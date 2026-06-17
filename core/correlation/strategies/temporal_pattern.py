"""
Temporal overlap strategy based on recent posting windows.
"""
from __future__ import annotations

from datetime import datetime


def temporal_overlap_score(left_ts: str, right_ts: str, max_hours: int = 24) -> float:
    if not left_ts or not right_ts:
        return 0.0
    try:
        left_dt = datetime.fromisoformat(left_ts.replace("Z", "+00:00"))
        right_dt = datetime.fromisoformat(right_ts.replace("Z", "+00:00"))
    except Exception:
        return 0.0
    delta_hours = abs((left_dt - right_dt).total_seconds()) / 3600.0
    if delta_hours > max_hours:
        return 0.0
    return max(0.0, 1.0 - (delta_hours / max_hours))
