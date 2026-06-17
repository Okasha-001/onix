"""
ONIX — spam / scam message detector trainer (real text, real labels)
====================================================================

Trains a TF-IDF + LogisticRegression text classifier on the **UCI SMS Spam
Collection** — 5,574 real messages hand-labelled spam/ham (the spam class is
mostly the scam/phishing SMS an investigator actually meets: prize bait,
premium-number lures, "verify your account"…).

Honest contract (same as the other ONIX-trained models):
  * real labelled data only — no synthetic spam;
  * held-out test split, metrics + provenance stored inside the artifact;
  * no artifact → the analyzer refuses to predict.

Unlike the host-feature models this one learns from raw text, so it has its
own train function (TF-IDF needs to be fit inside the pipeline) but shares the
artifact store (``common.save_artifact`` / ``common.load_artifact``).

CLI:  python -m core.cli train spam-text
"""
from __future__ import annotations

import io
import os
import zipfile

from core.ai.training import common

NAME = "spam_text"
ALGORITHM = "TF-IDF (word 1-2gram + char 3-5gram) + LogisticRegression"
DATASET_FILE = "SMS_Spam_Collection.zip"
FEATURE_NAMES = ["tfidf_word_1_2gram", "tfidf_char_3_5gram"]


def load_sms_corpus(dataset_dir: str = "datasets") -> tuple[list[str], list[str]]:
    """(spam_texts, ham_texts) from the bundled UCI zip. Real labels only."""
    fp = os.path.join(dataset_dir, DATASET_FILE)
    if not os.path.isfile(fp):
        raise FileNotFoundError(
            f"{fp} missing — download it first: "
            "python -m core.cli data download sms_spam_collection")
    spam, ham = [], []
    with zipfile.ZipFile(fp) as zf:
        member = next((n for n in zf.namelist()
                       if n.endswith("SMSSpamCollection")), None)
        if not member:
            raise ValueError(f"{fp} does not contain the SMSSpamCollection file")
        with io.TextIOWrapper(zf.open(member), encoding="utf-8",
                              errors="replace") as fh:
            for line in fh:
                label, _, text = line.partition("\t")
                text = text.strip()
                if not text:
                    continue
                if label.strip() == "spam":
                    spam.append(text)
                elif label.strip() == "ham":
                    ham.append(text)
    return spam, ham


def _train_text(positive: list[str], negative: list[str], *, seed: int = 42) -> dict:
    """TF-IDF text pipeline with the same held-out-metrics contract as
    ``common.train_binary`` (which is numeric-feature-only)."""
    if len(positive) < 50 or len(negative) < 50:
        raise ValueError("need at least 50 real samples per class")

    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import (accuracy_score, precision_score, recall_score,
                                 roc_auc_score)
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import FeatureUnion, Pipeline

    X = np.array(positive + negative, dtype=object)
    y = np.array([1] * len(positive) + [0] * len(negative))
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=seed, stratify=y)

    pipeline = Pipeline([
        ("tfidf", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2,
                                     sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                     min_df=2, sublinear_tf=True)),
        ])),
        ("clf", LogisticRegression(max_iter=2000, random_state=seed,
                                   class_weight="balanced")),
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


def train_and_save(dataset_dir: str = "datasets") -> dict:
    spam, ham = load_sms_corpus(dataset_dir)
    bundle = _train_text(spam, ham)
    return common.save_artifact(
        NAME, bundle, feature_names=FEATURE_NAMES, algorithm=ALGORITHM,
        provenance={
            "UCI SMS Spam Collection — spam (real)": len(spam),
            "UCI SMS Spam Collection — ham (real)": len(ham),
        })


def predict(pipeline, text: str) -> float:
    """P(spam/scam) for one message."""
    import numpy as np
    return float(pipeline.predict_proba(np.array([text], dtype=object))[0, 1])
