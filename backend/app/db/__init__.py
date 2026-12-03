"""Async SQLAlchemy engine/session for app metadata (tenants, bots, docs)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import async_db_url

engine = create_async_engine(async_db_url(), echo=False)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    from app.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if conn.dialect.name == "postgresql":
            await conn.execute(
                text("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS api_key_hash VARCHAR(128)")
            )
            await conn.execute(
                text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS chunks_count INTEGER DEFAULT 0")
            )
            await conn.execute(
                text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS source_type VARCHAR(16) NOT NULL DEFAULT 'file'")
            )
            await conn.execute(
                text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS source_url TEXT")
            )
            await conn.execute(
                text("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS owner_id VARCHAR(255)")
            )
            await conn.execute(
                text("ALTER TABLE bots ADD COLUMN IF NOT EXISTS telegram_token_fingerprint VARCHAR(64)")
            )
            await conn.execute(
                text("CREATE UNIQUE INDEX IF NOT EXISTS uq_bots_telegram_token_fingerprint ON bots (telegram_token_fingerprint)")
            )
            await conn.execute(
                text("ALTER TABLE telegram_updates ADD COLUMN IF NOT EXISTS payload JSONB")
            )
            await conn.execute(
                text("ALTER TABLE telegram_updates ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0")
            )
            await conn.execute(
                text("ALTER TABLE telegram_updates ADD COLUMN IF NOT EXISTS claimed_at TIMESTAMPTZ")
            )
            await conn.execute(
                text("ALTER TABLE telegram_updates ADD COLUMN IF NOT EXISTS last_error TEXT")
            )
            await conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_telegram_updates_queue ON telegram_updates (status, created_at)")
            )
            await conn.execute(
                text("UPDATE telegram_updates SET status = 'failed', last_error = 'Update payload was not persisted' WHERE payload IS NULL AND status IN ('queued', 'processing')")
            )
            await conn.execute(
                text("CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_tenant_source_url ON documents (tenant_id, source_url)")
            )
