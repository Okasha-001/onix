"""
ONIX — Operator-trained AI analyzers (real models, real local training)
=======================================================================

Models in this family are **genuinely trained on real open data, on the
operator's machine** (``python -m core.cli train …``). Honesty policy, same
as the GNN: no trained artifact → no predictions. Every prediction carries
the artifact's own held-out test metrics and data provenance, so the result
can always answer "how good is this model and what was it trained on?".
"""
from __future__ import annotations

from core.ai.analyzers import BaseAnalyzer
from core.ai.training import url_risk_trainer as urt

_cache: dict[str, tuple] = {}


def _artifact(name: str = "url_risk"):
    if name not in _cache:
        if name == "url_risk":
            _cache[name] = urt.load_artifact()
        else:
            from core.ai.training import common
            _cache[name] = common.load_artifact(name)
    return _cache[name]


def reset_cache() -> None:
    """Forget loaded artifacts (used after retraining / in tests)."""
    _cache.clear()


def _untrained(self, train_cmd: str) -> dict:
    return self._result(
        f"{self.name_en}: not trained yet",
        f"Train it locally on real open data: python -m core.cli {train_cmd}",
        {"trained": False, "how_to_train": f"python -m core.cli {train_cmd}"},
        status="unknown",
    )


class URLRiskMLAnalyzer(BaseAnalyzer):
    id = "url_risk_ml"
    task = "url_risk"
    name_en = "URL Risk (trained ML)"
    name_ar = "تقييم خطورة الروابط (نموذج مدرّب)"
    kind = "ml"
    requires = ("sklearn", "numpy")
    category = "risk"

    def analyze(self, payload) -> dict:
        pipeline, meta = _artifact("url_risk")
        if pipeline is None:
            return _untrained(self, "train url-risk")

        urls: list[str] = []
        if isinstance(payload, str):
            urls = [payload]
        elif isinstance(payload, dict):
            v = payload.get("url") or payload.get("urls") or payload.get("query")
            urls = [v] if isinstance(v, str) else list(v or [])
        elif isinstance(payload, list):
            urls = [str(u) for u in payload]
        urls = [u.strip() for u in urls if u and str(u).strip()][:50]
        # honesty guard: only score things that actually resolve to a hostname
        urls = [u for u in urls if "." in urt.host_of(u)]
        if not urls:
            return self._result("No URL/domain to score", "Provide a URL, a domain, "
                                "or {'urls': [...]}.", status="unknown")

        scored = []
        for u in urls:
            p = urt.predict(pipeline, u)
            verdict = "high risk" if p >= 0.8 else "suspicious" if p >= 0.5 else "low risk"
            scored.append({"url": u[:200], "host": urt.host_of(u),
                           "malicious_probability": round(p, 4), "verdict": verdict})
        scored.sort(key=lambda s: -s["malicious_probability"])
        worst = scored[0]
        m = meta.get("metrics", {})
        return self._result(
            f"URL risk: {worst['verdict']} ({worst['malicious_probability']:.0%}) — "
            f"{worst['url'][:60]}",
            f"Scores the hostname (fair host-vs-host training). Trained locally on real "
            f"feeds ({', '.join(meta.get('data_sources', {}))}); "
            f"held-out accuracy {m.get('accuracy')}, AUC {m.get('auc')}.",
            {"scored": scored, "model_meta": {
                "trained_at": meta.get("trained_at"), "metrics": m,
                "counts": meta.get("counts"), "algorithm": meta.get("algorithm")}},
        )


class BotHandleMLAnalyzer(BaseAnalyzer):
    id = "bot_handle_ml"
    task = "identity"
    name_en = "Bot-Style Handle Detector (trained ML)"
    name_ar = "كاشف أسماء المستخدمين الآلية (نموذج مدرّب)"
    kind = "ml"
    requires = ("sklearn", "numpy")
    category = "risk"

    def analyze(self, payload) -> dict:
        pipeline, meta = _artifact("bot_handle")
        if pipeline is None:
            return _untrained(self, "train bot-handle")

        handles: list[str] = []
        if isinstance(payload, str):
            handles = [payload]
        elif isinstance(payload, dict):
            v = payload.get("handle") or payload.get("username") or \
                payload.get("handles") or payload.get("query")
            handles = [v] if isinstance(v, str) else list(v or [])
        elif isinstance(payload, list):
            handles = [str(h) for h in payload]
        handles = [h.strip().lstrip("@") for h in handles if h and str(h).strip()][:100]
        if not handles:
            return self._result("No handle to score",
                                "Provide a username or {'handles': [...]}.",
                                status="unknown")

        from core.ai.training import common
        from core.ai.training.handle_trainer import extract_features
        scored = []
        for h in handles:
            p = common.predict_proba(pipeline, extract_features, h)
            verdict = ("machine-generated pattern" if p >= 0.8
                       else "possibly generated" if p >= 0.5 else "human-looking")
            scored.append({"handle": h[:60], "generated_probability": round(p, 4),
                           "verdict": verdict})
        scored.sort(key=lambda s: -s["generated_probability"])
        top = scored[0]
        m = meta.get("metrics", {})
        return self._result(
            f"Handle pattern: {top['verdict']} ({top['generated_probability']:.0%}) — "
            f"@{top['handle']}",
            "Detects the registration patterns of bot farms (word+digit-tail, random "
            f"alnum, sequential accounts). Held-out accuracy {m.get('accuracy')}, "
            f"AUC {m.get('auc')}. Pattern evidence, not proof of automation.",
            {"scored": scored, "model_meta": {
                "trained_at": meta.get("trained_at"), "metrics": m,
                "counts": meta.get("counts"), "data_sources": meta.get("data_sources")}},
        )


