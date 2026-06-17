"""
Master correlator that links normalized results into identity clusters.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.correlation.strategies.username_similarity import username_similarity_score
from core.schema.unified_result import RelationshipRef, UnifiedResult


@dataclass
class IdentityCluster:
    cluster_id: str
    result_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0
    factors: list[dict] = field(default_factory=list)


class MasterCorrelator:
    def correlate(self, results: list[UnifiedResult]) -> list[IdentityCluster]:
        by_value: dict[str, list[UnifiedResult]] = {}
        for result in results:
            key = result.value.strip().lower()
            if not key:
                continue
            by_value.setdefault(key, []).append(result)

        clusters: list[IdentityCluster] = []
        for idx, grouped in enumerate(by_value.values(), start=1):
            if not grouped:
                continue
            cluster_id = f"cluster_{idx}"
            confidence = min(0.99, sum(r.confidence for r in grouped) / len(grouped))
            factors = [{"type": "shared_value", "strength": confidence}]
            result_ids = [r.id for r in grouped]
            clusters.append(
                IdentityCluster(
                    cluster_id=cluster_id,
                    result_ids=result_ids,
                    confidence=confidence,
                    factors=factors,
                )
            )
            self._apply_relationships(grouped)
        self._apply_similarity_links(results, clusters)
        return clusters

    @staticmethod
    def _apply_relationships(grouped: list[UnifiedResult]) -> None:
        for i, left in enumerate(grouped):
            for right in grouped[i + 1 :]:
                strength = min(0.99, (left.confidence + right.confidence) / 2)
                left.relationships.append(
                    RelationshipRef(
                        to=right.id,
                        type="same_identity_candidate",
                        strength=strength,
                    )
                )
                right.relationships.append(
                    RelationshipRef(
                        to=left.id,
                        type="same_identity_candidate",
                        strength=strength,
                    )
                )

    @staticmethod
    def _apply_similarity_links(results: list[UnifiedResult], clusters: list[IdentityCluster]) -> None:
        cluster_map = {rid: c.cluster_id for c in clusters for rid in c.result_ids}
        for i, left in enumerate(results):
            for right in results[i + 1 :]:
                if cluster_map.get(left.id) == cluster_map.get(right.id):
                    continue
                score = username_similarity_score(left.value, right.value)
                if score < 0.88:
                    continue
                left.relationships.append(
                    RelationshipRef(
                        to=right.id,
                        type="username_similarity",
                        strength=round(score, 3),
                    )
                )
                right.relationships.append(
                    RelationshipRef(
                        to=left.id,
                        type="username_similarity",
                        strength=round(score, 3),
                    )
                )
