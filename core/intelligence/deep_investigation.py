"""
ONIX — Deep Investigation Mode (auto-expand to clusters & communities)
======================================================================

Takes a seed target and walks its **strong** social ties outward, hop by hop:

    Target
      → strong connections (relationship >= threshold)
        → strong connections OF those connections
          → grouped into strong clusters / communities

It reuses the dual-score engine (``engagement_tree.build_engagement_tree``) so
"strong" means an absolute relationship score, then runs connected-component
community detection over the resulting strong-tie graph.

Pure & injectable: ``fetch_fn(handle) -> engagement dict`` (the ``{author,
engagers,...}`` shape ``build_engagement_tree`` consumes). The default fetch
uses the keyless live collector; tests inject a fake map so there is no network.
"""
from __future__ import annotations

from typing import Callable

from core.intelligence.engagement_tree import build_engagement_tree

DEFAULT_HOPS = 2
DEFAULT_TOP_PER_HOP = 6
DEFAULT_STRONG_THRESHOLD = 40.0   # absolute relationship score (0-100)


def _default_fetch(handle: str) -> dict:
    from core.collectors.social_interactions import gather_interactions
    bundle = gather_interactions(handle) or {}
    # turn the interaction bundle into the engager shape
    engagers = []
    for ev in (bundle.get("interactions") or []):
        peer = str(ev.get("peer") or "")
        if peer:
            engagers.append({"handle": peer, "kind": ev.get("kind") or "comment",
                             "when": ev.get("when") or ""})
    return {"author": handle, "engagers": engagers,
            "platform": "+".join(bundle.get("sources") or [])}


def _components(node_ids: list[str], edges: list[tuple[str, str]]) -> dict[str, int]:
    """Union-find connected components → ``{node: community_id}``."""
    parent = {n: n for n in node_ids}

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
    roots: dict[str, int] = {}
    out: dict[str, int] = {}
    for n in node_ids:
        r = find(n)
        if r not in roots:
            roots[r] = len(roots)
        out[n] = roots[r]
    return out


def deep_investigation(
    target: str,
    *,
    fetch_fn: Callable[[str], dict] | None = None,
    hops: int = DEFAULT_HOPS,
    top_per_hop: int = DEFAULT_TOP_PER_HOP,
    strong_threshold: float = DEFAULT_STRONG_THRESHOLD,
) -> dict:
    """Expand the target's strong ties for ``hops`` hops into a relationship
    graph with clusters/communities. Returns
    ``{target, nodes, edges, communities, clusters, stats}``."""
    fetch = fetch_fn or _default_fetch
    target = str(target or "").strip().lstrip("@")
    if not target:
        return {"target": "", "nodes": [], "edges": [], "communities": [],
                "clusters": [], "stats": {"people": 0, "ties": 0, "communities": 0}}

    visited: set[str] = set()
    frontier = [target]
    edge_strength: dict[tuple[str, str], float] = {}
    node_hop: dict[str, int] = {target.lower(): 0}
    node_label: dict[str, str] = {target.lower(): target}
    node_meta: dict[str, dict] = {target.lower(): {"relationship": 100.0, "confidence": 100}}

    for hop in range(max(1, hops)):
        nxt: list[str] = []
        for person in frontier:
            pkey = person.lower()
            if pkey in visited:
                continue
            visited.add(pkey)
            try:
                eng = fetch(person) or {}
            except Exception:
                continue
            eng.setdefault("author", person)
            tree = build_engagement_tree(eng)
            strong = [p for p in tree.get("peers", [])
                      if p.get("relationship", 0) >= strong_threshold][:top_per_hop]
            for peer in strong:
                h = str(peer["handle"]).lstrip("@")
                hkey = h.lower()
                if hkey == pkey:
                    continue
                key = tuple(sorted((pkey, hkey)))
                edge_strength[key] = max(edge_strength.get(key, 0.0),
                                         float(peer.get("relationship", 0)))
                node_label.setdefault(hkey, h)
                node_meta.setdefault(hkey, {
                    "relationship": peer.get("relationship", 0),
                    "confidence": peer.get("confidence", 0)})
                if hkey not in node_hop:
                    node_hop[hkey] = hop + 1
                    nxt.append(h)
        frontier = nxt
        if not frontier:
            break

    node_ids = list(node_hop.keys())
    comm = _components(node_ids, list(edge_strength.keys()))

    nodes = [{
        "handle": node_label.get(k, k),
        "hop": node_hop[k],
        "is_target": k == target.lower(),
        "relationship": node_meta.get(k, {}).get("relationship", 0),
        "confidence": node_meta.get(k, {}).get("confidence", 0),
        "community": comm.get(k, 0),
    } for k in node_ids]
    nodes.sort(key=lambda n: (n["hop"], -n["relationship"]))

    edges = [{"a": node_label.get(a, a), "b": node_label.get(b, b),
              "strength": round(s, 1)} for (a, b), s in edge_strength.items()]
    edges.sort(key=lambda e: -e["strength"])

    # group members per community; a "strong cluster" has >= 3 members
    by_comm: dict[int, list[str]] = {}
    for k in node_ids:
        by_comm.setdefault(comm.get(k, 0), []).append(node_label.get(k, k))
    communities = [{"id": cid, "members": sorted(members), "size": len(members)}
                   for cid, members in sorted(by_comm.items(), key=lambda kv: -len(kv[1]))]
    clusters = [c for c in communities if c["size"] >= 3]

    return {
        "target": target,
        "nodes": nodes,
        "edges": edges,
        "communities": communities,
        "clusters": clusters,
        "stats": {"people": len(nodes), "ties": len(edges),
                  "communities": len(communities), "strong_clusters": len(clusters),
                  "hops": hops},
    }
