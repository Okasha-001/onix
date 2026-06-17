"""Email search handler (extracted from SearchRunnable)."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout

from ui.workers.search_handlers.common import run_holehe

logger = logging.getLogger(__name__)


def run(ctx) -> None:
    email = ctx._query.strip().lower()
    collected_results = []
    steps = []

    try:
        from core.engine.local_dataset_engine import LocalDatasetEngine

        for r in LocalDatasetEngine().search_all(email, search_type="email"):
            collected_results.append(r)
            ctx._emit_result(r)
    except Exception:
        pass

    try:
        from core.engine.email_enricher import EmailEnricher

        enricher = EmailEnricher()
        steps = [
            ("Email Validation", enricher._validate),
            ("Provider Detection", enricher._detect_provider),
            ("Disposable Check", enricher._disposable_check),
            ("Domain Analysis", enricher._domain_analysis),
            ("MX Records", enricher._mx_records),
            ("SPF/DMARC Check", enricher._spf_dmarc),
            ("Gravatar Profile", enricher._gravatar),
            ("GitHub Email Search", enricher._github_search),
            ("Username Extraction", enricher._extract_username_hints),
            ("Company Detection", enricher._company_detection),
            ("Google Search", enricher._google_search),
        ]
        total = len(steps) + 2
        for i, (name, func) in enumerate(steps):
            ctx.progress.emit(i + 1, total)
            try:
                with ThreadPoolExecutor(max_workers=1) as ex:
                    future = ex.submit(func, email)
                    try:
                        result = future.result(timeout=ctx._timeout)
                    except FuturesTimeout:
                        result = {
                            "source": name,
                            "status": "error",
                            "title": f"Timeout: {name}",
                            "description": f"Step timed out after {ctx._timeout}s",
                        }
                if result:
                    items = result if isinstance(result, list) else [result]
                    for r in items:
                        collected_results.append(r)
                        ctx._emit_result(r)
            except Exception as exc:
                ctx._emit_result({
                    "source": name,
                    "status": "error",
                    "title": f"Error: {name}",
                    "error": str(exc),
                })
    except Exception as exc:
        logger.error("email_enricher_init_failed error=%s", exc)

    total_steps = len(steps) + 2
    ctx.progress.emit(len(steps) + 1, total_steps)
    for r in run_holehe(ctx, email):
        collected_results.append(r)
        ctx._emit_result(r)

    ctx.progress.emit(total_steps, total_steps)
    try:
        from core.engine.account_discovery import EmailAccountDiscovery

        for r in EmailAccountDiscovery().plan(email):
            if isinstance(r, list):
                for item in r:
                    ctx._emit_result(item)
            else:
                ctx._emit_result(r)
    except Exception as exc:
        logger.warning("account_discovery_skipped error=%s", exc)

    if ctx._filters.get("breach_check", True):
        ctx._run_breach_check(email, "email")

    try:
        from core.engine.identity_resolution import IdentityResolutionEngine

        ctx._emit_result(IdentityResolutionEngine().as_result(email, collected_results))
    except Exception as exc:
        ctx._emit_result({
            "source": "Identity Resolution Engine",
            "status": "error",
            "title": "Identity resolution failed",
            "description": str(exc),
        })
