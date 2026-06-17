"""
ONIX — Breach and exposure metadata checker.

This module only marks a result as "found" when an API or deterministic check
confirms exposure. Search links and directories are emitted as manual review
leads so dashboards do not inflate confirmed findings.

A search runs every keyless source (XposedOrNot + analytics, LeakCheck, Hudson
Rock infostealer logs, COMB combolist, public-code), then a consolidated
``Breach Dossier`` rolls them up: unique breaches, date range, *what data was
exposed* (data classes, enriched via the keyless HIBP breach catalog), an
infostealer/combolist verdict, a severity rating and remediation. Passwords are
never surfaced — existence and metadata only.
"""
from __future__ import annotations

import hashlib
import random
import time
from urllib.parse import quote_plus

import httpx

from core.config.settings import USER_AGENTS


class BreachChecker:
    """Breach and credential exposure checks with conservative status labels."""

    def check(self, identifier: str, id_type: str = "email",
              api_keys: dict = None, callback=None) -> list[dict]:
        identifier = (identifier or "").strip()
        api_keys = api_keys or {}
        results: list[dict] = []

        if id_type == "email":
            steps = [
                ("Local Breach Index", lambda: self._local_index(identifier)),
                ("XposedOrNot", lambda: self._xposed_or_not(identifier)),
                ("LeakCheck", lambda: self._leakcheck_public(identifier)),
                ("Hudson Rock", lambda: self._hudson_rock(identifier, "email")),
                ("XposedOrNot Analytics", lambda: self._xposed_analytics(identifier)),
                ("COMB (ProxyNova)", lambda: self._proxynova_comb(identifier)),
                ("Public Code (grep.app)", lambda: self._grep_app(identifier)),
                ("Gravatar Presence", lambda: self._gravatar_presence(identifier)),
                ("Public Search", lambda: self._google_dork_email(identifier)),
                ("Paste Search", lambda: self._paste_search(identifier)),
            ]
        elif id_type == "password":
            steps = [
                ("Pwned Passwords", lambda: self._pwned_passwords(identifier)),
                ("Password Strength", lambda: self._password_strength(identifier)),
            ]
        elif id_type == "username":
            steps = [
                ("Local Breach Index", lambda: self._local_index(identifier)),
                ("LeakCheck", lambda: self._leakcheck_public(identifier)),
                ("Hudson Rock", lambda: self._hudson_rock(identifier, "username")),
                ("COMB (ProxyNova)", lambda: self._proxynova_comb(identifier)),
                ("Public Code (grep.app)", lambda: self._grep_app(identifier)),
                ("Breach Directory", lambda: self._breach_directory_username(identifier)),
                ("Paste Search", lambda: self._paste_search(identifier)),
            ]
        elif id_type == "domain":
            steps = [
                ("Hudson Rock", lambda: self._hudson_rock(identifier, "domain")),
                ("Public Code (grep.app)", lambda: self._grep_app(identifier)),
                ("Domain Breach", lambda: self._domain_breach(identifier)),
            ]
        else:
            steps = [("Generic Search", lambda: self._paste_search(identifier))]

        for i, (name, func) in enumerate(steps):
            if callback:
                callback(None, i + 1, len(steps))
            try:
                result = func()
                if isinstance(result, list):
                    results.extend(result)
                elif result:
                    results.append(result)
            except Exception as exc:
                results.append({
                    "source": name,
                    "url": "",
                    "status": "error",
                    "title": f"{name} check failed",
                    "description": str(exc),
                    "response_time": "error",
                    "verification": "error",
                })

        if results:
            results.insert(0, self._dossier(results, identifier, len(steps)))
        return results

    def _dossier(self, results: list[dict], identifier: str, sources_searched: int) -> dict:
        """Consolidate every breach source into one rich, prominent dossier:
        unique breaches, date range, what data was exposed (data classes,
        enriched via the keyless HIBP catalog), infostealer/combolist verdict,
        severity and remediation. Never includes any password."""
        names: set[str] = set()
        details: list[dict] = []
        infostealer = in_combo = code_exposed = False
        leakcheck_count = 0
        for r in results:
            src = str(r.get("source", ""))
            ex = r.get("extra") or {}
            if r.get("breach_found"):
                if "Hudson Rock" in src:
                    infostealer = True
                if "COMB" in src:
                    in_combo = True
                if src == "LeakCheck":
                    leakcheck_count = max(leakcheck_count, int(ex.get("found") or 0))
            if src.startswith("grep.app") and r.get("status") == "found":
                code_exposed = True
            # Curated *named* breaches only (XposedOrNot). LeakCheck's "sources"
            # is a raw leak count, kept separate so it doesn't swamp the names.
            for n in ex.get("breaches") or []:
                if isinstance(n, str) and n:
                    names.add(n)
            for d in ex.get("details") or []:
                if isinstance(d, dict):
                    details.append(d)
                    if d.get("name"):
                        names.add(d["name"])

        # Enrich names that arrived without detail (LeakCheck/COMB) via the
        # keyless HIBP breach catalog — best-effort, cached.
        try:
            from core.engine.breach_catalog import BreachCatalog, data_class_rollup
            detailed = {d.get("name") for d in details}
            missing = [n for n in names if n not in detailed]
            details += BreachCatalog.enrich(missing[:60])
            roll = data_class_rollup(details)
        except Exception:
            roll = {}

        years = sorted(y for y in (str(d.get("year") or "") for d in details) if y.isdigit())
        password_exposed = any("password" in dc.lower() for dc in roll)
        total = len(names)
        confirmed = sum(1 for r in results
                        if r.get("status") == "found" and r.get("breach_found"))

        if infostealer or password_exposed:
            severity = "CRITICAL"
        elif total or in_combo or leakcheck_count:
            severity = "HIGH"
        else:
            severity = "LOW"

        bits = []
        if total:
            bits.append(f"{total} unique breach(es)")
        if years:
            bits.append(f"{years[0]}–{years[-1]}")
        if leakcheck_count:
            bits.append(f"{leakcheck_count} leak source(s)")
        if in_combo:
            bits.append("in COMB combolist")
        if infostealer:
            bits.append("in infostealer logs")
        if code_exposed:
            bits.append("exposed in public code")
        exposed_str = ", ".join(f"{k} ({v})" for k, v in list(roll.items())[:8])
        if severity == "LOW":
            remediation = "No confirmed credential exposure; keep monitoring."
        else:
            remediation = "Rotate passwords and enable 2FA on affected accounts"
            if infostealer:
                remediation += "; this device may be infostealer-infected — run AV and revoke active sessions"
            remediation += "."

        desc = (" | ".join(bits) + ". ") if bits else "No confirmed exposure across sources. "
        if exposed_str:
            desc += f"Exposed data: {exposed_str}. "
        desc += f"Action: {remediation}"

        return {
            "source": "Breach Dossier",
            "url": "",
            "status": ("found" if (total or infostealer or in_combo or leakcheck_count or confirmed)
                       else "unknown"),
            "title": (f"Breach dossier [{severity}] — {total} unique breach(es)"
                      + (", infostealer logs" if infostealer else "")),
            "description": desc,
            "response_time": "-",
            "verification": "analysis",
            "category": "breach",
            # Summary row, not an independent finding: do not inflate counts.
            "breach_found": False,
            "extra": {
                "severity": severity,
                "unique_breaches": total,
                "breach_names": sorted(names)[:50],
                "exposed_data_classes": roll,
                "password_exposed": password_exposed,
                "infostealer": infostealer,
                "in_combolist": in_combo,
                "leakcheck_sources": leakcheck_count,
                "code_exposure": code_exposed,
                "date_range": [years[0], years[-1]] if years else [],
                "confirmed_breach_findings": confirmed,
                "sources_searched": sources_searched,
                "breach_details": details[:60],
            },
        }

    def _xposed_or_not(self, email: str) -> dict:
        url = f"https://api.xposedornot.com/v1/check-email/{quote_plus(email)}"
        start = time.time()
        try:
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                # XposedOrNot returns breaches as a single nested list:
                # {"breaches": [["LinkedIn", "Adobe", ...]]}. Flatten one level so
                # the names are extracted instead of crashing on `list.get`.
                raw = data.get("breaches", []) or []
                flat = []
                for item in raw:
                    flat.extend(item) if isinstance(item, list) else flat.append(item)
                names = [
                    b if isinstance(b, str) else (b.get("name", "") if isinstance(b, dict) else str(b))
                    for b in flat
                ]
                names = [n for n in names if n]
                if names:
                    return {
                        "source": "XposedOrNot",
                        "url": f"https://xposedornot.com/email/{quote_plus(email)}",
                        "status": "found",
                        "title": f"Found in {len(names)} breach(es)",
                        "description": f"Breaches: {', '.join(names[:10])}",
                        "response_time": f"{elapsed}s",
                        "verification": "verified",
                        "breach_found": True,
                        "category": "breach",
                        "extra": {"breach_count": len(names), "breaches": names[:25]},
                    }
                return self._no_exposure("XposedOrNot", f"https://xposedornot.com/email/{quote_plus(email)}", elapsed)
            if resp.status_code == 404:
                return self._no_exposure("XposedOrNot", f"https://xposedornot.com/email/{quote_plus(email)}", elapsed)
            return {
                "source": "XposedOrNot",
                "url": f"https://xposedornot.com/email/{quote_plus(email)}",
                "status": "unknown",
                "title": f"XposedOrNot returned HTTP {resp.status_code}",
                "response_time": f"{elapsed}s",
                "verification": "unverified",
            }
        except Exception as exc:
            return {
                "source": "XposedOrNot",
                "url": "",
                "status": "error",
                "title": "XposedOrNot check failed",
                "description": str(exc),
                "response_time": "error",
                "verification": "error",
            }

    def _local_index(self, identifier: str) -> dict | None:
        """Check the operator's privacy-preserving local breach hash index."""
        try:
            from core.engine.breach_index import LocalBreachIndex

            return LocalBreachIndex().as_result(identifier)
        except Exception:
            return None

    def _leakcheck_public(self, identifier: str) -> dict:
        """LeakCheck public API — free, no key. Returns breach existence and
        source names only (never the leaked data itself)."""
        url = f"https://leakcheck.io/api/public?check={quote_plus(identifier)}"
        start = time.time()
        try:
            with httpx.Client(timeout=10) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("success") and data.get("found"):
                    sources = data.get("sources", []) or []
                    names = [
                        s.get("name", "") if isinstance(s, dict) else str(s)
                        for s in sources
                    ]
                    fields = data.get("fields", []) or []
                    return {
                        "source": "LeakCheck",
                        "url": "https://leakcheck.io/",
                        "status": "found",
                        "title": f"Found in {data.get('found')} leak source(s)",
                        "description": (
                            "Sources: " + ", ".join(n for n in names if n)
                            + (f" | Exposed fields: {', '.join(fields)}" if fields else "")
                        ),
                        "response_time": f"{elapsed}s",
                        "verification": "verified",
                        "breach_found": True,
                        "category": "breach",
                        "extra": {"found": data.get("found"), "sources": names, "fields": fields},
                    }
                return self._no_exposure("LeakCheck", "https://leakcheck.io/", elapsed)
            if resp.status_code in (404, 400):
                return self._no_exposure("LeakCheck", "https://leakcheck.io/", elapsed)
            return {
                "source": "LeakCheck",
                "url": "https://leakcheck.io/",
                "status": "unknown",
                "title": f"LeakCheck returned HTTP {resp.status_code}",
                "response_time": f"{elapsed}s",
                "verification": "unverified",
            }
        except Exception as exc:
            return {
                "source": "LeakCheck",
                "url": "",
                "status": "error",
                "title": "LeakCheck check failed",
                "description": str(exc),
                "response_time": "error",
                "verification": "error",
            }

    def _hudson_rock(self, identifier: str, kind: str = "email") -> dict:
        """Hudson Rock Cavalier — free, keyless infostealer-exposure check.

        Reports whether an email/username/domain appears in info-stealer logs
        (real exposure data; it does not return the stolen data itself)."""
        endpoint = {
            "email": ("search-by-email", "email"),
            "username": ("search-by-username", "username"),
            "domain": ("search-by-domain", "domain"),
        }.get(kind, ("search-by-email", "email"))
        url = (
            f"https://cavalier.hudsonrock.com/api/json/v2/osint-tools/"
            f"{endpoint[0]}?{endpoint[1]}={quote_plus(identifier)}"
        )
        start = time.time()
        try:
            with httpx.Client(timeout=12) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code != 200:
                return {
                    "source": "Hudson Rock", "url": "https://www.hudsonrock.com/",
                    "status": "unknown", "title": f"Hudson Rock returned HTTP {resp.status_code}",
                    "response_time": f"{elapsed}s", "verification": "unverified",
                }
            data = resp.json() if resp.content else {}
            stealers = data.get("stealers") or data.get("data") or []
            total = data.get("total") or (len(stealers) if isinstance(stealers, list) else 0)
            message = str(data.get("message", ""))
            exposed = bool(total) or ("found" in message.lower() and "not found" not in message.lower())
            if exposed:
                return {
                    "source": "Hudson Rock",
                    "url": "https://www.hudsonrock.com/",
                    "status": "found",
                    "title": f"Infostealer exposure detected ({kind})",
                    "description": (
                        f"Hudson Rock indicates this {kind} appears in info-stealer "
                        f"logs. Indicators: {total or len(stealers) if isinstance(stealers, list) else total}."
                    ),
                    "response_time": f"{elapsed}s",
                    "verification": "verified",
                    "breach_found": True,
                    "category": "breach",
                    "extra": {"total": total, "message": message[:200]},
                }
            return self._no_exposure("Hudson Rock", "https://www.hudsonrock.com/", elapsed)
        except Exception as exc:
            return {
                "source": "Hudson Rock", "url": "", "status": "error",
                "title": "Hudson Rock check failed", "description": str(exc),
                "response_time": "error", "verification": "error",
            }

    def _proxynova_comb(self, identifier: str) -> dict:
        """ProxyNova COMB lookup — free, keyless. COMB is a ~3.2B combined
        credential list. We report only EXISTENCE + count; leaked passwords are
        never surfaced (redacted by design)."""
        url = f"https://api.proxynova.com/comb?query={quote_plus(identifier)}&start=0&limit=20"
        start = time.time()
        try:
            with httpx.Client(timeout=12) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code != 200:
                return {
                    "source": "COMB (ProxyNova)", "url": "", "status": "unknown",
                    "title": f"COMB returned HTTP {resp.status_code}",
                    "response_time": f"{elapsed}s", "verification": "unverified",
                }
            data = resp.json()
            count = int(data.get("count", 0) or 0)
            if count > 0:
                # Count distinct domains in the matched lines WITHOUT exposing
                # any password (split off and discard everything after ':').
                domains = set()
                for line in (data.get("lines") or [])[:20]:
                    local = str(line).split(":", 1)[0]
                    if "@" in local:
                        domains.add(local.split("@", 1)[1].lower())
                return {
                    "source": "COMB (ProxyNova)",
                    "url": "https://proxynova.com/tools/comb",
                    "status": "found",
                    "title": f"Found in COMB combolist ({count} entr{'y' if count == 1 else 'ies'})",
                    "description": (
                        "Identifier appears in the COMB combined credential list. "
                        "Passwords are intentionally not shown. Rotate credentials."
                        + (f" Domains seen: {', '.join(sorted(domains)[:5])}" if domains else "")
                    ),
                    "response_time": f"{elapsed}s",
                    "verification": "verified",
                    "breach_found": True,
                    "category": "breach",
                    "extra": {"comb_count": count},
                }
            return self._no_exposure("COMB (ProxyNova)", "https://proxynova.com/tools/comb", elapsed)
        except Exception as exc:
            return {
                "source": "COMB (ProxyNova)", "url": "", "status": "error",
                "title": "COMB check failed", "description": str(exc),
                "response_time": "error", "verification": "error",
            }

    def _grep_app(self, identifier: str) -> dict:
        """grep.app — free, keyless search of public source code. Flags an
        identifier (email / domain / handle) committed into public repositories:
        a real exposure lead. Only the hit count and repo names are surfaced —
        never the matched code, which may itself contain secrets.

        (Replaced psbdmp.ws, whose endpoint became unreachable.)"""
        url = f"https://grep.app/api/search?q={quote_plus(identifier)}"
        start = time.time()
        try:
            with httpx.Client(timeout=12) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code != 200:
                return {
                    "source": "grep.app (code)", "url": "https://grep.app/", "status": "unknown",
                    "title": f"grep.app returned HTTP {resp.status_code}",
                    "response_time": f"{elapsed}s", "verification": "unverified",
                }
            hits = (resp.json() or {}).get("hits", {}) or {}
            total = int(hits.get("total") or 0)
            if total:
                repos = []
                for h in (hits.get("hits") or [])[:8]:
                    repo = ((h.get("repo") or {}).get("raw") or "").strip()
                    if repo and repo not in repos:
                        repos.append(repo)
                return {
                    "source": "grep.app (code)",
                    "url": f"https://grep.app/search?q={quote_plus(identifier)}",
                    "status": "found",
                    "title": f"Found in public source code ({total} hit(s))",
                    "description": (
                        "Identifier appears in public repositories — a possible exposure in "
                        "committed code/config; review for leaked secrets. "
                        + (f"Repos: {', '.join(repos[:5])}" if repos else "")
                    ),
                    "response_time": f"{elapsed}s",
                    "verification": "verified",
                    # A code match is an exposure LEAD, not a confirmed credential
                    # breach, so it must not inflate the confirmed-breach count.
                    "breach_found": False,
                    "category": "exposure",
                    "extra": {"code_hits": total, "repos": repos},
                }
            return self._no_exposure("grep.app (code)", "https://grep.app/", elapsed)
        except Exception as exc:
            # Best-effort enrichment: transient failures / rate-limits degrade
            # quietly to "unknown" instead of surfacing an alarming error.
            return {
                "source": "grep.app (code)", "url": "https://grep.app/", "status": "unknown",
                "title": "grep.app temporarily unavailable",
                "description": f"Lookup did not complete: {str(exc)[:120]}",
                "response_time": "error", "verification": "unverified",
            }

    def _xposed_analytics(self, email: str) -> dict:
        """XposedOrNot breach-analytics — free, keyless, deep per-breach detail:
        which breaches, the year, record counts, password-risk and *what data
        was exposed* (data classes). Surfaces a rich, itemized breakdown."""
        url = f"https://api.xposedornot.com/v1/breach-analytics?email={quote_plus(email)}"
        page = f"https://xposedornot.com/email/{quote_plus(email)}"
        start = time.time()
        try:
            with httpx.Client(timeout=12) as client:
                resp = client.get(url, headers={"User-Agent": random.choice(USER_AGENTS)})
            elapsed = round(time.time() - start, 2)
            if resp.status_code != 200:
                return {
                    "source": "XposedOrNot Analytics", "url": "", "status": "unknown",
                    "title": f"Analytics returned HTTP {resp.status_code}",
                    "response_time": f"{elapsed}s", "verification": "unverified",
                }
            data = resp.json()
            raw = (((data.get("ExposedBreaches") or {}).get("breaches_details")) or [])
            if not raw:
                return self._no_exposure("XposedOrNot Analytics", page, elapsed)
            details = []
            for b in raw:
                dclasses = [d.strip() for d in
                            str(b.get("xposed_data", "") or "").replace(",", ";").split(";")
                            if d.strip()]
                details.append({
                    "name": b.get("breach", "") or "",
                    "year": str(b.get("xposed_date", "") or "")[:4],
                    "records": b.get("xposed_records") or 0,
                    "data_classes": dclasses,
                    "password_risk": b.get("password_risk", "") or "",
                    "industry": b.get("industry", "") or "",
                })
            names = [d["name"] for d in details if d["name"]]
            roll: dict[str, int] = {}
            for d in details:
                for dc in d["data_classes"]:
                    roll[dc] = roll.get(dc, 0) + 1
            roll = dict(sorted(roll.items(), key=lambda x: x[1], reverse=True))
            pw_breaches = sum(1 for d in details
                              if any("password" in dc.lower() for dc in d["data_classes"]))
            top = sorted(details, key=lambda d: (d.get("records") or 0), reverse=True)[:6]
            top_str = ", ".join(
                f"{d['name']}{(' ' + d['year']) if d['year'] else ''}" for d in top if d["name"])
            exposed_str = ", ".join(f"{k} ({v})" for k, v in list(roll.items())[:6])
            return {
                "source": "XposedOrNot Analytics",
                "url": page,
                "status": "found",
                "title": (f"Detailed exposure in {len(details)} breach(es)"
                          + (f" — passwords in {pw_breaches}" if pw_breaches else "")),
                "description": (f"Top: {top_str}."
                                + (f" Exposed data: {exposed_str}." if exposed_str else "")),
                "response_time": f"{elapsed}s",
                "verification": "verified",
                "breach_found": True,
                "category": "breach",
                "extra": {
                    "breaches": names,                  # backward-compatible name list
                    "details": details,                 # rich per-breach detail
                    "data_classes": roll,               # rollup: data class -> # breaches
                    "password_breach_count": pw_breaches,
                    "breach_count": len(details),
                },
            }
        except Exception as exc:
            return {
                "source": "XposedOrNot Analytics", "url": "", "status": "error",
                "title": "XposedOrNot analytics failed", "description": str(exc),
                "response_time": "error", "verification": "error",
            }

    def _pwned_passwords(self, password: str) -> dict:
        sha1 = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
        prefix = sha1[:5]
        suffix = sha1[5:]
        url = f"https://api.pwnedpasswords.com/range/{prefix}"
        start = time.time()
        try:
            with httpx.Client(timeout=8) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                for line in resp.text.strip().splitlines():
                    parts = line.strip().split(":")
                    if len(parts) == 2 and parts[0] == suffix:
                        count = int(parts[1])
                        return {
                            "source": "Pwned Passwords",
                            "url": "https://haveibeenpwned.com/Passwords",
                            "status": "found",
                            "title": f"Password exposed {count:,} times",
                            "description": "This password appears in known breach corpuses and must not be used.",
                            "response_time": f"{elapsed}s",
                            "verification": "verified",
                            "breach_found": True,
                            "extra": {"pwned_count": count, "is_pwned": True},
                        }
                return {
                    "source": "Pwned Passwords",
                    "url": "https://haveibeenpwned.com/Passwords",
                    "status": "not_found",
                    "title": "Password hash prefix checked; no exposure found",
                    "description": "No matching hash suffix was returned by the k-anonymity API.",
                    "response_time": f"{elapsed}s",
                    "verification": "not_found",
                    "breach_found": False,
                    "extra": {"pwned_count": 0, "is_pwned": False},
                }
            return {
                "source": "Pwned Passwords",
                "url": "https://haveibeenpwned.com/Passwords",
                "status": "unknown",
                "title": f"Pwned Passwords returned HTTP {resp.status_code}",
                "response_time": f"{elapsed}s",
                "verification": "unverified",
            }
        except Exception as exc:
            return {
                "source": "Pwned Passwords",
                "url": "",
                "status": "error",
                "title": "Pwned Passwords check failed",
                "description": str(exc),
                "response_time": "error",
                "verification": "error",
            }

    def _password_strength(self, password: str) -> dict:
        import re

        score = 0
        feedback = []
        if len(password) >= 8:
            score += 1
        else:
            feedback.append("Too short")
        if len(password) >= 12:
            score += 1
        if len(password) >= 16:
            score += 1
        if any(c.isupper() for c in password):
            score += 1
        else:
            feedback.append("No uppercase letters")
        if any(c.islower() for c in password):
            score += 1
        else:
            feedback.append("No lowercase letters")
        if any(c.isdigit() for c in password):
            score += 1
        else:
            feedback.append("No digits")
        if re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            score += 1
        else:
            feedback.append("No special characters")
        if re.search(r"(123|abc|password|qwerty|admin|letmein)", password.lower()):
            score -= 2
            feedback.append("Contains a common pattern")

        labels = {
            0: "Very weak", 1: "Very weak", 2: "Weak", 3: "Fair",
            4: "Good", 5: "Strong", 6: "Very strong", 7: "Excellent",
        }
        score = max(0, min(7, score))
        return {
            "source": "Password Strength",
            "url": "",
            "status": "unknown",
            "title": f"Strength: {labels[score]} ({score}/7)",
            "description": f"Issues: {', '.join(feedback)}" if feedback else "No obvious strength issues found.",
            "response_time": "0.01s",
            "verification": "analysis",
            "extra": {"score": score, "max_score": 7, "level": labels[score]},
        }

    def _breach_directory(self, email: str) -> dict:
        return self._manual_link(
            "Breach Directory",
            f"https://breachdirectory.org/?q={quote_plus(email)}",
            f"Breach Directory lookup for {email}",
        )

    def _breach_directory_username(self, username: str) -> dict:
        return self._manual_link(
            "Breach Directory",
            f"https://breachdirectory.org/?q={quote_plus(username)}",
            f"Breach Directory lookup for {username}",
        )

    def _domain_breach(self, domain: str) -> dict:
        return self._manual_link(
            "Domain Breach",
            f"https://breachdirectory.org/?q={quote_plus(domain)}",
            f"Manual domain breach lookup for {domain}",
        )

    def _gravatar_presence(self, email: str) -> dict | None:
        email_hash = hashlib.md5(email.lower().encode()).hexdigest()
        url = f"https://www.gravatar.com/avatar/{email_hash}?d=404"
        start = time.time()
        try:
            with httpx.Client(timeout=6) as client:
                resp = client.get(url)
            elapsed = round(time.time() - start, 2)
            if resp.status_code == 200:
                return {
                    "source": "Gravatar Presence",
                    "url": f"https://www.gravatar.com/{email_hash}",
                    "status": "found",
                    "title": "Gravatar avatar found",
                    "description": "Public Gravatar profile indicator; review manually for relevance.",
                    "response_time": f"{elapsed}s",
                    "verification": "verified",
                    "breach_found": False,
                }
        except Exception:
            return None
        return None

    def _google_dork_email(self, email: str) -> dict:
        return self._manual_link(
            "Manual Public Search",
            f"https://www.google.com/search?q=%22{quote_plus(email)}%22+breach",
            f"Manual public breach search for {email}",
        )

    def _paste_search(self, identifier: str) -> list[dict]:
        quoted = quote_plus(identifier)
        return [
            self._manual_link(
                "Pastebin Search",
                f"https://www.google.com/search?q=site:pastebin.com+%22{quoted}%22",
                f"Pastebin public search for {identifier}",
            ),
            self._manual_link(
                "GitHub Gist Search",
                f"https://gist.github.com/search?q=%22{quoted}%22",
                f"GitHub Gist search for {identifier}",
            ),
        ]

    def _manual_link(self, source: str, url: str, title: str) -> dict:
        return {
            "source": source,
            "url": url,
            "status": "unknown",
            "title": title,
            "description": "Manual review link. Verify source, authorization, and relevance before treating it as evidence.",
            "response_time": "N/A",
            "verification": "manual_review",
        }

    def _no_exposure(self, source: str, url: str, elapsed: float) -> dict:
        return {
            "source": source,
            "url": url,
            "status": "not_found",
            "title": "No exposure found",
            "description": "The queried breach source did not report this identifier.",
            "response_time": f"{elapsed}s",
            "verification": "not_found",
            "breach_found": False,
        }
