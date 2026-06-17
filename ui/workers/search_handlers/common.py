"""Shared search handler utilities."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

from core.engine.async_runner import run_coroutine

logger = logging.getLogger(__name__)


def run_holehe(ctx, email: str) -> list:
    results = []
    try:
        import holehe.core as holehe_core
        import httpx

        out = []
        modules = holehe_core.import_submodules()

        async def _async_run():
            async with httpx.AsyncClient(timeout=10) as client:
                for module in modules:
                    try:
                        await module(email, client, out)
                    except Exception:
                        pass

        with ThreadPoolExecutor(max_workers=1) as ex:
            future = ex.submit(lambda: run_coroutine(_async_run(), timeout=55))
            try:
                future.result(timeout=60)
            except FuturesTimeout:
                logger.warning("holehe_timeout email=%s", email)

        for item in out:
            if isinstance(item, dict) and item.get("exists"):
                name = item.get("name", "Unknown")
                results.append({
                    "source": f"Holehe: {name}",
                    "url": item.get("url", ""),
                    "status": "found",
                    "title": f"Account found: {name}",
                    "description": f"Email registered on {name}",
                    "verification": "platform_verified",
                    "response_time": "holehe",
                })
    except ImportError:
        pass
    except Exception as exc:
        logger.warning("holehe_error email=%s error=%s", email, exc)
    return results
