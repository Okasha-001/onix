"""
ONIX — bot-style handle detector trainer
========================================

Trains a classifier that scores how *machine-generated* a username looks
(``name84920``, ``xk7q2mzr``, ``sarah_smith_19284`` …) — the registration
pattern of bot farms and sockpuppet batches.

Honesty note on labels:
  * **Human class — real data**: 50K real-world usernames (SecLists
    xato-net corpus, bundled in ``datasets/``).
  * **Bot class — documented generator**: bot handles ARE programmatic
    patterns, so the positive class is produced by a seeded generator that
    implements the well-known registration patterns (word+digit-tail, random
    alphanumeric, name_name_digits, keyboard walks). The artifact metadata
    declares this openly — the model detects "machine-generated pattern",
    it does NOT claim knowledge of actual bot accounts.

CLI:  python -m core.cli train bot-handle
"""
from __future__ import annotations

import os
import random
import re

from core.ai.training import common

NAME = "bot_handle"
ALGORITHM = "LogisticRegression (scaled handle-shape features)"
FEATURE_NAMES = [
    "length", "digit_ratio", "trailing_digits", "digit_blocks", "entropy",
    "vowel_ratio", "max_consonant_run", "separator_count", "repeat_run",
    "year_suffix", "leet_chars", "alpha_blocks", "starts_digit",
    "entropy_per_char", "unique_ratio",
]

_VOWELS = set("aeiou")
_LEET = set("0134578")


def extract_features(handle: str) -> list[float]:
    h = (handle or "").strip().lower()
    n = max(len(h), 1)
    alpha = "".join(c for c in h if c.isalpha())
    digits = sum(c.isdigit() for c in h)
    m = re.search(r"(\d+)$", h)
    trailing = len(m.group(1)) if m else 0
    runs = re.findall(r"[bcdfghjklmnpqrstvwxz]+", alpha)
    repeat = max((len(r.group(0)) for r in re.finditer(r"(.)\1+", h)), default=1)
    ent = common.entropy(h)

    return [
        float(len(h)),
        digits / n,
        float(trailing),
        float(len(re.findall(r"\d+", h))),
        ent,
        (sum(c in _VOWELS for c in alpha) / max(len(alpha), 1)),
        float(max((len(r) for r in runs), default=0)),
        float(sum(c in "._-" for c in h)),
        float(repeat),
        1.0 if re.search(r"(19[5-9]\d|20[0-4]\d)$", h) else 0.0,
        float(sum(c in _LEET for c in h)),
        float(len(re.findall(r"[a-z]+", h))),
        1.0 if h[:1].isdigit() else 0.0,
        ent / n,
        len(set(h)) / n,
    ]


# --------------------------------------------------------------------------- #
# Bot-pattern generator (the documented positive class)
# --------------------------------------------------------------------------- #
_WORDS = ("alex", "sara", "mike", "anna", "john", "nour", "omar", "lisa",
          "dave", "emma", "mark", "user", "real", "official", "its", "the",
          "crypto", "news", "fan", "shop", "store", "team", "global")


def generate_bot_handles(n: int, seed: int = 7) -> list[str]:
    rng = random.Random(seed)
    out: list[str] = []
    while len(out) < n:
        kind = rng.randrange(5)
        if kind == 0:      # word + long digit tail: sara84920134
            out.append(rng.choice(_WORDS) + str(rng.randrange(10**4, 10**9)))
        elif kind == 1:    # pure random alnum: xk7q2mzr4t
            out.append("".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789")
                               for _ in range(rng.randrange(8, 14))))
        elif kind == 2:    # word_word_digits: sara_mike_2841
            out.append(f"{rng.choice(_WORDS)}_{rng.choice(_WORDS)}_{rng.randrange(100, 99999)}")
        elif kind == 3:    # sequential farm: user04821
            out.append(f"{rng.choice(('user','account','member','profile'))}"
                       f"{rng.randrange(10, 10**6):05d}")
        else:              # word + year + digits: emma2019_847
            out.append(f"{rng.choice(_WORDS)}{rng.randrange(2008, 2026)}_{rng.randrange(10, 999)}")
    return out


def load_real_usernames(dataset_dir: str = "datasets",
                        limit: int = 20000) -> list[str]:
    """Real human-chosen handles from the bundled SecLists corpus."""
    import csv
    fp = os.path.join(dataset_dir, "SecLists_Real_Usernames.csv")
    out: list[str] = []
    if os.path.isfile(fp):
        with open(fp, encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh):
                u = (row.get("username") or "").strip()
                if 2 <= len(u) <= 39:
                    out.append(u)
                if len(out) >= limit:
                    break
    return out


def train_and_save(dataset_dir: str = "datasets") -> dict:
    humans = load_real_usernames(dataset_dir)
    bots = generate_bot_handles(len(humans) or 20000)
    bundle = common.train_binary(extract_features, bots, humans)
    return common.save_artifact(
        NAME, bundle, feature_names=FEATURE_NAMES, algorithm=ALGORITHM,
        provenance={
            "human handles (real): SecLists xato-net corpus": len(humans),
            "bot-pattern handles (documented seeded generator)": len(bots),
        })
