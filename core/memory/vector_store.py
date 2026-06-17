"""
Memory wrapper around the project vector store.
"""
from __future__ import annotations

from core.db.vector_store import VectorStore


class MemoryVectorStore:
    def __init__(self):
        self._store = VectorStore()

    def remember_result(self, result: dict) -> str:
        text = " | ".join(
            str(result.get(key, "")) for key in ("source", "title", "description", "url")
        ).strip()
        if not text:
            text = str(result)
        metadata = {
            "source": result.get("source", ""),
            "status": result.get("status", ""),
            "type": result.get("type", ""),
        }
        return self._store.store(text=text, metadata=metadata, category="search_result")

    def recall(self, query: str, top_k: int = 5) -> list[dict]:
        return self._store.search_similar(query, top_k=top_k)
