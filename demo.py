#!/usr/bin/env python
"""
ONIX — One-click demo
=====================

Runs the whole "beast" workflow on a real target and produces a deliverable pack
you can open — no GUI needed:

    python demo.py                      # defaults to: username torvalds
    python demo.py username dang
    python demo.py email someone@example.com
    python demo.py person "Linus Torvalds"

Steps: autopilot investigation  ->  fold into the persistent knowledge graph
->  AI brief  ->  PDF + HTML + interactive-graph dossier  ->  export the whole
knowledge graph as an interactive HTML  ->  open the graph in your browser.

Everything is free / keyless. The collection steps hit the network (be patient,
~30-90s); the graph/AI steps are local and instant.
"""
from __future__ import annotations

import sys
import webbrowser
from pathlib import Path

# Windows consoles are cp1252; make sure the unicode in briefs prints cleanly.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

OUT = Path("onix_demo_output")


def banner(text: str) -> None:
    print("\n" + "=" * 64 + f"\n  {text}\n" + "=" * 64)


def main() -> int:
    search_type = sys.argv[1] if len(sys.argv) > 1 else "username"
    query = sys.argv[2] if len(sys.argv) > 2 else "torvalds"
    OUT.mkdir(exist_ok=True)
    base = OUT / f"{search_type}_{''.join(c for c in query if c.isalnum() or c in '-_')[:40]}"

    from core.intelligence.ai_analyst import AIAnalyst, explain_connection
    from core.intelligence.graph_view import build_graph_view
    from core.intelligence.investigation_engine import run_autopilot
    from core.intelligence.knowledge_graph import KnowledgeGraph
    from core.reports import report_builder
    from core.reports.graph_html import write_graph_html

    # 1) AUTOPILOT — search the seed and auto-expand the best leads ------------ #
    banner(f"1/6  AUTOPILOT  ->  {search_type}: {query}")
    print("   Running real keyless searches (~177 sources, concurrent).")
    print("   This takes ~30-90s — please wait (Ctrl+C to stop)…\n")

    # Use the fast keyless aggregator directly (skips the heavy UsernameChecker /
    # full orchestrator) so the demo stays snappy while still hitting real sources.
    def _light_search(stype, q):
        from core.collectors.free_source_aggregator import FreeSourceAggregator
        try:
            return FreeSourceAggregator().collect(stype, q, limit=10)
        except Exception:
            return []

    def _ev(e):
        if e.get("phase") == "searched":
            print(f"   - {e['type']}:{e['query']} -> {e.get('results', 0)} result(s)", flush=True)
        elif e.get("phase") == "pivot":
            print(f"      -> next: {e['type']}:{e['query']}", flush=True)

    try:
        inv = run_autopilot(search_type, query, max_hops=1, max_pivots=2,
                            search_fn=_light_search, on_event=_ev)
    except KeyboardInterrupt:
        print("\n   (interrupted — continuing with whatever was collected)")
        inv = type("X", (), {"results": [], "expansions": []})()
    except Exception as exc:
        print(f"   ! autopilot failed (network?): {exc}")
        inv = type("X", (), {"results": [], "expansions": []})()
    results = list(getattr(inv, "results", []))
    print(f"   => {len(results)} finding(s), {len(getattr(inv, 'expansions', []))} expansion(s)")

    # 2) KNOWLEDGE GRAPH — fold the investigation into the persistent memory --- #
    banner("2/6  KNOWLEDGE GRAPH  (persistent, accumulating)")
    kg = KnowledgeGraph.load()
    kg.ingest(results, case=query)
    merges = kg.resolve_entities()
    kg.save()
    st = kg.stats()
    print(f"   resolved {merges} alias merge(s); graph now: {st['entities']} entities, "
          f"{st['relationships']} links, {st['communities']} cluster(s)")
    hubs = kg.hubs(6)
    if hubs:
        print("   top hubs: " + ", ".join(f"{h['value']}[{h['type']}]({h['degree']})" for h in hubs))

    # 3) AI BRIEF — narrative intelligence (local LLM if present, else extractive) #
    banner("3/6  AI ANALYST BRIEF")
    brief = AIAnalyst().narrative(results, target=query, search_type=search_type)
    print(f"   [{brief['engine']}]")
    for line in (brief["text"] or "").splitlines():
        print("   " + line)

    # 4) DOSSIER — PDF + HTML + this investigation's interactive graph --------- #
    banner("4/6  DOSSIER PACK  (PDF + HTML + graph)")
    data = {"target": query, "results": results}
    title = f"ONIX Dossier: {query}"
    html_path = str(base) + ".html"
    Path(html_path).write_text(report_builder.build_html(data, title=title), encoding="utf-8")
    pdf_path = report_builder.build_pdf(data, str(base) + ".pdf", title=title,
                                        narrative=brief["text"])
    view = build_graph_view(query, search_type, results)
    sgraph_path = write_graph_html(view["nodes"], view["edges"], str(base) + "_graph.html",
                                   title=f"ONIX Graph: {query}")
    print(f"   HTML report : {html_path}")
    print(f"   PDF report  : {pdf_path or 'fpdf2 not installed'}")
    print(f"   graph (this): {sgraph_path or 'pyvis not installed'}")

    # 5) EXPORT the whole accumulated knowledge graph as interactive HTML ------ #
    banner("5/6  EXPORT FULL KNOWLEDGE GRAPH  ->  interactive HTML")
    kgv = kg.to_view()
    kg_html = write_graph_html(kgv["nodes"], kgv["edges"], str(OUT / "knowledge_graph.html"),
                               title="ONIX Knowledge Graph")
    print(f"   {len(kgv['nodes'])} node(s) / {len(kgv['edges'])} edge(s) -> {kg_html}")

    # 6) REASONING demo — explain how two entities connect (if we have >=2) ---- #
    banner("6/6  GRAPH REASONING  (how are two entities connected?)")
    peers = [n.get("label") for n in kgv["nodes"][:10] if n.get("label")]
    explained = False
    # Try a few pairs until we find two that are actually connected.
    for i in range(len(peers)):
        for j in range(i + 1, len(peers)):
            brief = kg.connection_brief(peers[i], peers[j])
            if brief.get("connected"):
                out = explain_connection(brief)
                print(f"   [{out['engine']}] {out['text']}")
                explained = True
                break
        if explained:
            break
    if not explained:
        print("   (no connected pair among the top entities yet — "
              "run the demo again to accumulate more)")

    # Open the graph in the browser
    graph_to_open = kg_html or sgraph_path
    if graph_to_open:
        try:
            webbrowser.open(Path(graph_to_open).resolve().as_uri())
            print(f"\nOpening {graph_to_open} in your browser…")
        except Exception:
            pass

    banner("DONE — everything is in ./onix_demo_output/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
