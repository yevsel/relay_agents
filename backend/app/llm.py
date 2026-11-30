"""Model factories for chat and embeddings (provider-agnostic)."""

from app.config import (
    CHAT_MODEL,
    EMBEDDING_MODEL,
    EMBEDDING_PROVIDER,
    GROQ_API_KEY,
    GROQ_MODEL,
    LLM_PROVIDER,
    OLLAMA_BASE_URL,
    OLLAMA_EMBED_MODEL,
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
)


def get_chat_llm():
    """Return a chat model based on LLM_PROVIDER."""
    if LLM_PROVIDER == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(model=GROQ_MODEL, api_key=GROQ_API_KEY, temperature=0.2)
    if LLM_PROVIDER == "openai":
        from langchain_openai import ChatOpenAI

        kwargs = {"model": CHAT_MODEL, "api_key": OPENAI_API_KEY, "temperature": 0.2}
        if OPENAI_BASE_URL:
            kwargs["base_url"] = OPENAI_BASE_URL
        return ChatOpenAI(**kwargs)
    raise ValueError(f"Unknown LLM_PROVIDER: {LLM_PROVIDER}")


def get_embeddings():
    """Return an embeddings model based on EMBEDDING_PROVIDER."""
    if EMBEDDING_PROVIDER == "ollama":
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(model=OLLAMA_EMBED_MODEL, base_url=OLLAMA_BASE_URL)
    if EMBEDDING_PROVIDER == "openai":
        from langchain_openai import OpenAIEmbeddings

        kwargs = {"api_key": OPENAI_API_KEY}
        if OPENAI_BASE_URL:
            kwargs["base_url"] = OPENAI_BASE_URL
        return OpenAIEmbeddings(model=EMBEDDING_MODEL, **kwargs)
    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {EMBEDDING_PROVIDER}")