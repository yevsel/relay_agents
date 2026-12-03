"""Application configuration loaded from environment variables."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root (one level above app/)
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/support",
)

def async_db_url() -> str:
    """SQLAlchemy async URL used by PGVector (psycopg3 async driver)."""
    if DATABASE_URL.startswith("postgresql+psycopg://"):
        return DATABASE_URL
    if DATABASE_URL.startswith("postgresql://"):
        return DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    if DATABASE_URL.startswith("postgres://"):
        return DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
    return DATABASE_URL

TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")

OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL: str | None = os.getenv("OPENAI_BASE_URL") or None
if not OPENAI_BASE_URL:
    # Prevent the OpenAI SDK from picking up an empty OPENAI_BASE_URL env var.
    os.environ.pop("OPENAI_BASE_URL", None)

# Chat model provider: "openai" or "groq"
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "openai").lower()
CHAT_MODEL: str = os.getenv("CHAT_MODEL", "gpt-4o-mini")
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# Embedding provider: "openai" or "ollama" (Groq has no embeddings API)
EMBEDDING_PROVIDER: str = os.getenv("EMBEDDING_PROVIDER", "openai").lower()
EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_EMBED_MODEL: str = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

COLLECTION_NAME: str = os.getenv("COLLECTION_NAME", "faq_collection")

# How many FAQ chunks to retrieve per query
RETRIEVAL_K: int = int(os.getenv("RETRIEVAL_K", "4"))
HYBRID_ALPHA: float = float(os.getenv("HYBRID_ALPHA", "0.5"))
if not 0.0 <= HYBRID_ALPHA <= 1.0:
    raise ValueError("HYBRID_ALPHA must be between 0 and 1")

DOCS_DIR: Path = Path(os.getenv("DOCS_DIR", str(ROOT_DIR / "docs")))

REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# Keycloak (frontend OIDC)
KEYCLOAK_URL: str = os.getenv("KEYCLOAK_URL", "http://localhost:8081").rstrip("/")
KEYCLOAK_REALM: str = os.getenv("KEYCLOAK_REALM", "relay")
CORS_ORIGINS: tuple[str, ...] = tuple(
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080").split(",")
    if origin.strip()
)
