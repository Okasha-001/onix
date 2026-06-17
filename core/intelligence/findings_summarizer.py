"""
ONIX — Auto Findings Summarizer
===============================

Runs at the end of a search over everything that was found and produces a short
"what the whole search adds up to" digest — without the investigator pressing
anything. It reuses the analyzer models:

  * Correlation Linker — identifiers (emails / @handles) that appear across two
    or more distinct sources (likely the same entity).
  * Contact / crypto mining — every unique email, phone, national ID and crypto
    address surfaced anywhere in the results.

Pure function (no I/O), so it is trivially testable; the search worker calls it
during finalize and emits the digest items.
"""
from __future__ import annotations

from core.ai.analyzers import AnalyzerRegistry


def _digest(title: str, description: str, data: dict) -> dict:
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


def summarize_findings(results: list[dict], query: str | None = None,
                       search_type: str | None = None, max_results: int = 1000) -> list[dict]:
    """Return 0..N digest result dicts summarizing a search's findings.

    ``query``/``search_type`` are optional; when supplied they let the entity
    link-graph anchor on the search target. Kept optional for backward-compat."""
    found = [
        r for r in (results or [])
        if isinstance(r, dict)
        and r.get("status") == "found"
        and r.get("category") not in ("execution_summary", "auto_summary")
    ][:max_results]
    if not found:
        return []

    out: list[dict] = []

    # 1) Cross-source correlation
    corr = AnalyzerRegistry.run("correlation_linker", {"results": found})
    links = corr.get("raw_data", {}).get("links", []) if isinstance(corr, dict) else []
    if links:
        top = ", ".join(f"{l['identifier']} ({l['source_count']}x)" for l in links[:5])
        out.append(_digest(
            f"{len(links)} identifier(s) corroborated across multiple sources",
            f"Most-corroborated: {top}",
            {"links": links},
        ))

    # 2) All unique identifiers mined across the whole search
    blob = " ".join(
        str(r.get(k, "")) for r in found for k in ("title", "description", "value", "url")
    )
    contacts = AnalyzerRegistry.run("contact_miner", blob)
    ids = contacts.get("raw_data", {}).get("identifiers", {}) if isinstance(contacts, dict) else {}
    ids = {k: sorted(set(v)) for k, v in ids.items() if v}
    if ids:
        parts = " | ".join(f"{k}: {len(v)}" for k, v in ids.items())
        out.append(_digest(
            f"Identifiers discovered across the search ({parts})",
            "; ".join(f"{k}: {', '.join(v[:8])}" for k, v in ids.items()),
            {"identifiers": ids},
        ))

    # 3) Crypto addresses anywhere in the results
    crypto = AnalyzerRegistry.run("crypto_addresses", blob)
    cdata = crypto.get("raw_data", {}) if isinstance(crypto, dict) else {}
    total_crypto = sum(len(v) for v in cdata.values()) if cdata else 0
    if total_crypto:
        out.append(_digest(
            f"{total_crypto} crypto address(es) found in results",
            f"BTC: {len(cdata.get('bitcoin', []))} | ETH: {len(cdata.get('ethereum', []))} "
            f"| TRON: {len(cdata.get('tron', []))}",
            {"crypto": cdata},
        ))

    # 4) Entity link graph — relationships, clusters and pivot priorities.
    try:
        from core.intelligence.entity_graph import build_entity_graph, graph_digest
        out.extend(graph_digest(build_entity_graph(query, search_type, found)))
    except Exception:
        pass

    # 5) Key analysis models surfaced automatically (so the tool is never "muted"):
    #    target risk, PII exposure, a synthesized persona and next-step tradecraft.
    #    Wrapped as auto-summary digests so the Models layer feeds the search output.
    try:
        mp = {"results": found, "target": query or "", "query": query or ""}
        # the trained URL-risk model only makes sense for host-shaped targets
        extra = ("url_risk_ml",) if search_type in ("domain", "url") else ()
        for mid in ("target_risk_score", "pii_exposure", "persona_dossier",
                    "investigation_checklist", "infra_summary", "geo_summary",
                    "crypto_summary", "contradiction_detector") + extra:
            try:
                m = AnalyzerRegistry.run(mid, mp)
                if isinstance(m, dict) and m.get("status") == "found" and m.get("title"):
                    data = {"model": mid}
                    data.update(m.get("raw_data") or {})
                    out.append(_digest(m["title"], m.get("description", ""), data))
            except Exception:
                pass
    except Exception:
        pass

    return out
