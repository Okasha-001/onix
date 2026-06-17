"""
Runtime settings helpers.

This module is intentionally small and dependency-free so workers and engines can
load user preferences without importing UI code.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from core.config.settings import SETTINGS_FILE, REQUEST_TIMEOUT, MAX_CONCURRENT_REQUESTS


@dataclass(frozen=True)
class RuntimeSettings:
    request_timeout: int = REQUEST_TIMEOUT
    max_concurrent: int = MAX_CONCURRENT_REQUESTS
    rate_limit_delay_ms: int = 50
    respect_robots: bool = True
    use_tor: bool = False
    proxies: list[str] = field(default_factory=list)
    rotate_ua: bool = True
    audit_logging: bool = True
    api_keys: dict[str, str] = field(default_factory=dict)


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return default


def _as_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def load_settings_dict() -> dict[str, Any]:
    """Load raw persisted settings, returning an empty dict if unavailable."""
    try:
        if SETTINGS_FILE.exists():
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def get_runtime_settings(overrides: dict[str, Any] | None = None) -> RuntimeSettings:
    """Return normalized runtime settings with optional filter overrides."""
    data = load_settings_dict()
    if overrides:
        data = {**data, **overrides}

    proxy_text = str(data.get("proxy_list", "") or "")
    proxies = [p.strip() for p in proxy_text.split(",") if p.strip()]
    api_keys = {
        "openai": str(data.get("openai_key", "") or "").strip(),
        "github": str(data.get("github_key", "") or "").strip(),
        "hibp": str(data.get("hibp_key", "") or "").strip(),
        "haveibeenpwned": str(data.get("hibp_key", "") or "").strip(),
        "virustotal": str(data.get("virustotal_key", "") or "").strip(),
        "abuseipdb": str(data.get("abuseipdb_key", "") or "").strip(),
        "etherscan": str(data.get("etherscan_key", "") or "").strip(),
        "newsapi": str(data.get("newsapi_key", "") or "").strip(),
        "intelx": str(data.get("intelx_key", "") or "").strip(),
        "shodan": str(data.get("shodan_key", "") or "").strip(),
        "numverify": str(data.get("numverify_key", "") or "").strip(),
    }
    try:
        from core.config.api_keys import api_key_manager

        for service, key in api_key_manager.get_all().items():
            if key:
                api_keys[service] = key
        hibp = api_keys.get("haveibeenpwned") or api_keys.get("hibp", "")
        if hibp:
            api_keys["hibp"] = hibp
            api_keys["haveibeenpwned"] = hibp
    except Exception:
        pass

    return RuntimeSettings(
        request_timeout=_as_int(data.get("timeout", data.get("request_timeout")), REQUEST_TIMEOUT, 2, 60),
        max_concurrent=_as_int(data.get("max_concurrent"), MAX_CONCURRENT_REQUESTS, 1, 100),
        rate_limit_delay_ms=_as_int(data.get("rate_limit_delay"), 50, 0, 5000),
        respect_robots=_as_bool(data.get("respect_robots"), True),
        use_tor=_as_bool(data.get("use_tor", data.get("use_proxy")), False),
        proxies=proxies,
        rotate_ua=_as_bool(data.get("rotate_ua"), True),
        audit_logging=_as_bool(data.get("audit_logging"), True),
        api_keys={k: v for k, v in api_keys.items() if v},
    )


def normalize_search_filters(filters: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize UI filters and persisted settings into one worker config."""
    filters = dict(filters or {})
    runtime = get_runtime_settings(filters)
    filters["use_tor"] = bool(filters.get("use_tor", filters.get("use_proxy", runtime.use_tor)))
    filters["timeout"] = runtime.request_timeout
    filters["max_concurrent"] = runtime.max_concurrent
    filters["api_keys"] = runtime.api_keys
    filters["proxies"] = runtime.proxies
    filters["audit_logging"] = runtime.audit_logging
    filters.setdefault("max_results", 50)
    filters.setdefault("confidence", "medium")
    filters.setdefault("pattern", "")
    return filters
