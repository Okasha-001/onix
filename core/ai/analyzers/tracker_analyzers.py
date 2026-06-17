"""
Tracking-ID and network-range models (desktop, offline).

Inspired by the open-source Flowsint project (reconurge/flowsint, Apache-2.0)
which lists "web tracker identification" among its enrichers. This is a pure,
local re-implementation: it extracts analytics / advertising / pixel IDs from
text the desktop tool already holds. There is NO web service or external stack
here — just regex over strings.

Why it matters: the same Google Analytics, AdSense or Facebook Pixel ID appearing
on different sites is strong evidence they share an owner — a classic OSINT
infrastructure-correlation pivot.
"""
from __future__ import annotations

import ipaddress
import re

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.text_analyzers import _text

# id type -> compiled pattern
_TRACKER_PATTERNS = {
    "google_analytics_ua": re.compile(r"\bUA-\d{4,10}-\d{1,4}\b"),
    "google_analytics_g": re.compile(r"\bG-[A-Z0-9]{6,12}\b"),
    "google_tag_manager": re.compile(r"\bGTM-[A-Z0-9]{4,10}\b"),
    "google_adsense": re.compile(r"\b(?:ca-)?pub-\d{10,20}\b"),
    "facebook_pixel": re.compile(r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d{10,20})['\"]"),
    "yandex_metrika": re.compile(r"ym\(\s*(\d{6,12})\s*,"),
    "hotjar": re.compile(r"hjid\s*[:=]\s*(\d{5,10})"),
    "mixpanel": re.compile(r"mixpanel\.init\(\s*['\"]([0-9a-f]{20,40})['\"]"),
}


class TrackingIdExtractor(BaseAnalyzer):
    id = "tracking_ids"
    task = "infrastructure"
    name_en = "Tracking ID Extractor"
    name_ar = "مستخرج معرّفات التتبّع"
    category = "infrastructure"

    def analyze(self, payload) -> dict:
        text = _text(payload)
        found: dict[str, list[str]] = {}
        for kind, pattern in _TRACKER_PATTERNS.items():
            hits = sorted(set(pattern.findall(text)))
            if hits:
                found[kind] = hits
        total = sum(len(v) for v in found.values())
        return self._result(
            f"Found {total} tracking ID(s)" if total else "No tracking IDs found",
            " | ".join(f"{k}: {', '.join(v[:5])}" for k, v in found.items()) or
            "No analytics / pixel / tag IDs detected.",
            {"trackers": found,
             "correlatable": [v for vals in found.values() for v in vals]},
            status="found" if total else "not_found",
        )


class CIDRExpander(BaseAnalyzer):
    id = "cidr_expand"
    task = "network"
    name_en = "CIDR / IP Range Expander"
    name_ar = "مفكّك نطاق العناوين"
    category = "infrastructure"

    def analyze(self, payload) -> dict:
        text = _text(payload).strip()
        try:
            net = ipaddress.ip_network(text, strict=False)
        except ValueError:
            return self._result("Not a CIDR / network", f"'{text}' is not a valid network.",
                                status="unknown")
        total = net.num_addresses
        sample = [str(h) for _, h in zip(range(64), net.hosts())]
        return self._result(
            f"{net} → {total} address(es)",
            f"Version IPv{net.version} | usable hosts sampled: {len(sample)} "
            f"(first: {sample[0] if sample else net.network_address})",
            {"network": str(net), "version": net.version, "num_addresses": total,
             "netmask": str(net.netmask), "broadcast": str(getattr(net, 'broadcast_address', '')),
             "sample_hosts": sample},
        )


ANALYZERS = [
    TrackingIdExtractor,
    CIDRExpander,
]
