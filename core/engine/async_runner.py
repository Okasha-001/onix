"""
Safe asyncio execution from sync / QThread contexts.
"""
from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from typing import Any, Awaitable, Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


def run_coroutine(coro: Awaitable[T], timeout: float | None = None) -> T:
    """Run a coroutine in a fresh event loop (safe inside QThread)."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        if timeout is not None:
            return loop.run_until_complete(asyncio.wait_for(coro, timeout=timeout))
        return loop.run_until_complete(coro)
    finally:
        loop.close()
        asyncio.set_event_loop(None)


def run_coroutine_in_thread(
    coro: Awaitable[T],
    timeout: float | None = None,
    thread_timeout: float | None = None,
) -> T:
    """Run coroutine in a dedicated thread with its own event loop."""
    def _target():
        return run_coroutine(coro, timeout=timeout)

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_target)
        wait = thread_timeout if thread_timeout is not None else (timeout or 60) + 5
        return future.result(timeout=wait)


async def gather_limited(
    coros: list[Awaitable[Any]],
    limit: int = 10,
    return_exceptions: bool = True,
) -> list[Any]:
    sem = asyncio.Semaphore(max(1, limit))

    async def _wrap(coro):
        async with sem:
            return await coro

    return await asyncio.gather(
        *[_wrap(c) for c in coros],
        return_exceptions=return_exceptions,
    )
