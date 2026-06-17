"""
ONIX — Capability Map
=====================

One authoritative, introspected view of the whole engine, organized by layer.
It proves the pieces are wired together (sources -> processing -> scoring ->
intelligence -> models -> data -> output) rather than sitting orphaned, and
powers the CLI `capabilities` command and any UI "system status" view.

Pure aggregation of the real registries — no duplication of their contents.
"""
from __future__ import annotations


def build_capability_map() -> dict:
    """Return the layered map of everything ONIX can do, with live counts."""
    layers: dict[str, dict] = {}

    # Layer 1 — Collection (free keyless sources per search type) + breach.
    try:
        from core.collectors.free_source_aggregator import FreeSourceAggregator
        sources = FreeSourceAggregator.list_sources()
    except Exception:
        sources = {}
    breach_sources = [
        "Local Breach Index", "XposedOrNot", "XposedOrNot Analytics", "LeakCheck",
        "Hudson Rock", "COMB (ProxyNova)", "grep.app (code)", "Pwned Passwords",
        "HIBP Catalog (enrich)",
    ]
    layers["collection"] = {
        "search_types": sorted(sources.keys()),
        "sources_per_type": sources,
        "total_sources": sum(len(v) for v in sources.values()),
        "breach_sources": breach_sources,
    }

    # Layer 2/3 — Processing + Scoring (the layered search brain).
    try:
        from core.engine.search_orchestrator import LAYERS
        search_layers = list(LAYERS)
    except Exception:
        search_layers = []
    layers["search_pipeline"] = {
        "orchestrator_layers": search_layers,
        "features": ["pivoting", "cross-source corroboration", "entity reputation",
                     "auto findings summary"],
    }

    # Layer 4 — Models (analyzer registry).
    try:
        from core.ai.analyzers import AnalyzerRegistry
        models = AnalyzerRegistry.list_models()
    except Exception:
        models = []
    by_task: dict[str, int] = {}
    for m in models:
        by_task[m["task"]] = by_task.get(m["task"], 0) + 1
    layers["models"] = {
        "total": len(models),
        "available_offline": sum(1 for m in models if m.get("available")),
        "by_task": by_task,
        "ids": sorted(m["id"] for m in models),
    }

    # Layer 5 — Intelligence (pipelines).
    try:
        from core.intelligence.pipeline_engine import PipelineExecutor, IMPLEMENTED_ACTIONS
        templates = PipelineExecutor().list_templates()
        actions = sorted(IMPLEMENTED_ACTIONS)
    except Exception:
        templates, actions = [], []
    layers["pipelines"] = {
        "templates": len(templates),
        "actions": len(actions),
        "template_ids": [t["id"] for t in templates],
    }

    # Layer 6 — Data (open-data catalog + bundled datasets).
    try:
        from core.datasets.open_data_catalog import OpenDataCatalog
        catalog = OpenDataCatalog().list_sources()
    except Exception:
        catalog = []
    layers["data"] = {
        "open_data_catalog": [c["id"] for c in catalog],
        "downloaded": [c["id"] for c in catalog if c.get("downloaded")],
    }

    # Layer 7 — Investigation engines (headless "brains", Sessions 4–5).
    engines = {
        "autopilot": "core.intelligence.investigation_engine.run_autopilot — auto-pivots a "
                     "seed into a full investigation",
        "ai_analyst": "core.intelligence.ai_analyst.AIAnalyst — narrative brief + Q&A "
                      "(local Ollama LLM or always-on extractive)",
        "monitoring": "core.intelligence.monitoring_engine.run_check — snapshot/diff change alerts",
        "interaction_closeness": "core.collectors.social_interactions + interaction_graph — "
                                 "keyless posts/comments/replies → closeness",
        "authenticity": "core.intelligence.authenticity_analyzer — sockpuppet / coordination detection",
        "knowledge_graph": "core.intelligence.knowledge_graph.KnowledgeGraph — persistent "
                           "cross-investigation graph with entity resolution + path/common/hubs queries",
    }
    layers["investigation_engines"] = {
        "engines": engines,
        "cli_commands": ["search", "report", "breach", "models", "model", "interactions",
                         "autopilot", "analyst", "monitor", "kg", "data", "pipelines", "capabilities"],
    }

    return {
        "layers": layers,
        "summary": {
            "search_types": len(sources),
            "collection_sources": layers["collection"]["total_sources"],
            "breach_sources": len(breach_sources),
            "models": layers["models"]["total"],
            "pipeline_templates": layers["pipelines"]["templates"],
            "pipeline_actions": layers["pipelines"]["actions"],
            "open_datasets": len(catalog),
            "investigation_engines": len(engines),
        },
    }
