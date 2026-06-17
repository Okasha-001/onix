"""
ONIX — Relationship & Link-Analysis Models
==========================================

A family of analyzers that turn a search's raw results into RELATIONSHIP
intelligence centred on the target: who/what is connected, how strongly, which
identifiers are the same person across platforms, which connections are risky,
what to pivot on next, and how it all clusters. All pure (no network), free, and
plug into the same AnalyzerRegistry / pipelines / CLI as every other model.

Payload: ``{"results": [<result dict>, ...], "target": "<query>"}`` (a bare list
of results also works). Each model reuses the verified typed-entity extraction in
``core.intelligence.entity_graph``.
"""
from __future__ import annotations

import re
from collections import defaultdict

from core.ai.analyzers import BaseAnalyzer


# --------------------------------------------------------------------------- #
# shared helpers
# --------------------------------------------------------------------------- #
def _payload(payload):
    if isinstance(payload, dict):
        results = payload.get("results") or []
        target = str(payload.get("target") or payload.get("query") or "").strip()
        return (results if isinstance(results, list) else []), target
    if isinstance(payload, list):
        return payload, ""
    return [], ""


def _graph(target, results):
    from core.intelligence.entity_graph import build_entity_graph
    return build_entity_graph(target or None, None, results)


def _entity_index(results):
    """value -> {type, sources:set, count, cats:set} across all results."""
    from core.intelligence.entity_graph import _entities_in_result
    idx: dict[str, dict] = {}
    for r in results:
        if not isinstance(r, dict):
            continue
        src = str(r.get("source", "?") or "?")
        cat = str(r.get("category", "") or "")
        for (t, v) in _entities_in_result(r):
            e = idx.setdefault(v, {"type": t, "sources": set(), "count": 0, "cats": set()})
            e["sources"].add(src)
            e["count"] += 1
            if cat:
                e["cats"].add(cat)
    return idx


def _components(nodes, edges):
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        if a in parent and b in parent:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb
    groups: dict[str, list] = defaultdict(list)
    for n in nodes:
        groups[find(n)].append(n)
    return sorted(groups.values(), key=len, reverse=True)


# --------------------------------------------------------------------------- #
# models
# --------------------------------------------------------------------------- #
class RelationshipMapper(BaseAnalyzer):
    id = "relationship_map"
    task = "relationships"
    name_en = "Relationship Mapper"
    name_ar = "خريطة العلاقات"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results to map", "Provide search results.", status="unknown")
        g = _graph(target, results)
        rels = g.get("relationships", [])
        tval = (g.get("query") or "").split(":", 1)[-1] if g.get("query") else target.lower()
        direct = [r for r in rels if tval and (r["a"] == tval or r["b"] == tval)]
        top = ", ".join(f"{(r['b'] if r['a'] == tval else r['a'])}×{r['count']}" for r in direct[:6])
        st = g.get("stats", {})
        return self._result(
            f"{st.get('entities', 0)} entities, {st.get('relationships', 0)} links, "
            f"{st.get('clusters', 0)} cluster(s)",
            (f"Directly linked to target: {top}" if direct
             else "Top links: " + ", ".join(f"{r['a']}–{r['b']}" for r in rels[:5])),
            {"stats": st, "direct_to_target": direct[:25], "relationships": rels},
            status="found" if rels else "not_found",
        )


class ConnectionStrengthScorer(BaseAnalyzer):
    id = "connection_strength"
    task = "relationships"
    name_en = "Connection Strength Scorer"
    name_ar = "قوة الارتباط"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        pv = _graph(target, results).get("pivot_priorities", [])
        for p in pv:
            sc = p.get("score", 0)
            p["strength"] = "strong" if sc >= 9 else "medium" if sc >= 4 else "weak"
        top = ", ".join(f"{p['entity']} [{p['strength']}]" for p in pv[:6])
        return self._result(
            f"{len(pv)} connection(s) scored to the target",
            f"Strongest: {top}" if top else "No connections found.",
            {"connections": pv}, status="found" if pv else "not_found",
        )


