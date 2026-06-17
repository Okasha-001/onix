"""
Priority queue for fanout tasks with simple preemption support.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
import heapq
import itertools
from typing import Any


class TaskPriority(IntEnum):
    HIGH = 0
    MEDIUM = 1
    LOW = 2


@dataclass(order=True)
class QueuedTask:
    sort_key: tuple[int, int] = field(init=False, repr=False)
    priority: TaskPriority
    sequence: int
    collector: str
    query: str
    timeout: int = 15
    retries: int = 2
    metadata: dict[str, Any] = field(default_factory=dict, compare=False)

    def __post_init__(self) -> None:
        self.sort_key = (int(self.priority), self.sequence)


class TaskQueue:
    def __init__(self) -> None:
        self._heap: list[QueuedTask] = []
        self._counter = itertools.count()

    def add_task(
        self,
        collector: str,
        query: str,
        priority: TaskPriority = TaskPriority.MEDIUM,
        timeout: int = 15,
        retries: int = 2,
        metadata: dict[str, Any] | None = None,
    ) -> QueuedTask:
        task = QueuedTask(
            priority=priority,
            sequence=next(self._counter),
            collector=collector,
            query=query,
            timeout=timeout,
            retries=retries,
            metadata=metadata or {},
        )
        heapq.heappush(self._heap, task)
        return task

    def preempt(self, task: QueuedTask) -> None:
        task.sequence = next(self._counter)
        task.__post_init__()
        heapq.heappush(self._heap, task)

    def pop(self) -> QueuedTask | None:
        if not self._heap:
            return None
        return heapq.heappop(self._heap)

    def __len__(self) -> int:
        return len(self._heap)
