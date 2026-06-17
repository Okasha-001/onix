"""
Repository error types and safe-operation helpers.
"""
from __future__ import annotations

import logging
from functools import wraps
from typing import Any, Callable, TypeVar

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


class RepositoryError(Exception):
    """Raised when a repository operation fails after logging."""


def repository_safe(default=None, reraise: bool = True):
    """Decorator: log exceptions from repository methods."""

    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                logger.exception("Repository.%s failed: %s", func.__name__, exc)
                if reraise:
                    raise RepositoryError(str(exc)) from exc
                return default

        return wrapper  # type: ignore[return-value]

    return decorator
