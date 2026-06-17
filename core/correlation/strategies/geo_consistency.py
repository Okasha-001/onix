"""
Geo consistency strategy using great-circle distance.
"""
from __future__ import annotations

from core.intelligence.similarity_metrics import haversine_km


def geo_consistency_score(
    left_lat: float | None,
    left_lng: float | None,
    right_lat: float | None,
    right_lng: float | None,
    max_distance_km: float = 1000.0,
) -> float:
    if None in (left_lat, left_lng, right_lat, right_lng):
        return 0.0
    distance = haversine_km(float(left_lat), float(left_lng), float(right_lat), float(right_lng))
    if distance >= max_distance_km:
        return 0.0
    return max(0.0, 1.0 - (distance / max_distance_km))
