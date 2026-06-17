"""
ONIX — Graph View Builder (entity graph → renderer-ready nodes + edges)
=======================================================================

The bridge between the headless link-analysis (``entity_graph`` /
``interaction_graph``) and *any* visual renderer (the pyvis graph page today, a
native QGraphicsView later). It turns a search's results into a typed,
styled node/edge structure — real entities (emails, @handles, domains, IPs,
crypto, people) sized by how corroborated they are and colored by type, with
co-occurrence edges and the target highlighted — instead of the naive
"source zone" tree the UI used to draw.

Pure function (no Qt, no network), so it is fully testable and reusable.
"""
from __future__ import annotations

from core.intelligence.entity_graph import build_entity_graph

_TYPE_COLOR = {
    "email": "#3b82f6", "handle": "#8b5cf6", "domain": "#06b6d4", "ip": "#ef4444",
    "crypto": "#f59e0b", "phone": "#22c55e", "person": "#ec4899",
    "term": "#94a3b8", "entity": "#64748b",
}
_TARGET_COLOR = "#10b981"
_CORROBORATED_RING = "#f43f5e"


# entity types that are common threat/abuse pivots → a slightly raised baseline
_ELEVATED_TYPES = {"ip", "crypto", "domain"}
_RISK_TERMS = ("breach", "leak", "sanction", "malware", "threat", "phish",
               "infostealer", "exposed", "compromise", "blocklist", "abuse")


def _confidence_for(source_count: int, mentions: int, corroborated: bool,
                    is_target: bool) -> int:
    """0-100: how sure we are this entity is real and relevant — grounded in how
    many independent sources name it, how often, and cross-source corroboration."""
    if is_target:
        return 100
    score = source_count * 28 + min(mentions * 6, 24) + (20 if corroborated else 0)
    return max(5, min(100, score))


def build_graph_view(target, search_type, results, *, max_nodes: int = 140) -> dict:
    """Return ``{nodes, edges, stats, pivot_priorities}`` ready for a renderer.

    Each node carries type / risk / confidence / source_count / evidence; each
    edge carries a relationship type, strength (0-100) and evidence.
    """
    results = results or []
    g = build_entity_graph(target, search_type, results)
    pivots = {p["entity"]: p for p in g.get("pivot_priorities", [])}
    corroborated = {c["entity"] for c in g.get("corroborated", [])}

    # which entity values show up inside a risk-flagged finding → high risk
    risky_values: set[str] = set()
    for r in results:
        blob = (str(r.get("category", "")) + " " + str(r.get("title", "")) + " "
                + str(r.get("source", "")) + " " + str(r.get("description", ""))).lower()
        if any(t in blob for t in _RISK_TERMS):
            for v in (r.get("title"), r.get("url"), r.get("value")):
                if v:
                    risky_values.add(str(v).lower())

    def _risk_for(value: str, ntype: str) -> str:
        v = value.lower()
        if any(v and v in rv or rv in v for rv in risky_values):
            return "high"
        return "elevated" if ntype in _ELEVATED_TYPES else "low"

    nodes = []
    for n in g.get("nodes", [])[:max_nodes]:
        nid = n["id"]
        value = nid.split(":", 1)[-1] if ":" in nid else nid
        ntype = n.get("type", "entity")
        is_target = bool(n.get("is_query"))
        is_corrob = value in corroborated
        srcs = n.get("sources", []) or []
        confidence = _confidence_for(n.get("source_count", 0), n.get("mentions", 0),
                                     is_corrob, is_target)
        risk = _risk_for(value, ntype)
        nodes.append({
            "id": nid,
            "label": value,
            "type": ntype,
            "risk": risk,
            "confidence": confidence,
            "color": _TARGET_COLOR if is_target else _TYPE_COLOR.get(ntype, "#94a3b8"),
            "size": 34 if is_target else min(14 + n.get("source_count", 0) * 4
                                             + n.get("mentions", 0), 40),
            "source_count": n.get("source_count", 0),
            "mentions": n.get("mentions", 0),
            "evidence": srcs[:8],          # the source names that name this entity
            "is_target": is_target,
            "corroborated": is_corrob,
            "border": _CORROBORATED_RING if is_corrob else None,
            "pivot_score": pivots.get(value, {}).get("score", 0),
            "title": (f"{value} [{ntype}]\nrisk: {risk} · confidence: {confidence}%"
                      f"\nsources ({n.get('source_count', 0)}): {', '.join(srcs[:6])}"
                      f"\nmentions: {n.get('mentions', 0)}"
                      + ("\nCORROBORATED (multi-source)" if is_corrob else "")
                      + (f"\npivot score: {pivots[value]['score']}" if value in pivots else "")),
        })

    id_by_label = {n["label"]: n["id"] for n in nodes}
    max_count = max((r.get("count", 1) for r in g.get("relationships", [])), default=1) or 1
    edges = []
    for r in g.get("relationships", []):
        a = id_by_label.get(r["a"])
        b = id_by_label.get(r["b"])
        if a and b and a != b:
            count = r.get("count", 1)
            strength = max(10, min(100, round(100 * count / max_count)))
            edges.append({
                "from": a, "to": b, "weight": count,
                "rel_type": r.get("type") or "co-occurrence",
                "strength": strength,
                "evidence": f"co-occur in {count} source pairing(s)",
            })

    return {
        "nodes": nodes,
        "edges": edges,
        "stats": g.get("stats", {}),
        "pivot_priorities": g.get("pivot_priorities", [])[:10],
        "corroborated": g.get("corroborated", [])[:10],
    }
