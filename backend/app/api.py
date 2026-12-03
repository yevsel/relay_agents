"""FastAPI app: health, tenant management, doc upload, and Telegram webhooks."""

import asyncio
import hmac
import logging
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from telegram import Bot, Update
from starlette.concurrency import run_in_threadpool
from starlette.middleware.cors import CORSMiddleware

from app.bot import START_MESSAGE, chunk_text, extract_reply
from app.db import SessionLocal, init_db
from app.models import Bot as BotModel, Document, Tenant, TelegramUpdate
from app.rag.ingest import SUPPORTED_EXTENSIONS, ingest_documents, ingest_file, load_webpage
from app.rag.vector_store import close_vector_store, delete_vectors_for_document, get_vector_store
from app.auth import email_from_request, owner_from_request
from app.security import decrypt_telegram_token, encrypt_telegram_token, telegram_token_fingerprint
from app.tenants import (
    collection_name,
    generate_api_key,
    get_bot,
    get_bot_by_token,
    get_tenant_by_email,
    list_documents,
    persist_uploaded_file,
    remove_stored_doc,
    stored_doc_path,
    verify_api_key,
)
# Gmail integration removed

logger = logging.getLogger(__name__)
WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "/webhook")

# Shared checkpointer (initialized in lifespan) and graph cache.
_checkpointer = None
_graph_cache: dict[uuid.UUID, object] = {}


def set_checkpointer(cp) -> None:
    global _checkpointer
    _checkpointer = cp


class CreateTenantRequest(BaseModel):
    name: str
    email: str | None = None
    telegram_token: str


class CreateWebpageRequest(BaseModel):
    url: str


def _extract_api_key(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("X-API-Key", "").strip()


def _require_tenant_auth(tenant: Tenant, request: Request) -> None:
    if not tenant.api_key_hash:
        return
    api_key = _extract_api_key(request)
    if not api_key:
        raise HTTPException(status_code=401, detail="missing API key")
    if not verify_api_key(api_key, tenant.api_key_hash):
        raise HTTPException(status_code=403, detail="invalid API key")


async def _build_graph_for_tenant(tenant_id: uuid.UUID):
    if tenant_id in _graph_cache:
        return _graph_cache[tenant_id]

    from app.graph.builder import build_graph
    from app.llm import get_chat_llm

    llm = get_chat_llm()

    store = await get_vector_store(collection_name(tenant_id))
    graph = build_graph(_checkpointer, store, llm)
    _graph_cache[tenant_id] = graph
    return graph


@asynccontextmanager
async def lifespan(app: FastAPI):
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    from app.config import DATABASE_URL

    await init_db()
    async with AsyncPostgresSaver.from_conn_string(DATABASE_URL) as checkpointer:
        await checkpointer.setup()
        set_checkpointer(checkpointer)
        update_worker = asyncio.create_task(_telegram_update_worker())

        try:
            yield
        finally:
            update_worker.cancel()
            try:
                await update_worker
            except asyncio.CancelledError:
                pass
            set_checkpointer(None)
            _graph_cache.clear()
            await close_vector_store()


app = FastAPI(title="Relay Agents", lifespan=lifespan)


# ---------- Health ----------
@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


# ---------- Tenants ----------
tenants_router = APIRouter(prefix="/tenants", tags=["tenants"])


@tenants_router.post("")
async def create_tenant_endpoint(payload: CreateTenantRequest, request: Request) -> dict:
    name = payload.name.strip()
    email = (payload.email or "").strip() or None
    token = payload.telegram_token.strip()
    if not name or not token:
        raise HTTPException(status_code=400, detail="name and telegram_token required")
    try:
        encrypted_token = encrypt_telegram_token(token)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    owner_id = owner_from_request(request)

    async with SessionLocal() as session:
        if await get_bot_by_token(session, token):
            raise HTTPException(status_code=409, detail="telegram token already registered")
        if email and await get_tenant_by_email(session, email):
            raise HTTPException(status_code=409, detail="email already registered")

    # Validate the bot token with Telegram.
    bot = Bot(token=token)
    try:
        me = await bot.get_me()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"invalid telegram token: {exc}")

    api_key, api_key_hash = generate_api_key()
    secret = secrets.token_urlsafe(24)

    async with SessionLocal() as session:
        tenant = Tenant(name=name, email=email, api_key_hash=api_key_hash, owner_id=owner_id)
        session.add(tenant)
        await session.flush()
        bot_row = BotModel(
            tenant_id=tenant.id,
            telegram_token=encrypted_token,
            telegram_token_fingerprint=telegram_token_fingerprint(token),
            bot_username=me.username,
            webhook_secret=secret,
        )
        session.add(bot_row)
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise HTTPException(status_code=409, detail="tenant or bot already exists") from exc
        await session.refresh(tenant)
        await session.refresh(bot_row)

    # Set webhook to our per-bot URL.
    webhook_url = os.getenv("WEBHOOK_URL")
    full_webhook_url = None
    if webhook_url:
        full_webhook_url = f"{webhook_url.rstrip('/')}{WEBHOOK_PATH}/{bot_row.id}"
        await bot.set_webhook(url=full_webhook_url, secret_token=secret, drop_pending_updates=True)

    return {
        "tenant_id": str(tenant.id),
        "bot_id": str(bot_row.id),
        "bot_username": me.username,
        "webhook_url": full_webhook_url,
        "api_key": api_key,
    }


