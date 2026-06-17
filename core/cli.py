"""
ONIX — Headless CLI
===================

A terminal interface to the whole engine, so every capability is usable without
the desktop GUI:

    python -m core.cli search person "John Doe"
    python -m core.cli models
    python -m core.cli model arabic_dialect "ازيك عامل ايه"
    python -m core.cli data list
    python -m core.cli data download opensanctions_targets
    python -m core.cli pipelines

It only dispatches to the existing tested engines — no new logic, no GUI.
"""
from __future__ import annotations

import argparse
import json
import sys


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def _resolve_type(args) -> None:
    """Allow ``auto`` anywhere a search type is expected — detect from the query."""
    if getattr(args, "type", None) == "auto":
        from core.intelligence.query_classifier import detect_query_type
        det = detect_query_type(args.query)
        args.type = det["type"]
        print(f"[auto] detected type: {det['type']} "
              f"({det['confidence']:.0%} — {det['reason']})")


def cmd_search(args) -> int:
    from core.engine.search_orchestrator import SearchOrchestrator

    _resolve_type(args)
    outcome = SearchOrchestrator().run(args.type, args.query, max_depth=args.depth)
    results = outcome.get("results", [])
    if args.json:
        _print(outcome)
    else:
        print(f"[{args.type}] {args.query} — {len(results)} result(s)")
        for r in results[: args.limit]:
            print(f"  - ({r.get('source','?')}) {r.get('title','')} "
                  f"[{r.get('confidence', r.get('status',''))}]")
        for d in outcome.get("summary", []):
            print(f"  * SUMMARY: {d.get('title','')}")
    return 0


def cmd_report(args) -> int:
    import re
    from datetime import datetime
    from pathlib import Path

    from core import branding
    from core.engine.search_orchestrator import SearchOrchestrator
    from core.reports import report_builder

    _resolve_type(args)
    outcome = SearchOrchestrator().run(args.type, args.query, max_depth=args.depth)
    results = outcome.get("results", [])
    data = {
        "target": args.query,
        "results": results,
        "timeline": results,
        "correlation": outcome.get("fusion_summary") or {},
    }
    title = f"{branding.BRAND_FULL_NAME} Report — {args.query}"
    fmt = (args.format or "html").lower()
    if fmt in ("txt", "md"):
        content = report_builder.build_text(data, title=title)
        ext = fmt
    else:
        content = report_builder.build_html(data, title=title, source_label=f"{args.type} search")
        ext = "html"

    if args.out:
        out_path = Path(args.out)
        if out_path.parent != Path("."):
            out_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        from core.config.settings import REPORTS_DIR

        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", args.query).strip("_")[:50] or "report"
        out_path = REPORTS_DIR / f"ONIX_{slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{ext}"
    out_path.write_text(content, encoding="utf-8")

    if args.json:
        _print({"type": args.type, "query": args.query,
                "results": len(results), "format": ext, "path": str(out_path)})
    else:
        print(f"[report] {args.type} {args.query} — {len(results)} result(s)")
        print(f"  wrote {ext.upper()} report: {out_path}")
    return 0


def cmd_models(args) -> int:
    from core.ai.analyzers import AnalyzerRegistry
    from core.ai.analyzers.model_kinds import KIND_LABELS

    models = AnalyzerRegistry.list_models()
    if getattr(args, "audit", False):
        from core.ai.analyzers.model_audit import (
            audit_models, summarize_audit, write_audit_markdown)
        rows = audit_models(network=getattr(args, "network", False))
        s = summarize_audit(rows)
        if args.json:
            _print({"summary": s, "models": rows})
        else:
            print(f"ONIX model audit — every analyzer executed on its own example")
            print(f"  total: {s['total']}")
            for k, v in sorted(s["by_verdict"].items()):
                print(f"    {k:<8} {v:>3}")
            for r in rows:
                if r["verdict"] in ("error", "weak"):
                    print(f"  !! {r['verdict'].upper():<5} {r['id']:<24} {r['detail']}")
            path = write_audit_markdown(rows)
            print(f"  full report: {path}")
        return 0
    if getattr(args, "census", False):
        c = AnalyzerRegistry.census()
        if args.json:
            _print(c)
        else:
            print(f"ONIX model census — {c['total']} analyzers total")
            print(f"  REAL AI / ML models  : {c['real_ai']}")
            print("  by kind:")
            for k, label in KIND_LABELS.items():
                print(f"    - {k:<11} {c['by_kind'].get(k, 0):>3}  {label['en']}")
        return 0
    if args.json:
        _print(models)
    else:
        print(f"{len(models)} models")
        for m in models:
            mark = "[x]" if m["available"] else "[ ]"
            tag = (m.get("kind") or "?")[:3].upper()
            print(f"  {mark} {tag} {m['id']:<22} [{m['task']}] {m['name']}")
    return 0


def cmd_model(args) -> int:
    from core.ai.analyzers import AnalyzerRegistry

    result = AnalyzerRegistry.run(args.id, args.input)
    _print(result)
    return 0


