"""
ONIX — Semantic AI analyzers (real embedding models)
====================================================

Genuinely-AI analyzers built on local sentence-transformer embeddings
(``core/ai/semantic_engine.py``). These are classified ``kind="ml"`` because
they run a real trained model — unlike the regex/heuristic/graph analyzers.

Free / keyless / offline. Cache-gated: if the embedding model is not yet on
disk, each returns a clear "one-time download needed" result instead of
freezing the app.
"""
from __future__ import annotations

from typing import Any

from core.ai.analyzers import BaseAnalyzer
from core.ai import semantic_engine as se


# ── payload → texts helpers ───────────────────────────────────────────────
_TEXT_KEYS = ("text", "content", "description", "title", "bio", "snippet",
              "body", "summary", "value")


def _texts(payload: Any, unique: bool = True) -> list[str]:
    """Best-effort extraction of analysable strings from ONIX-shaped payloads.

    ``unique=False`` keeps exact repeats (the near-duplicate detector needs to
    see them); other callers collapse duplicates to avoid redundant compute.
    """
    out: list[str] = []

    def add(s: Any) -> None:
        if isinstance(s, str):
            s = s.strip()
            if s:
                out.append(s)

    def walk(obj: Any) -> None:
        if isinstance(obj, str):
            add(obj)
        elif isinstance(obj, dict):
            for key in ("results", "posts", "comments", "texts", "corpus", "items"):
                if key in obj:
                    walk(obj[key])
            picked = [obj[k] for k in _TEXT_KEYS if isinstance(obj.get(k), str)]
            if picked:
                add(" ".join(picked))
        elif isinstance(obj, (list, tuple)):
            for item in obj:
                walk(item)

    walk(payload)
    if not unique:
        return out[:400]
    # de-dup while preserving order, bound the work
    seen, uniq = set(), []
    for t in out:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return uniq[:400]


class _SemanticBase(BaseAnalyzer):
    kind = "ml"
    category = "semantic"
    requires = ("sentence_transformers",)

    def _gate(self) -> dict | None:
        if not se.available():
            cached = se.is_cached()
            return self._result(
                f"{self.name_en}: one-time model download needed",
                f"Free/OSS embedding model '{se.MODEL_NAME}' is not cached yet. "
                "Pre-download it once (no API key) to enable semantic AI.",
                {"available": se.lib_installed(), "cached": cached, "model": se.MODEL_NAME},
                status="unknown",
            )
        return None


class SemanticDedupAnalyzer(_SemanticBase):
    id = "semantic_dedup"
    task = "semantic"
    name_en = "Semantic Near-Duplicate Detector"
    name_ar = "كشف التكرار الدلالي"

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        threshold = 0.85
        if isinstance(payload, dict) and isinstance(payload.get("threshold"), (int, float)):
            threshold = float(payload["threshold"])
        texts = _texts(payload, unique=False)
        if len(texts) < 2:
            return self._result("Not enough text", "Need 2+ texts to compare.",
                                {"count": len(texts)}, status="unknown")
        groups = se.cluster(texts, threshold=threshold)
        dup_groups = [[texts[i] for i in g] for g in groups if len(g) > 1]
        duplicated = sum(len(g) for g in dup_groups)
        ratio = round(duplicated / len(texts), 3)
        return self._result(
            f"{len(dup_groups)} near-duplicate cluster(s); {ratio:.0%} of texts repeated",
            "High repetition can indicate copy-paste campaigns or bot content.",
            {"clusters": dup_groups[:20], "duplicate_ratio": ratio,
             "total_texts": len(texts), "threshold": threshold},
        )


class AuthorshipSimilarityAnalyzer(_SemanticBase):
    id = "authorship_match"
    task = "authorship"
    name_en = "Authorship Similarity (embeddings)"
    name_ar = "تطابق أسلوب الكتابة"

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        a = b = None
        if isinstance(payload, dict):
            a = payload.get("a") or payload.get("group_a") or payload.get("target")
            b = payload.get("b") or payload.get("group_b") or payload.get("candidate")
        ta, tb = _texts(a), _texts(b)
        if not ta or not tb:
            return self._result(
                "Two text sets required",
                "Provide {'a': [...texts...], 'b': [...texts...]} to compare authorship.",
                {"a_count": len(ta), "b_count": len(tb)}, status="unknown")
        score = se.mean_cross_similarity(ta, tb)
        verdict = ("likely same author" if score >= 0.75
                   else "possibly related" if score >= 0.55 else "unlikely same author")
        return self._result(
            f"Authorship similarity {score:.2f} — {verdict}",
            "Mean semantic similarity of writing across the two text sets.",
            {"similarity": round(score, 4), "verdict": verdict,
             "a_count": len(ta), "b_count": len(tb)},
        )


