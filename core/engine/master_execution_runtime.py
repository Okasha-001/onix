"""
Live runtime pipeline for normalized scoring, correlation, evidence, and memory.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.correlation.master_correlator import MasterCorrelator
from core.correlation.identity_resolver import IdentityResolver
from core.engine.result_aggregator import ResultAggregator
from core.engine.scoring_router import ScoringRouter
from core.memory.cross_case_index import CrossCaseIndex
from core.memory.vector_store import MemoryVectorStore
from core.schema.unified_result import UnifiedResult


@dataclass
class RuntimeState:
    normalized: list[UnifiedResult] = field(default_factory=list)
    evidence_uuids: list[str] = field(default_factory=list)
    cluster_count: int = 0
    resolved_count: int = 0


class MasterExecutionRuntime:
    def __init__(self, query: str, case_id: int = 1):
        self.query = query
        self.case_id = case_id
        self._aggregator = ResultAggregator()
        self._scoring = ScoringRouter()
        self._correlator = MasterCorrelator()
        self._resolver = IdentityResolver()
        self._memory = MemoryVectorStore()
        self._cross_case = CrossCaseIndex(case_id=case_id)
        self.state = RuntimeState()

    def process_live_result(self, raw_result: dict[str, Any]) -> dict[str, Any]:
        normalized = self._aggregator.normalize([raw_result], target=self.query)
        scored = self._scoring.score(normalized)
        self.state.normalized.extend(scored)
        if scored:
            first = scored[0]
            raw_result["unified_result_id"] = first.id
            raw_result["normalized_confidence"] = round(first.confidence * 100, 2)
            raw_result["confidence_factors"] = [f.factor for f in first.confidence_factors]
        # Nota is manual-only: investigators pin from result cards explicitly.
        self._safe_memory_store(raw_result)
        return raw_result

    def finalize(self) -> dict[str, Any]:
        deduped = self._aggregator.deduplicate(self.state.normalized)
        rescored = self._scoring.score(deduped)
        clusters = self._correlator.correlate(rescored)
        resolved = self._resolver.resolve(clusters)
        overlaps = self._cross_case.find_related(self.query)
        self.state.cluster_count = len(clusters)
        self.state.resolved_count = len(resolved)
        return {
            "clusters": len(clusters),
            "resolved_clusters": len(resolved),
            "results_after_dedupe": len(rescored),
            "evidence_items": len(self.state.evidence_uuids),
            "cross_case_hits": len(overlaps),
            "cross_case_preview": overlaps[:3],
        }

    def _safe_memory_store(self, result: dict[str, Any]) -> None:
        try:
            self._memory.remember_result(result)
        except Exception:
            pass