class IdentityConfidenceScorer(BaseAnalyzer):
    id = "identity_confidence"
    task = "relationships"
    name_en = "Identity Confidence Scorer"
    name_ar = "ثقة الهوية الموحّدة"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        g = _graph(target, results)
        corr = g.get("corroborated", [])
        st = g.get("stats", {})
        ents = max(st.get("entities", 1), 1)
        srcs = st.get("sources", 0)
        score = min(100, int((len(corr) / ents) * 60) + min(srcs * 4, 40))
        verdict = ("HIGH — multiple independent sources agree" if score >= 60
                   else "MEDIUM — some corroboration" if score >= 30
                   else "LOW — mostly single-source")
        return self._result(
            f"Identity-coherence confidence: {score}/100 ({verdict.split(' —')[0]})",
            f"{len(corr)} identifier(s) corroborated across {srcs} source(s). {verdict}.",
            {"confidence": score, "corroborated": corr[:25], "sources": srcs},
        )


class AliasCorrelator(BaseAnalyzer):
    id = "alias_correlation"
    task = "relationships"
    name_en = "Alias Correlator"
    name_ar = "ربط الأسماء المستعارة"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        idx = _entity_index(results)
        handles = [v for v, e in idx.items() if e["type"] == "handle"]
        if target:
            handles.append(target.lower())
        # group by a normalized base (strip digits, separators, common suffixes)
        groups: dict[str, set] = defaultdict(set)
        for h in handles:
            base = re.sub(r"[^a-z]", "", h.lower())
            base = re.sub(r"(official|real|the|hq)$", "", base) or h.lower()
            if len(base) >= 3:
                groups[base[:12]].add(h)
        clusters = sorted((sorted(v) for v in groups.values() if len(v) >= 2), key=len, reverse=True)
        return self._result(
            f"{len(clusters)} alias cluster(s) (likely same owner)",
            "; ".join("/".join(c) for c in clusters[:5]) or "No alias clusters detected.",
            {"alias_clusters": clusters[:25]}, status="found" if clusters else "not_found",
        )


class CrossPlatformIdentity(BaseAnalyzer):
    id = "cross_platform_identity"
    task = "relationships"
    name_en = "Cross-Platform Identity"
    name_ar = "هوية عبر المنصات"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        platforms = sorted({str(r.get("source", "")) for r in results
                            if isinstance(r, dict) and r.get("status") == "found"
                            and str(r.get("category", "")) in ("social", "social_candidate", "account")})
        return self._result(
            f"Handle present on {len(platforms)} platform(s)",
            ("Platforms: " + ", ".join(platforms[:15])) if platforms else "No social platforms matched.",
            {"platforms": platforms, "platform_count": len(platforms), "target": target},
            status="found" if platforms else "not_found",
        )


class SharedAttributeLinker(BaseAnalyzer):
    id = "shared_attributes"
    task = "relationships"
    name_en = "Shared-Attribute Linker"
    name_ar = "ربط السمات المشتركة"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        idx = _entity_index(results)
        by_domain: dict[str, set] = defaultdict(set)
        for v, e in idx.items():
            if e["type"] == "email" and "@" in v:
                by_domain[v.split("@", 1)[1]].add(v)
            elif e["type"] == "domain":
                by_domain[v].add(v)
        shared = sorted(((d, sorted(vs)) for d, vs in by_domain.items() if len(vs) >= 2),
                        key=lambda kv: len(kv[1]), reverse=True)
        return self._result(
            f"{len(shared)} shared-attribute group(s)",
            "; ".join(f"{d}: {', '.join(vs[:4])}" for d, vs in shared[:5]) or "No shared attributes.",
            {"shared_groups": [{"attribute": d, "entities": vs} for d, vs in shared[:25]]},
            status="found" if shared else "not_found",
        )


class DomainAffiliationAnalyzer(BaseAnalyzer):
    id = "domain_affiliation"
    task = "relationships"
    name_en = "Domain / Org Affiliation"
    name_ar = "الانتماء للنطاقات والمؤسسات"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        idx = _entity_index(results)
        domains = sorted(((v, e) for v, e in idx.items() if e["type"] == "domain"),
                         key=lambda kv: len(kv[1]["sources"]), reverse=True)
        emails_by_domain: dict[str, int] = defaultdict(int)
        for v, e in idx.items():
            if e["type"] == "email" and "@" in v:
                emails_by_domain[v.split("@", 1)[1]] += 1
        affil = [{"domain": v, "sources": sorted(e["sources"]),
                  "emails_on_domain": emails_by_domain.get(v, 0)} for v, e in domains[:25]]
        return self._result(
            f"{len(affil)} affiliated domain(s)",
            ", ".join(a["domain"] for a in affil[:8]) or "No domain affiliations found.",
            {"affiliations": affil}, status="found" if affil else "not_found",
        )


