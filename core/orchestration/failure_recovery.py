"""
Retry and fallback helpers for pipeline steps.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any


class FailureRecovery:
    def run_with_retries(
        self,
        fn: Callable[..., Any],
        *args: Any,
        retries: int = 2,
        fallback: Callable[[], Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        last_error: Exception | None = None
        for _ in range(retries + 1):
            try:
                return fn(*args, **kwargs)
            except Exception as error:  # pragma: no cover - intentionally broad
                last_error = error
        if fallback:
            return fallback()
        if last_error:
            raise last_error
        return None
