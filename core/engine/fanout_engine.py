"""
Fanout task generation from expanded candidates.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.engine.task_queue import TaskPriority, TaskQueue


@dataclass
class ExpandedCandidate:
    variant: str
    candidate_type: str
    base_confidence: float


@dataclass
class PlatformSpec:
    name: str
    collector: str
    timeout: int = 15
    retries: int = 2
    supported_types: tuple[str, ...] = ("base", "exact", "translit", "slug", "typo", "username", "text")


class FanoutEngine:
    def __init__(self, queue: TaskQueue | None = None):
        self.queue = queue or TaskQueue()

    def build_tasks(
        self,
        candidates: list[ExpandedCandidate],
        platforms: list[PlatformSpec],
        target: str,
    ) -> TaskQueue:
        for candidate in candidates:
            for platform in platforms:
                if candidate.candidate_type not in platform.supported_types:
                    continue
                priority = self._priority_for(candidate)
                self.queue.add_task(
                    collector=platform.collector,
                    query=candidate.variant,
                    priority=priority,
                    timeout=platform.timeout,
                    retries=platform.retries,
                    metadata={
                        "platform": platform.name,
                        "target": target,
                        "candidate_type": candidate.candidate_type,
                        "candidate_confidence": candidate.base_confidence,
                    },
                )
        return self.queue

    @staticmethod
    def _priority_for(candidate: ExpandedCandidate) -> TaskPriority:
        ctype = candidate.candidate_type.lower()
        if ctype in {"exact", "base"}:
            return TaskPriority.HIGH
        if ctype in {"translit", "slug"}:
            return TaskPriority.MEDIUM
        return TaskPriority.LOW
