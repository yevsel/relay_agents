"""PGVector-backed FAQ vector store (async), tenant-aware."""

import asyncio

from langchain_core.documents import Document
from sqlalchemy import text
from langchain_postgres import PGVector

from app.config import HYBRID_ALPHA, RETRIEVAL_K, async_db_url
from app.llm import get_embeddings

_stores: dict[str, PGVector] = {}
_fts_index_lock = asyncio.Lock()
_fts_index_ready = False


async def _ensure_fts_index(store: PGVector) -> None:
    """Index chunk text once so PostgreSQL full-text candidate search stays fast."""
    global _fts_index_ready
    if _fts_index_ready:
        return
    async with _fts_index_lock:
        if _fts_index_ready:
            return
        if store._async_engine is None:
            raise RuntimeError("Hybrid search requires an async PGVector store")
        async with store._async_engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    CREATE INDEX IF NOT EXISTS ix_langchain_pg_embedding_document_fts
                    ON langchain_pg_embedding
                    USING GIN (to_tsvector('english', coalesce(document, '')))
                    """
                )
            )
        _fts_index_ready = True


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
    # acreate_collection performs PGVector's async initialization first; that
    # creates the embedding tables before we add our full-text index.
    await store.acreate_collection()
    await _ensure_fts_index(store)
    _stores[collection] = store
    return store


def _normalized_scores(rows, *, lower_is_better: bool) -> dict[str, float]:
    if not rows:
        return {}
    values = [float(row["score"]) for row in rows]
    low, high = min(values), max(values)
    if high == low:
        return {str(row["id"]): 1.0 for row in rows}
    if lower_is_better:
        return {
            str(row["id"]): (high - float(row["score"])) / (high - low)
            for row in rows
        }
    return {str(row["id"]): (float(row["score"]) - low) / (high - low) for row in rows}


async def hybrid_search(store: PGVector, query: str, k: int | None = None) -> list[Document]:
    """Blend cosine similarity and PostgreSQL full-text relevance for one collection."""
    result_count = k or RETRIEVAL_K
    candidate_count = max(result_count * 4, 16)
    engine = store._async_engine
    if engine is None:
        raise RuntimeError("Hybrid search requires an async PGVector store")

    embedding = await store.embeddings.aembed_query(query)
    embedding_literal = "[" + ",".join(
        format(float(value), ".9g") for value in embedding
    ) + "]"
    vector_sql = text(
        """
        SELECT e.id, e.document, e.cmetadata,
               e.embedding <=> CAST(:embedding AS vector) AS score
        FROM langchain_pg_embedding AS e
        JOIN langchain_pg_collection AS c ON c.uuid = e.collection_id
        WHERE c.name = :collection
        ORDER BY e.embedding <=> CAST(:embedding AS vector)
        LIMIT :candidate_count
        """
    )
    keyword_sql = text(
        """
        WITH query AS (
            SELECT plainto_tsquery('english', :query) AS terms
        )
        SELECT e.id, e.document, e.cmetadata,
               ts_rank_cd(
                   to_tsvector('english', coalesce(e.document, '')),
                   query.terms
               ) AS score
        FROM langchain_pg_embedding AS e
        JOIN langchain_pg_collection AS c ON c.uuid = e.collection_id
        CROSS JOIN query
        WHERE c.name = :collection
          AND to_tsvector('english', coalesce(e.document, '')) @@ query.terms
        ORDER BY score DESC
        LIMIT :candidate_count
        """
    )
    async with engine.connect() as conn:
        vector_rows = (await conn.execute(
            vector_sql,
            {
                "collection": store.collection_name,
                "candidate_count": candidate_count,
                "embedding": embedding_literal,
            },
        )).mappings().all()
        keyword_rows = (await conn.execute(
            keyword_sql,
            {
                "collection": store.collection_name,
                "candidate_count": candidate_count,
                "query": query,
            },
        )).mappings().all()

    vector_scores = _normalized_scores(vector_rows, lower_is_better=True)
    keyword_scores = _normalized_scores(keyword_rows, lower_is_better=False)
    candidates: dict[str, dict] = {}
    for rows, normalized, weight in (
        (vector_rows, vector_scores, HYBRID_ALPHA),
        (keyword_rows, keyword_scores, 1.0 - HYBRID_ALPHA),
    ):
        for row in rows:
            doc_id = str(row["id"])
            candidate = candidates.setdefault(
                doc_id,
                {
                    "page_content": row["document"] or "",
                    "metadata": row["cmetadata"] or {},
                    "score": 0.0,
                },
            )
            candidate["score"] += normalized[doc_id] * weight

    ranked = sorted(candidates.values(), key=lambda item: item["score"], reverse=True)
    return [
        Document(page_content=item["page_content"], metadata=item["metadata"])
        for item in ranked[:result_count]
    ]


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
                    OR e.cmetadata->>'source' = CAST(:source AS text)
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
