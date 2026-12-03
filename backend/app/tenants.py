"""Tenant helpers: collection naming, API key auth, bot & document helpers."""

import hashlib
import hmac
import secrets
import shutil
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import DOCS_DIR
from app.models import Bot, Document, Tenant
from app.security import encrypt_telegram_token, telegram_token_fingerprint


def collection_name(tenant_id: uuid.UUID) -> str:
    return f"faq_{tenant_id.hex}"


def tenant_doc_dir(tenant_id: uuid.UUID, document_id: uuid.UUID) -> Path:
    return DOCS_DIR / "tenants" / tenant_id.hex / document_id.hex


def stored_doc_path(tenant_id: uuid.UUID, document_id: uuid.UUID, filename: str) -> Path:
    return tenant_doc_dir(tenant_id, document_id) / Path(filename).name


def persist_uploaded_file(tenant_id: uuid.UUID, document_id: uuid.UUID, filename: str, content: bytes) -> Path:
    target_dir = tenant_doc_dir(tenant_id, document_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    for existing in target_dir.iterdir():
        if existing.is_file():
            existing.unlink()
    target = target_dir / Path(filename).name
    target.write_bytes(content)
    return target


def remove_stored_doc(tenant_id: uuid.UUID, document_id: uuid.UUID) -> None:
    target_dir = tenant_doc_dir(tenant_id, document_id)
    if target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str]:
    """Return (plaintext_api_key, sha256_hex_hash)."""
    raw = f"sb_{secrets.token_urlsafe(32)}"
    return raw, hash_api_key(raw)


def verify_api_key(api_key: str, expected_hash: str | None) -> bool:
    if not api_key or not expected_hash:
        return False
    return hmac.compare_digest(hash_api_key(api_key), expected_hash)


async def create_tenant(
    session: AsyncSession,
    name: str,
    email: str | None = None,
    api_key_hash: str | None = None,
) -> Tenant:
    tenant = Tenant(name=name, email=email, api_key_hash=api_key_hash)
    session.add(tenant)
    await session.commit()
    await session.refresh(tenant)
    return tenant


async def get_tenant_by_email(session: AsyncSession, email: str) -> Tenant | None:
    result = await session.execute(select(Tenant).where(Tenant.email == email))
    return result.scalar_one_or_none()


async def register_bot(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    token: str,
    username: str | None = None,
    secret: str | None = None,
) -> Bot:
    bot = Bot(
        tenant_id=tenant_id,
        telegram_token=encrypt_telegram_token(token),
        telegram_token_fingerprint=telegram_token_fingerprint(token),
        bot_username=username,
        webhook_secret=secret,
    )
    session.add(bot)
    await session.commit()
    await session.refresh(bot)
    return bot


async def get_bot(session: AsyncSession, bot_id: uuid.UUID) -> Bot | None:
    return await session.get(Bot, bot_id)


async def get_bot_by_token(session: AsyncSession, token: str) -> Bot | None:
    result = await session.execute(
        select(Bot).where(Bot.telegram_token_fingerprint == telegram_token_fingerprint(token))
    )
    bot = result.scalar_one_or_none()
    if bot:
        return bot
    # Compatibility for rows created before token encryption/fingerprints.
    result = await session.execute(select(Bot).where(Bot.telegram_token == token))
    return result.scalar_one_or_none()


async def list_documents(session: AsyncSession, tenant_id: uuid.UUID) -> list[Document]:
    result = await session.execute(
        select(Document)
        .where(Document.tenant_id == tenant_id)
        .order_by(Document.created_at.desc())
    )
    return list(result.scalars().all())
