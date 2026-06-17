"""
ONIX — Stylometry / Authorship analyzers
========================================

Two forensic-linguistics models built on ``core.intelligence.stylometry_fingerprint``:

* ``writing_fingerprint`` — feed many texts by one author → a writing-style
  fingerprint + the recurring **Arabic orthographic-error signature** (drops
  hamza, writes ى as ي, elongation, Arabizi). Statistical/rule-based → kind
  ``heuristic`` (honest: not a trained neural net).

* ``authorship_closest`` — a target's texts + N candidates' texts → which
  candidate the target writes most like. Uses real MiniLM embeddings when the
  model is on disk (kind ``ml``), blended with stylometry + the Arabic signature;
  degrades to stylometry alone when embeddings aren't available.

Everything is counted from the supplied text — never fabricated.
"""
from __future__ import annotations

from typing import Any

from core.ai.analyzers import BaseAnalyzer
from core.intelligence.stylometry_fingerprint import build_fingerprint, closest_author

_PLACEHOLDERS = {"", "test", "example", "demo", "sample"}


def _as_texts(payload: Any) -> list[str]:
    """Many texts from: a list of strings, a newline string, or {texts:[...]}."""
    if isinstance(payload, str):
        return [l.strip() for l in payload.splitlines() if l.strip()]
    if isinstance(payload, list):
        return [str(x).strip() for x in payload if str(x).strip()]
    if isinstance(payload, dict):
        for k in ("texts", "posts", "value", "corpus", "lines"):
            v = payload.get(k)
            if isinstance(v, list):
                return [str(x).strip() for x in v if str(x).strip()]
            if isinstance(v, str):
                return [l.strip() for l in v.splitlines() if l.strip()]
    return []


class WritingFingerprint(BaseAnalyzer):
    id = "writing_fingerprint"
    task = "authorship"
    name_en = "Writing-Style Fingerprint"
    name_ar = "بصمة الكتابة والأخطاء اللغوية"
    category = "relationships"
    kind = "heuristic"

    def analyze(self, payload: Any) -> dict:
        texts = _as_texts(payload)
        if len(texts) == 1 and texts[0].lower() in _PLACEHOLDERS:
            texts = []
        if not texts:
            return self._result(
                "Writing fingerprint",
                "Paste several texts/posts by ONE author (one per line) — the more "
                "text, the sharper the fingerprint.",
                {"texts": 0}, status="unknown")
        fp = build_fingerprint(texts)
        sig = fp.get("arabic_signature", {})
        lines = [fp["fingerprint"]]
        if sig.get("signature"):
            lines.append("Recurring Arabic errors (a personal signature): "
                         + "; ".join(sig["signature"]))
        if fp.get("top_vocab"):
            lines.append("Signature vocabulary: " + ", ".join(fp["top_vocab"]))
        return self._result(
            f"Fingerprint over {fp['texts']} text(s) · {fp['total_words']} words",
            "\n".join(lines), fp, status="found")


class AuthorshipClosest(BaseAnalyzer):
    id = "authorship_closest"
    task = "authorship"
    name_en = "Closest Author (target vs candidates)"
    name_ar = "التارجت أقرب لمين"
    category = "relationships"
    kind = "ml"   # MiniLM embeddings when cached; stylometry fallback otherwise

    def analyze(self, payload: Any) -> dict:
        target, candidates = self._parse(payload)
        if not target or len(candidates) < 2:
            return self._result(
                "Closest-author attribution",
                "Provide JSON: {\"target\": [texts…], \"candidates\": "
                "{\"Person A\": [texts…], \"Person B\": [texts…], …}} — the target's "
                "writing is matched against each candidate.",
                {"need": "target + at least 2 candidates"}, status="unknown")
        res = closest_author(target, candidates)
        best = res.get("closest")
        if not best:
            return self._result("Closest-author attribution",
                                "Candidates had no usable text.", res, status="unknown")
        engine = "MiniLM embeddings + stylometry" if res.get("semantic_used") else "stylometry"
        rank = " > ".join(f"{r['author']} {r['score']}%" for r in res["ranking"])
        margin = f" (margin {res['margin']}%)" if res.get("margin") is not None else ""
        return self._result(
            f"Target writes most like '{best['author']}' — {best['score']}%{margin}",
            f"Ranking: {rank}\nSignal: {engine}.",
            res, status="found")

    @staticmethod
    def _parse(payload: Any):
        target: list[str] = []
        candidates: dict[str, list[str]] = {}
        if isinstance(payload, dict):
            t = payload.get("target")
            target = _as_texts(t) if t is not None else []
            cands = payload.get("candidates")
            if isinstance(cands, dict):
                for name, texts in cands.items():
                    ct = _as_texts(texts)
                    if ct:
                        candidates[str(name)] = ct
        return target, candidates


ANALYZERS = [WritingFingerprint, AuthorshipClosest]
