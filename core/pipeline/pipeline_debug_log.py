"""
Pipeline execution debug trace (Phase 5).
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class PipelineStepLog:
    pipeline_id: str
    step_index: int
    action: str
    label: str
    status: str
    duration_ms: float
    message: str = ""
    result_count: int = 0


class PipelineDebugLog:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self._runs: dict[str, list[PipelineStepLog]] = {}
        self._listeners: list = []

    @classmethod
    def instance(cls) -> "PipelineDebugLog":
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def clear(self, pipeline_id: str) -> None:
        self._runs[pipeline_id] = []

    def record(
        self,
        pipeline_id: str,
        step_index: int,
        action: str,
        label: str,
        status: str,
        started: float,
        message: str = "",
        result_count: int = 0,
    ) -> None:
        entry = PipelineStepLog(
            pipeline_id=pipeline_id,
            step_index=step_index,
            action=action,
            label=label,
            status=status,
            duration_ms=round((time.time() - started) * 1000, 1),
            message=message,
            result_count=result_count,
        )
        self._runs.setdefault(pipeline_id, []).append(entry)
        for listener in list(self._listeners):
            try:
                listener(entry)
            except Exception:
                pass

    def get_run(self, pipeline_id: str) -> list[PipelineStepLog]:
        return list(self._runs.get(pipeline_id, []))

    def add_listener(self, callback) -> None:
        self._listeners.append(callback)