class SocialCircleMapper(BaseAnalyzer):
    id = "social_circle"
    task = "relationships"
    name_en = "Social Circle Mapper"
    name_ar = "خريطة الدائرة الاجتماعية"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        accounts = [r for r in results if isinstance(r, dict) and r.get("status") == "found"
                    and str(r.get("category", "")) in ("social", "social_candidate", "account")]
        by_platform = {}
        for r in accounts:
            by_platform[str(r.get("source", "?"))] = r.get("url", "")
        return self._result(
            f"{len(by_platform)} account(s) in the social circle",
            ", ".join(by_platform.keys()) if by_platform else "No social accounts found.",
            {"accounts": [{"platform": k, "url": v} for k, v in by_platform.items()]},
            status="found" if by_platform else "not_found",
        )


class CommunicationChannelMapper(BaseAnalyzer):
    id = "comm_channels"
    task = "relationships"
    name_en = "Communication Channels"
    name_ar = "قنوات التواصل"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        idx = _entity_index(results)
        channels = defaultdict(list)
        for v, e in idx.items():
            if e["type"] in ("email", "phone", "handle"):
                channels[e["type"]].append(v)
        total = sum(len(v) for v in channels.values())
        parts = " | ".join(f"{k}: {len(v)}" for k, v in channels.items())
        return self._result(
            f"{total} communication channel(s) discovered",
            (parts + " — " + "; ".join(f"{k}: {', '.join(v[:5])}" for k, v in channels.items()))
            if total else "No contact channels found.",
            {"channels": {k: v for k, v in channels.items()}}, status="found" if total else "not_found",
        )


class CoOccurrenceAnalyzer(BaseAnalyzer):
    id = "co_occurrence"
    task = "relationships"
    name_en = "Co-occurrence Analyzer"
    name_ar = "تحليل التواجد المشترك"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        rels = _graph(target, results).get("relationships", [])
        top = [r for r in rels if r["count"] >= 2][:20] or rels[:20]
        return self._result(
            f"{len(top)} co-occurring entity pair(s)",
            "; ".join(f"{r['a']}↔{r['b']} (×{r['count']})" for r in top[:6]) or "No co-occurrences.",
            {"pairs": top}, status="found" if top else "not_found",
        )


class EntityClusterDetector(BaseAnalyzer):
    id = "entity_clusters"
    task = "relationships"
    name_en = "Entity Cluster Detector"
    name_ar = "كشف العناقيد"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        g = _graph(target, results)
        nodes = [n["id"] for n in g.get("nodes", [])]
        # rebuild edges from relationships (node ids are "type:value"; match by value)
        val_to_id = {n["id"].split(":", 1)[-1]: n["id"] for n in g.get("nodes", [])}
        edges = [(val_to_id.get(r["a"]), val_to_id.get(r["b"]))
                 for r in g.get("relationships", [])
                 if val_to_id.get(r["a"]) and val_to_id.get(r["b"])]
        comps = [c for c in _components(nodes, edges) if len(c) >= 2]
        clusters = [[nid.split(":", 1)[-1] for nid in c] for c in comps[:15]]
        return self._result(
            f"{len(clusters)} connected cluster(s)",
            "; ".join("{" + ", ".join(c[:5]) + "}" for c in clusters[:4]) or "No multi-node clusters.",
            {"clusters": clusters}, status="found" if clusters else "not_found",
        )


class InfluenceRanker(BaseAnalyzer):
    id = "influence_rank"
    task = "relationships"
    name_en = "Influence / Hub Ranker"
    name_ar = "ترتيب المحاور الأكثر تأثيراً"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        nodes = [n for n in _graph(target, results).get("nodes", []) if not n.get("is_query")]
        ranked = sorted(nodes, key=lambda n: (n["source_count"], n["mentions"]), reverse=True)[:15]
        top = ", ".join(f"{n['id'].split(':', 1)[-1]} ({n['source_count']}src)" for n in ranked[:6])
        return self._result(
            f"{len(ranked)} hub entit(y/ies) ranked by connectedness",
            f"Most central: {top}" if top else "No hubs found.",
            {"hubs": ranked}, status="found" if ranked else "not_found",
        )


class PivotRecommender(BaseAnalyzer):
    id = "pivot_recommender"
    task = "relationships"
    name_en = "Pivot Recommender"
    name_ar = "توصيات نقاط الارتكاز"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        pv = _graph(target, results).get("pivot_priorities", [])[:10]
        recs = [{"pivot": p["entity"], "type": p["type"], "score": p["score"]} for p in pv]
        return self._result(
            f"{len(recs)} recommended pivot(s)",
            "Investigate next: " + (", ".join(f"{r['pivot']} [{r['type']}]" for r in recs[:6])
                                    or "nothing high-value"),
            {"pivots": recs}, status="found" if recs else "not_found",
        )


