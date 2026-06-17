"""
ONIX — RAG Investigation Engine (retrieval-augmented answers over findings)
===========================================================================

The AI analyst's ``ask`` grounds its answer in the *aggregated brief* (counts,
identifiers, pivots). This engine goes deeper: it indexes the **actual text of
every collected finding** with local embeddings, retrieves the passages most
relevant to the question, and answers from those passages — with citations to
the exact sources. Free / keyless / offline:

  * Retrieval — sentence-transformer embeddings (``core/ai/semantic_engine``,
    cache-gated, never auto-downloads). If the model is not cached yet it falls
    back to keyword-overlap retrieval, so the feature always works.
  * Generation — local Ollama if reachable (same policy as ``ai_analyst``),
    else an extractive answer assembled from the retrieved passages.

Pure parts (chunking, keyword retrieval, extractive answer) are fully testable
offline; embedding + LLM calls are best-effort.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from core.ai import semantic_engine as se

_WORD = re.compile(r"[a-z0-9]{3,}")
_MAX_CHUNKS = 500
_CHUNK_CHARS = 700


# --------------------------------------------------------------------------- #
# Index
# --------------------------------------------------------------------------- #
@dataclass
class RagIndex:
    chunks: list[dict] = field(default_factory=list)   # {text, source, category}
    matrix: object = None                              # np.ndarray when semantic
    retrieval: str = "keyword"                         # "semantic" | "keyword"


def _chunk_results(results) -> list[dict]:
    """One retrievable passage per confirmed finding (title + description)."""
    chunks: list[dict] = []
    seen: set[str] = set()
    for r in results or []:
        if not isinstance(r, dict) or r.get("status") not in (None, "found"):
            continue
        if r.get("category") in ("auto_summary", "execution_summary"):
            continue
        text = " — ".join(
            s for s in (str(r.get("title", "")).strip(),
                        str(r.get("description", "")).strip()) if s
        )[:_CHUNK_CHARS]
        if len(text) < 8 or text in seen:
            continue
        seen.add(text)
        chunks.append({
            "text": text,
            "source": str(r.get("source", "?")),
            "category": str(r.get("category", "")),
        })
        if len(chunks) >= _MAX_CHUNKS:
            break
    return chunks


def build_index(results) -> RagIndex:
    """Index findings for retrieval — semantic when the embedding model is
    cached, keyword otherwise (always usable)."""
    index = RagIndex(chunks=_chunk_results(results))
    if index.chunks and se.available():
        try:
            index.matrix = se.encode([c["text"] for c in index.chunks])
            index.retrieval = "semantic"
        except Exception:
            index.matrix = None
            index.retrieval = "keyword"
    return index


# --------------------------------------------------------------------------- #
# Retrieval
# --------------------------------------------------------------------------- #
def _keyword_scores(question: str, chunks: list[dict]) -> list[float]:
    q_words = set(_WORD.findall(question.lower()))
    scores = []
    for c in chunks:
        words = set(_WORD.findall(c["text"].lower()))
        scores.append(len(q_words & words) / len(q_words) if q_words else 0.0)
    return scores


def retrieve(index: RagIndex, question: str, top_k: int = 6) -> list[dict]:
    """Passages most relevant to the question, scored 0..1, with sources."""
    if not index.chunks or not question:
        return []
    if index.retrieval == "semantic" and index.matrix is not None:
        q = se.encode([question])[0]
        scores = [float(s) for s in (index.matrix @ q)]
    else:
        scores = _keyword_scores(question, index.chunks)
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
    return [{**index.chunks[i], "score": round(scores[i], 4)}
            for i in order if scores[i] > 0]


# --------------------------------------------------------------------------- #
# Answering
# --------------------------------------------------------------------------- #
def _extractive_answer(question: str, passages: list[dict]) -> str:
    if not passages:
        return (f"Q: {question}\nNo collected finding matches the question — "
                "the investigation data may not cover this.")
    lines = [f"Q: {question}", "", "Grounded in the collected findings:"]
    for i, p in enumerate(passages, 1):
        lines.append(f"  [{i}] ({p['source']}) {p['text'][:220]}")
    return "\n".join(lines)


def _citations(passages: list[dict]) -> list[dict]:
    return [{"n": i, "source": p["source"], "score": p["score"],
             "excerpt": p["text"][:160]} for i, p in enumerate(passages, 1)]


def answer(question: str, results, *, target: str | None = None,
           top_k: int = 6, use_llm: bool = True) -> dict:
    """RAG answer over the findings: retrieve → generate (or extract).

    Returns ``{engine, retrieval, text, citations, question}`` — every answer
    is traceable to the exact source passages it used.
    """
    index = build_index(results)
    passages = retrieve(index, question, top_k=top_k)

    text = None
    engine = "extractive"
    if use_llm and passages:
        from core.intelligence.ai_analyst import _generate
        numbered = "\n".join(f"[{i}] ({p['source']}) {p['text']}"
                             for i, p in enumerate(passages, 1))
        out = _generate(
            "You are an OSINT analyst. Answer the question using ONLY the numbered "
            "evidence passages below. Cite passages like [1]. If the evidence does "
            "not answer it, say so plainly.\n\n"
            + (f"SUBJECT: {target}\n" if target else "")
            + f"EVIDENCE:\n{numbered}\n\nQ: {question}\nA:")
        if out:
            text, engine = out, "ollama"
    if text is None:
        text = _extractive_answer(question, passages)

    return {
        "engine": engine,
        "retrieval": index.retrieval,
        "question": question,
        "text": text,
        "citations": _citations(passages),
        "chunks_indexed": len(index.chunks),
    }
