"""
ONIX — AI Analyst (local, keyless narrative intelligence)
=========================================================

The layer that *reads* everything ONIX collected and talks about it like a human
analyst: it turns a pile of findings + the entity graph into a written
intelligence brief, and answers natural-language questions about the target.

Two engines, picked automatically:

  * **Local LLM** — if a keyless local model is reachable (Ollama on
    ``localhost:11434``), it writes the narrative / answers the question. No API
    keys, fully offline, never auto-downloaded (cache-gated like CLIP). Model via
    ``ONIX_OLLAMA_MODEL`` or the first installed model.
  * **Extractive fallback** — a deterministic, template-based brief assembled
    straight from the structured facts. **Always available**, needs no model, so
    the feature works on any machine with zero setup.

``build_brief`` (the structured digest) and ``_fallback_narrative`` are pure and
fully tested; the LLM call is best-effort and degrades silently.
"""
from __future__ import annotations

import os
import re
from collections import Counter, defaultdict

from core.intelligence.entity_graph import build_entity_graph

_OLLAMA = os.environ.get("ONIX_OLLAMA_HOST", "http://localhost:11434")
_YEAR = re.compile(r"\b(19[7-9]\d|20[0-4]\d)\b")
_RISK_CATS = {"breach", "exposure", "threat", "sanction", "sanctions", "malware"}


# --------------------------------------------------------------------------- #
# Structured brief (pure)
# --------------------------------------------------------------------------- #
def _identifiers_by_type(graph: dict) -> dict:
    out: dict[str, list] = defaultdict(list)
    for n in graph.get("nodes", []):
        nid = n.get("id", "")
        if ":" in nid and not n.get("is_query"):
            t, v = nid.split(":", 1)
            if v not in out[t]:
                out[t].append(v)
    return out


def build_brief(results, *, target=None, search_type=None, graph=None) -> dict:
    """Distill raw results + the entity graph into a structured intelligence brief."""
    results = [r for r in (results or []) if isinstance(r, dict)]
    found = [r for r in results if r.get("status") == "found"
             and r.get("category") not in ("auto_summary", "execution_summary")]
    graph = graph or build_entity_graph(target, search_type, found)
    ids = _identifiers_by_type(graph)

    sources = Counter(str(r.get("source", "?")) for r in found)
    socials = sorted({str(r.get("source", "")) for r in found
                      if str(r.get("category", "")) in ("social", "social_candidate", "account")})

    risky = []
    years: set[str] = set()
    for r in found:
        cat = str(r.get("category", "")).lower()
        blob = (str(r.get("title", "")) + " " + str(r.get("description", ""))).lower()
        if (cat in _RISK_CATS or r.get("breach_found")
                or any(w in blob for w in ("breach", "infostealer", "leaked", "sanction", "malware"))):
            risky.append(str(r.get("title", ""))[:80])
        m = _YEAR.search(str(r.get("title", "")) + " " + str(r.get("description", "")))
        if m:
            years.add(m.group(0))

    st = graph.get("stats", {})
    return {
        "target": target or "",
        "search_type": search_type or "",
        "counts": {
            "results": len(results), "found": len(found), "sources": len(sources),
            "entities": st.get("entities", 0), "relationships": st.get("relationships", 0),
            "clusters": st.get("clusters", 0),
        },
        "top_sources": sources.most_common(8),
        "identifiers": {k: v[:20] for k, v in ids.items()},
        "corroborated": graph.get("corroborated", [])[:10],
        "pivots": graph.get("pivot_priorities", [])[:8],
        "social_platforms": socials,
        "risks": risky[:10],
        "years": sorted(years),
    }