@tenants_router.get("/{tenant_id}")
async def get_tenant(tenant_id: uuid.UUID, request: Request) -> dict:
    async with SessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="tenant not found")
        _require_tenant_auth(tenant, request)
        result = await session.execute(
            select(BotModel).where(BotModel.tenant_id == tenant_id)
        )
        bots = result.scalars().all()
        docs = await list_documents(session, tenant_id)
        return {
            "tenant_id": str(tenant.id),
            "name": tenant.name,
            "email": tenant.email,
            "bots": [{"id": str(b.id), "username": b.bot_username} for b in bots],
            "documents": [
                {
                    "id": str(d.id),
                    "filename": d.filename,
                    "source_type": d.source_type,
                    "source_url": d.source_url,
                    "status": d.status,
                    "chunks_count": d.chunks_count,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
                for d in docs
            ],
        }


@tenants_router.post("/{tenant_id}/docs")
async def upload_doc(tenant_id: uuid.UUID, file: UploadFile, request: Request) -> dict:
    async with SessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="tenant not found")
        _require_tenant_auth(tenant, request)

    safe_name = Path(file.filename or "doc.txt").name or "doc.txt"
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"unsupported file type '{suffix}'; allowed: {sorted(SUPPORTED_EXTENSIONS)}",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="uploaded file is empty")

    async with SessionLocal() as session:
        doc = Document(tenant_id=tenant_id, filename=safe_name, status="pending", chunks_count=0)
        session.add(doc)
        await session.commit()
        await session.refresh(doc)

    try:
        target = persist_uploaded_file(tenant_id, doc.id, safe_name, content)
        n = await ingest_file(target, collection=collection_name(tenant_id), document_id=str(doc.id))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Document ingestion failed for tenant %s", tenant_id)
        async with SessionLocal() as session:
            db_doc = await session.get(Document, doc.id)
            if db_doc:
                db_doc.status = "failed"
                await session.commit()
        raise HTTPException(status_code=500, detail=f"ingestion failed: {exc}") from exc

    async with SessionLocal() as session:
        db_doc = await session.get(Document, doc.id)
        if db_doc:
            db_doc.status = "ingested"
            db_doc.chunks_count = n
            await session.commit()

    return {
        "document_id": str(doc.id),
        "tenant_id": str(tenant_id),
        "chunks_ingested": n,
        "filename": safe_name,
        "status": "ingested",
    }


