"""
Identity resolver that returns high confidence clusters.
"""
from __future__ import annotations

from core.correlation.master_correlator import IdentityCluster


class IdentityResolver:
    def resolve(self, clusters: list[IdentityCluster], threshold: float = 0.55) -> list[IdentityCluster]:
        return [cluster for cluster in clusters if cluster.confidence >= threshold]
