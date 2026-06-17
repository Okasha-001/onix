"""
ONIX — Analyzer Models
======================

A uniform layer of small, free, open-source analysis "models". Each analyzer
exposes the same interface so the UI, pipelines, and agents can list, check,
and run them the same way:

    analyzer.id          # stable id
    analyzer.task        # what it does
    analyzer.available() # are its (optional) dependencies importable?
    analyzer.analyze(x)  # -> ONIX result dict

Rules every analyzer follows:
  * Free / open-source only, no paid API keys.
  * Heavy dependencies are imported lazily and degrade gracefully — a model
    that is not installed returns a clear "not installed" result; it never
    freezes the app and never fabricates output.
"""
from __future__ import annotations

import importlib.util
from typing import Any


class BaseAnalyzer:
    id: str = ""
    task: str = ""
    name_en: str = ""
    name_ar: str = ""
    requires: tuple[str, ...] = ()          # python modules needed (optional)
    category: str = "analysis"
    # Honest taxonomy: "ml" only for genuinely trained models. Left blank here
    # so the central map in model_kinds.py classifies legacy analyzers; real ML
    # analyzers set kind = "ml" on the class and the registry honours it.
    kind: str = ""

    def available(self) -> bool:
        # Use find_spec so we never import (and pay the cost of loading) heavy
        # libraries like torch just to answer "is it installed?".
        for mod in self.requires:
            try:
                if importlib.util.find_spec(mod) is None:
                    return False
            except Exception:
                return False
        return True

    def analyze(self, payload: Any) -> dict:  # pragma: no cover - interface
        raise NotImplementedError

    # helpers ---------------------------------------------------------------
    def _result(self, title: str, description: str = "", data: dict | None = None,
                status: str = "found") -> dict:
        return {
            "source": f"Model: {self.name_en or self.id}",
            "status": status,
            "title": title,
            "description": description,
            "category": self.category,
            "verification": "analysis",
            "model_id": self.id,
            "raw_data": data or {},
        }

    def _not_installed(self) -> dict:
        hint = ", ".join(self.requires)
        return self._result(
            f"{self.name_en or self.id}: model not installed",
            f"Install (free/OSS) to enable: {hint}. The tool keeps working without it.",
            {"available": False, "requires": list(self.requires)},
            status="unknown",
        )


class AnalyzerRegistry:
    """Discovers and serves all analyzers via a single entry point."""

    _cache: dict[str, BaseAnalyzer] | None = None

    @classmethod
    def _all(cls) -> dict[str, BaseAnalyzer]:
        if cls._cache is None:
            from core.ai.analyzers import (
                text_analyzers, social_analyzers, media_analyzers, osint_analyzers,
                enrichment_analyzers, intel_analyzers, tracker_analyzers,
                forensic_analyzers, decode_analyzers, egypt_analyzers,
                breach_intel_analyzers, credentials_analyzers, relationship_analyzers,
                profile_analyzers, interaction_analyzers, authenticity_analyzers,
                geo_analyzers, infra_analyzers, crypto_analyzers, semantic_analyzers,
                transformer_analyzers, face_analyzers, trained_analyzers,
                comparison_analyzers, social_deep_dive, relationship_intel_analyzers,
                media_intel_analyzers, stylometry_analyzers, landmark_analyzers,
            )
            try:
                from core.ai.analyzers import heavy_analyzers
                heavy = heavy_analyzers.ANALYZERS
            except Exception:
                heavy = []
            instances: dict[str, BaseAnalyzer] = {}
            for mod_analyzers in (
                text_analyzers.ANALYZERS,
                social_analyzers.ANALYZERS,
                media_analyzers.ANALYZERS,
                osint_analyzers.ANALYZERS,
                enrichment_analyzers.ANALYZERS,
                intel_analyzers.ANALYZERS,
                tracker_analyzers.ANALYZERS,
                forensic_analyzers.ANALYZERS,
                decode_analyzers.ANALYZERS,
                egypt_analyzers.ANALYZERS,
                breach_intel_analyzers.ANALYZERS,
                credentials_analyzers.ANALYZERS,
                relationship_analyzers.ANALYZERS,
                profile_analyzers.ANALYZERS,
                interaction_analyzers.ANALYZERS,
                authenticity_analyzers.ANALYZERS,
                geo_analyzers.ANALYZERS,
                infra_analyzers.ANALYZERS,
                crypto_analyzers.ANALYZERS,
                semantic_analyzers.ANALYZERS,
                transformer_analyzers.ANALYZERS,
                face_analyzers.ANALYZERS,
                trained_analyzers.ANALYZERS,
                comparison_analyzers.ANALYZERS,
                social_deep_dive.ANALYZERS,
                relationship_intel_analyzers.ANALYZERS,
                media_intel_analyzers.ANALYZERS,
                stylometry_analyzers.ANALYZERS,
                landmark_analyzers.ANALYZERS,
                heavy,
            ):
                for klass in mod_analyzers:
                    inst = klass()
                    instances[inst.id] = inst
            cls._cache = instances
        return cls._cache

    @classmethod
    def list_models(cls) -> list[dict]:
        from core.ai.analyzers.model_kinds import kind_for

        out = []
        for a in cls._all().values():
            out.append({
                "id": a.id,
                "name": a.name_en,
                "name_ar": a.name_ar,
                "task": a.task,
                "category": a.category,
                "kind": a.kind or kind_for(a.id),
                "available": a.available(),
                "requires": list(a.requires),
            })
        return sorted(out, key=lambda m: (m["task"], m["id"]))

    @classmethod
    def census(cls) -> dict:
        """Honest per-kind census (real AI count vs heuristics/extractors/…)."""
        from core.ai.analyzers.model_kinds import census
        return census(cls.list_models())

    @classmethod
    def get(cls, analyzer_id: str) -> BaseAnalyzer | None:
        return cls._all().get(analyzer_id)

    @classmethod
    def run(cls, analyzer_id: str, payload: Any) -> dict:
        analyzer = cls.get(analyzer_id)
        if not analyzer:
            return {
                "source": "Analyzer Registry", "status": "error",
                "title": f"Unknown analyzer: {analyzer_id}",
            }
        if not analyzer.available():
            return analyzer._not_installed()
        try:
            return analyzer.analyze(payload)
        except Exception as exc:
            return {
                "source": f"Model: {analyzer.name_en or analyzer.id}",
                "status": "error",
                "title": f"{analyzer.id} failed",
                "description": str(exc),
            }
