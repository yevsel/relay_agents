"""Retriever tool factory backed by the FAQ vector store."""

from app.config import RETRIEVAL_K
from langchain_core.tools import tool


def make_retriever_tool(vector_store):
    k = RETRIEVAL_K

    @tool
    async def search_faq(query: str) -> str:
        """Search the company FAQ/knowledge base for information relevant to the
        user's question. Use this before answering any factual question."""
        try:
            docs = await vector_store.asimilarity_search(query, k=k)
        except Exception as exc:  # noqa: BLE001
            return f"Error searching FAQ: {exc}"
        if not docs:
            return "No relevant FAQ entries found."
        parts = []
        for i, d in enumerate(docs, 1):
            parts.append(f"[{i}] {d.page_content}")
        return "\n\n".join(parts)

    return search_faq