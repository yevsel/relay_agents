"""Ingest FAQ documents into the PGVector store."""

import logging
import ipaddress
import socket
from urllib.parse import urldefrag, urlsplit
from pathlib import Path

from langchain_core.documents import Document
from langchain_community.document_loaders import WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
import requests

from app.config import DOCS_DIR
from app.rag.vector_store import get_vector_store

logger = logging.getLogger(__name__)

TEXT_EXTENSIONS = {".txt", ".md", ".markdown"}
SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | {".pdf"}
MAX_WEBPAGE_BYTES = 5 * 1024 * 1024


def _validate_public_url(url: str) -> str:
    """Allow only public HTTP(S) destinations to limit SSRF exposure."""
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Enter a valid webpage URL.") from exc
    if parsed.scheme not in {"http", "https"} or not host or parsed.username or parsed.password:
        raise ValueError("Only public http:// or https:// webpage URLs are supported.")
    if port not in (None, 80, 443):
        raise ValueError("Only standard web ports are supported.")
    normalized_host = host.rstrip(".").lower()
    if normalized_host == "localhost" or normalized_host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Local and private network URLs cannot be scraped.")
    try:
        addresses = {ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(normalized_host, port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)}
    except (OSError, ValueError) as exc:
        raise ValueError("The webpage host could not be resolved.") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Local and private network URLs cannot be scraped.")
    return urldefrag(url)[0]


class PublicWebSession(requests.Session):
    """Requests session for WebBaseLoader that blocks redirects and private targets."""

    def request(self, method, url, **kwargs):
        _validate_public_url(url)
        kwargs["allow_redirects"] = False
        kwargs["stream"] = True
        response = super().request(method, url, **kwargs)
        connection = getattr(getattr(response.raw, "_connection", None), "sock", None)
        if connection:
            try:
                if not ipaddress.ip_address(connection.getpeername()[0]).is_global:
                    response.close()
                    raise ValueError("Local and private network URLs cannot be scraped.")
            except (OSError, ValueError) as exc:
                response.close()
                if isinstance(exc, ValueError) and "private network" in str(exc):
                    raise
                raise ValueError("Could not verify the webpage host address.") from exc
        if response.is_redirect:
            response.close()
            raise requests.HTTPError("This webpage redirects. Add its final URL instead.")
        declared_size = response.headers.get("Content-Length")
        if declared_size and declared_size.isdigit() and int(declared_size) > MAX_WEBPAGE_BYTES:
            response.close()
            raise ValueError("Webpages must be smaller than 5 MB.")
        chunks = []
        size = 0
        for chunk in response.iter_content(64 * 1024):
            size += len(chunk)
            if size > MAX_WEBPAGE_BYTES:
                response.close()
                raise ValueError("Webpages must be smaller than 5 MB.")
            chunks.append(chunk)
        response._content = b"".join(chunks)
        response._content_consumed = True
        response.close()
        return response


def load_webpage(url: str) -> Document:
    """Scrape one public webpage into a LangChain document."""
    safe_url = _validate_public_url(url)
    session = PublicWebSession()
    session.trust_env = False
    loader = WebBaseLoader(
        web_paths=[safe_url],
        session=session,
        requests_kwargs={"timeout": 15},
        raise_for_status=True,
        show_progress=False,
        bs_get_text_kwargs={"separator": "\n"},
    )
    documents = loader.load()
    if not documents or not documents[0].page_content.strip():
        raise ValueError("No readable text was found on that webpage.")
    document = documents[0]
    document.metadata["source"] = safe_url
    return document


def load_file(path: Path) -> Document | None:
    """Load a single supported document (.txt, .md, .markdown, .pdf) from disk."""
    if not path.is_file():
        return None
    suffix = path.suffix.lower()
    if suffix in TEXT_EXTENSIONS:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if not text.strip():
            return None
        return Document(page_content=text, metadata={"source": path.name})
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            text = "\n".join(p.extract_text() or "" for p in reader.pages)
            if not text.strip():
                return None
            return Document(page_content=text, metadata={"source": path.name})
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skipping %s: %s", path, exc)
            return None
    return None


def load_documents(docs_dir: Path) -> list[Document]:
    """Recursively load all supported documents in a directory."""
    docs: list[Document] = []
    for path in sorted(docs_dir.rglob("*")):
        doc = load_file(path)
        if doc is not None:
            docs.append(doc)
    return docs


async def ingest_documents(
    documents: list[Document],
    reset: bool = False,
    collection: str = "faq_collection",
    document_id: str | None = None,
) -> int:
    """Chunk and upsert a list of Documents into the target PGVector collection."""
    if not documents:
        return 0

    splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)
    chunks = splitter.split_documents(documents)
    if not chunks:
        return 0
    if document_id:
        for chunk in chunks:
            chunk.metadata["document_id"] = document_id
    logger.info("Split %d doc(s) -> %d chunk(s)", len(documents), len(chunks))

    store = await get_vector_store(collection)
    if reset:
        try:
            await store.adelete_collection()
        except Exception as exc:  # noqa: BLE001
            logger.info("reset skipped: %s", exc)
        await store.acreate_collection()
    ids = [f"{document_id}:{i}" for i in range(len(chunks))] if document_id else None
    await store.aadd_documents(chunks, ids=ids)
    logger.info("Ingestion complete for collection %s.", collection)
    return len(chunks)


async def ingest_file(
    path: Path,
    collection: str = "faq_collection",
    document_id: str | None = None,
) -> int:
    """Load, chunk, and ingest a single file into the target PGVector collection."""
    doc = load_file(path)
    if doc is None:
        return 0
    return await ingest_documents([doc], reset=False, collection=collection, document_id=document_id)


async def ingest_directory(
    docs_dir: Path | None = None,
    reset: bool = False,
    collection: str = "faq_collection",
) -> int:
    """Load, chunk, and ingest all supported files in a directory."""
    docs_dir = docs_dir or DOCS_DIR
    documents = load_documents(docs_dir)
    if not documents:
        logger.info("No documents found in %s", docs_dir)
        return 0
    return await ingest_documents(documents, reset=reset, collection=collection)
