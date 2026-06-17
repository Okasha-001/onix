"""Credential-leak models backed by the bundled local datasets (offline)."""
from __future__ import annotations

import csv
from pathlib import Path

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.text_analyzers import _text

_DATASETS = Path("datasets")
_DEFAULT_CREDS = _DATASETS / "Default_Credentials_Real.csv"
_PASSWORDS = _DATASETS / "SecLists_Real_Passwords.csv"


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8", errors="ignore", newline="") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


class DefaultCredentialsAnalyzer(BaseAnalyzer):
    id = "default_creds"
    task = "credentials"
    name_en = "Default Credentials Lookup"
    name_ar = "كلمات السر الافتراضية"
    category = "credentials"

    _cache: list[dict] | None = None

    def analyze(self, payload) -> dict:
        q = _text(payload).strip().lower()
        if not q:
            return self._result("No vendor/device", "Provide a vendor or device name.",
                                status="unknown")
        if DefaultCredentialsAnalyzer._cache is None:
            DefaultCredentialsAnalyzer._cache = _read_csv(_DEFAULT_CREDS)
        rows = DefaultCredentialsAnalyzer._cache
        if not rows:
            return self._result("Default-credentials dataset unavailable", "", status="unknown")
        matches = []
        for r in rows:
            vendor = (r.get("vendor") or "").lower()
            if q in vendor:
                matches.append({"vendor": r.get("vendor", "").strip('"'),
                                "username": r.get("username", ""),
                                "password": r.get("password", ""),
                                "risk": r.get("risk", "")})
            if len(matches) >= 25:
                break
        if not matches:
            return self._result(f"No default credentials for '{q}'", "", {"matches": []},
                                status="not_found")
        top = matches[0]
        return self._result(
            f"{len(matches)} default credential(s) for '{q}'",
            f"e.g. {top['vendor']}: {top['username']}/{top['password']} (risk: {top['risk']})",
            {"matches": matches},
        )


class CommonPasswordAnalyzer(BaseAnalyzer):
    id = "common_password"
    task = "credentials"
    name_en = "Common / Weak Password Check"
    name_ar = "فحص كلمات السر الشائعة"
    category = "credentials"

    _cache: dict[str, dict] | None = None

    def analyze(self, payload) -> dict:
        pw = _text(payload).strip()
        if not pw:
            return self._result("No password", "Provide a password to check.", status="unknown")
        if CommonPasswordAnalyzer._cache is None:
            index = {}
            for r in _read_csv(_PASSWORDS):
                p = r.get("password")
                if p is not None:
                    index.setdefault(p, r)
            CommonPasswordAnalyzer._cache = index
        idx = CommonPasswordAnalyzer._cache
        if not idx:
            return self._result("Password list unavailable", "", status="unknown")
        hit = idx.get(pw)
        if hit:
            rank = hit.get("rank", "?")
            return self._result(
                f"WEAK — appears in common-password list (rank {rank})",
                "This password is widely known/leaked and must not be used.",
                {"common": True, "rank": rank, "length": len(pw)},
            )
        return self._result(
            "Not in the bundled common-password list",
            "Not among the most common passwords (still verify against breaches).",
            {"common": False, "length": len(pw)},
            status="not_found",
        )


ANALYZERS = [
    DefaultCredentialsAnalyzer,
    CommonPasswordAnalyzer,
]
