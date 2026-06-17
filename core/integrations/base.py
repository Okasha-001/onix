"""
ONIX — OSINT tool integration layer.

Every external open-source tool is wrapped as a small ``Integration`` with a
uniform interface so the rest of ONIX never imports the tool directly:

    name        human-readable name
    categories  which search types it applies to (username/person/email/phone/...)
    available() True only if the tool is installed (optional dependency)
    run(query)  -> list[dict] of standard ONIX result dicts

This keeps the tool 100% free and robust: a tool that is not installed simply
reports "unavailable" instead of crashing, and `pip install`-ing it later turns
it on with zero code changes.
"""
from __future__ import annotations

import importlib.util
import logging
from typing import Iterable

logger = logging.getLogger(__name__)


def module_installed(module_name: str) -> bool:
    try:
        return importlib.util.find_spec(module_name) is not None
    except Exception:
        return False


class Integration:
    """Base class for a wrapped OSINT tool."""

    name: str = "tool"
    pip_name: str = ""
    module_name: str = ""
    categories: set[str] = set()

    def available(self) -> bool:
        return module_installed(self.module_name) if self.module_name else False

    def run(self, query: str) -> list[dict]:  # pragma: no cover - overridden
        raise NotImplementedError

    # Helpers for subclasses ------------------------------------------------
    def _unavailable(self) -> list[dict]:
        return [{
            "source": self.name,
            "status": "unavailable",
            "title": f"{self.name} not installed",
            "description": f"Enable this source with:  pip install {self.pip_name or self.module_name}",
            "verification": "tool_not_installed",
            "confidence": 0,
        }]

    def _result(self, title: str, **kw) -> dict:
        base = {
            "source": self.name,
            "status": "found",
            "title": title,
            "confidence": kw.pop("confidence", 60),
            "verification": kw.pop("verification", "tool_derived"),
        }
        base.update(kw)
        return base

    def safe_run(self, query: str) -> list[dict]:
        """Never raise: returns results, an unavailable note, or an error dict."""
        if not self.available():
            return self._unavailable()
        try:
            return self.run(query) or []
        except Exception as e:
            logger.warning("integration_failed name=%s error=%s", self.name, e)
            return [{
                "source": self.name, "status": "error",
                "title": f"{self.name} error", "description": str(e)[:160],
                "confidence": 0,
            }]


def applicable(integrations: Iterable[Integration], search_type: str) -> list[Integration]:
    return [i for i in integrations if search_type in i.categories]
