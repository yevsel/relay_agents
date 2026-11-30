"""Tests for RAG document loading and ingestion."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import tests  # noqa: F401
from app.rag import ingest as ingest_mod


class RagIngestTests(unittest.IsolatedAsyncioTestCase):
    def test_load_file_and_load_documents(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "faq.md").write_text("# Refund\nWithin 48 hours.", encoding="utf-8")
            (root / "notes.txt").write_text("Shipping takes 1-3 days.", encoding="utf-8")
            (root / "empty.txt").write_text("   \n", encoding="utf-8")
            (root / "ignored.exe").write_bytes(b"\x00\x01")

            docs = ingest_mod.load_documents(root)
            self.assertEqual(len(docs), 2)
            sources = {d.metadata["source"] for d in docs}
            self.assertEqual(sources, {"faq.md", "notes.txt"})

    async def test_ingest_file_only_ingests_single_file(self):
        fake_store = MagicMock()
        fake_store.aadd_documents = AsyncMock()
        fake_store.adelete_collection = AsyncMock()
        fake_store.acreate_collection = AsyncMock()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "first.txt"
            second = root / "second.txt"
            first.write_text("First document content.", encoding="utf-8")
            second.write_text("Second document content.", encoding="utf-8")

            with patch.object(ingest_mod, "get_vector_store", AsyncMock(return_value=fake_store)):
                n = await ingest_mod.ingest_file(second, collection="faq_test", document_id="doc-1")

        self.assertEqual(n, 1)
        fake_store.aadd_documents.assert_awaited_once()
        added_chunks = fake_store.aadd_documents.call_args.args[0]
        self.assertEqual(len(added_chunks), 1)
        self.assertEqual(added_chunks[0].metadata["source"], "second.txt")
        self.assertEqual(added_chunks[0].metadata["document_id"], "doc-1")
        self.assertEqual(fake_store.aadd_documents.call_args.kwargs.get("ids"), ["doc-1:0"])
        fake_store.adelete_collection.assert_not_called()

    async def test_ingest_directory_with_reset(self):
        fake_store = MagicMock()
        fake_store.aadd_documents = AsyncMock()
        fake_store.adelete_collection = AsyncMock()
        fake_store.acreate_collection = AsyncMock()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "faq.txt").write_text("FAQ content here.", encoding="utf-8")

            with patch.object(ingest_mod, "get_vector_store", AsyncMock(return_value=fake_store)):
                n = await ingest_mod.ingest_directory(root, reset=True, collection="faq_test")

        self.assertEqual(n, 1)
        fake_store.adelete_collection.assert_awaited_once()
        fake_store.acreate_collection.assert_awaited_once()
        fake_store.aadd_documents.assert_awaited_once()
