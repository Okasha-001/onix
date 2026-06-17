"""dnstwist — typosquat / look-alike domain discovery (phishing & brand abuse). Free."""
from __future__ import annotations

from core.integrations.base import Integration

_MAX = 40


class DnstwistTool(Integration):
    name = "dnstwist (typosquats)"
    pip_name = "dnstwist"
    module_name = "dnstwist"
    categories = {"domain"}

    def run(self, query: str) -> list[dict]:
        import dnstwist

        domain = query.strip().lower()
        if domain.startswith("http"):
            domain = domain.split("//", 1)[1]
        domain = domain.split("/")[0]
        if "." not in domain:
            return []

        import threading

        box: dict = {}

        def _scan():
            # dnstwist.run returns permutation dicts when format='null'. Be tolerant
            # of signature differences across versions.
            for kwargs in (
                {"domain": domain, "registered": True, "format": "null", "threads": 40},
                {"domain": domain, "registered": True, "format": "null"},
                {"domain": domain, "format": "null"},
            ):
                try:
                    box["data"] = dnstwist.run(**kwargs)
                    return
                except TypeError:
                    continue
                except Exception:
                    return

        # Bound the runtime: typosquat DNS scans on popular domains are huge. The
        # daemon thread dies with the process, so we never hang on exit.
        worker = threading.Thread(target=_scan, daemon=True)
        worker.start()
        worker.join(timeout=30)
        if worker.is_alive():
            return [self._result(
                f"Typosquat scan of {domain} exceeded 30s — narrow the domain",
                status="candidate", confidence=0, verification="dnstwist_timeout")]
        data = box.get("data")
        if data is None:
            return []

        results = []
        for entry in data[:_MAX]:
            d = entry.get("domain") or entry.get("domain-name") or ""
            if not d or d == domain:
                continue
            fuzz = entry.get("fuzzer", "")
            a = entry.get("dns_a") or entry.get("dns-a") or []
            mx = entry.get("dns_mx") or entry.get("dns-mx") or []
            ip = (a[0] if isinstance(a, list) and a else a) or ""
            results.append(self._result(
                f"Look-alike domain: {d}",
                url=f"http://{d}",
                description=f"Fuzzer: {fuzz}" + (f" · A: {ip}" if ip else "") + (" · has MX" if mx else ""),
                verification="dnstwist_registered", confidence=65,
                extra={"domain": d, "fuzzer": fuzz, "a": a, "mx": mx},
            ))
        if not results:
            results.append(self._result(
                f"No registered look-alike domains for {domain}", status="not_found", confidence=0))
        return results