class SemanticSearchAnalyzer(_SemanticBase):
    id = "semantic_search"
    task = "semantic"
    name_en = "Semantic Search"
    name_ar = "بحث دلالي"

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        query, corpus, top_k = "", [], 5
        if isinstance(payload, dict):
            query = str(payload.get("query") or payload.get("q") or "")
            top_k = int(payload.get("top_k") or 5)
            corpus = _texts(payload.get("corpus") or payload.get("results")
                            or payload.get("texts") or payload)
        if not query or not corpus:
            return self._result(
                "Query and corpus required",
                "Provide {'query': '...', 'corpus': [...texts...]}.",
                {"has_query": bool(query), "corpus_size": len(corpus)}, status="unknown")
        hits = se.nearest(query, corpus, top_k=top_k)
        top = "; ".join(f"{h['text'][:50]} ({h['score']})" for h in hits[:3])
        return self._result(
            f"Top semantic matches for '{query[:40]}': {top}",
            "Local embedding similarity ranking (no keyword overlap needed).",
            {"query": query, "results": hits, "corpus_size": len(corpus)},
        )


class SemanticEntityResolutionAnalyzer(_SemanticBase):
    id = "semantic_entity_resolution"
    task = "relationships"
    name_en = "Semantic Entity Resolution"
    name_ar = "توحيد الكيانات دلالياً"

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        entities = []
        if isinstance(payload, dict):
            entities = payload.get("entities") or payload.get("profiles") or []
        if not isinstance(entities, list) or len(entities) < 2:
            return self._result(
                "Two+ entities required",
                "Provide {'entities': [{'id':..., 'bio'|'text':..., 'email'?, 'phone'?}, ...]}.",
                {"count": len(entities) if isinstance(entities, list) else 0},
                status="unknown")

        labels, descriptions = [], []
        for i, ent in enumerate(entities):
            if isinstance(ent, dict):
                labels.append(str(ent.get("id") or ent.get("username") or ent.get("name") or i))
                descriptions.append(" ".join(
                    str(ent.get(k)) for k in ("bio", "description", "text", "name", "username")
                    if ent.get(k)) or labels[-1])
            else:
                labels.append(str(i))
                descriptions.append(str(ent))

        groups = se.cluster(descriptions, threshold=0.78)

        # Strong exact identifiers force a merge regardless of text similarity.
        def ident(i, key):
            e = entities[i]
            return e.get(key) if isinstance(e, dict) else None

        merged = [list(g) for g in groups]
        for key in ("email", "phone"):
            buckets: dict[str, int] = {}
            for gi, g in enumerate(merged):
                for i in g:
                    v = ident(i, key)
                    if v:
                        if v in buckets and buckets[v] != gi:
                            merged[buckets[v]].extend(g)
                            merged[gi] = []
                        else:
                            buckets[v] = gi
        clusters = [[labels[i] for i in g] for g in merged if g]
        linked = [c for c in clusters if len(c) > 1]
        return self._result(
            f"{len(clusters)} resolved identit(ies); {len(linked)} merge group(s)",
            "Identities clustered by semantic bio/text similarity + exact identifiers.",
            {"clusters": clusters, "linked_groups": linked,
             "entities_in": len(entities)},
        )


class RagQAAnalyzer(_SemanticBase):
    id = "rag_qa"
    task = "semantic"
    name_en = "RAG Investigation Q&A"
    name_ar = "سؤال وجواب موثّق بالأدلة"

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        question, results = "", []
        if isinstance(payload, dict):
            question = str(payload.get("question") or payload.get("ask")
                           or payload.get("query") or "")
            results = payload.get("results") or payload.get("findings") or []
        if not question or not isinstance(results, list) or not results:
            return self._result(
                "Question and results required",
                "Provide {'question': '...', 'results': [...findings...]}.",
                {"has_question": bool(question),
                 "results_count": len(results) if isinstance(results, list) else 0},
                status="unknown")
        from core.intelligence.rag_engine import answer
        out = answer(question, results,
                     target=str(payload.get("target") or "") or None)
        cited = len(out["citations"])
        return self._result(
            f"RAG answer ({out['engine']}, {cited} cited passage(s))",
            out["text"][:400],
            out,
        )


ANALYZERS = [
    SemanticDedupAnalyzer,
    AuthorshipSimilarityAnalyzer,
    SemanticSearchAnalyzer,
    SemanticEntityResolutionAnalyzer,
    RagQAAnalyzer,
]
