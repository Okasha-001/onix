"""
ONIX — Entity Correlation Graph (headless link analysis)
========================================================

Turns a flat list of search results into a real *link graph*: it extracts the
typed identifiers that appear anywhere in the results (emails, @handles,
domains, IPs, crypto addresses, phones), connects the ones that co-occur, and
then answers the questions an investigator actually asks:

  * which identifiers are **corroborated** across two or more distinct sources
    (the same entity, seen independently);
  * which identifiers are the highest-value **pivot targets** (well-connected,
    widely-seen) and therefore worth investigating next;
  * how the entities **cluster** into connected groups, and which pairs
    **co-occur** most often (the relationships).

This is the keyless, dependency-light analogue of Maltego/SpiderFoot link
analysis. It is a pure function (no I/O, no network), so it is trivially
testable and feeds the auto-summary, the CLI, the report and the UI graph.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

# --- typed identifier extractors --------------------------------------- #
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
_BTC = re.compile(r"\b(?:bc1[a-z0-9]{20,60}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")
_ETH = re.compile(r"\b0x[0-9a-fA-F]{40}\b")
_HANDLE = re.compile(r"(?<![\w/.@])@([A-Za-z0-9_]{2,30})\b")
_PHONE = re.compile(r"\+\d[\d\-\s().]{6,}\d")
_URLHOST = re.compile(r"https?://([A-Za-z0-9.\-:]+)")

# Ubiquitous hosts that would otherwise become false "hub" nodes — the source
# platforms themselves are not investigative pivots.
_DOMAIN_STOPLIST = {
    "github.com", "gitlab.com", "twitter.com", "x.com", "facebook.com", "instagram.com",
    "linkedin.com", "reddit.com", "youtube.com", "google.com", "bing.com", "duckduckgo.com",
    "wikipedia.org", "en.wikipedia.org", "wikidata.org", "www.wikidata.org", "t.me", "wa.me",
    "bsky.app", "dev.to", "lichess.org", "codeberg.org", "npmjs.com", "www.npmjs.com",
    "stackoverflow.com", "keybase.io", "mastodon.social", "archive.org", "web.archive.org",
    "crt.sh", "shodan.io", "www.shodan.io", "gravatar.com", "orcid.org", "openlibrary.org",
    "blockstream.info", "mempool.space", "blockchain.info", "viz.greynoise.io",
    "otx.alienvault.com", "isc.sans.edu", "metrics.torproject.org", "dblp.org", "arxiv.org",
}

_TYPE_FOR_SEARCH = {
    "email": "email", "username": "handle", "domain": "domain", "ip": "ip",
    "crypto": "crypto", "phone": "phone", "person": "person", "keyword": "term",
}

_MENTION_FIELDS = ("title", "description", "value")


def _entities_in_result(r: dict, max_hosts: int = 8) -> set[tuple[str, str]]:
    """Extract the set of (type, value) identifiers mentioned by one result."""
    parts = [str(r.get(k, "") or "") for k in _MENTION_FIELDS]
    try:
        rd = json.dumps(r.get("raw_data") or {}, default=str)[:3000]
    except Exception:
        rd = ""
    blob = " ".join(parts) + " " + rd
    ents: set[tuple[str, str]] = set()

    for e in _EMAIL.findall(blob):
        ents.add(("email", e.lower()))
    for ip in _IPV4.findall(blob):
        ents.add(("ip", ip))
    for c in _BTC.findall(blob):
        ents.add(("crypto", c))
    for c in _ETH.findall(blob):
        ents.add(("crypto", c.lower()))
    for h in _HANDLE.findall(blob):
        ents.add(("handle", h.lower()))
    for p in _PHONE.findall(blob):
        digits = re.sub(r"\D", "", p)
        if 8 <= len(digits) <= 15:
            ents.add(("phone", "+" + digits))

    # Domains only from real URL hosts (avoids filename/version noise).
    hosts: set[str] = set()
    for h in _URLHOST.findall(str(r.get("url", "") or "") + " " + blob):
        h = h.split(":")[0].lower().lstrip(".")
        if h.startswith("www."):
            h = h[4:]
        if h and "." in h and h not in _DOMAIN_STOPLIST:
            hosts.add(h)
    for h in sorted(hosts)[:max_hosts]:
        ents.add(("domain", h))
    return ents


def _components(node_ids, edges) -> int:
    """Number of connected components (union-find) over the co-occurrence edges."""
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
    return len({find(n) for n in node_ids}) if node_ids else 0


def build_entity_graph(query: str | None, search_type: str | None,
                       results: list[dict], *, max_results: int = 400) -> dict:
    """Build the entity link graph for a search. Pure; safe on any input."""
    found = [
        r for r in (results or [])
        if isinstance(r, dict) and r.get("status") == "found"
        and r.get("category") not in ("auto_summary", "execution_summary")
    ][:max_results]

    nodes: dict[str, dict] = {}          # id -> {type, sources:set, mentions:int, is_query}
    cooc: dict[tuple[str, str], int] = defaultdict(int)
    sources_seen: set[str] = set()

    q_norm = (query or "").strip().lower()
    q_type = _TYPE_FOR_SEARCH.get(search_type or "", "entity")
    qid = f"{q_type}:{q_norm}" if q_norm else None
    if qid:
        nodes[qid] = {"type": q_type, "sources": set(), "mentions": 0, "is_query": True}

    def _touch(nid: str, ntype: str, source: str):
        n = nodes.get(nid)
        if n is None:
            n = nodes[nid] = {"type": ntype, "sources": set(), "mentions": 0}
        n["mentions"] += 1
        if source:
            n["sources"].add(source)

    for r in found:
        source = r.get("source", "?") or "?"
        sources_seen.add(source)
        ids: list[str] = []
        for (t, v) in _entities_in_result(r):
            nid = f"{t}:{v}"
            _touch(nid, t, source)
            ids.append(nid)
        if qid:
            nodes[qid]["sources"].add(source)
            for nid in ids:
                if nid != qid:
                    cooc[tuple(sorted((qid, nid)))] += 1
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                if ids[i] != ids[j]:
                    cooc[tuple(sorted((ids[i], ids[j])))] += 1

    # --- derived intelligence ----------------------------------------- #
    def _value(nid: str) -> str:
        return nid.split(":", 1)[1] if ":" in nid else nid

    corroborated = sorted(
        ({"entity": _value(nid), "type": n["type"], "source_count": len(n["sources"]),
          "sources": sorted(n["sources"])}
         for nid, n in nodes.items()
         if not n.get("is_query") and len(n["sources"]) >= 2),
        key=lambda x: x["source_count"], reverse=True,
    )

    pivots = sorted(
        ({"entity": _value(nid), "type": n["type"],
          "score": len(n["sources"]) * 3 + n["mentions"],
          "source_count": len(n["sources"]), "sources": sorted(n["sources"])}
         for nid, n in nodes.items()
         if not n.get("is_query") and _value(nid) != q_norm),
        key=lambda x: (x["score"], x["source_count"]), reverse=True,
    )

    relationships = sorted(
        ({"a": _value(a), "b": _value(b), "count": c} for (a, b), c in cooc.items()),
        key=lambda x: x["count"], reverse=True,
    )

    clusters = _components(list(nodes.keys()), list(cooc.keys()))

    node_list = sorted(
        ({"id": nid, "type": n["type"], "source_count": len(n["sources"]),
          "mentions": n["mentions"], "is_query": bool(n.get("is_query")),
          "sources": sorted(n["sources"])}
         for nid, n in nodes.items()),
        key=lambda x: (x["source_count"], x["mentions"]), reverse=True,
    )[:150]

    return {
        "query": qid,
        "stats": {"entities": len(nodes), "sources": len(sources_seen),
                  "relationships": len(cooc), "clusters": clusters},
        "corroborated": corroborated,
        "pivot_priorities": pivots[:10],
        "relationships": relationships[:12],
        "nodes": node_list,
    }


def _row(title: str, description: str, data: dict) -> dict:
    return {
        "source": "Auto Intelligence Summary",
        "status": "found",
        "verification": "analysis",
        "category": "auto_summary",
        "title": title,
        "description": description,
        "confidence": 80,
        "raw_data": data,
    }


def graph_digest(graph: dict) -> list[dict]:
    """Render the link graph into 0..N auto-summary digest rows."""
    st = graph.get("stats", {}) if isinstance(graph, dict) else {}
    if st.get("entities", 0) <= 1 or not st.get("relationships"):
        return []
    pv = graph.get("pivot_priorities", [])
    top = ", ".join(f"{p['entity']} [{p['type']}]" for p in pv[:5]) or "n/a"
    return [_row(
        (f"Entity link graph: {st['entities']} entities, {st['relationships']} link(s), "
         f"{st['clusters']} cluster(s) across {st['sources']} source(s)"),
        f"Top pivot targets: {top}",
        {"stats": st, "pivot_priorities": pv,
         "relationships": graph.get("relationships", []),
         "corroborated": graph.get("corroborated", [])[:10]},
    )]