class DisposableDomainMLAnalyzer(BaseAnalyzer):
    id = "disposable_domain_ml"
    task = "email"
    name_en = "Disposable-Domain Detector (trained ML)"
    name_ar = "كاشف نطاقات البريد المؤقت (نموذج مدرّب)"
    kind = "ml"
    requires = ("sklearn", "numpy")
    category = "contact"

    def analyze(self, payload) -> dict:
        pipeline, meta = _artifact("disposable_domain")
        if pipeline is None:
            return _untrained(self, "train disposable-domain")

        values: list[str] = []
        if isinstance(payload, str):
            values = [payload]
        elif isinstance(payload, dict):
            v = payload.get("domain") or payload.get("email") or \
                payload.get("domains") or payload.get("query")
            values = [v] if isinstance(v, str) else list(v or [])
        elif isinstance(payload, list):
            values = [str(v) for v in payload]

        domains = []
        for v in values:
            v = str(v).strip().lower()
            if "@" in v:
                v = v.rsplit("@", 1)[-1]
            h = urt.host_of(v)
            if h and "." in h:
                domains.append(h)
        domains = list(dict.fromkeys(domains))[:50]
        if not domains:
            return self._result("No domain/email to check",
                                "Provide a domain, an email, or {'domains': [...]}.",
                                status="unknown")

        # 3-tier honesty: known disposable list → certain; known major
        # provider → certain legit; ML only for genuinely UNSEEN domains.
        from core.ai.training import common
        from core.ai.training.disposable_trainer import (MAJOR_MAIL_PROVIDERS,
                                                         extract_features,
                                                         load_disposable_domains)
        known = set(load_disposable_domains())
        majors = set(MAJOR_MAIL_PROVIDERS)
        scored = []
        for d in domains:
            if d in known:
                scored.append({"domain": d, "disposable_probability": 1.0,
                               "verdict": "disposable (known provider)",
                               "basis": "list"})
                continue
            if d in majors:
                scored.append({"domain": d, "disposable_probability": 0.0,
                               "verdict": "major mail provider",
                               "basis": "list"})
                continue
            p = common.predict_proba(pipeline, extract_features, d)
            verdict = ("likely disposable" if p >= 0.8
                       else "suspicious" if p >= 0.5 else "looks legitimate")
            scored.append({"domain": d, "disposable_probability": round(p, 4),
                           "verdict": verdict, "basis": "ml (unseen domain)"})
        scored.sort(key=lambda s: -s["disposable_probability"])
        top = scored[0]
        m = meta.get("metrics", {})
        return self._result(
            f"Disposable check: {top['verdict']} ({top['disposable_probability']:.0%}) "
            f"— {top['domain']}",
            "Generalizes beyond the known disposable-provider list to UNSEEN burner "
            f"domains. Held-out accuracy {m.get('accuracy')}, AUC {m.get('auc')}.",
            {"scored": scored, "model_meta": {
                "trained_at": meta.get("trained_at"), "metrics": m,
                "counts": meta.get("counts"), "data_sources": meta.get("data_sources")}},
        )


class SpamTextMLAnalyzer(BaseAnalyzer):
    id = "spam_text_ml"
    task = "text_risk"
    name_en = "Spam / Scam Message Detector (trained ML)"
    name_ar = "كاشف رسائل الاحتيال والسبام (نموذج مدرّب)"
    kind = "ml"
    requires = ("sklearn", "numpy")
    category = "risk"

    def analyze(self, payload) -> dict:
        pipeline, meta = _artifact("spam_text")
        if pipeline is None:
            return _untrained(self, "train spam-text")

        texts: list[str] = []
        if isinstance(payload, str):
            texts = [payload]
        elif isinstance(payload, dict):
            v = payload.get("text") or payload.get("message") or \
                payload.get("texts") or payload.get("query")
            texts = [v] if isinstance(v, str) else list(v or [])
        elif isinstance(payload, list):
            texts = [str(t) for t in payload]
        texts = [t.strip() for t in texts if t and str(t).strip()][:50]
        if not texts:
            return self._result("No message to score",
                                "Provide a message text or {'texts': [...]}.",
                                status="unknown")

        from core.ai.training.spam_text_trainer import predict
        scored = []
        for t in texts:
            p = predict(pipeline, t)
            verdict = ("spam/scam" if p >= 0.8
                       else "suspicious" if p >= 0.5 else "looks legitimate")
            scored.append({"text": t[:160], "spam_probability": round(p, 4),
                           "verdict": verdict})
        scored.sort(key=lambda s: -s["spam_probability"])
        top = scored[0]
        m = meta.get("metrics", {})
        return self._result(
            f"Message risk: {top['verdict']} ({top['spam_probability']:.0%})",
            "Trained locally on the real UCI SMS Spam Collection (5.5K labelled "
            f"messages). Held-out accuracy {m.get('accuracy')}, AUC {m.get('auc')}. "
            "Scores message *style* — investigative lead, not proof.",
            {"scored": scored, "model_meta": {
                "trained_at": meta.get("trained_at"), "metrics": m,
                "counts": meta.get("counts"), "data_sources": meta.get("data_sources")}},
        )


ANALYZERS = [URLRiskMLAnalyzer, BotHandleMLAnalyzer, DisposableDomainMLAnalyzer,
             SpamTextMLAnalyzer]
