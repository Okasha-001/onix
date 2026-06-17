"""
ONIX — Transformer AI analyzers (real neural models, cache-gated)
=================================================================

Genuine deep-learning analyzers on HuggingFace ``transformers`` (free / OSS /
offline after a one-time download — no API key):

  * ``transformer_ner``  — BERT named-entity recognition (people / orgs /
    locations) far beyond regex extractors.
  * ``zero_shot_threat`` — NLI zero-shot classification of text into
    OSINT-relevant threat categories, no task-specific training needed.

Cache-gated like CLIP: if the weights are not already on disk, the analyzer
returns a clear "one-time download needed" result instantly — it never
freezes the app downloading hundreds of MB inline. Models are overridable via
``ONIX_NER_MODEL`` / ``ONIX_ZEROSHOT_MODEL``.
"""
from __future__ import annotations

import os
from typing import Any

from core.ai.analyzers import BaseAnalyzer

NER_MODEL = os.environ.get("ONIX_NER_MODEL", "dslim/bert-base-NER")
ZEROSHOT_MODEL = os.environ.get("ONIX_ZEROSHOT_MODEL",
                                "typeform/distilbert-base-uncased-mnli")

THREAT_LABELS = [
    "cybercrime or hacking", "phishing or scam", "malware distribution",
    "data breach or leak", "extremism or radicalization", "disinformation",
    "drugs or contraband trade", "financial fraud",
    "ordinary personal or professional content",
]

_ner_pipe = None
_zs_pipe = None


def _hf_cached(model_name: str) -> bool:
    """True only if the HF weights are already on disk (no download)."""
    home = os.path.expanduser("~")
    hf = os.environ.get("HF_HOME") or os.path.join(home, ".cache", "huggingface")
    return os.path.isdir(os.path.join(hf, "hub", "models--" + model_name.replace("/", "--")))


def _offline_load(loader):
    """Run a model load with HF forced offline, restoring env after."""
    prev = (os.environ.get("HF_HUB_OFFLINE"), os.environ.get("TRANSFORMERS_OFFLINE"))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        return loader()
    finally:
        for key, val in zip(("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"), prev):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val


def _payload_text(payload: Any, limit: int = 4000) -> str:
    if isinstance(payload, str):
        return payload[:limit]
    if isinstance(payload, dict):
        parts = []
        for key in ("text", "content", "description", "title"):
            if isinstance(payload.get(key), str):
                parts.append(payload[key])
        for key in ("texts", "results", "posts", "comments"):
            items = payload.get(key)
            if isinstance(items, list):
                for it in items[:80]:
                    if isinstance(it, str):
                        parts.append(it)
                    elif isinstance(it, dict):
                        parts.append(" ".join(str(it.get(k, "")) for k in
                                              ("title", "description", "text", "content")))
        return " \n".join(p for p in parts if p.strip())[:limit]
    if isinstance(payload, list):
        return " \n".join(str(p) for p in payload[:80])[:limit]
    return str(payload or "")[:limit]


class _TransformerBase(BaseAnalyzer):
    kind = "ml"
    category = "semantic"
    requires = ("transformers", "torch")
    model_name = ""

    def _gate(self) -> dict | None:
        if not _hf_cached(self.model_name):
            return self._result(
                f"{self.name_en}: one-time model download needed",
                f"Free/OSS model '{self.model_name}' is not cached yet. Pre-download "
                "it once (no API key) to enable this neural analyzer offline.",
                {"available": True, "cached": False, "model": self.model_name},
                status="unknown",
            )
        return None


class TransformerNERAnalyzer(_TransformerBase):
    id = "transformer_ner"
    task = "nlp_entities"
    name_en = "Transformer NER (BERT)"
    name_ar = "استخراج الكيانات بالشبكات العصبية"
    model_name = NER_MODEL

    @staticmethod
    def _pipe():
        global _ner_pipe
        if _ner_pipe is None:
            from transformers import pipeline
            _ner_pipe = _offline_load(lambda: pipeline(
                "ner", model=NER_MODEL, aggregation_strategy="simple"))
        return _ner_pipe

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        text = _payload_text(payload)
        if len(text.strip()) < 3:
            return self._result("No text to analyze", "Provide text/results.",
                                status="unknown")
        ents = self._pipe()(text)
        grouped: dict[str, list[dict]] = {"PER": [], "ORG": [], "LOC": [], "MISC": []}
        for e in ents:
            label = str(e.get("entity_group", ""))
            if label in grouped:
                item = {"text": str(e.get("word", "")).strip(),
                        "score": round(float(e.get("score", 0)), 3)}
                if item["text"] and item not in grouped[label]:
                    grouped[label].append(item)
        n = sum(len(v) for v in grouped.values())
        top = ", ".join(f"{i['text']} [{lbl}]" for lbl in ("PER", "ORG", "LOC")
                        for i in grouped[lbl][:3])
        return self._result(
            f"Neural NER: {n} entit(ies) — {top}" if n else "Neural NER: no entities",
            "BERT named-entity recognition (local, offline).",
            {"entities": grouped, "total": n, "model": self.model_name},
        )


class ZeroShotThreatClassifier(_TransformerBase):
    id = "zero_shot_threat"
    task = "risk"
    name_en = "Zero-Shot Threat Classifier"
    name_ar = "تصنيف التهديد بدون تدريب مسبق"
    model_name = ZEROSHOT_MODEL

    @staticmethod
    def _pipe():
        global _zs_pipe
        if _zs_pipe is None:
            from transformers import pipeline
            _zs_pipe = _offline_load(lambda: pipeline(
                "zero-shot-classification", model=ZEROSHOT_MODEL))
        return _zs_pipe

    def analyze(self, payload) -> dict:
        gate = self._gate()
        if gate:
            return gate
        labels = THREAT_LABELS
        if isinstance(payload, dict) and isinstance(payload.get("labels"), list):
            labels = [str(l) for l in payload["labels"]][:15] or THREAT_LABELS
        text = _payload_text(payload, limit=1800)
        if len(text.strip()) < 3:
            return self._result("No text to analyze", "Provide text/results.",
                                status="unknown")
        out = self._pipe()(text, labels, multi_label=True)
        ranked = [{"label": l, "score": round(float(s), 3)}
                  for l, s in zip(out["labels"], out["scores"])]
        top = ranked[0]
        benign = "ordinary personal or professional content"
        threats = [r for r in ranked if r["label"] != benign and r["score"] >= 0.5]
        verdict = (f"threat signals: {', '.join(r['label'] for r in threats[:3])}"
                   if threats else "no strong threat signal")
        return self._result(
            f"Zero-shot classification — {verdict} (top: {top['label']} {top['score']})",
            "NLI zero-shot threat categorization (local, offline).",
            {"ranked": ranked, "threat_hits": threats, "model": self.model_name},
        )


ANALYZERS = [TransformerNERAnalyzer, ZeroShotThreatClassifier]
