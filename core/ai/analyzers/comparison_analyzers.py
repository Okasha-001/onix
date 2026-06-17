"""
ONIX — Contradiction Engine & Persona Comparison
================================================

Two investigator-grade analyzers:

* **contradiction_detector** — sweeps one search's results for sources that
  *disagree*: one says Egypt, another says UAE; two different real names;
  conflicting birth years. Output is an explicit ``Conflict Detected`` report
  with the exact claims and which sources made them — auto-surfaced in every
  search summary (a conflicting story is one of the strongest sockpuppet /
  stolen-identity signals).

* **persona_comparison** — Target A vs Target B: shared accounts (same
  handles), shared communication channels (emails/domains), shared interests
  (overlapping topical vocabulary), and shared relations (people co-mentioned
  in both result sets) + what's unique to each side.

Both are pure (no network) over ONIX result payloads.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from core.ai.analyzers import BaseAnalyzer
from core.ai.analyzers.geo_analyzers import _CITY_COUNTRY, _COUNTRIES

_NAME_KEYS = ("display_name", "name", "full_name", "real_name")
_LOC_KEYS = ("location", "city", "country", "region", "hometown")
_BIRTH = re.compile(r"\b(19[4-9]\d|200\d)\b")
_WORD = re.compile(r"[A-Za-z؀-ۿ]{4,}")

_STOP = {
    "with", "from", "this", "that", "have", "about", "https", "http", "profile",
    "account", "found", "user", "page", "search", "result", "data", "info",
}


def _results_of(payload):
    if isinstance(payload, dict):
        r = payload.get("results")
        return r if isinstance(r, list) else [payload]
    return payload if isinstance(payload, list) else []


def _norm_country(text: str) -> str:
    t = (text or "").strip().lower()
    if not t:
        return ""
    for city, (country, _off) in _CITY_COUNTRY.items():
        if city in t:
            return country
    for c in _COUNTRIES:
        if re.search(rf"\b{re.escape(c)}\b", t):
            return c
    return ""


class ContradictionDetector(BaseAnalyzer):
    id = "contradiction_detector"
    task = "verification"
    name_en = "Contradiction Engine"
    name_ar = "محرك التناقضات"
    kind = "heuristic"
    category = "verification"

    def analyze(self, payload) -> dict:
        results = [r for r in _results_of(payload)
                   if isinstance(r, dict) and r.get("status") == "found"]
        if not results:
            return self._result("No results to cross-examine",
                                "Feed it a search's results.", status="unknown")

        countries: dict[str, set] = defaultdict(set)   # claim -> sources
        names: dict[str, set] = defaultdict(set)
        births: dict[str, set] = defaultdict(set)
        for r in results:
            src = str(r.get("source") or "?")
            raw = r.get("raw_data") or {}
            if isinstance(raw, dict):
                for k in _LOC_KEYS:
                    c = _norm_country(str(raw.get(k) or ""))
                    if c:
                        countries[c].add(src)
                for k in _NAME_KEYS:
                    v = str(raw.get(k) or "").strip()
                    if 3 < len(v) < 50 and not v.startswith("http"):
                        names[v.lower()].add(src)
                for k in ("birth_year", "born", "age", "birthday", "birthdate"):
                    m = _BIRTH.search(str(raw.get(k) or ""))
                    if m:
                        births[m.group(1)].add(src)

        conflicts = []
        if len(countries) > 1:
            claims = sorted(countries.items(), key=lambda kv: -len(kv[1]))
            conflicts.append({
                "attribute": "country",
                "claims": [{"value": c, "sources": sorted(s)}
                           for c, s in claims],
                "summary": " vs ".join(f"{c} ({len(s)} src)"
                                       for c, s in claims[:3]),
            })
        # different real names that aren't substrings of each other
        distinct_names = list(names)
        clashing = []
        for i, a in enumerate(distinct_names):
            for b in distinct_names[i + 1:]:
                if a in b or b in a:
                    continue
                # share no word => likely two different identities claimed
                if not (set(a.split()) & set(b.split())):
                    clashing.append((a, b))
        if clashing:
            a, b = clashing[0]
            conflicts.append({
                "attribute": "name",
                "claims": [{"value": a, "sources": sorted(names[a])},
                           {"value": b, "sources": sorted(names[b])}],
                "summary": f"'{a}' vs '{b}'",
            })
        if len(births) > 1:
            conflicts.append({
                "attribute": "birth_year",
                "claims": [{"value": y, "sources": sorted(s)}
                           for y, s in sorted(births.items())],
                "summary": " vs ".join(sorted(births)),
            })

        if not conflicts:
            return self._result(
                "No contradictions across sources",
                f"Cross-examined {len(results)} result(s): location, names and "
                "birth-year claims are consistent.",
                {"conflicts": [], "checked": len(results)}, status="not_found")
        top = conflicts[0]
        return self._result(
            f"⚠ Conflict Detected — {top['attribute']}: {top['summary']}",
            f"{len(conflicts)} contradictory claim group(s) across sources. "
            "Conflicting stories are a strong sockpuppet / stolen-identity "
            "signal — verify which claim is real.",
            {"conflicts": conflicts, "checked": len(results)})


class PersonaComparison(BaseAnalyzer):
    id = "persona_comparison"
    task = "verification"
    name_en = "Persona Comparison (A vs B)"
    name_ar = "مقارنة شخصيتين"
    kind = "graph"
    category = "verification"

    def analyze(self, payload) -> dict:
        if not isinstance(payload, dict):
            return self._result(
                "Two targets required",
                "payload: {'target_a':.., 'results_a':[..], "
                "'target_b':.., 'results_b':[..]}", status="unknown")
        ra = [r for r in (payload.get("results_a") or [])
              if isinstance(r, dict) and r.get("status") == "found"]
        rb = [r for r in (payload.get("results_b") or [])
              if isinstance(r, dict) and r.get("status") == "found"]
        ta = str(payload.get("target_a") or "A")
        tb = str(payload.get("target_b") or "B")
        if not ra or not rb:
            return self._result("Two result sets required",
                                "Provide results_a and results_b.",
                                status="unknown")

        def profile(results):
            from core.intelligence.entity_graph import _entities_in_result
            idents: dict[str, set] = defaultdict(set)
            words: Counter = Counter()
            people: set = set()
            for r in results:
                for kind, value in _entities_in_result(r):
                    idents[kind].add(value.lower())
                raw = r.get("raw_data") or {}
                if isinstance(raw, dict):
                    for k in ("username", "handle", "screen_name", "acct"):
                        v = str(raw.get(k) or "").strip().lstrip("@").lower()
                        if v:
                            idents["handle"].add(v)
                blob = " ".join(str(r.get(k) or "")
                                for k in ("title", "description"))
                for w in _WORD.findall(blob.lower()):
                    if w not in _STOP:
                        words[w] += 1
                raw = r.get("raw_data") or {}
                if isinstance(raw, dict):
                    for k in _NAME_KEYS:
                        v = str(raw.get(k) or "").strip()
                        if 3 < len(v) < 50:
                            people.add(v.lower())
            return idents, words, people

        ia, wa, pa = profile(ra)
        ib, wb, pb = profile(rb)

        shared_accounts = sorted(ia.get("handle", set()) & ib.get("handle", set()))
        shared_channels = sorted((ia.get("email", set()) | ia.get("domain", set()))
                                 & (ib.get("email", set()) | ib.get("domain", set())))
        top_a = {w for w, _n in wa.most_common(40)}
        top_b = {w for w, _n in wb.most_common(40)}
        shared_interests = sorted(top_a & top_b,
                                  key=lambda w: -(wa[w] + wb[w]))[:12]
        shared_relations = sorted((pa & pb) - {ta.lower(), tb.lower()})

        overlap_score = (len(shared_accounts) * 3 + len(shared_channels) * 3
                         + len(shared_relations) * 2 + len(shared_interests))
        verdict = ("strong overlap — possibly the same person or close circle"
                   if overlap_score >= 8 else
                   "moderate overlap" if overlap_score >= 3 else
                   "little overlap — likely unrelated personas")
        return self._result(
            f"{ta} vs {tb}: {verdict}",
            f"shared accounts: {len(shared_accounts)} · shared channels: "
            f"{len(shared_channels)} · shared relations: {len(shared_relations)}"
            f" · shared interests: {len(shared_interests)}",
            {"target_a": ta, "target_b": tb,
             "shared_accounts": shared_accounts,
             "shared_channels": shared_channels,
             "shared_interests": shared_interests,
             "shared_relations": shared_relations,
             "unique_to_a": {"handles": sorted(ia.get("handle", set())
                                               - ib.get("handle", set()))[:15]},
             "unique_to_b": {"handles": sorted(ib.get("handle", set())
                                               - ia.get("handle", set()))[:15]},
             "overlap_score": overlap_score, "verdict": verdict})


ANALYZERS = [ContradictionDetector, PersonaComparison]
