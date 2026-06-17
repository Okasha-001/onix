"""
Cross-case indexing wrapper for overlap retrieval.
"""
from __future__ import annotations

from core.intelligence.cross_case_memory import CrossCaseMemory


class CrossCaseIndex:
    def __init__(self, case_id: int = 1):
        self._memory = CrossCaseMemory(current_case_id=case_id)

    def find_related(self, query: str, email: str = "", phone: str = "") -> list[dict]:
        return self._memory.find_overlaps(text=query, email=email, phone=phone)
