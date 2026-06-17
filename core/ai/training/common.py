"""
ONIX — shared training plumbing for small tabular classifiers.

Every ONIX-trained model follows the same honest contract:
  * binary classifier over transparent, named features;
  * held-out test split with metrics stored INSIDE the artifact metadata;
  * data provenance stored alongside (what it was trained on, and when);
  * loaders return (None, None) when untrained — analyzers refuse to guess.
Artifacts live under ``~/.onix/models/<name>.joblib`` + ``<name>_meta.json``.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone


def models_dir() -> str:
    d = os.path.join(os.path.expanduser("~"), ".onix", "models")
    os.makedirs(d, exist_ok=True)
    return d


def artifact_paths(name: str) -> tuple[str, str]:
    return (os.path.join(models_dir(), f"{name}.joblib"),
            os.path.join(models_dir(), f"{name}_meta.json"))


def entropy(s: str) -> float:
    if not s:
        return 0.0
    freq: dict[str, int] = {}
    for ch in s:
        freq[ch] = freq.get(ch, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in freq.values())


def train_binary(features_fn, positive: list[str], negative: list[str],
                 *, seed: int = 42) -> dict:
    """Train LogisticRegression(scaled) on features_fn(sample); label 1=positive.

    Returns {"pipeline", "metrics", "counts"} with held-out-split metrics.
    """
    if len(positive) < 10 or len(negative) < 10:
        raise ValueError("need at least 10 real samples per class")

    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import (accuracy_score, precision_score, recall_score,
                                 roc_auc_score)
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    X = np.array([features_fn(s) for s in positive + negative])
    y = np.array([1] * len(positive) + [0] * len(negative))
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=seed, stratify=y)

    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=2000, random_state=seed)),
    ])
    pipeline.fit(X_tr, y_tr)

    pred = pipeline.predict(X_te)
    proba = pipeline.predict_proba(X_te)[:, 1]
    return {
        "pipeline": pipeline,
        "metrics": {
            "accuracy": round(float(accuracy_score(y_te, pred)), 4),
            "precision": round(float(precision_score(y_te, pred)), 4),
            "recall": round(float(recall_score(y_te, pred)), 4),
            "auc": round(float(roc_auc_score(y_te, proba)), 4),
            "test_samples": int(len(y_te)),
        },
        "counts": {"positive": len(positive), "negative": len(negative)},
    }


def save_artifact(name: str, bundle: dict, *, feature_names: list[str],
                  algorithm: str, provenance: dict, version: str = "1.0",
                  model_file: str | None = None, meta_file: str | None = None) -> dict:
    import joblib
    mf, jf = artifact_paths(name)
    model_file, meta_file = model_file or mf, meta_file or jf
    joblib.dump(bundle["pipeline"], model_file)
    meta = {
        "model": name, "version": version, "algorithm": algorithm,
        "feature_names": feature_names,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metrics": bundle["metrics"], "counts": bundle["counts"],
        "data_sources": provenance,
    }
    with open(meta_file, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
    return meta


def load_artifact(name: str, *, model_file: str | None = None,
                  meta_file: str | None = None):
    """(pipeline, meta) — or (None, None) when the model was never trained."""
    mf, jf = artifact_paths(name)
    model_file, meta_file = model_file or mf, meta_file or jf
    if not (os.path.isfile(model_file) and os.path.isfile(meta_file)):
        return None, None
    try:
        import joblib
        with open(meta_file, encoding="utf-8") as fh:
            meta = json.load(fh)
        return joblib.load(model_file), meta
    except Exception:
        return None, None


def predict_proba(pipeline, features_fn, sample: str) -> float:
    import numpy as np
    return float(pipeline.predict_proba(np.array([features_fn(sample)]))[0, 1])