# demo command per trainable key (registry lives in core.ai.training.runner,
# shared with the GUI's in-app Train buttons)
_TRAIN_DEMOS = {
    "url-risk": "model url_risk_ml http://suspicious-login.example.xyz",
    "bot-handle": "model bot_handle_ml sara84920134",
    "disposable-domain": "model disposable_domain_ml tempmail-now.icu",
    "spam-text": 'model spam_text_ml "URGENT! You have won a prize, call now"',
}


def cmd_train(args) -> int:
    """Train ONIX's local ML models on real open data."""
    from core.ai.training.runner import TRAINABLE, train_model

    targets = list(TRAINABLE) if args.model == "all" else [args.model]
    unknown = [t for t in targets if t not in TRAINABLE]
    if unknown:
        print(f"unknown trainable model(s): {', '.join(unknown)}; "
              f"available: {', '.join(TRAINABLE)} or 'all'")
        return 2

    rc = 0
    for target in targets:
        log = lambda msg: print(f"[train:{target}] {msg}")
        try:
            meta = train_model(target, download=not args.no_download, log=log)
        except ValueError as exc:
            log(f"not enough real data: {exc}")
            rc = 1
            continue
        m = meta["metrics"]
        counts = " + ".join(f"{v}" for v in meta["counts"].values())
        print(f"[train:{target}] {meta['model']} trained — {counts} samples")
        print(f"        held-out: accuracy {m['accuracy']}  precision {m['precision']}  "
              f"recall {m['recall']}  AUC {m['auc']}")
        print(f"        sources: {', '.join(meta['data_sources'])}")
        print(f"        try it:  python -m core.cli {_TRAIN_DEMOS.get(target, '')}")
    return rc


# Interaction/closeness models + authenticity (sockpuppet) models — all consume
# the same collected interaction bundle.
_INTERACTION_MODELS = [
    "relationship_closeness", "comment_analysis", "inner_circle", "interaction_reciprocity",
    "frequent_contacts", "reply_network", "mention_network", "co_participation",
    "thread_participation", "interaction_cadence", "engagement_affinity", "interaction_summary",
    "bot_likelihood", "coordinated_behavior", "authenticity_summary",
]


def cmd_interactions(args) -> int:
    """Collect a person's real public posts/comments/replies (keyless) and run the
    interaction-closeness models — plus the existing collected-posts behaviour
    models — on that one bundle."""
    from core.ai.analyzers import AnalyzerRegistry
    from core.collectors.social_interactions import gather_interactions

    sources = [s.strip() for s in args.sources.split(",")] if args.sources else None
    bundle = gather_interactions(args.username, sources=sources)
    social = {
        "engagement": {"posts": bundle["posts"]},
        "comment_sentiment": {"comments": bundle["comments"]},
        "relationship_cooccurrence": {"posts": bundle["posts"]},
        "posting_cadence": {"posts": bundle["posts"]},
    }
    reports = {mid: AnalyzerRegistry.run(mid, bundle) for mid in _INTERACTION_MODELS}
    reports.update({mid: AnalyzerRegistry.run(mid, pl) for mid, pl in social.items()})

    if args.json:
        _print({
            "target": bundle["target"], "sources": bundle["sources"],
            "counts": {k: len(bundle[k]) for k in ("posts", "comments", "interactions")},
            "models": reports,
        })
    else:
        print(f"[interactions] {args.username} — sources: {', '.join(bundle['sources']) or 'none'} | "
              f"{len(bundle['posts'])} posts, {len(bundle['comments'])} comments, "
              f"{len(bundle['interactions'])} interactions")
        for mid in _INTERACTION_MODELS + list(social):
            r = reports[mid]
            print(f"\n  > {mid} [{r.get('status')}]  {r.get('title', '')}")
            if r.get("description"):
                print(f"    {r['description']}")
    return 0


def cmd_autopilot(args) -> int:
    """Auto-pivot a single seed into a whole investigation."""
    from core.intelligence.investigation_engine import run_autopilot

    def _evt(e):
        if args.json:
            return
        ph = e.get("phase")
        if ph == "search":
            print(f"  > searching {e['type']}:{e['query']} (hop {e['depth']})")
        elif ph == "pivot":
            print(f"     -> pivot {e['type']}:{e['query']} [score {e.get('score')}]")
        elif ph == "done":
            print(f"  done: {e['results']} result(s), {e['expansions']} expansion(s)")

    _resolve_type(args)
    inv = run_autopilot(args.type, args.query, max_hops=args.hops,
                        max_pivots=args.pivots, on_event=_evt)
    summ = inv.summary()

    if not args.no_kg:
        try:
            from core.intelligence.knowledge_graph import KnowledgeGraph
            kg = KnowledgeGraph.load()
            kg.ingest(inv.results, case=args.query)
            merges = kg.resolve_entities()
            kg.save()
            st = kg.stats()
            if not args.json:
                print(f"  [kg] folded into the knowledge graph (+{merges} merge(s)); "
                      f"graph now {st['entities']} entities, {st['relationships']} links.")
        except Exception as exc:
            logger = __import__("logging").getLogger(__name__)
            logger.debug("autopilot_kg_ingest_failed err=%s", exc)
    if args.json:
        _print(summ)
    else:
        st = summ["stats"]
        print(f"\n[autopilot] {args.type}:{args.query} — {st['results']} results, "
              f"{st['expansions']} expansions, {st.get('entities', 0)} entities, "
              f"{st.get('relationships', 0)} links, {st.get('clusters', 0)} cluster(s)")
        print("  Expanded: " + (", ".join(f"{e['type']}:{e['value']}" for e in summ["expanded"]) or "none"))
        for d in summ["dossier"][:10]:
            print(f"  * {d.get('title', '')}")
    return 0