@tenants_router.post("/{tenant_id}/webpages")
async def add_webpage(tenant_id: uuid.UUID, payload: CreateWebpageRequest, request: Request) -> dict:
    async with SessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="tenant not found")
        _require_tenant_auth(tenant, request)

    url = payload.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="webpage URL is required")
    if len(url.encode("utf-8")) > 2048:
        raise HTTPException(status_code=400, detail="webpage URLs must be 2048 bytes or shorter")
    try:
        web_document = await run_in_threadpool(load_webpage, url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.info("Unable to scrape webpage for tenant %s: %s", tenant_id, exc)
        raise HTTPException(status_code=422, detail="Could not read that webpage. Check the URL and try again.") from exc

    source_url = web_document.metadata["source"]
    async with SessionLocal() as session:
        existing = (await session.execute(
            select(Document).where(Document.tenant_id == tenant_id, Document.source_url == source_url)
        )).scalar_one_or_none()
        if existing:
            raise HTTPException(status_code=409, detail="That webpage is already in your knowledge base")
        title = str(web_document.metadata.get("title") or source_url)
        doc = Document(
            tenant_id=tenant_id,
            filename=title[:512],
            source_type="webpage",
            source_url=source_url,
            status="pending",
            chunks_count=0,
        )
        session.add(doc)
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise HTTPException(status_code=409, detail="That webpage is already in your knowledge base") from exc
        await session.refresh(doc)

    try:
        chunks = await ingest_documents(
            [web_document],
            collection=collection_name(tenant_id),
            document_id=str(doc.id),
        )
        if chunks < 1:
            raise ValueError("No readable content was found to add to the knowledge base.")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Webpage ingestion failed for tenant %s", tenant_id)
        async with SessionLocal() as session:
            db_doc = await session.get(Document, doc.id)
            if db_doc:
                db_doc.status = "failed"
                await session.commit()
        raise HTTPException(status_code=500, detail="The webpage was fetched but could not be added to the knowledge base") from exc

    async with SessionLocal() as session:
        db_doc = await session.get(Document, doc.id)
        if db_doc:
            db_doc.status = "ingested"
            db_doc.chunks_count = chunks
            await session.commit()

    return {
        "document_id": str(doc.id),
        "tenant_id": str(tenant_id),
        "chunks_ingested": chunks,
        "filename": doc.filename,
        "source_type": "webpage",
        "source_url": source_url,
        "status": "ingested",
    }


@tenants_router.post("/{tenant_id}/docs/{document_id}/reingest")
async def reingest_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    file: UploadFile | None = File(None),
) -> dict:
    """Re-scrape a webpage or re-index a stored/replaced file into the tenant collection."""
    async with SessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="tenant not found")
        _require_tenant_auth(tenant, request)
        doc = await session.get(Document, document_id)
        if not doc or doc.tenant_id != tenant_id:
            raise HTTPException(status_code=404, detail="document not found")
        source_type = doc.source_type
        source_url = doc.source_url
        filename = doc.filename
        previous_source = doc.source_url or doc.filename

    collection = collection_name(tenant_id)
    try:
        if source_type == "webpage":
            if not source_url:
                raise HTTPException(status_code=400, detail="webpage has no source URL to re-ingest")
            try:
                web_document = await run_in_threadpool(load_webpage, source_url)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            except Exception as exc:  # noqa: BLE001
                logger.info("Unable to re-scrape webpage for tenant %s: %s", tenant_id, exc)
                raise HTTPException(status_code=422, detail="Could not read that webpage. Check the URL and try again.") from exc
            await delete_vectors_for_document(collection, str(document_id), source=previous_source)
            chunks = await ingest_documents([web_document], collection=collection, document_id=str(document_id))
            if chunks < 1:
                raise ValueError("No readable content was found to add to the knowledge base.")
            title = str(web_document.metadata.get("title") or source_url)[:512]
            async with SessionLocal() as session:
                db_doc = await session.get(Document, document_id)
                if db_doc:
                    db_doc.filename = title
                    db_doc.source_url = web_document.metadata.get("source") or source_url
                    db_doc.status = "ingested"
                    db_doc.chunks_count = chunks
                    await session.commit()
            return {
                "document_id": str(document_id),
                "tenant_id": str(tenant_id),
                "chunks_ingested": chunks,
                "filename": title,
                "source_type": "webpage",
                "source_url": source_url,
                "status": "ingested",
            }

        # File document: optional replacement upload, otherwise re-read stored bytes.
        if file is not None and file.filename:
            safe_name = Path(file.filename).name or filename
            suffix = Path(safe_name).suffix.lower()
            if suffix not in SUPPORTED_EXTENSIONS:
                raise HTTPException(
                    status_code=400,
                    detail=f"unsupported file type '{suffix}'; allowed: {sorted(SUPPORTED_EXTENSIONS)}",
                )
            content = await file.read()
            if not content:
                raise HTTPException(status_code=400, detail="uploaded file is empty")
            target = persist_uploaded_file(tenant_id, document_id, safe_name, content)
            filename = safe_name
        else:
            target = stored_doc_path(tenant_id, document_id, filename)
            if not target.exists():
                raise HTTPException(
                    status_code=409,
                    detail="Original file is not stored. Upload a replacement file to re-ingest.",
                )

        await delete_vectors_for_document(collection, str(document_id), source=previous_source)
        chunks = await ingest_file(target, collection=collection, document_id=str(document_id))
        if chunks < 1:
            raise ValueError("No readable content was found to add to the knowledge base.")
        async with SessionLocal() as session:
            db_doc = await session.get(Document, document_id)
            if db_doc:
                db_doc.filename = filename
                db_doc.status = "ingested"
                db_doc.chunks_count = chunks
                await session.commit()
        return {
            "document_id": str(document_id),
            "tenant_id": str(tenant_id),
            "chunks_ingested": chunks,
            "filename": filename,
            "source_type": "file",
            "status": "ingested",
        }
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("Re-ingestion failed for document %s tenant %s", document_id, tenant_id)
        async with SessionLocal() as session:
            db_doc = await session.get(Document, document_id)
            if db_doc:
                db_doc.status = "failed"
                await session.commit()
        raise HTTPException(status_code=500, detail=f"re-ingestion failed: {exc}") from exc