def _fallback_narrative(brief: dict) -> str:
    """Deterministic, readable brief assembled from the structured facts."""
    c = brief["counts"]
    tgt = brief["target"] or "the subject"
    lines = [f"# Intelligence Brief — {tgt}", ""]
    lines.append(
        f"The investigation of {tgt} ({brief['search_type'] or 'mixed'}) drew on "
        f"{c['found']} confirmed finding(s) across {c['sources']} source(s), yielding "
        f"{c['entities']} linked entit(y/ies) and {c['relationships']} relationship(s)."
    )

    ids = brief["identifiers"]
    contact_bits = []
    for label, key in (("email", "email"), ("handle", "handle"), ("domain", "domain"),
                       ("phone", "phone"), ("crypto address", "crypto"), ("IP", "ip")):
        vals = ids.get(key) or []
        if vals:
            contact_bits.append(f"{len(vals)} {label}(s) ({', '.join(vals[:4])}"
                                + ("…" if len(vals) > 4 else "") + ")")
    if contact_bits:
        lines += ["", "**Identifiers & contact surface:** " + "; ".join(contact_bits) + "."]

    if brief["corroborated"]:
        top = ", ".join(f"{ci['entity']} ({ci['source_count']}×)" for ci in brief["corroborated"][:5])
        lines += ["", f"**Corroboration:** {len(brief['corroborated'])} identifier(s) were seen "
                  f"independently across multiple sources — most-confirmed: {top}. These are the "
                  f"highest-confidence anchors for the subject's identity."]

    if brief["social_platforms"]:
        lines += ["", f"**Social footprint:** present on {len(brief['social_platforms'])} platform(s): "
                  f"{', '.join(brief['social_platforms'][:12])}."]

    if brief["risks"]:
        lines += ["", f"**Risk exposure:** {len(brief['risks'])} risk-bearing finding(s) "
                  f"(breach / threat / sanctions), including: " + "; ".join(brief["risks"][:4]) + "."]
    else:
        lines += ["", "**Risk exposure:** no breach/threat/sanctions findings surfaced."]

    if brief["years"]:
        lines += ["", f"**Timeline:** dated activity spans {brief['years'][0]}–{brief['years'][-1]}."]

    if brief["pivots"]:
        nxt = ", ".join(f"{p['entity']} [{p['type']}]" for p in brief["pivots"][:5])
        lines += ["", f"**Recommended next steps:** pivot on the most-connected leads — {nxt}."]

    return "\n".join(lines)


def prompt_context(brief: dict) -> str:
    """Compact factual context fed to the LLM (no instructions, just facts)."""
    c = brief["counts"]
    parts = [f"TARGET: {brief['target']} (type: {brief['search_type']})",
             f"FINDINGS: {c['found']} found / {c['results']} total from {c['sources']} sources; "
             f"{c['entities']} entities, {c['relationships']} links."]
    for k, v in brief["identifiers"].items():
        if v:
            parts.append(f"{k.upper()}S: {', '.join(v[:12])}")
    if brief["corroborated"]:
        parts.append("CORROBORATED: " + ", ".join(
            f"{ci['entity']}({ci['source_count']}x)" for ci in brief["corroborated"]))
    if brief["social_platforms"]:
        parts.append("SOCIAL: " + ", ".join(brief["social_platforms"]))
    if brief["risks"]:
        parts.append("RISKS: " + "; ".join(brief["risks"]))
    if brief["pivots"]:
        parts.append("TOP_PIVOTS: " + ", ".join(f"{p['entity']}[{p['type']}]" for p in brief["pivots"]))
    return "\n".join(parts)


def _fallback_answer(brief: dict, question: str) -> str:
    """Keyword-grounded answer over the brief when no LLM is present."""
    q = (question or "").lower()
    ctx = prompt_context(brief)
    hits = [ln for ln in ctx.splitlines()
            if any(w in ln.lower() for w in re.findall(r"[a-z]{3,}", q))]
    body = "\n".join(hits) if hits else ctx
    return (f"(No local LLM available — answering from the structured brief.)\n"
            f"Q: {question}\n{body}")


# --------------------------------------------------------------------------- #
# Local LLM backend (Ollama, keyless, best-effort)
# --------------------------------------------------------------------------- #
def _ollama_models() -> list[str]:
    try:
        import httpx
        r = httpx.get(f"{_OLLAMA}/api/tags", timeout=2)
        if r.status_code == 200:
            return [m.get("name", "") for m in (r.json().get("models") or []) if m.get("name")]
    except Exception:
        return []
    return []