def cmd_analyst(args) -> int:
    """Write an AI/extractive intelligence brief over a search, or answer a question."""
    from core.engine.search_orchestrator import SearchOrchestrator
    from core.intelligence.ai_analyst import AIAnalyst

    _resolve_type(args)
    outcome = SearchOrchestrator().run(args.type, args.query, max_depth=args.depth)
    results = outcome.get("results", [])
    analyst = AIAnalyst()
    kw = dict(target=args.query, search_type=args.type, graph=outcome.get("graph"),
              use_llm=not args.no_llm)
    if args.ask and getattr(args, "rag", False):
        from core.intelligence.rag_engine import answer as rag_answer
        out = rag_answer(args.ask, results, target=args.query,
                         use_llm=not args.no_llm)
        out["engine"] = f"rag/{out['retrieval']}+{out['engine']}"
    elif args.ask:
        out = analyst.ask(args.ask, results, **kw)
    else:
        out = analyst.narrative(results, **kw)
    if args.json:
        _print(out)
    else:
        print(f"[analyst:{out['engine']}] {args.query}\n")
        print(out["text"])
        for c in out.get("citations", []):
            print(f"  [{c['n']}] {c['source']} ({c['score']}): {c['excerpt']}")
    return 0


def cmd_kg(args) -> int:
    """Persistent cross-investigation knowledge graph: ingest searches, then query it."""
    from core.intelligence.knowledge_graph import KnowledgeGraph

    kg = KnowledgeGraph.load()
    act = args.action

    if act == "ingest":
        if not args.a or not args.b:
            print("usage: kg ingest <type> <query>")
            return 2
        from core.engine.search_orchestrator import SearchOrchestrator
        outcome = SearchOrchestrator().run(args.a, args.b, max_depth=1)
        added = kg.ingest(outcome.get("results", []), case=args.b)
        merges = kg.resolve_entities()
        kg.save()
        st = kg.stats()
        print(f"[kg] ingested {added} entity-mention(s) from {args.a}:{args.b}; "
              f"resolved {merges} alias merge(s). Graph now: {st['entities']} entities, "
              f"{st['relationships']} links, {st['communities']} cluster(s).")
        return 0

    if act == "stats":
        st = kg.stats()
        if args.json:
            _print(st)
        else:
            print(f"[kg] {st['entities']} entities · {st['relationships']} links · "
                  f"{st['communities']} cluster(s) · {st['merged_aliases']} merged alias(es)")
            print("  by type: " + ", ".join(f"{k}={v}" for k, v in st["by_type"].items()))
            print("  cases: " + (", ".join(st["cases"]) or "none"))
        return 0

    if act == "export":
        from core.reports.graph_html import write_graph_html
        view = kg.to_view()
        out = args.a or "onix_knowledge_graph.html"
        path = write_graph_html(view["nodes"], view["edges"], out, title="ONIX Knowledge Graph")
        print(f"[kg] exported {len(view['nodes'])} node(s) / {len(view['edges'])} edge(s) -> "
              f"{path or 'pyvis not installed'}")
        return 0

    if args.json:
        result = {"find": kg.find(args.a or ""), "path": None, "common": None,
                  "neighbors": None, "hubs": None}.get(act)
        if act == "path":
            result = kg.shortest_path(args.a or "", args.b or "")
        elif act == "common":
            result = kg.common_connections(args.a or "", args.b or "")
        elif act == "neighbors":
            result = kg.neighbors(args.a or "")
        elif act == "hubs":
            result = kg.hubs(20)
        elif act == "explain":
            from core.intelligence.ai_analyst import explain_connection
            brief = kg.connection_brief(args.a or "", args.b or "")
            result = {"brief": brief, "narrative": explain_connection(brief)}
        _print(result)
        return 0

    if act == "find":
        hits = kg.find(args.a or "")
        print(f"[kg] {len(hits)} match(es) for '{args.a}'")
        for h in hits[:15]:
            extra = f" aka {', '.join(h['aliases'])}" if h.get("aliases") else ""
            print(f"  - {h['value']} [{h['type']}] ({h['mentions']}x, {len(h['sources'])} src){extra}")
    elif act == "path":
        path = kg.shortest_path(args.a or "", args.b or "")
        print("  " + (" -> ".join(f"{p['value']}[{p['type']}]" for p in path)
                      if path else f"no path between '{args.a}' and '{args.b}'"))
    elif act == "common":
        common = kg.common_connections(args.a or "", args.b or "")
        print(f"[kg] {len(common)} common connection(s): "
              + (", ".join(c["value"] for c in common) or "none"))
    elif act == "neighbors":
        nbrs = kg.neighbors(args.a or "")
        print(f"[kg] {len(nbrs)} neighbor(s) of '{args.a}': "
              + (", ".join(f"{n['value']}[{n['type']}]" for n in nbrs[:20]) or "none"))
    elif act == "hubs":
        print("[kg] most-connected entities:")
        for h in kg.hubs(20):
            print(f"  - {h['value']} [{h['type']}] degree {h['degree']} ({len(h['sources'])} src)")
    elif act == "explain":
        from core.intelligence.ai_analyst import explain_connection
        out = explain_connection(kg.connection_brief(args.a or "", args.b or ""))
        print(f"[kg:{out['engine']}] {out['text']}")
    return 0