@tenants_router.delete("/{tenant_id}/docs/{document_id}")
async def delete_document(tenant_id: uuid.UUID, document_id: uuid.UUID, request: Request) -> dict:
    async with SessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="tenant not found")
        _require_tenant_auth(tenant, request)
        doc = await session.get(Document, document_id)
        if not doc or doc.tenant_id != tenant_id:
            raise HTTPException(status_code=404, detail="document not found")
        source = doc.source_url or doc.filename
        await session.delete(doc)
        await session.commit()

    await delete_vectors_for_document(collection_name(tenant_id), str(document_id), source=source)
    remove_stored_doc(tenant_id, document_id)
    return {"document_id": str(document_id), "status": "deleted"}


@app.get("/workspaces")
async def list_my_tenants(request: Request) -> dict:
    owner_id = owner_from_request(request)
    if not owner_id:
        raise HTTPException(status_code=401, detail="login required")
    email = email_from_request(request)
    async with SessionLocal() as session:
        from sqlalchemy import and_, or_

        conditions = [Tenant.owner_id == owner_id]
        if email:
            conditions.append(and_(Tenant.owner_id.is_(None), Tenant.email == email))
        result = await session.execute(
            select(Tenant).where(or_(*conditions))
        )
        tenants = result.scalars().all()
        # Backfill owner_id only for ownerless tenants that match the caller's email.
        for t in tenants:
            if t.owner_id is None:
                t.owner_id = owner_id
        await session.commit()
        out = []
        for t in tenants:
            bots = (await session.execute(select(BotModel).where(BotModel.tenant_id == t.id))).scalars().all()
            docs = await list_documents(session, t.id)
            out.append({
                "tenant_id": str(t.id),
                "name": t.name,
                "email": t.email,
                "bots": [{"id": str(b.id), "username": b.bot_username} for b in bots],
                "documents": [{"id": str(d.id), "filename": d.filename, "status": d.status, "chunks_count": d.chunks_count} for d in docs],
            })
        return {"tenants": out}


