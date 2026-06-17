"""
ONIX — Wikidata Collector
=========================

Free, keyless structured intelligence from Wikidata (the open knowledge base
behind Wikipedia). For a name it returns who the entity is — occupation,
citizenship, birth/death, organizations — and, crucially for OSINT, the
*official* social-media handles a notable person/org has declared. Those
handles flow straight into the pivot engine.

It also flags PEPs (Politically Exposed Persons): if an entity holds a
political position, that is surfaced for due-diligence workflows.

Everything here uses the public Wikidata API with no key and no cost.
"""
from __future__ import annotations

import logging
import urllib.parse

import httpx

logger = logging.getLogger(__name__)

_TIMEOUT = 12
_API = "https://www.wikidata.org/w/api.php"

# Wikimedia enforces a User-Agent policy: requests without a descriptive UA are
# answered with HTTP 403 ("respect our robot policy"). Source the shared
# descriptive UA so the keyless Wikidata API keeps working.
# https://meta.wikimedia.org/wiki/User-Agent_policy
try:
    from core.config.settings import WIKIMEDIA_USER_AGENT as _WM_UA
except Exception:  # pragma: no cover
    _WM_UA = ("ONIX-OSINT/2.0 (open-source intelligence desktop tool; "
              "+https://github.com/onix-osint) python-httpx")
_HEADERS = {"User-Agent": _WM_UA}

# Wikidata external-id properties -> how to turn the value into a URL.
_SOCIAL_PROPS = {
    "P2002": ("Twitter", "https://twitter.com/{}"),
    "P2003": ("Instagram", "https://instagram.com/{}"),
    "P2013": ("Facebook", "https://facebook.com/{}"),
    "P2397": ("YouTube", "https://youtube.com/channel/{}"),
    "P4033": ("Mastodon", "https://{}"),
    "P3185": ("VK", "https://vk.com/{}"),
    "P2009": ("LinkedIn", "https://linkedin.com/company/{}"),
    "P856": ("Website", "{}"),
}

# Item-valued properties we resolve to labels for a human-readable profile.
_ITEM_PROPS = {
    "P31": "instance of",
    "P106": "occupation",
    "P27": "citizenship",
    "P39": "position held",
    "P108": "employer",
}

_POLITICIAN_QID = "Q82955"  # occupation: politician


class WikidataCollector:
    """Keyless entity intelligence from Wikidata."""

    def search(self, query: str, limit: int = 2) -> list[dict]:
        query = (query or "").strip()
        if not query:
            return []
        results: list[dict] = []
        for lang in ("en", "ar"):
            for hit in self._wbsearch(query, lang, limit):
                try:
                    profile = self._build_profile(hit, lang)
                    if profile:
                        results.append(profile)
                except Exception as exc:
                    logger.debug("wikidata_profile_failed qid=%s error=%s", hit.get("id"), exc)
        return self._dedupe(results)

    # ------------------------------------------------------------------ #
    def _wbsearch(self, query: str, lang: str, limit: int) -> list[dict]:
        params = {
            "action": "wbsearchentities", "search": query, "language": lang,
            "uselang": lang, "format": "json", "limit": limit,
        }
        url = f"{_API}?{urllib.parse.urlencode(params)}"
        with httpx.Client(timeout=_TIMEOUT, headers=_HEADERS) as client:
            resp = client.get(url)
        if resp.status_code != 200:
            return []
        return resp.json().get("search", []) or []

    def _build_profile(self, hit: dict, lang: str) -> dict | None:
        qid = hit.get("id")
        if not qid:
            return None
        params = {
            "action": "wbgetentities", "ids": qid, "format": "json",
            "props": "claims|labels|descriptions",
        }
        url = f"{_API}?{urllib.parse.urlencode(params)}"
        with httpx.Client(timeout=_TIMEOUT, headers=_HEADERS) as client:
            resp = client.get(url)
        if resp.status_code != 200:
            return None
        entity = resp.json().get("entities", {}).get(qid, {})
        claims = entity.get("claims", {})

        # Item-valued properties -> collect QIDs, then resolve labels in one call.
        item_qids: dict[str, list[str]] = {}
        for prop in _ITEM_PROPS:
            ids = self._claim_item_ids(claims.get(prop, []))
            if ids:
                item_qids[prop] = ids
        all_qids = sorted({q for ids in item_qids.values() for q in ids})
        labels = self._labels(all_qids, lang) if all_qids else {}

        # Social handles / website -> URLs (these feed the pivot engine).
        social: list[str] = []
        for prop, (platform, tmpl) in _SOCIAL_PROPS.items():
            val = self._claim_string(claims.get(prop, []))
            if val:
                social.append(f"{platform}: {tmpl_format(tmpl, val)}")

        is_pep = "P39" in item_qids or _POLITICIAN_QID in item_qids.get("P106", [])

        desc_bits = [hit.get("description", "")]
        for prop, key in _ITEM_PROPS.items():
            vals = [labels.get(q, q) for q in item_qids.get(prop, [])]
            if vals:
                desc_bits.append(f"{key}: {', '.join(vals[:4])}")
        if social:
            desc_bits.append("accounts: " + " | ".join(social))
        if is_pep:
            desc_bits.append("⚠ PEP (politically exposed person)")

        label = hit.get("label") or qid
        return {
            "source": f"Wikidata ({lang})",
            "url": f"https://www.wikidata.org/wiki/{qid}",
            "title": f"{label} ({qid})",
            "description": " | ".join(b for b in desc_bits if b),
            "status": "found",
            "verification": "verified",
            "category": "entity",
            "confidence": 88,
            "is_pep": is_pep,
            "raw_data": {
                "qid": qid,
                "label": label,
                "social": social,
                "is_pep": is_pep,
            },
        }

    # ------------------------------------------------------------------ #
    @staticmethod
    def _claim_item_ids(claim_list) -> list[str]:
        ids = []
        for c in claim_list or []:
            try:
                ids.append(c["mainsnak"]["datavalue"]["value"]["id"])
            except (KeyError, TypeError):
                continue
        return ids

    @staticmethod
    def _claim_string(claim_list) -> str:
        for c in claim_list or []:
            try:
                val = c["mainsnak"]["datavalue"]["value"]
                return val if isinstance(val, str) else ""
            except (KeyError, TypeError):
                continue
        return ""

    def _labels(self, qids: list[str], lang: str) -> dict[str, str]:
        if not qids:
            return {}
        params = {
            "action": "wbgetentities", "ids": "|".join(qids[:50]),
            "format": "json", "props": "labels", "languages": f"{lang}|en",
        }
        url = f"{_API}?{urllib.parse.urlencode(params)}"
        try:
            with httpx.Client(timeout=_TIMEOUT, headers=_HEADERS) as client:
                resp = client.get(url)
            entities = resp.json().get("entities", {})
        except Exception:
            return {}
        out = {}
        for qid, ent in entities.items():
            lbls = ent.get("labels", {})
            chosen = lbls.get(lang) or lbls.get("en")
            if chosen:
                out[qid] = chosen.get("value", qid)
        return out

    @staticmethod
    def _dedupe(results: list[dict]) -> list[dict]:
        seen, out = set(), []
        for r in results:
            qid = r.get("raw_data", {}).get("qid")
            if qid in seen:
                continue
            seen.add(qid)
            out.append(r)
        return out


def tmpl_format(template: str, value: str) -> str:
    """Format a URL template, tolerating templates with no placeholder."""
    return template.format(value) if "{}" in template else value