def cmd_deepnet(args) -> int:
    """Deep investigation: expand a target's strong ties hop-by-hop into a
    relationship graph with clusters/communities (keyless, live)."""
    from core.intelligence.deep_investigation import deep_investigation
    handle = str(args.handle).lstrip("@")
    print(f"[deepnet] expanding @{handle} — {args.hops} hop(s), top "
          f"{args.top_per_hop}/hop, strong>= {args.threshold}…")
    out = deep_investigation(handle, hops=args.hops, top_per_hop=args.top_per_hop,
                             strong_threshold=args.threshold)
    if args.json:
        _print(out)
        return 0
    s = out["stats"]
    print(f"\nDeep network for @{out['target']}: {s['people']} people, "
          f"{s['ties']} strong ties, {s['communities']} communities, "
          f"{s.get('strong_clusters', 0)} strong cluster(s)")
    for n in out["nodes"][:args.top]:
        indent = "  " * (n["hop"] + 1)
        tag = "★" if n["is_target"] else f"c{n['community']}"
        print(f"{indent}{tag} @{n['handle']:<24} hop {n['hop']} · "
              f"rel {n['relationship']:g}% · conf {n['confidence']:g}%")
    for c in out["clusters"][:6]:
        print(f"  cluster #{c['id']} ({c['size']}): {', '.join(c['members'][:8])}")
    return 0


def cmd_closeness(args) -> int:
    """Paste a social post/profile link → who engaged (commenters/likers) →
    closeness percentage tree + branded HTML report + interactive graph."""
    import re as _re
    from pathlib import Path
    from core.collectors.post_engagement import collect_post_engagement
    from core.intelligence.engagement_tree import (
        build_engagement_tree, enrich_reciprocity, tree_from_bundle)

    data = collect_post_engagement(args.link)
    platform = data.get("platform")
    if platform in ("walled", "unknown"):
        for n in data.get("notes") or []:
            print(f"[closeness] {n}")
        return 1
    if platform == "profile":
        from core.collectors.social_interactions import gather_interactions
        sources = [data["source"]] if data.get("source") else None
        print(f"[closeness] profile mode — collecting @{data.get('handle')}'s "
              f"live interactions…")
        bundle = gather_interactions(data.get("handle", ""), sources=sources)
        tree = tree_from_bundle(bundle)
    else:
        print(f"[closeness] {platform}: {len(data.get('engagers') or [])} engagement "
              f"event(s) collected for @{data.get('author')}")
        recip = {}
        if not args.no_boost and data.get("engagers"):
            print(f"[closeness] reciprocity boost — checking whether "
                  f"@{data.get('author')} engages the top {args.boost_top} back…")
            recip = enrich_reciprocity(data, top_n=args.boost_top)
        tree = build_engagement_tree(data, recip)

    if args.deep:
        from core.intelligence.face_sweep import face_sweep
        print(f"[closeness] deep mode — face-checking top avatars against {args.deep}…")
        tree = face_sweep(tree, args.deep, max_peers=args.deep_top)

    if args.json:
        _print(tree)
        return 0

    peers = tree.get("peers") or []
    counts = tree.get("counts") or {}
    print(f"\nCloseness tree for @{tree.get('target')} "
          f"({counts.get('engagers', 0)} people, {counts.get('events', 0)} interactions, "
          f"{counts.get('reciprocal', 0)} mutual)")
    for n in tree.get("notes") or []:
        print(f"  note: {n}")
    for p in peers[:args.top]:
        bar = "#" * int(p["pct"] / 5)
        marks = ("⇄" if p.get("reciprocal") else " ") + \
                ("F" if (p.get("face") or {}).get("same_person") else " ")
        sig = p.get("signals") or {}
        print(f"  {p['pct']:>5.1f}% {marks} {p['handle']:<28} [{bar:<20}] "
              f"{p['level']:<10} c:{sig.get('comments', 0)} l:{sig.get('likes', 0)} "
              f"r:{sig.get('reposts', 0)}")

    safe = _re.sub(r"[^A-Za-z0-9_.-]+", "_", str(tree.get("target") or "target"))[:40]
    base = Path(args.out) if args.out else Path(f"closeness_{safe}")
    from core.reports.closeness_report import write_closeness_html, closeness_graph
    # str-concat, not with_suffix: a handle like "bsky.app" carries a fake suffix
    html_path = write_closeness_html(tree, str(base) + ".html")
    print(f"\n  report : {html_path}")
    nodes, edges = closeness_graph(tree)
    from core.reports.graph_html import write_graph_html
    graph_path = write_graph_html(
        nodes, edges, str(base) + "_graph.html",
        title=f"Closeness — @{tree.get('target')}")
    if graph_path:
        print(f"  graph  : {graph_path}")
    return 0