@tenants_router.post("/{tenant_id}/rotate-key")
async def rotate_api_key(tenant_id: uuid.UUID, request: Request) -> dict:
    owner_id = owner_from_request(request)
    async with SessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        if not tenant:
            raise HTTPException(status_code=404, detail="tenant not found")
        if tenant.owner_id and owner_id and tenant.owner_id != owner_id:
            raise HTTPException(status_code=403, detail="not your workspace")
        if tenant.owner_id is None and owner_id:
            tenant.owner_id = owner_id
            await session.commit()
        if owner_id and tenant.owner_id and tenant.owner_id != owner_id:
            raise HTTPException(status_code=403, detail="not your tenant")
    api_key, api_key_hash = generate_api_key()
    async with SessionLocal() as session:
        tenant = await session.get(Tenant, tenant_id)
        tenant.api_key_hash = api_key_hash
        if owner_id and not tenant.owner_id:
            tenant.owner_id = owner_id
        await session.commit()
    return {"tenant_id": str(tenant_id), "api_key": api_key}


app.include_router(tenants_router)
# gmail router removed


# ---------- Webhooks ----------
async def _process_bot_update(bot_row: BotModel, data: dict, record_id: uuid.UUID) -> None:
    outcome = "processed"
    last_error = None
    try:
        tg_bot = Bot(token=decrypt_telegram_token(bot_row.telegram_token))
        update = Update.de_json(data, tg_bot)
        if not update or not update.message or not update.message.text or not update.effective_chat:
            return

        chat_id = update.effective_chat.id
        text = update.message.text
        if text.strip().split()[0].split("@")[0] == "/start":
            await tg_bot.send_message(chat_id=chat_id, text=START_MESSAGE)
            return

        tenant_id = bot_row.tenant_id
        graph = await _build_graph_for_tenant(tenant_id)
        thread_id = f"{tenant_id}:{chat_id}"
        try:
            await tg_bot.send_chat_action(chat_id=chat_id, action="typing")
        except Exception:  # noqa: BLE001
            pass

        try:
            from langchain_core.messages import HumanMessage

            result = await graph.ainvoke(
                {"messages": [HumanMessage(content=text)]},
                config={"configurable": {"thread_id": thread_id}},
            )
            reply = extract_reply(result)
        except Exception:  # noqa: BLE001
            logger.exception("Webhook graph invocation failed for bot %s", bot_row.id)
            reply = "Sorry, something went wrong while processing your request. Please try again."

        for chunk in chunk_text(reply):
            await tg_bot.send_message(chat_id=chat_id, text=chunk)
    except asyncio.CancelledError:
        outcome = "failed"
        last_error = "Worker stopped during update processing"
        raise
    except Exception as exc:
        outcome = "failed"
        last_error = str(exc)[:2000]
        raise
    finally:
        async with SessionLocal() as session:
            update_record = await session.get(TelegramUpdate, record_id)
            if update_record:
                update_record.status = outcome
                update_record.last_error = last_error
                if outcome == "processed":
                    update_record.payload = None
                await session.commit()


