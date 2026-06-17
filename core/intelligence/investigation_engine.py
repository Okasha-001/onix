"""
ONIX — Investigation Engine (auto-pivoting "autopilot")
=======================================================

Turns a single seed (an email / username / domain / ip / phone / crypto) into a
whole *investigation*: it searches the seed, builds the entity link graph, then
automatically expands the highest-value entities (the graph's own pivot
priorities — the most-connected, most-corroborated identifiers) for a bounded
number of hops, merging everything into one growing, de-duplicated picture and a
consolidated dossier.

This is the shared backbone of two features:
  * **Autopilot** — ``run_autopilot(seed)`` drives the whole expansion itself.
  * **Interactive graph** — ``expand_entity(type, value)`` is one hop, called when
    the investigator clicks a node to grow the graph by hand.

It owns no collectors of its own: it reuses ``SearchOrchestrator`` (execution),
``build_entity_graph`` (which entities are worth expanding) and
``summarize_findings`` (the dossier). Search execution is injectable
(``search_fn``) so it is fully testable with no network.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from core.intelligence.entity_graph import build_entity_graph

logger = logging.getLogger(__name__)

# entity_graph node types -> the search type used to expand them.
_GRAPH_TYPE_TO_SEARCH = {
    "email": "email", "handle": "username", "domain": "domain",
    "ip": "ip", "crypto": "crypto", "phone": "phone",
}

SearchFn = "callable[[str, str], list[dict]]"


def _norm(search_type: str, value: str) -> str:
    return f"{search_type}:{(value or '').strip().lower()}"


def _default_search_fn(search_type: str, query: str) -> list[dict]:
    """Run one real layered search (no internal pivoting — the engine pivots)."""
    from core.engine.search_orchestrator import SearchOrchestrator
    outcome = SearchOrchestrator().run(search_type, query, max_depth=0)
    return list(outcome.get("results", []))


@dataclass
class Investigation:
    """The accumulating state of one auto-pivoting investigation."""

    seed_type: str
    seed_value: str
    results: list = field(default_factory=list)
    searched: set = field(default_factory=set)
    expansions: list = field(default_factory=list)   # provenance: (type, value, depth)

    def add_results(self, rows: list, origin: tuple) -> int:
        added = 0
        for r in rows or []:
            if isinstance(r, dict):
                r.setdefault("_pivot_origin", f"{origin[0]}:{origin[1]}")
                self.results.append(r)
                added += 1
        return added

    def graph(self) -> dict:
        return build_entity_graph(self.seed_value, self.seed_type, self.results)

    def dossier(self) -> list:
        from core.intelligence.findings_summarizer import summarize_findings
        return summarize_findings(self.results, query=self.seed_value,
                                  search_type=self.seed_type)

    def summary(self) -> dict:
        g = self.graph()
        return {
            "seed": {"type": self.seed_type, "value": self.seed_value},
            "stats": {
                "results": len(self.results),
                "expansions": len(self.expansions),
                **g.get("stats", {}),
            },
            "expanded": [{"type": t, "value": v, "depth": d} for t, v, d in self.expansions],
            "graph": g,
            "dossier": self.dossier(),
        }


def expand_entity(search_type: str, value: str, search_fn=None) -> list:
    """One pivot hop: search a single entity and return its result rows."""
    search_fn = search_fn or _default_search_fn
    try:
        return list(search_fn(search_type, value) or [])
    except Exception as exc:
        logger.warning("expand_entity_failed type=%s value=%s err=%s", search_type, value, exc)
        return []


def run_autopilot(seed_type: str, seed_value: str, *, max_hops: int = 2,
                  max_pivots: int = 8, search_fn=None, on_event=None) -> Investigation:
    """Auto-expand a seed into a full investigation.

    Searches the seed, then repeatedly expands the entity graph's top
    ``pivot_priorities`` (most-connected unseen identifiers) breadth-first up to
    ``max_hops`` deep and ``max_pivots`` total expansions. Bounded and
    de-duplicated; ``search_fn(search_type, query) -> rows`` is injectable.
    """
    seed_value = (seed_value or "").strip()
    inv = Investigation(seed_type, seed_value)
    if not seed_value:
        return inv
    search_fn = search_fn or _default_search_fn

    def _emit(phase, **data):
        if on_event:
            try:
                on_event({"phase": phase, **data})
            except Exception:
                pass

    frontier = [(seed_type, seed_value, 0)]
    inv.searched.add(_norm(seed_type, seed_value))
    pivots_done = 0

    while frontier:
        t, v, depth = frontier.pop(0)
        _emit("search", type=t, query=v, depth=depth)
        rows = expand_entity(t, v, search_fn)
        inv.add_results(rows, (t, v, depth))
        if depth > 0:
            inv.expansions.append((t, v, depth))
        _emit("searched", type=t, query=v, depth=depth, results=len(rows))

        if depth >= max_hops or pivots_done >= max_pivots:
            continue

        # Plan the next hop from the *current whole-graph* pivot priorities.
        for p in inv.graph().get("pivot_priorities", []):
            if pivots_done >= max_pivots:
                break
            ptype = _GRAPH_TYPE_TO_SEARCH.get(p.get("type", ""))
            pval = (p.get("entity") or "").strip()
            if not ptype or not pval:
                continue
            key = _norm(ptype, pval)
            if key in inv.searched:
                continue
            inv.searched.add(key)
            frontier.append((ptype, pval, depth + 1))
            pivots_done += 1
            _emit("pivot", type=ptype, query=pval, depth=depth + 1,
                  score=p.get("score"), source_count=p.get("source_count"))

    _emit("done", results=len(inv.results), expansions=len(inv.expansions))
    return inv


def run_batch(targets, search_type: str, *, max_hops: int = 1, max_pivots: int = 4,
              search_fn=None, on_event=None) -> list:
    """Run a bounded autopilot investigation for each target in a list.

    The force-multiplier: a list of targets in, a list of finished
    ``Investigation`` objects out (each is the full per-target graph + dossier).
    ``search_fn`` is threaded through so it is testable with no network.
    """
    out = []
    for t in (targets or []):
        t = (t or "").strip()
        if not t:
            continue
        if on_event:
            try:
                on_event({"phase": "batch_target", "target": t})
            except Exception:
                pass
        out.append(run_autopilot(search_type, t, max_hops=max_hops,
                                 max_pivots=max_pivots, search_fn=search_fn))
    return out
