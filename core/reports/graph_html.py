"""
ONIX — Standalone Interactive Graph HTML Export
===============================================

Writes a **self-contained, offline** interactive graph to a single ``.html`` file
that opens in any browser — no PyQt app, no WebEngine, no internet needed. This is
how the full knowledge graph (or any single search's entity graph) becomes
*visual* without running the desktop UI: the vis-network library is inlined into
the file (``cdn_resources='in_line'``).

``write_graph_html(nodes, edges, out_path)`` takes the renderer-ready node/edge
shape produced by ``core.intelligence.graph_view`` / ``KnowledgeGraph.to_view``.
Returns the written path, or ``None`` if pyvis is unavailable (graceful).
"""
from __future__ import annotations

from pathlib import Path

_OPTIONS = """
var options = {
  "nodes": { "font": { "size": 13, "face": "Segoe UI" }, "borderWidth": 1 },
  "edges": { "smooth": false, "color": { "color": "#334155", "opacity": 0.55 } },
  "physics": {
    "solver": "barnesHut",
    "barnesHut": { "gravitationalConstant": -16000, "centralGravity": 0.3,
                   "springLength": 140, "springConstant": 0.04, "damping": 0.6,
                   "avoidOverlap": 0.3 },
    "stabilization": { "enabled": true, "iterations": 120 }
  },
  "interaction": { "hover": true, "tooltipDelay": 120, "navigationButtons": true,
                   "keyboard": true }
}
"""


def write_graph_html(nodes, edges, out_path, *, title: str = "ONIX Graph",
                     bgcolor: str = "#0f172a") -> str | None:
    """Render nodes/edges to a self-contained interactive HTML file."""
    try:
        from pyvis.network import Network
    except Exception:
        return None
    if not nodes:
        return None

    try:
        net = Network(height="900px", width="100%", bgcolor=bgcolor,
                      font_color="white", directed=False, cdn_resources="in_line")
    except TypeError:                       # older pyvis without cdn_resources kwarg
        net = Network(height="900px", width="100%", bgcolor=bgcolor,
                      font_color="white", directed=False)

    seen = set()
    for n in nodes:
        nid = n.get("id")
        if not nid or nid in seen:
            continue
        seen.add(nid)
        net.add_node(nid, label=str(n.get("label", nid)), title=str(n.get("title", "")),
                     color=n.get("color", "#94a3b8"), size=n.get("size", 14), shape="dot",
                     borderWidth=3 if n.get("corroborated") else 1)
    for e in edges:
        a, b = e.get("from"), e.get("to")
        if a in seen and b in seen and a != b:
            net.add_edge(a, b, value=e.get("weight", 1))

    try:
        net.set_options(_OPTIONS)
    except Exception:
        pass

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # pyvis's own save_graph/write_html open the file with the OS locale encoding
    # (cp1252 on Windows) and crash on the inlined unicode vis-network JS. So we
    # take the HTML string and write it ourselves as UTF-8.
    try:
        html_doc = net.generate_html(notebook=False)
    except TypeError:
        html_doc = net.generate_html()
    except Exception:
        return None
    try:
        out_path.write_text(html_doc, encoding="utf-8")
    except Exception:
        return None
    return str(out_path)
