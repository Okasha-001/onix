"""
ONIX — URL-risk model trainer (REAL training on REAL data)
===========================================================

Trains a genuine machine-learning classifier that scores how likely a URL /
domain is malicious. Everything is honest and local:

  * **Real labels** — malicious URLs from the bundled URLhaus feed (and, when
    available, the downloadable OpenPhish / Phishing-DB feeds from the open-data
    catalog); benign domains from the Majestic-Million top-sites list.
  * **Real training** — scikit-learn logistic regression over ~25 transparent
    lexical features, with a held-out test split; the artifact stores its own
    test metrics + dataset provenance so the model can always say how good it
    is and what it was trained on.
  * **Local artifact** — saved under ``~/.onix/models/``; the ``url_risk_ml``
    analyzer refuses to predict until a trained artifact exists (no
    random-weight "probabilities", same policy as the GNN).

CLI:  python -m core.cli train url-risk
"""
from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

MODEL_VERSION = "1.0"
_SUSPICIOUS_TLDS = {
    "zip", "mov", "xyz", "top", "club", "work", "click", "link", "gq", "ml",
    "cf", "tk", "buzz", "rest", "fit", "loan", "win", "men", "stream", "icu",
    "wiki", "monkey", "lol", "pw", "su", "cam", "quest", "cyou",
}
_PHISH_WORDS = (
    "login", "verify", "secure", "account", "update", "confirm", "signin",
    "banking", "password", "wallet", "invoice", "payment", "alert", "suspend",
)
# The model scores the HOSTNAME only. Training on full malicious URLs vs bare
# benign domains taught an earlier version "has a path = malicious" (it scored
# github.com/torvalds/linux as 100% malicious). Hosts vs hosts is a fair,
# structurally-identical comparison — so these are all host-level features.
FEATURE_NAMES = [
    "host_length", "num_hyphens", "num_dots", "subdomain_depth",
    "has_ip_host", "suspicious_tld", "phish_word_hits", "host_entropy",
    "digit_ratio", "tld_length", "longest_label", "shortest_label",
    "vowel_ratio", "consonant_run", "brand_with_extra", "label_count_digits",
    "starts_xn", "avg_label_len",
]
_BRANDS = ("paypal", "apple", "microsoft", "google", "amazon", "facebook",
           "instagram", "netflix", "whatsapp", "bank")


def _models_dir() -> str:
    d = os.path.join(os.path.expanduser("~"), ".onix", "models")
    os.makedirs(d, exist_ok=True)
    return d


def model_path() -> str:
    return os.path.join(_models_dir(), "url_risk.joblib")


def meta_path() -> str:
    return os.path.join(_models_dir(), "url_risk_meta.json")


# --------------------------------------------------------------------------- #
# Features (pure)
# --------------------------------------------------------------------------- #
def _entropy(s: str) -> float:
    if not s:
        return 0.0
    freq: dict[str, int] = {}
    for ch in s:
        freq[ch] = freq.get(ch, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in freq.values())


def host_of(url_or_host: str) -> str:
    """Normalize any URL / bare domain to its lowercase hostname."""
    raw = (url_or_host or "").strip()
    if "://" not in raw:
        raw = "http://" + raw
    try:
        return (urlparse(raw).hostname or "").lower().strip(".")
    except Exception:
        return ""


def extract_features(url_or_host: str) -> list[float]:
    """Transparent lexical features for the HOSTNAME of a URL/domain."""
    host = host_of(url_or_host)
    labels = [l for l in host.split(".") if l]
    tld = labels[-1] if labels else ""
    core_labels = labels[:-1] if len(labels) > 1 else labels
    joined = "".join(core_labels)
    vowels = sum(c in "aeiou" for c in joined)
    runs = re.findall(r"[bcdfghjklmnpqrstvwxz]+", joined)
    brand_extra = any(b in host and not host.startswith(b + ".")
                      and host != b + "." + tld for b in _BRANDS)

    return [
        float(len(host)),
        float(host.count("-")),
        float(host.count(".")),
        float(max(len(labels) - 2, 0)),
        1.0 if re.fullmatch(r"[0-9.]+", host or "x") else 0.0,
        1.0 if tld in _SUSPICIOUS_TLDS else 0.0,
        float(sum(w in host for w in _PHISH_WORDS)),
        _entropy(host),
        sum(c.isdigit() for c in host) / max(len(host), 1),
        float(len(tld)),
        float(max((len(l) for l in labels), default=0)),
        float(min((len(l) for l in labels), default=0)),
        vowels / max(len(joined), 1),
        float(max((len(r) for r in runs), default=0)),
        1.0 if brand_extra else 0.0,
        float(sum(any(c.isdigit() for c in l) for l in labels)),
        1.0 if host.startswith("xn--") else 0.0,
        (sum(len(l) for l in labels) / max(len(labels), 1)),
    ]


