"""
Normalize raw collector outputs to UnifiedResult and deduplicate.
"""
from __future__ import annotations

from typing import Any

from core.schema.unified_result import UnifiedResult


class ResultAggregator:
    def normalize(self, raw_results: list[dict[str, Any]], target: str) -> list[UnifiedResult]:
        normalized: list[UnifiedResult] = []
        for raw in raw_results:
            source = str(raw.get("source") or raw.get("platform") or "unknown")
            result_type = str(raw.get("type") or self._infer_type(raw))
            value = str(raw.get("value") or raw.get("username") or raw.get("url") or "")
            normalized.append(
                UnifiedResult.from_raw(
                    source=source,
                    result_type=result_type,
                    target=target,
                    value=value,
                    raw_payload=raw,
                    processed_by="result_aggregator",
                )
            )
        return normalized

    def deduplicate(self, results: list[UnifiedResult]) -> list[UnifiedResult]:
        merged: dict[str, UnifiedResult] = {}
        for result in results:
            key = result.dedupe_key()
            if key not in merged:
                merged[key] = result
                continue
            existing = merged[key]
            existing.metadata.update(result.metadata)
            existing.evidence.extend(result.evidence)
            existing.relationships.extend(result.relationships)
        return list(merged.values())

    @staticmethod
    def _infer_type(raw: dict[str, Any]) -> str:
        if raw.get("email"):
            return "email"
        if raw.get("phone"):
            return "phone"
        if raw.get("domain"):
            return "domain"
        return "account"