def _generate(prompt: str, *, timeout: int = 120) -> str | None:
    models = _ollama_models()
    if not models:
        return None
    model = os.environ.get("ONIX_OLLAMA_MODEL") or models[0]
    try:
        import httpx
        r = httpx.post(f"{_OLLAMA}/api/generate",
                       json={"model": model, "prompt": prompt, "stream": False},
                       timeout=timeout)
        if r.status_code == 200:
            return (r.json().get("response") or "").strip() or None
    except Exception:
        return None
    return None


_NARRATIVE_INSTRUCTION = (
    "You are an OSINT analyst. Using ONLY the verified facts below, write a concise, "
    "professional intelligence brief about the subject: who they appear to be, their "
    "identifiers and online footprint, what is corroborated vs single-source, any risk "
    "exposure, and the best next investigative steps. Do not invent facts.\n\nFACTS:\n"
)


def explain_connection(brief: dict) -> dict:
    """Narrate how two entities are connected, grounded in a knowledge-graph
    ``connection_brief``. Uses the local LLM if present, else an extractive
    explanation. Pure of network when no LLM is reachable."""
    frm = brief.get("from")
    to = brief.get("to")
    fname = frm["value"] if isinstance(frm, dict) else str(frm)
    tname = to["value"] if isinstance(to, dict) else str(to)

    if not brief.get("connected"):
        common = brief.get("common_connections") or []
        text = f"No path connects {fname} and {tname} in the knowledge graph yet."
        if common:
            text += " They do share " + ", ".join(c["value"] for c in common[:5]) + "."
        return {"engine": "extractive", "text": text, "brief": brief}

    chain = " -> ".join(f"{p['value']} [{p['type']}]" for p in brief["path"])
    inter = [p["value"] for p in brief.get("intermediaries", [])]
    common = [c["value"] for c in brief.get("common_connections", [])]
    facts = (f"FROM: {fname}\nTO: {tname}\nHOPS: {brief['hops']}\nPATH: {chain}\n"
             f"INTERMEDIARIES: {', '.join(inter) or 'none (direct)'}\n"
             f"SHARED_CONNECTIONS: {', '.join(common) or 'none'}")
    out = _generate("You are a link-analysis assistant. Explain in plain language how the two "
                    "entities are connected, using ONLY these graph facts. Be concise.\n\n" + facts)
    if out:
        return {"engine": "ollama", "text": out, "brief": brief}

    text = f"{fname} connects to {tname} in {brief['hops']} hop(s): {chain}."
    if inter:
        text += " The link runs through " + ", ".join(inter) + "."
    if common:
        text += f" They also share {len(common)} common connection(s): " + ", ".join(common[:5]) + "."
    return {"engine": "extractive", "text": text, "brief": brief}


class AIAnalyst:
    """Narrative intelligence over collected findings (local LLM or extractive)."""

    def available(self) -> bool:
        return bool(_ollama_models())

    def narrative(self, results, *, target=None, search_type=None, graph=None,
                  use_llm: bool = True) -> dict:
        brief = build_brief(results, target=target, search_type=search_type, graph=graph)
        if use_llm:
            out = _generate(_NARRATIVE_INSTRUCTION + prompt_context(brief))
            if out:
                return {"engine": "ollama", "text": out, "brief": brief}
        return {"engine": "extractive", "text": _fallback_narrative(brief), "brief": brief}

    def ask(self, question: str, results, *, target=None, search_type=None,
            graph=None, use_llm: bool = True) -> dict:
        brief = build_brief(results, target=target, search_type=search_type, graph=graph)
        if use_llm:
            out = _generate(
                "You are an OSINT analyst. Answer the question using ONLY these verified "
                f"facts; say what is unknown.\n\nFACTS:\n{prompt_context(brief)}\n\nQ: {question}\nA:")
            if out:
                return {"engine": "ollama", "text": out, "brief": brief}
        return {"engine": "extractive", "text": _fallback_answer(brief, question), "brief": brief}
