"""Tests for FastAPI tenant, upload, auth, and webhook endpoints."""

import tempfile
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

import tests  # noqa: F401
from app import api as api_mod
from app.bot import START_MESSAGE
from app.models import Bot as BotModel, Document as DocModel, Tenant


class _FakeResult:
    def __init__(self, items):
        self._items = items

    def scalar_one_or_none(self):
        return self._items[0] if self._items else None

    def scalars(self):
        items = self._items

        class _Scalars:
            def all(self):
                return items

        return _Scalars()


class _InMemoryDB:
    def __init__(self):
        self.tenants: dict[uuid.UUID, Tenant] = {}
        self.bots: dict[uuid.UUID, BotModel] = {}
        self.docs: dict[uuid.UUID, DocModel] = {}

    def session(self):
        db = self

        class _Session:
            def __init__(self):
                self._pending = []

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            def add(self, obj):
                if getattr(obj, "id", None) is None:
                    obj.id = uuid.uuid4()
                if getattr(obj, "created_at", None) is None:
                    obj.created_at = datetime.now(timezone.utc)
                self._pending.append(obj)

            async def flush(self):
                await self.commit()

            async def commit(self):
                for obj in self._pending:
                    if isinstance(obj, Tenant):
                        db.tenants[obj.id] = obj
                    elif isinstance(obj, BotModel):
                        db.bots[obj.id] = obj
                    elif isinstance(obj, DocModel):
                        db.docs[obj.id] = obj
                self._pending.clear()

            async def rollback(self):
                self._pending.clear()

            async def refresh(self, obj):
                return None

            async def delete(self, obj):
                if isinstance(obj, Tenant):
                    db.tenants.pop(obj.id, None)
                elif isinstance(obj, BotModel):
                    db.bots.pop(obj.id, None)
                elif isinstance(obj, DocModel):
                    db.docs.pop(obj.id, None)

            async def get(self, model, key):
                if model is Tenant:
                    return db.tenants.get(key)
                if model is BotModel:
                    return db.bots.get(key)
                if model is DocModel:
                    return db.docs.get(key)
                return None

            async def execute(self, stmt):
                sql = str(stmt)
                params = stmt.compile().params
                if "FROM bots" in sql:
                    if "telegram_token" in sql:
                        tok = next(iter(params.values()))
                        return _FakeResult([b for b in db.bots.values() if b.telegram_token == tok])
                    if "tenant_id" in sql:
                        tid = next(iter(params.values()))
                        return _FakeResult([b for b in db.bots.values() if b.tenant_id == tid])
                    return _FakeResult(list(db.bots.values())[:1])
                if "FROM tenants" in sql and "email" in sql:
                    email = next(iter(params.values()))
                    return _FakeResult([t for t in db.tenants.values() if t.email == email])
                if "FROM documents" in sql:
                    tid = next(iter(params.values()))
                    docs = [d for d in db.docs.values() if d.tenant_id == tid]
                    return _FakeResult(sorted(docs, key=lambda d: d.created_at, reverse=True))
                return _FakeResult([])

        return _Session()


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = _InMemoryDB()
        self.tg_bot = MagicMock()
        self.tg_bot.defaults = None
        self.tg_bot.get_me = AsyncMock(return_value=SimpleNamespace(username="shoppady_test_bot"))
        self.tg_bot.set_webhook = AsyncMock()
        self.tg_bot.send_chat_action = AsyncMock()
        self.tg_bot.send_message = AsyncMock()

        self.patches = [
            patch.object(api_mod, "SessionLocal", self.db.session),
            patch.object(api_mod, "Bot", return_value=self.tg_bot),
        ]
        for p in self.patches:
            p.start()

        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api_mod.app),
            base_url="http://test",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        for p in reversed(self.patches):
            p.stop()

    async def test_health(self):
        res = await self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok"})

    async def test_create_tenants_empty_email_and_duplicate_token(self):
        with patch.dict("os.environ", {"WEBHOOK_URL": "https://bot.example.com"}):
            r1 = await self.client.post(
                "/tenants",
                json={"name": "Shop A", "email": "", "telegram_token": "tok-1"},
            )
            self.assertEqual(r1.status_code, 200)
            body1 = r1.json()
            self.assertIn("api_key", body1)
            self.assertEqual(body1["bot_username"], "shoppady_test_bot")
            self.assertTrue(body1["webhook_url"].endswith(f"/webhook/{body1['bot_id']}"))

            r2 = await self.client.post(
                "/tenants",
                json={"name": "Shop B", "email": "   ", "telegram_token": "tok-2"},
            )
            self.assertEqual(r2.status_code, 200)

            r_dup = await self.client.post(
                "/tenants",
                json={"name": "Shop C", "email": None, "telegram_token": "tok-1"},
            )
            self.assertEqual(r_dup.status_code, 409)

    async def test_tenant_auth_and_doc_upload_sanitization(self):
        created = (
            await self.client.post(
                "/tenants",
                json={"name": "Acme", "email": "a@example.com", "telegram_token": "tok-acme"},
            )
        ).json()
        tid = created["tenant_id"]
        api_key = created["api_key"]

        # Auth enforced on GET /tenants/{id} and POST /tenants/{id}/docs
        self.assertEqual((await self.client.get(f"/tenants/{tid}")).status_code, 401)
        self.assertEqual(
            (await self.client.get(f"/tenants/{tid}", headers={"Authorization": "Bearer wrong"})).status_code,
            403,
        )

        # Unsupported extension rejected
        bad_ext = await self.client.post(
            f"/tenants/{tid}/docs",
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": ("script.exe", b"binary", "application/octet-stream")},
        )
        self.assertEqual(bad_ext.status_code, 400)

        # Path traversal filename sanitized & file persisted for re-ingest
        captured: list[tuple[Path, str | None]] = []

        async def fake_ingest_file(path: Path, collection: str, document_id: str | None = None):
            captured.append((path, document_id))
            self.assertTrue(path.exists())
            return 3

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(api_mod, "DOCS_DIR", Path(tmp), create=True), patch(
                "app.tenants.DOCS_DIR", Path(tmp)
            ), patch.object(api_mod, "ingest_file", side_effect=fake_ingest_file), patch.object(
                api_mod, "delete_vectors_for_document", AsyncMock()
            ):
                ok_upload = await self.client.post(
                    f"/tenants/{tid}/docs",
                    headers={"Authorization": f"Bearer {api_key}"},
                    files={"file": ("../../etc/faq.md", b"# FAQ\nHello", "text/markdown")},
                )
                self.assertEqual(ok_upload.status_code, 200)
                up = ok_upload.json()
                self.assertEqual(up["filename"], "faq.md")
                self.assertEqual(up["chunks_ingested"], 3)
                self.assertEqual(up["status"], "ingested")
                self.assertTrue(captured[0][0].exists())
                self.assertEqual(captured[0][1], up["document_id"])

                info = await self.client.get(
                    f"/tenants/{tid}",
                    headers={"X-API-Key": api_key},
                )
                self.assertEqual(info.status_code, 200)
                self.assertEqual(len(info.json()["documents"]), 1)
                self.assertEqual(info.json()["documents"][0]["filename"], "faq.md")

                reingest = await self.client.post(
                    f"/tenants/{tid}/docs/{up['document_id']}/reingest",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                self.assertEqual(reingest.status_code, 200)
                self.assertEqual(reingest.json()["chunks_ingested"], 3)

                deleted = await self.client.delete(
                    f"/tenants/{tid}/docs/{up['document_id']}",
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                self.assertEqual(deleted.status_code, 200)
                after = await self.client.get(
                    f"/tenants/{tid}",
                    headers={"X-API-Key": api_key},
                )
                self.assertEqual(after.json()["documents"], [])

    async def test_webhook_secret_start_and_message(self):
        created = (
            await self.client.post(
                "/tenants",
                json={"name": "Acme", "email": None, "telegram_token": "tok-hook"},
            )
        ).json()
        bot_id = uuid.UUID(created["bot_id"])
        secret = self.db.bots[bot_id].webhook_secret

        # Wrong secret -> 403
        bad = await self.client.post(
            f"/webhook/{bot_id}",
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
            json={"update_id": 1},
        )
        self.assertEqual(bad.status_code, 403)

        # /start command
        start_res = await self.client.post(
            f"/webhook/{bot_id}",
            headers={"X-Telegram-Bot-Api-Secret-Token": secret},
            json={
                "update_id": 2,
                "message": {
                    "message_id": 10,
                    "date": 1700000000,
                    "chat": {"id": 555, "type": "private"},
                    "text": "/start",
                },
            },
        )
        self.assertEqual(start_res.status_code, 200)
        self.tg_bot.send_message.assert_awaited_with(chat_id=555, text=START_MESSAGE)

        # Normal message -> invokes tenant graph
        fake_graph = MagicMock()
        fake_graph.ainvoke = AsyncMock(
            return_value={"messages": [SimpleNamespace(type="ai", content="Here is your answer.")]}
        )
        with patch.object(api_mod, "_build_graph_for_tenant", AsyncMock(return_value=fake_graph)):
            msg_res = await self.client.post(
                f"/webhook/{bot_id}",
                headers={"X-Telegram-Bot-Api-Secret-Token": secret},
                json={
                    "update_id": 3,
                    "message": {
                        "message_id": 11,
                        "date": 1700000001,
                        "chat": {"id": 555, "type": "private"},
                        "text": "What is your return policy?",
                    },
                },
            )
        self.assertEqual(msg_res.status_code, 200)
        fake_graph.ainvoke.assert_awaited_once()
        cfg = fake_graph.ainvoke.call_args.kwargs["config"]
        self.assertEqual(cfg["configurable"]["thread_id"], f"{created['tenant_id']}:555")
        self.tg_bot.send_message.assert_awaited_with(chat_id=555, text="Here is your answer.")

        # Graph error -> still returns 200 and sends friendly fallback message
        failing_graph = MagicMock()
        failing_graph.ainvoke = AsyncMock(side_effect=RuntimeError("boom"))
        with patch.object(api_mod, "_build_graph_for_tenant", AsyncMock(return_value=failing_graph)):
            err_res = await self.client.post(
                f"/webhook/{bot_id}",
                headers={"X-Telegram-Bot-Api-Secret-Token": secret},
                json={
                    "update_id": 4,
                    "message": {
                        "message_id": 12,
                        "date": 1700000002,
                        "chat": {"id": 555, "type": "private"},
                        "text": "Trigger error",
                    },
                },
            )
        self.assertEqual(err_res.status_code, 200)
        self.assertIn("something went wrong", self.tg_bot.send_message.call_args.kwargs["text"].lower())

    async def test_serves_built_frontend_and_preserves_api_404s(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            (dist / "index.html").write_text("<html><body>Support Bot SaaS</body></html>", encoding="utf-8")
            (dist / "assets").mkdir()
            (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")

            with patch.dict("os.environ", {"FRONTEND_DIST": str(dist)}):
                root_res = await self.client.get("/")
                self.assertEqual(root_res.status_code, 200)
                self.assertIn("Support Bot SaaS", root_res.text)

                asset_res = await self.client.get("/assets/app.js")
                self.assertEqual(asset_res.status_code, 200)
                self.assertIn("console.log('ok')", asset_res.text)

                spa_res = await self.client.get("/dashboard/bots")
                self.assertEqual(spa_res.status_code, 200)
                self.assertIn("Support Bot SaaS", spa_res.text)

                missing_api = await self.client.get(f"/tenants/{uuid.uuid4()}")
                self.assertEqual(missing_api.status_code, 404)