async def _claim_telegram_update() -> tuple[uuid.UUID, uuid.UUID, dict] | None:
    """Lease one durable webhook job, reclaiming work abandoned by a dead process."""
    now = datetime.now(timezone.utc)
    max_attempts = 5
    lease_expired = now - timedelta(minutes=5)
    retry_after = now - timedelta(seconds=30)

    async with SessionLocal() as session:
        await session.execute(
            update(TelegramUpdate)
            .where(
                TelegramUpdate.status == "processing",
                TelegramUpdate.attempts >= max_attempts,
                TelegramUpdate.claimed_at <= lease_expired,
            )
            .values(status="failed", last_error="Worker lease expired after retry limit")
        )
        result = await session.execute(
            select(TelegramUpdate)
            .where(
                or_(
                    TelegramUpdate.status == "queued",
                    and_(
                        TelegramUpdate.status == "failed",
                        TelegramUpdate.attempts < max_attempts,
                        TelegramUpdate.claimed_at <= retry_after,
                    ),
                    and_(
                        TelegramUpdate.status == "processing",
                        TelegramUpdate.attempts < max_attempts,
                        TelegramUpdate.claimed_at <= lease_expired,
                    ),
                )
            )
            .order_by(TelegramUpdate.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        record = result.scalar_one_or_none()
        if not record:
            await session.commit()
            return None
        record.status = "processing"
        record.claimed_at = now
        record.attempts += 1
        await session.commit()
        return record.id, record.bot_id, record.payload


async def _telegram_update_worker() -> None:
    """Process webhook records from Postgres so accepted work survives restarts."""
    while True:
        try:
            job = await _claim_telegram_update()
            if job is None:
                await asyncio.sleep(1)
                continue
            record_id, bot_id, payload = job
            async with SessionLocal() as session:
                bot_row = await session.get(BotModel, bot_id)
            if not bot_row or not payload:
                async with SessionLocal() as session:
                    record = await session.get(TelegramUpdate, record_id)
                    if record:
                        record.status = "failed"
                        record.last_error = "Bot or update payload is unavailable"
                        await session.commit()
                continue
            await _process_bot_update(bot_row, payload, record_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Telegram update worker failed")
            await asyncio.sleep(1)


async def _schedule_bot_webhook(
    bot_row: BotModel,
    request: Request,
    check_secret: bool = True,
) -> Response:
    if check_secret and not bot_row.webhook_secret:
        logger.error("Bot %s has no Telegram webhook secret configured", bot_row.id)
        raise HTTPException(status_code=503, detail="webhook secret is not configured")
    if check_secret:
        header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(header_secret, bot_row.webhook_secret):
            raise HTTPException(status_code=403, detail="bad secret")

    data = await request.json()
    try:
        update_id = int(data["update_id"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=400, detail="missing or invalid update_id")

    record = TelegramUpdate(
        bot_id=bot_row.id,
        update_id=update_id,
        status="queued",
        payload=data,
    )
    async with SessionLocal() as session:
        session.add(record)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            # Telegram retries are acknowledged without processing the update twice.
            return Response(status_code=200)
        await session.refresh(record)

    return Response(status_code=200)


@app.post(f"{WEBHOOK_PATH}/{{bot_id}}")
async def tenant_webhook(
    bot_id: uuid.UUID,
    request: Request,
) -> Response:
    async with SessionLocal() as session:
        bot_row = await get_bot(session, bot_id)
    if not bot_row:
        raise HTTPException(status_code=404, detail="bot not found")
    return await _schedule_bot_webhook(bot_row, request, check_secret=True)


# ---------- Legacy single-webhook (back-compat) ----------
@app.post(WEBHOOK_PATH)
async def legacy_webhook(request: Request) -> Response:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise HTTPException(status_code=400, detail="no bot configured")
    async with SessionLocal() as session:
        bot_row = await get_bot_by_token(session, token)
        if not bot_row:
            result = await session.execute(select(BotModel).limit(1))
            bot_row = result.scalar_one_or_none()
    if not bot_row:
        raise HTTPException(status_code=404, detail="no bots registered")
    expected_secret = os.getenv("WEBHOOK_SECRET", "")
    if expected_secret:
        header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(header_secret, expected_secret):
            raise HTTPException(status_code=403, detail="bad secret")
    return await _schedule_bot_webhook(bot_row, request, check_secret=False)


# ---------- Frontend (built React SPA) ----------
def find_frontend_dist() -> Path | None:
    """Locate the built frontend dist directory (Docker or local repo layout)."""
    candidates: list[Path] = []
    if env_dir := os.getenv("FRONTEND_DIST"):
        candidates.append(Path(env_dir))
    app_root = Path(__file__).resolve().parent.parent
    candidates.append(app_root / "frontend_dist")
    candidates.append(app_root.parent / "frontend" / "dist")
    for path in candidates:
        if (path / "index.html").is_file():
            return path
    return None


@app.get("/", include_in_schema=False)
async def serve_frontend_root():
    dist = find_frontend_dist()
    if not dist:
        raise HTTPException(status_code=404, detail="frontend not built")
    return FileResponse(dist / "index.html")


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_frontend_spa(full_path: str):
    if full_path.startswith(("tenants", "webhook", "health", "workspaces", "gmail")):
        raise HTTPException(status_code=404, detail="not found")
    dist = find_frontend_dist()
    if not dist:
        raise HTTPException(status_code=404, detail="not found")
    dist_resolved = dist.resolve()
    candidate = (dist_resolved / full_path).resolve()
    if candidate.is_file() and candidate.is_relative_to(dist_resolved):
        return FileResponse(candidate)
    if full_path.startswith("assets/"):
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(dist_resolved / "index.html")