# --------------------------------------------------------------------------- #
# Real-data gathering (bundled + catalog feeds)
# --------------------------------------------------------------------------- #
def gather_training_data(dataset_dir: str = "datasets",
                         max_per_class: int = 20000) -> tuple[list[str], list[str], dict]:
    """Collect (malicious_hosts, benign_hosts, provenance) from real open data.

    Both classes are deduped to unique HOSTNAMES — URL feeds repeat the same
    host hundreds of times, and letting one host land in both the train and
    test split would fake the metrics.
    """
    malicious: dict[str, None] = {}
    provenance: dict[str, int] = {}

    bundled = os.path.join(dataset_dir, "URLhaus_Malicious_URLs_Real.csv")
    if os.path.isfile(bundled):
        import csv
        with open(bundled, encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh):
                h = host_of((row.get("url") or "").strip())
                if h and "." in h:
                    malicious.setdefault(h)
        provenance["URLhaus (bundled)"] = len(malicious)

    for fname, key in (("URLhaus_Recent.csv", "URLhaus (recent feed)"),
                       ("OpenPhish_Feed.txt", "OpenPhish feed"),
                       ("Phishing_DB_Active.txt", "Phishing.Database active")):
        fp = os.path.join(dataset_dir, fname)
        if not os.path.isfile(fp):
            continue
        before = len(malicious)
        with open(fp, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = re.search(r"https?://\S+", line.strip().strip('",'))
                if m:
                    h = host_of(m.group(0))
                    if h and "." in h:
                        malicious.setdefault(h)
        provenance[key] = len(malicious) - before

    benign: dict[str, None] = {}
    fp = os.path.join(dataset_dir, "Majestic_Million.csv")
    if os.path.isfile(fp):
        import csv
        with open(fp, encoding="utf-8", errors="replace") as fh:
            for row in csv.reader(fh):
                # majestic: rank,tld_rank,domain,...
                for cell in row:
                    cell = cell.strip().lower()
                    if "." in cell and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", cell):
                        benign.setdefault(cell)
                        break
                if len(benign) >= max_per_class:
                    break
        provenance["Majestic Million top sites"] = len(benign)

    # a malicious host that is ALSO a top site is compromised-benign noise —
    # drop the overlap from the malicious side
    overlap = set(malicious) & set(benign)
    for h in overlap:
        malicious.pop(h, None)

    return (list(malicious)[:max_per_class], list(benign)[:max_per_class], provenance)


# --------------------------------------------------------------------------- #
# Training (real scikit-learn, held-out metrics)
# --------------------------------------------------------------------------- #
def train(malicious: list[str], benign: list[str], *, seed: int = 42) -> dict:
    """Train + evaluate on a held-out split. Returns {pipeline, metrics, counts}."""
    if len(malicious) < 10 or len(benign) < 10:
        raise ValueError("need at least 10 samples per class of real data")

    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    X = np.array([extract_features(u) for u in malicious + benign])
    y = np.array([1] * len(malicious) + [0] * len(benign))
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=seed, stratify=y)

    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=2000, random_state=seed)),
    ])
    pipeline.fit(X_tr, y_tr)

    pred = pipeline.predict(X_te)
    proba = pipeline.predict_proba(X_te)[:, 1]
    metrics = {
        "accuracy": round(float(accuracy_score(y_te, pred)), 4),
        "precision": round(float(precision_score(y_te, pred)), 4),
        "recall": round(float(recall_score(y_te, pred)), 4),
        "auc": round(float(roc_auc_score(y_te, proba)), 4),
        "test_samples": int(len(y_te)),
    }
    return {"pipeline": pipeline, "metrics": metrics,
            "counts": {"malicious": len(malicious), "benign": len(benign)}}


def save_artifact(bundle: dict, provenance: dict, *,
                  model_file: str | None = None, meta_file: str | None = None) -> dict:
    import joblib
    model_file = model_file or model_path()
    meta_file = meta_file or meta_path()
    joblib.dump(bundle["pipeline"], model_file)
    meta = {
        "model": "url_risk_ml",
        "version": MODEL_VERSION,
        "algorithm": "LogisticRegression (scaled lexical features)",
        "feature_names": FEATURE_NAMES,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metrics": bundle["metrics"],
        "counts": bundle["counts"],
        "data_sources": provenance,
    }
    with open(meta_file, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
    return meta


def load_artifact(model_file: str | None = None, meta_file: str | None = None):
    """(pipeline, meta) or (None, None) when not trained yet."""
    model_file = model_file or model_path()
    meta_file = meta_file or meta_path()
    if not (os.path.isfile(model_file) and os.path.isfile(meta_file)):
        return None, None
    try:
        import joblib
        with open(meta_file, encoding="utf-8") as fh:
            meta = json.load(fh)
        return joblib.load(model_file), meta
    except Exception:
        return None, None


def train_and_save(dataset_dir: str = "datasets") -> dict:
    """Full pipeline: real data → train → evaluate → persist. Returns meta."""
    malicious, benign, provenance = gather_training_data(dataset_dir)
    bundle = train(malicious, benign)
    return save_artifact(bundle, provenance)


def predict(pipeline, url: str) -> float:
    """Malicious probability 0..1 for one URL/domain."""
    import numpy as np
    return float(pipeline.predict_proba(np.array([extract_features(url)]))[0, 1])
