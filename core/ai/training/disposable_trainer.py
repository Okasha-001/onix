"""
ONIX — disposable-email-domain detector trainer
===============================================

The bundled disposable-domain list catches KNOWN throwaway providers; this
model generalizes to **unseen** ones (new burner services appear daily) from
the *shape* of the domain name. Real labels on both sides:

  * positive — 5.4K real disposable provider domains
    (disposable-email-domains project, bundled in ``datasets/``);
  * negative — Majestic-Million top legitimate sites.

Reuses the host-level features from the URL-risk trainer (same fair
host-vs-host comparison).

CLI:  python -m core.cli train disposable-domain
"""
from __future__ import annotations

import os

from core.ai.training import common
from core.ai.training.url_risk_trainer import (FEATURE_NAMES as _HOST_FEATURES,
                                               extract_features as _host_features,
                                               host_of)

NAME = "disposable_domain"
ALGORITHM = "LogisticRegression (scaled host features + mail-domain vocabulary)"

# Vocabulary that actually distinguishes burner-mail providers
_MAIL_WORDS = ("mail", "post", "inbox", "letter", "mx", "smtp", "email")
_TEMP_WORDS = ("temp", "tmp", "trash", "spam", "fake", "burn", "throw",
               "disposable", "minute", "hour", "guerrilla", "yop", "junk",
               "drop", "dump", "anon", "nada", "mute", "dispos", "wegwerf",
               "jetable", "moakt", "grr", "spambog", "discard")
FEATURE_NAMES = _HOST_FEATURES + ["mail_word_hits", "temp_word_hits",
                                  "mail_and_temp", "num_token"]


def extract_features(domain: str) -> list[float]:
    host = host_of(domain)
    mail_hits = float(sum(w in host for w in _MAIL_WORDS))
    temp_hits = float(sum(w in host for w in _TEMP_WORDS))
    import re
    return _host_features(domain) + [
        mail_hits,
        temp_hits,
        1.0 if (mail_hits and temp_hits) else 0.0,
        1.0 if re.search(r"\d", host.split(".")[0] if host else "") else 0.0,
    ]


def load_disposable_domains(dataset_dir: str = "datasets") -> list[str]:
    import csv
    out: list[str] = []
    fp = os.path.join(dataset_dir, "Disposable_Email_Domains_Real.csv")
    if os.path.isfile(fp):
        with open(fp, encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh):
                d = host_of((row.get("domain") or "").strip())
                if d and "." in d:
                    out.append(d)
    # live list (downloadable via the catalog) adds the newest providers
    fp2 = os.path.join(dataset_dir, "Disposable_Email_Domains_Live.txt")
    if os.path.isfile(fp2):
        with open(fp2, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                d = host_of(line.strip())
                if d and "." in d:
                    out.append(d)
    return list(dict.fromkeys(out))


def load_benign_domains(dataset_dir: str = "datasets", limit: int = 20000) -> list[str]:
    import csv
    import re
    out: dict[str, None] = {}
    fp = os.path.join(dataset_dir, "Majestic_Million.csv")
    if os.path.isfile(fp):
        with open(fp, encoding="utf-8", errors="replace") as fh:
            for row in csv.reader(fh):
                for cell in row:
                    cell = cell.strip().lower()
                    if "." in cell and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", cell):
                        out.setdefault(cell)
                        break
                if len(out) >= limit:
                    break
    return list(out)


# Real, major legitimate mail providers — oversampled in the negative class so
# the model learns that "mail" in a domain is NOT by itself a burner signal
# (an earlier version scored gmail.com 86% disposable because of it).
MAJOR_MAIL_PROVIDERS = [
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com",
    "yahoo.com", "ymail.com", "icloud.com", "me.com", "protonmail.com",
    "proton.me", "zoho.com", "mail.com", "gmx.com", "gmx.de", "web.de",
    "fastmail.com", "tutanota.com", "tuta.io", "aol.com", "mail.ru",
    "yandex.com", "yandex.ru", "qq.com", "163.com", "126.com", "naver.com",
    "rediffmail.com", "seznam.cz", "wp.pl", "o2.pl", "interia.pl", "libero.it",
    "orange.fr", "wanadoo.fr", "free.fr", "t-online.de", "comcast.net",
]


def train_and_save(dataset_dir: str = "datasets") -> dict:
    disposable = load_disposable_domains(dataset_dir)
    benign = load_benign_domains(dataset_dir, limit=max(len(disposable) * 3, 1000))
    overlap = set(disposable) & set(benign)
    benign = [b for b in benign if b not in overlap]
    providers = [p for p in MAJOR_MAIL_PROVIDERS if p not in set(disposable)]
    benign = benign + providers * 40
    bundle = common.train_binary(extract_features, disposable, benign)
    return common.save_artifact(
        NAME, bundle, feature_names=FEATURE_NAMES, algorithm=ALGORITHM,
        provenance={
            "disposable-email-domains project (real)": len(disposable),
            "Majestic Million top sites (real)": len(benign) - len(providers) * 40,
            "major mail providers oversampled x40 (real)": len(providers),
        })
