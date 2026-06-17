"""
ONIX — Knowledge Graph (persistent, accumulating, queryable)
============================================================

The cross-investigation *memory* that turns ONIX from a per-search tool into an
intelligence platform: every confirmed entity and relationship from any search,
autopilot run or interaction bundle is folded into one graph that **persists and
grows** on disk. The same person seen across platforms/cases is **resolved** into
a single canonical node (fuzzy alias merging), and the accumulated graph answers
the questions elite link-analysis tools answer:

  * ``find(query)``               — which entities do we know that match this?
  * ``neighbors(entity)``         — who/what is directly connected?
  * ``shortest_path(a, b)``       — how are two targets connected (the chain)?
  * ``common_connections(a, b)``  — who do two targets both connect to?
  * ``hubs()`` / ``communities()``— the most-connected entities and the clusters.

Pure Python — no NetworkX, no DB server, no network. Graph algorithms (BFS,
degree centrality, union-find) are implemented locally; persistence is a single
JSON file (default ``~/.onix/knowledge_graph.json``). Reuses the verified
entity extraction (``entity_graph._entities_in_result``) and the dependency-free
``FuzzyAliasMatcher`` for entity resolution.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from collections import defaultdict, deque
from pathlib import Path

from core.intelligence.entity_graph import _entities_in_result
from core.intelligence.fuzzy_alias_matcher import FuzzyAliasMatcher

DEFAULT_PATH = Path.home() / ".onix" / "knowledge_graph.json"
_MERGE_TYPES = {"handle", "person"}     # types eligible for fuzzy alias merging
_MERGE_THRESHOLD = 0.92
_FIND_THRESHOLD = 0.85


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _nid(t: str, v: str) -> str:
    return f"{t}:{(v or '').strip().lower()}"


_DIGIT_TAIL = re.compile(r"^(.*?)(\d+)$")


def _sequential_variant(a: str, b: str) -> bool:
    """True for handles differing only in a trailing number (alice98 vs alice99) —
    those are almost always *distinct* accounts (sockpuppet-farm pattern), so they
    must NOT be resolved into one identity."""
    ma, mb = _DIGIT_TAIL.match(a), _DIGIT_TAIL.match(b)
    return bool(ma and mb and ma.group(1) == mb.group(1)
                and ma.group(2) != mb.group(2) and len(ma.group(1)) >= 2)


class KnowledgeGraph:
    """A persistent, accumulating entity knowledge graph (pure, keyless)."""

    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: dict[tuple, dict] = defaultdict(lambda: {"count": 0, "kinds": set()})
        self._alias_to_canon: dict[str, str] = {}

    # ------------------------------------------------------------------ #
    # Ingestion
    # ------------------------------------------------------------------ #
    def ingest(self, results, *, case: str = "", source_label: str = "") -> int:
        """Fold a search's confirmed results into the graph. Returns entities added."""
        added = 0
        for r in results or []:
            if not isinstance(r, dict) or r.get("status") != "found":
                continue
            if r.get("category") in ("auto_summary", "execution_summary"):
                continue
            src = source_label or str(r.get("source", "?") or "?")
            ids = []
            for (t, v) in _entities_in_result(r):
                ids.append(self._touch(t, v, src, case))
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    self._link(ids[i], ids[j], "co_occur")
            added += len(ids)
        return added

    def ingest_interactions(self, bundle: dict, *, case: str = "") -> int:
        """Fold an interaction bundle (actor→peer reply/mention edges) into the graph."""
        if not isinstance(bundle, dict):
            return 0
        target = (bundle.get("target") or "").strip()
        tnid = self._touch("handle", target, "interactions", case) if target else None
        added = 1 if tnid else 0
        for ev in bundle.get("interactions", []) or []:
            peer = (ev.get("peer") or "").strip()
            if not peer:
                continue
            pnid = self._touch("handle", peer, ev.get("platform", "interactions") or "interactions", case)
            added += 1
            if tnid:
                self._link(tnid, pnid, ev.get("kind", "interacts"))
        return added

    def ingest_outcome(self, outcome: dict, *, case: str = "") -> int:
        return self.ingest(outcome.get("results", []) if isinstance(outcome, dict) else [], case=case)

    def _touch(self, t: str, v: str, src: str, case: str) -> str:
        nid = self._canon(_nid(t, v))
        n = self.nodes.get(nid)
        if n is None:
            n = self.nodes[nid] = {"type": t, "value": v, "aliases": set(), "sources": set(),
                                   "cases": set(), "mentions": 0,
                                   "first_seen": _now(), "last_seen": _now()}
        n["mentions"] += 1
        if src:
            n["sources"].add(src)
        if case:
            n["cases"].add(case)
        n["last_seen"] = _now()
        return nid

    def _link(self, a: str, b: str, kind: str) -> None:
        a, b = self._canon(a), self._canon(b)
        if a == b:
            return
        e = self.edges[tuple(sorted((a, b)))]
        e["count"] += 1
        e["kinds"].add(kind)

    def _canon(self, nid: str) -> str:
        seen = set()
        while nid in self._alias_to_canon and nid not in seen:
            seen.add(nid)
            nid = self._alias_to_canon[nid]
        return nid

    # ------------------------------------------------------------------ #
    # Entity resolution (fuzzy alias merge)
    # ------------------------------------------------------------------ #
    def resolve_entities(self, threshold: float = _MERGE_THRESHOLD) -> int:
        merges = 0
        for t in _MERGE_TYPES:
            nids = [nid for nid, n in self.nodes.items() if n["type"] == t]
            for i in range(len(nids)):
                a = nids[i]
                if a not in self.nodes:
                    continue
                for j in range(i + 1, len(nids)):
                    b = nids[j]
                    if b not in self.nodes:
                        continue
                    av, bv = self.nodes[a]["value"].lower(), self.nodes[b]["value"].lower()
                    if _sequential_variant(av, bv):
                        continue   # distinct accounts, never merge
                    sim = FuzzyAliasMatcher.jaro_winkler_similarity(av, bv)
                    if sim >= threshold:
                        self._merge(a, b)
                        merges += 1
                        if a not in self.nodes:      # a got merged away → stop on this a
                            break
        return merges

    def _merge(self, a: str, b: str) -> None:
        a, b = self._canon(a), self._canon(b)
        if a == b or a not in self.nodes or b not in self.nodes:
            return
        if self.nodes[b]["mentions"] > self.nodes[a]["mentions"]:
            a, b = b, a
        na, nb = self.nodes[a], self.nodes[b]
        na["aliases"].add(nb["value"])
        na["aliases"].update(nb["aliases"])
        na["sources"].update(nb["sources"])
        na["cases"].update(nb["cases"])
        na["mentions"] += nb["mentions"]
        for key in [k for k in self.edges if b in k]:
            e = self.edges.pop(key)
            other = key[0] if key[1] == b else key[1]
            if other in (a, b):
                continue
            tgt = self.edges[tuple(sorted((a, other)))]
            tgt["count"] += e["count"]
            tgt["kinds"].update(e["kinds"])
        del self.nodes[b]
        self._alias_to_canon[b] = a

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    def _adjacency(self) -> dict:
        adj: dict[str, set] = defaultdict(set)
        for (a, b) in self.edges:
            adj[a].add(b)
            adj[b].add(a)
        return adj

    def _resolve_query(self, q: str) -> str:
        if q in self.nodes:
            return q
        ql = (q or "").strip().lower()
        if ":" in ql and self._canon(ql) in self.nodes:
            return self._canon(ql)
        for nid, n in self.nodes.items():
            if n["value"].lower() == ql or ql in {a.lower() for a in n["aliases"]}:
                return nid
        return q

    def neighbors(self, entity: str) -> list:
        nid = self._canon(self._resolve_query(entity))
        adj = self._adjacency()
        return [self._node_brief(x) for x in sorted(adj.get(nid, set()))]

    def shortest_path(self, a: str, b: str) -> list:
        a = self._canon(self._resolve_query(a))
        b = self._canon(self._resolve_query(b))
        if a not in self.nodes or b not in self.nodes:
            return []
        adj = self._adjacency()
        q = deque([[a]])
        seen = {a}
        while q:
            path = q.popleft()
            if path[-1] == b:
                return [self._node_brief(x) for x in path]
            for nxt in sorted(adj.get(path[-1], set())):
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(path + [nxt])
        return []

    def common_connections(self, a: str, b: str) -> list:
        a = self._canon(self._resolve_query(a))
        b = self._canon(self._resolve_query(b))
        adj = self._adjacency()
        return [self._node_brief(x) for x in sorted(adj.get(a, set()) & adj.get(b, set()))]

    def hubs(self, n: int = 10) -> list:
        adj = self._adjacency()
        ranked = sorted(self.nodes, key=lambda x: (len(adj.get(x, set())),
                                                   len(self.nodes[x]["sources"])), reverse=True)
        out = []
        for nid in ranked[:n]:
            b = self._node_brief(nid)
            b["degree"] = len(adj.get(nid, set()))
            out.append(b)
        return out

    def communities(self) -> list:
        parent = {nid: nid for nid in self.nodes}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for (a, b) in self.edges:
            if a in parent and b in parent:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[ra] = rb
        groups: dict[str, list] = defaultdict(list)
        for nid in self.nodes:
            groups[find(nid)].append(nid)
        clusters = [sorted(self.nodes[x]["value"] for x in g)
                    for g in groups.values() if len(g) >= 2]
        clusters.sort(key=len, reverse=True)
        return clusters

    def find(self, query: str) -> list:
        ql = (query or "").strip().lower()
        if not ql:
            return []
        hits = []
        for nid, n in self.nodes.items():
            vals = [n["value"]] + list(n["aliases"])
            if any(ql in v.lower() for v in vals):
                score = 1.0
            else:
                score = max((FuzzyAliasMatcher.jaro_winkler_similarity(ql, v.lower()) for v in vals),
                            default=0.0)
                if score < _FIND_THRESHOLD:
                    continue
            b = self._node_brief(nid)
            b["match"] = round(score, 3)
            hits.append((score, b))
        hits.sort(key=lambda x: x[0], reverse=True)
        return [b for _, b in hits[:25]]

    def connection_brief(self, a: str, b: str) -> dict:
        """Structured 'how are A and B connected' report: the chain, the
        intermediaries linking them, and any shared connections."""
        path = self.shortest_path(a, b)
        common = self.common_connections(a, b)
        if not path:
            return {"connected": False, "from": a, "to": b, "common_connections": common}
        return {"connected": True, "from": path[0], "to": path[-1], "path": path,
                "hops": len(path) - 1, "intermediaries": path[1:-1],
                "common_connections": common}

    def _node_brief(self, nid: str) -> dict:
        n = self.nodes[nid]
        return {"id": nid, "value": n["value"], "type": n["type"],
                "aliases": sorted(n["aliases"]), "sources": sorted(n["sources"]),
                "cases": sorted(n["cases"]), "mentions": n["mentions"]}

    def to_view(self, max_nodes: int = 300) -> dict:
        """Renderer-ready ``{nodes, edges}`` of the whole graph (for HTML export):
        colored by entity type, sized by degree, tooltip with sources/cases."""
        from core.intelligence.graph_view import _TYPE_COLOR
        adj = self._adjacency()
        ranked = sorted(self.nodes, key=lambda x: len(adj.get(x, set())), reverse=True)[:max_nodes]
        keep = set(ranked)
        nodes = []
        for nid in ranked:
            n = self.nodes[nid]
            deg = len(adj.get(nid, set()))
            aka = (" · aka " + ", ".join(sorted(n["aliases"])[:3])) if n["aliases"] else ""
            nodes.append({
                "id": nid, "label": n["value"],
                "color": _TYPE_COLOR.get(n["type"], "#94a3b8"),
                "size": min(12 + deg * 3, 42),
                "title": (f"{n['value']} [{n['type']}] · degree {deg} · "
                          f"{len(n['sources'])} source(s) · {len(n['cases'])} case(s)" + aka),
            })
        edges = [{"from": a, "to": b, "weight": e["count"]}
                 for (a, b), e in self.edges.items() if a in keep and b in keep]
        return {"nodes": nodes, "edges": edges}

    def stats(self) -> dict:
        adj = self._adjacency()
        types: dict[str, int] = defaultdict(int)
        for n in self.nodes.values():
            types[n["type"]] += 1
        return {
            "entities": len(self.nodes),
            "relationships": len(self.edges),
            "by_type": dict(sorted(types.items(), key=lambda kv: kv[1], reverse=True)),
            "cases": sorted({c for n in self.nodes.values() for c in n["cases"]}),
            "merged_aliases": len(self._alias_to_canon),
            "communities": len(self.communities()),
            "isolated": sum(1 for nid in self.nodes if not adj.get(nid)),
        }

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save(self, path: str | Path | None = None) -> Path:
        path = Path(path or DEFAULT_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "nodes": {nid: {"type": n["type"], "value": n["value"],
                            "aliases": sorted(n["aliases"]), "sources": sorted(n["sources"]),
                            "cases": sorted(n["cases"]), "mentions": n["mentions"],
                            "first_seen": n["first_seen"], "last_seen": n["last_seen"]}
                      for nid, n in self.nodes.items()},
            "edges": [{"a": a, "b": b, "count": e["count"], "kinds": sorted(e["kinds"])}
                      for (a, b), e in self.edges.items()],
            "aliases": self._alias_to_canon,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path | None = None) -> "KnowledgeGraph":
        kg = cls()
        path = Path(path or DEFAULT_PATH)
        if not path.exists():
            return kg
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return kg
        for nid, n in (data.get("nodes") or {}).items():
            kg.nodes[nid] = {"type": n.get("type", ""), "value": n.get("value", ""),
                             "aliases": set(n.get("aliases", [])), "sources": set(n.get("sources", [])),
                             "cases": set(n.get("cases", [])), "mentions": n.get("mentions", 0),
                             "first_seen": n.get("first_seen", ""), "last_seen": n.get("last_seen", "")}
        for e in data.get("edges", []) or []:
            kg.edges[tuple(sorted((e["a"], e["b"])))] = {"count": e.get("count", 0),
                                                         "kinds": set(e.get("kinds", []))}
        kg._alias_to_canon = dict(data.get("aliases", {}) or {})
        return kg
