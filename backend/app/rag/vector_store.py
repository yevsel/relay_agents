"""PGVector-backed FAQ vector store (async), tenant-aware."""

from sqlalchemy import text
from langchain_postgres import PGVector

from app.config import async_db_url
from app.llm import get_embeddings

_stores: dict[str, PGVector] = {}


async def get_vector_store(collection: str = "faq_collection") -> PGVector:
    if collection in _stores:
        return _stores[collection]

    embeddings = get_embeddings()

    store = PGVector(
        embeddings=embeddings,
        collection_name=collection,
        connection=async_db_url(),
        async_mode=True,
        create_extension=True,
        use_jsonb=True,
    )
    await store.acreate_tables_if_not_exists()
    try:
        await store.acreate_collection()
    except Exception:
        pass
    _stores[collection] = store
    return store


async def delete_vectors_for_document(
    collection: str,
    document_id: str,
    source: str | None = None,
) -> None:
    """Remove chunks for one knowledge-base document from a tenant collection."""
    store = await get_vector_store(collection)
    engine = getattr(store, "_async_engine", None)
    if engine is None:
        return
    async with engine.begin() as conn:
        await conn.execute(
            text(
                """
                DELETE FROM langchain_pg_embedding AS e
                USING langchain_pg_collection AS c
                WHERE e.collection_id = c.uuid
                  AND c.name = :collection
                  AND (
                    e.cmetadata->>'document_id' = :document_id
                    OR (:source IS NOT NULL AND e.cmetadata->>'source' = :source)
                  )
                """
            ),
            {"collection": collection, "document_id": document_id, "source": source},
        )


async def close_vector_store(collection: str | None = None) -> None:
    targets = [collection] if collection else list(_stores)
    for c in targets:
        store = _stores.pop(c, None)
        if store is not None:
            try:
                await store._async_engine.dispose()
            except Exception:
                pass