class RiskRelationshipAnalyzer(BaseAnalyzer):
    id = "risk_relationships"
    task = "risk"
    name_en = "Risky Connection Analyzer"
    name_ar = "تحليل الروابط الخطرة"
    category = "risk"

    _RISK_CATS = {"breach", "exposure", "threat", "sanction", "sanctions", "malware"}

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        risky = []
        for r in results:
            if not isinstance(r, dict):
                continue
            cat = str(r.get("category", "")).lower()
            blob = (str(r.get("title", "")) + " " + str(r.get("description", ""))).lower()
            if (cat in self._RISK_CATS or r.get("breach_found")
                    or any(w in blob for w in ("breach", "infostealer", "malware", "sanction",
                                               "leaked", "combolist", "phishing", "threat"))):
                risky.append({"source": r.get("source"), "title": r.get("title"), "category": cat})
        level = "CRITICAL" if len(risky) >= 5 else "HIGH" if risky else "LOW"
        return self._result(
            f"Risk exposure: {level} — {len(risky)} risky connection(s)",
            "; ".join(str(x["title"])[:60] for x in risky[:5]) or "No risky connections detected.",
            {"risk_level": level, "risky": risky[:30]},
            status="found" if risky else "not_found",
        )


class TimelineCorrelator(BaseAnalyzer):
    id = "timeline_correlation"
    task = "temporal"
    name_en = "Timeline Correlator"
    name_ar = "ربط الخط الزمني"
    category = "temporal"

    _YEAR = re.compile(r"\b(19[7-9]\d|20[0-4]\d)\b")

    def analyze(self, payload) -> dict:
        results, _ = _payload(payload)
        events = []
        for r in results:
            if not isinstance(r, dict):
                continue
            rd = r.get("raw_data") or {}
            when = ""
            for k in ("date", "year", "created", "created_at", "registration", "breachedDate",
                      "date_joined", "joined", "published"):
                if rd.get(k):
                    when = str(rd[k])[:10]
                    break
            if not when:
                m = self._YEAR.search(str(r.get("title", "")) + " " + str(r.get("description", "")))
                when = m.group(0) if m else ""
            if when:
                events.append({"when": when, "what": str(r.get("title", ""))[:80],
                               "source": r.get("source")})
        events.sort(key=lambda e: e["when"])
        span = f"{events[0]['when']} → {events[-1]['when']}" if events else "n/a"
        return self._result(
            f"{len(events)} dated event(s) on the timeline ({span})",
            "; ".join(f"{e['when']}: {e['what']}" for e in events[:6]) or "No dated events found.",
            {"timeline": events[:50], "span": span}, status="found" if events else "not_found",
        )


class NetworkSummary(BaseAnalyzer):
    id = "network_summary"
    task = "relationships"
    name_en = "Relationship Network Summary"
    name_ar = "ملخّص شبكة العلاقات"
    category = "relationships"

    def analyze(self, payload) -> dict:
        results, target = _payload(payload)
        if not results:
            return self._result("No results", status="unknown")
        g = _graph(target, results)
        st = g.get("stats", {})
        pv = g.get("pivot_priorities", [])
        corr = g.get("corroborated", [])
        return self._result(
            (f"Network: {st.get('entities', 0)} entities · {st.get('relationships', 0)} links · "
             f"{st.get('clusters', 0)} clusters · {st.get('sources', 0)} sources"),
            (f"Top pivots: {', '.join(p['entity'] for p in pv[:5]) or 'n/a'}. "
             f"Corroborated: {len(corr)}."),
            {"stats": st, "top_pivots": pv[:8], "corroborated": corr[:10]},
        )


ANALYZERS = [
    RelationshipMapper,
    ConnectionStrengthScorer,
    IdentityConfidenceScorer,
    AliasCorrelator,
    CrossPlatformIdentity,
    SharedAttributeLinker,
    DomainAffiliationAnalyzer,
    SocialCircleMapper,
    CommunicationChannelMapper,
    CoOccurrenceAnalyzer,
    EntityClusterDetector,
    InfluenceRanker,
    PivotRecommender,
    RiskRelationshipAnalyzer,
    TimelineCorrelator,
    NetworkSummary,
]
