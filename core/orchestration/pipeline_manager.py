"""
Pipeline manager for explicit step-by-step orchestration.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from core.orchestration.dependency_resolver import DependencyResolver
from core.orchestration.failure_recovery import FailureRecovery


@dataclass
class PipelineStep:
    name: str
    runner: Callable[[dict[str, Any]], dict[str, Any]]
    depends_on: list[str] = field(default_factory=list)
    retries: int = 1


class PipelineManager:
    def __init__(self) -> None:
        self._resolver = DependencyResolver()
        self._recovery = FailureRecovery()

    def run(self, steps: list[PipelineStep], initial_context: dict[str, Any] | None = None) -> dict[str, Any]:
        context = dict(initial_context or {})
        step_map = {step.name: step for step in steps}
        dependencies = {step.name: step.depends_on for step in steps}
        ordered = self._resolver.resolve(dependencies)

        for step_name in ordered:
            step = step_map[step_name]
            context = self._recovery.run_with_retries(
                step.runner,
                context,
                retries=step.retries,
            )
        return context
