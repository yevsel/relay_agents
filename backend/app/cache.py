"""Redis-backed semantic cache for LLM answers."""

import json
import os
import uuid

import numpy as np
import redis.asyncio as redis

from app.config import REDIS_URL
from app.llm import get_embeddings

_client = None
_threshold = 0.92


def _redis_url() -> str:
    return os.getenv("REDIS_URL", REDIS_URL or "redis://localhost:6379/0")


async def get_client():
    global _client
    if _client is None:
        _client = redis.from_url(_redis_url(), decode_responses=True)
    return _client


def _tenant_from_config(config) -> str:
    try:
        tid = config.get("configurable", {}).get("thread_id", "")
        return str(tid).split(":")[0] if ":" in str(tid) else "global"
    except Exception:
        return "global"


async def lookup(query: str, config) -> str | None:
    try:
        client = await get_client()
        emb = (await get_embeddings().aembed_query(query))
        vec = np.array(emb, dtype=np.float32)
        tenant = _tenant_from_config(config)
        keys = await client.keys(f"semcache:{tenant}:*")
        best_score = -1.0
        best_answer = None
        for k in keys:
            raw = await client.get(k)
            if not raw:
                continue
            entry = json.loads(raw)
            stored = np.array(entry["embedding"], dtype=np.float32)
            score = float(np.dot(vec, stored) / (np.linalg.norm(vec) * np.linalg.norm(stored) + 1e-9))
            if score > best_score:
                best_score = score
                best_answer = entry["answer"]
        if best_score >= _threshold and best_answer:
            return best_answer
    except Exception:
        return None
    return None


async def store(query: str, answer: str, config) -> None:
    try:
        client = await get_client()
        emb = await get_embeddings().aembed_query(query)
        tenant = _tenant_from_config(config)
        key = f"semcache:{tenant}:{uuid.uuid4().hex}"
        await client.set(key, json.dumps({"embedding": emb, "answer": answer}), ex=3600)
    except Exception:
        pass