def cmd_deep_dive(args) -> int:
    """MK-3 social deep dive: username (+ optional photos) → keyless interaction
    collection → relationship-strength tree → interaction patterns → depth-2 plan
    → media intelligence → branded HTML dashboard + interactive graph + PDF."""
    import re as _re
    from pathlib import Path
    from core.intelligence.deep_dive import compose_deep_dive
    from core.reports.deep_dive_report import write_deep_dive_pack

    bundle = None
    if args.bundle:
        import json as _json
        try:
            bundle = _json.loads(Path(args.bundle).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[deep-dive] could not read bundle JSON: {exc}")
            return 1
        print(f"[deep-dive] using collected bundle from {args.bundle}")
    else:
        print(f"[deep-dive] collecting keyless interactions for {args.target}…")

    res = compose_deep_dive(args.target, bundle=bundle, image_paths=args.image or [])

    if args.json:
        _print(res)
        return 0

    stats = res["stats"]
    print(f"\nDeep dive — {res['target']} ({res['platform'] or 'multi-source'}, "
          f"{res['duration_sec']}s) → {res['status']}")
    for n in res.get("notes") or []:
        print(f"  note: {n}")
    print(f"  people scored: {stats['people_scored']} · close ties: {stats['close_ties']} · "
          f"comments: {stats['comments']} · interactions: {stats['interactions']}")
    print(f"  photos: {stats['photos_analyzed']} · cars: {stats['cars_detected']} · "
          f"locations: {stats['locations']} · people-in-photos: {stats['people_in_photos']}")
    for t in res["top_interactors"][:args.top]:
        bar = "#" * int(t["strength"] * 20)
        ev = t["evidence"]
        print(f"  {t['strength'] * 100:>5.1f}% {t['person']:<26} [{bar:<20}] {t['type']:<13} "
              f"c:{ev['comments_exchanged']} ph:{ev['photos_together']} "
              f"{'⇄' if ev['reciprocal'] else ''}")

    safe = _re.sub(r"[^A-Za-z0-9_.-]+", "_", str(res.get("target") or "target"))[:40]
    base = Path(args.out) if args.out else Path(f"deep_dive_{safe}")
    paths = write_deep_dive_pack(res, str(base))
    print()
    for kind in ("html", "graph", "pdf"):
        if paths.get(kind):
            print(f"  {kind:<6}: {paths[kind]}")
    return 0


def cmd_dossier(args) -> int:
    """Autopilot → AI brief → branded PDF + HTML investigation dossier."""
    import re as _re
    from pathlib import Path
    from core.intelligence.ai_analyst import AIAnalyst
    from core.intelligence.investigation_engine import run_autopilot
    from core.reports import report_builder

    _resolve_type(args)
    inv = run_autopilot(args.type, args.query, max_hops=args.hops, max_pivots=args.pivots)
    brief = AIAnalyst().narrative(inv.results, target=args.query, search_type=args.type)
    data = {"target": args.query, "results": inv.results}
    base = args.out or f"onix_dossier_{_re.sub(r'[^A-Za-z0-9._-]+', '_', args.query)[:60]}"
    base = base[:-4] if base.lower().endswith((".pdf", ".html")) else base
    title = f"ONIX Dossier: {args.query}"

    html_path = base + ".html"
    Path(html_path).write_text(
        report_builder.build_html(data, title=title, analyst=args.analyst), encoding="utf-8")
    pdf_path = report_builder.build_pdf(data, base + ".pdf", title=title,
                                        narrative=brief["text"], analyst=args.analyst)
    json_path = base + ".json"
    Path(json_path).write_text(
        report_builder.build_json(data, title=title, narrative=brief["text"],
                                  analyst=args.analyst), encoding="utf-8")

    from core.intelligence.graph_view import build_graph_view
    from core.reports.graph_html import write_graph_html
    view = build_graph_view(args.query, args.type, inv.results)
    graph_path = write_graph_html(view["nodes"], view["edges"], base + "_graph.html",
                                  title=f"ONIX Graph: {args.query}")

    print(f"[dossier] {args.type}:{args.query} — {len(inv.results)} finding(s), "
          f"brief by {brief['engine']}")
    print(f"  HTML:  {html_path}")
    print(f"  PDF:   {pdf_path or 'fpdf2 not installed — HTML only'}")
    print(f"  JSON:  {json_path}")
    print(f"  GRAPH: {graph_path or 'pyvis not installed'}")
    return 0


def cmd_batch(args) -> int:
    """Investigate a whole file of targets at once; fold them into the knowledge graph."""
    from pathlib import Path
    from core.intelligence.investigation_engine import run_batch

    p = Path(args.file)
    if not p.exists():
        print(f"file not found: {args.file}")
        return 2
    targets = [ln.strip().split(",")[0].strip() for ln in p.read_text(encoding="utf-8").splitlines()
               if ln.strip() and not ln.strip().startswith("#")][: args.limit]
    if not targets:
        print("no targets found in file")
        return 2

    def _evt(e):
        if e.get("phase") == "batch_target" and not args.json:
            print(f"  > investigating {e['target']} ...")

    invs = run_batch(targets, args.type, max_hops=args.hops, max_pivots=args.pivots, on_event=_evt)

    kg = None
    if not args.no_kg:
        from core.intelligence.knowledge_graph import KnowledgeGraph
        kg = KnowledgeGraph.load()

    rows = []
    for inv in invs:
        g = inv.graph()
        if kg is not None:
            kg.ingest(inv.results, case=inv.seed_value)
        rows.append({"target": inv.seed_value, "results": len(inv.results),
                     "entities": g["stats"].get("entities", 0),
                     "links": g["stats"].get("relationships", 0),
                     "expansions": len(inv.expansions)})
    if kg is not None:
        kg.resolve_entities()
        kg.save()

    if args.json:
        _print({"targets": rows, "kg_entities": (kg.stats()["entities"] if kg else None)})
    else:
        print(f"[batch] investigated {len(rows)} target(s):")
        for r in rows:
            print(f"  - {r['target']}: {r['results']} finding(s), {r['entities']} entities, "
                  f"{r['links']} links")
        if kg is not None:
            print(f"  [kg] all folded into the knowledge graph "
                  f"({kg.stats()['entities']} entities total).")
    return 0


def cmd_monitor(args) -> int:
    """Watch a target and alert on what changed since the last check."""
    from core.intelligence.monitoring_engine import MonitoringStore, run_check

    store = MonitoringStore()
    if args.action == "list":
        watched = store.watched()
        if args.json:
            _print(watched)
        else:
            print(f"{len(watched)} watched target(s)")
            for w in watched:
                print(f"  - {w['search_type']}:{w['target']} "
                      f"({w['snapshots']} snapshot(s), last {w['last_check']})")
        return 0

    if not args.type or not args.query:
        print("usage: monitor add|check <type> <query>")
        return 2
    diff = run_check(args.query, args.type, store=store)
    if args.json:
        _print(diff)
        return 0
    s = diff["summary"]
    if diff["is_baseline"]:
        print(f"[monitor] baseline saved for {args.type}:{args.query} "
              f"({s['new_findings']} finding(s)). Re-run `monitor check` later to see changes.")
    else:
        print(f"[monitor] {args.type}:{args.query} — {len(diff['alerts'])} alert(s): "
              f"{s['new_findings']} new finding(s), {s['new_breaches']} new breach(es), "
              f"{s['new_identifiers']} new identifier(s)")
        for a in diff["alerts"][:25]:
            print(f"  [{a['severity']}] {a['kind']}: {a['detail']}")
    return 0


def cmd_data(args) -> int:
    from core.datasets.open_data_catalog import OpenDataCatalog

    cat = OpenDataCatalog()
    if args.action == "list":
        if args.json:
            _print(cat.list_sources())
        else:
            for s in cat.list_sources():
                mark = "[x]" if s["downloaded"] else "[ ]"
                print(f"  {mark} {s['id']:<24} {s['name']}  ({s['license']})")
        return 0
    if args.action == "download":
        if not args.id:
            print("error: 'data download' needs a dataset id", file=sys.stderr)
            return 2
        _print(cat.download(args.id))
        return 0
    return 2


def cmd_breach(args) -> int:
    from core.engine.breach_index import LocalBreachIndex
    from pathlib import Path

    idx = LocalBreachIndex()
    if args.action == "import":
        if not args.target:
            print("error: 'breach import' needs a file or folder path", file=sys.stderr)
            return 2
        p = Path(args.target)
        if p.is_dir():
            _print(idx.import_directory(str(p), column=args.column))
        else:
            added = idx.import_file(str(p), breach_name=args.name, column=args.column)
            _print({"file": str(p), "added": added})
        return 0
    if args.action == "check":
        if not args.target:
            print("error: 'breach check' needs an identifier", file=sys.stderr)
            return 2
        breaches = idx.lookup(args.target)
        _print({"identifier": args.target, "found_in": breaches, "count": len(breaches)})
        return 0
    if args.action == "stats":
        _print(idx.stats())
        return 0
    if args.action in ("email", "username"):
        if not args.target:
            print(f"error: 'breach {args.action}' needs an identifier", file=sys.stderr)
            return 2
        from core.engine.breach_checker import BreachChecker

        results = BreachChecker().check(args.target, id_type=args.action)
        if args.json:
            _print(results)
        else:
            confirmed = [r for r in results if r.get("breach_found")]
            print(f"breach report for {args.target} — {len(confirmed)} confirmed exposure(s)")
            for r in results:
                if r.get("status") in ("found", "not_found"):
                    flag = "!" if r.get("breach_found") else " "
                    print(f"  [{flag}] {r.get('source','?'):<24} {r.get('title','')}")
        return 0
    return 2


def cmd_capabilities(args) -> int:
    from core.capabilities import build_capability_map

    cap = build_capability_map()
    if args.json:
        _print(cap)
    else:
        s = cap["summary"]
        print("ONIX capability map (everything wired, by layer)")
        print(f"  search types         : {s['search_types']}")
        print(f"  collection sources   : {s['collection_sources']}")
        print(f"  breach sources       : {s['breach_sources']}")
        from core.ai.analyzers import AnalyzerRegistry
        _cen = AnalyzerRegistry.census()
        print(f"  analyzer models      : {s['models']} "
              f"({_cen['real_ai']} real AI/ML, {s['models'] - _cen['real_ai']} rule/graph/aggregator)")
        print(f"  pipeline templates   : {s['pipeline_templates']}")
        print(f"  pipeline actions     : {s['pipeline_actions']}")
        print(f"  open datasets        : {s['open_datasets']}")
        print("  sources per type:")
        for t, srcs in cap["layers"]["collection"]["sources_per_type"].items():
            print(f"    - {t:<10} {len(srcs)}: {', '.join(srcs)}")
    return 0


def cmd_pipelines(args) -> int:
    from core.intelligence.pipeline_engine import PipelineExecutor

    templates = PipelineExecutor().list_templates()
    if args.json:
        _print(templates)
    else:
        print(f"{len(templates)} pipeline templates")
        for p in templates:
            print(f"  - {p['id']:<24} {p['name']} ({p['steps']} steps)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="onix", description="ONIX OSINT — headless CLI")
    parser.add_argument("--json", action="store_true", help="emit raw JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search", help="run a layered search")
    p_search.add_argument("type", help="auto/email/username/person/domain/ip/phone/keyword/crypto/url")
    p_search.add_argument("query")
    p_search.add_argument("--depth", type=int, default=1, help="pivot depth (0 disables)")
    p_search.add_argument("--limit", type=int, default=25)
    p_search.set_defaults(func=cmd_search)

    p_report = sub.add_parser("report", help="run a search and write a branded ONIX report")
    p_report.add_argument("type", help="auto/email/username/person/domain/ip/phone/keyword/crypto/url")
    p_report.add_argument("query")
    p_report.add_argument("--depth", type=int, default=1, help="pivot depth (0 disables)")
    p_report.add_argument("--format", default="html", choices=["html", "txt", "md"])
    p_report.add_argument("--out", help="output file path (default: the reports directory)")
    p_report.set_defaults(func=cmd_report)

    p_models = sub.add_parser("models", help="list analyzer models")
    p_models.add_argument("--census", action="store_true",
                          help="honest count by kind (real AI vs heuristics/extractors/…)")
    p_models.add_argument("--audit", action="store_true",
                          help="RUN every model on its own example and report "
                               "ok/gated/weak/error (writes docs/MODEL_AUDIT.md)")
    p_models.add_argument("--network", action="store_true",
                          help="with --audit: also run models whose example hits the live network")
    p_models.set_defaults(func=cmd_models)

    p_model = sub.add_parser("model", help="run one analyzer model")
    p_model.add_argument("id")
    p_model.add_argument("input")
    p_model.set_defaults(func=cmd_model)

    p_train = sub.add_parser("train", help="train local ML models on real open data")
    p_train.add_argument("model",
                         help="url-risk / bot-handle / disposable-domain / spam-text / all")
    p_train.add_argument("--no-download", action="store_true",
                         help="train only from already-downloaded datasets")
    p_train.set_defaults(func=cmd_train)

    p_inter = sub.add_parser(
        "interactions",
        help="collect keyless posts/comments/replies for a username and analyze closeness")
    p_inter.add_argument("username")
    p_inter.add_argument("--sources", help="comma list: hackernews,mastodon,bluesky,lemmy")
    p_inter.set_defaults(func=cmd_interactions)

    p_close = sub.add_parser(
        "closeness",
        help="paste a post/profile link -> commenters+likers -> closeness %% tree "
             "+ branded report (Bluesky/HN/Mastodon/Lemmy, keyless)")
    p_close.add_argument("link", help="post URL, profile URL, or bare handle")
    p_close.add_argument("--top", type=int, default=20, help="rows printed")
    p_close.add_argument("--no-boost", action="store_true",
                         help="skip the reciprocity accuracy boost (faster)")
    p_close.add_argument("--boost-top", type=int, default=6,
                         help="how many top engagers to reciprocity-check")
    p_close.add_argument("--deep", metavar="PHOTO",
                         help="deep mode: face-match top engagers' avatars "
                              "against this target photo (needs insightface)")
    p_close.add_argument("--deep-top", type=int, default=8,
                         help="how many avatars deep mode checks")
    p_close.add_argument("--out", help="output base path (without extension)")
    p_close.set_defaults(func=cmd_closeness)

    p_dd = sub.add_parser(
        "deep-dive",
        help="MK-3 social deep dive: username (+photos) -> relationship tree + "
             "interaction patterns + media intel -> HTML dashboard + graph + PDF")
    p_dd.add_argument("target", help="username/handle (HN/Mastodon/Bluesky/Lemmy keyless)")
    p_dd.add_argument("--bundle", help="path to a pre-collected engagement bundle JSON "
                                       "(skip live collection)")
    p_dd.add_argument("--image", action="append", metavar="PATH",
                      help="photo to push through media intelligence (repeatable)")
    p_dd.add_argument("--top", type=int, default=15, help="interactor rows printed")
    p_dd.add_argument("--out", help="output base path (without extension)")
    p_dd.add_argument("--json", action="store_true", help="print full result as JSON")
    p_dd.set_defaults(func=cmd_deep_dive)

    p_deep = sub.add_parser(
        "deepnet",
        help="deep investigation: expand a handle's STRONG ties hop-by-hop into "
             "a relationship graph with clusters/communities (keyless, live)")
    p_deep.add_argument("handle", help="seed handle (HN/Mastodon/Bluesky/Lemmy)")
    p_deep.add_argument("--hops", type=int, default=2, help="expansion depth")
    p_deep.add_argument("--top-per-hop", type=int, default=6,
                        help="strong ties followed per person")
    p_deep.add_argument("--threshold", type=float, default=40.0,
                        help="min relationship score (0-100) to count as strong")
    p_deep.add_argument("--top", type=int, default=40, help="rows printed")
    p_deep.set_defaults(func=cmd_deepnet)

    p_auto = sub.add_parser(
        "autopilot",
        help="auto-pivot a seed into a whole investigation (searches + expands top leads)")
    p_auto.add_argument("type", help="auto/email/username/person/domain/ip/phone/crypto")
    p_auto.add_argument("query")
    p_auto.add_argument("--hops", type=int, default=2, help="max pivot depth")
    p_auto.add_argument("--pivots", type=int, default=8, help="max total expansions")
    p_auto.add_argument("--no-kg", action="store_true",
                        help="don't fold the investigation into the persistent knowledge graph")
    p_auto.set_defaults(func=cmd_autopilot)

    p_analyst = sub.add_parser(
        "analyst",
        help="AI/extractive intelligence brief over a search (local LLM if present, else extractive)")
    p_analyst.add_argument("type", help="auto/email/username/person/domain/ip/phone/crypto/keyword")
    p_analyst.add_argument("query")
    p_analyst.add_argument("--ask", help="ask a question about the target instead of a full brief")
    p_analyst.add_argument("--depth", type=int, default=1, help="pivot depth for the underlying search")
    p_analyst.add_argument("--no-llm", action="store_true", help="force the extractive engine")
    p_analyst.add_argument("--rag", action="store_true",
                           help="with --ask: retrieval-augmented answer cited to the actual findings")
    p_analyst.set_defaults(func=cmd_analyst)

    p_dossier = sub.add_parser(
        "dossier", help="autopilot -> AI brief -> branded PDF + HTML investigation dossier")
    p_dossier.add_argument("type", help="auto/email/username/person/domain/ip/phone/crypto")
    p_dossier.add_argument("query")
    p_dossier.add_argument("--hops", type=int, default=2)
    p_dossier.add_argument("--pivots", type=int, default=8)
    p_dossier.add_argument("--out", help="output base path (without extension)")
    p_dossier.add_argument("--analyst", default="ONIX")
    p_dossier.set_defaults(func=cmd_dossier)

    p_batch = sub.add_parser(
        "batch", help="investigate a file of targets at once; folds them into the knowledge graph")
    p_batch.add_argument("type", help="auto/email/username/person/domain/ip/phone/crypto")
    p_batch.add_argument("file", help="one target per line (or CSV first column); # comments ignored")
    p_batch.add_argument("--hops", type=int, default=1)
    p_batch.add_argument("--pivots", type=int, default=4)
    p_batch.add_argument("--limit", type=int, default=50)
    p_batch.add_argument("--no-kg", action="store_true")
    p_batch.set_defaults(func=cmd_batch)

    p_kg = sub.add_parser(
        "kg", help="persistent cross-investigation knowledge graph (ingest, then query)")
    p_kg.add_argument("action",
                      choices=["ingest", "find", "path", "common", "neighbors", "hubs",
                               "stats", "explain", "export"])
    p_kg.add_argument("a", nargs="?", help="ingest: type · find/neighbors: entity · path/common/explain: entity A")
    p_kg.add_argument("b", nargs="?", help="ingest: query · path/common/explain: entity B")
    p_kg.set_defaults(func=cmd_kg)

    p_mon = sub.add_parser(
        "monitor", help="watch a target and alert on changes between checks")
    p_mon.add_argument("action", choices=["add", "check", "list"])
    p_mon.add_argument("type", nargs="?", help="auto/email/username/person/domain/ip/phone/crypto")
    p_mon.add_argument("query", nargs="?")
    p_mon.set_defaults(func=cmd_monitor)

    p_data = sub.add_parser("data", help="open-data catalog")
    p_data.add_argument("action", choices=["list", "download"])
    p_data.add_argument("id", nargs="?")
    p_data.set_defaults(func=cmd_data)

    p_breach = sub.add_parser("breach", help="local breach index (hash-only)")
    p_breach.add_argument("action", choices=["import", "check", "stats", "email", "username"])
    p_breach.add_argument("target", nargs="?",
                          help="file/folder (import), or identifier (check/email/username)")
    p_breach.add_argument("--name", help="breach label for a single-file import")
    p_breach.add_argument("--column", type=int, help="0-based CSV column of the identifier")
    p_breach.set_defaults(func=cmd_breach)

    sub.add_parser("pipelines", help="list pipeline templates").set_defaults(func=cmd_pipelines)
    sub.add_parser("capabilities", help="layered map of everything wired").set_defaults(func=cmd_capabilities)
    return parser


def main(argv=None) -> int:
    # Make output robust on legacy consoles (e.g. Windows cp1252) so Arabic,
    # dashes and other non-ASCII never crash printing.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
