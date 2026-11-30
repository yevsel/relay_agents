"""CLI entrypoint: ingest FAQ docs into Postgres/pgvector."""

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import DOCS_DIR
from app.rag.ingest import ingest_directory


async def main():
    reset = "--reset" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--reset"]
    docs_dir = Path(args[0]) if args else DOCS_DIR
    await ingest_directory(docs_dir, reset=reset)


if __name__ == "__main__":
    asyncio.run(main())