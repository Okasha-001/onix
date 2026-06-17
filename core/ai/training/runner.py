"""
ONIX — one entry point for local model training (used by CLI *and* GUI)
=======================================================================

``train_model("spam-text")`` downloads the real open datasets the trainer
needs (via the open-data catalog), trains, saves the artifact under
``~/.onix/models`` and returns the artifact metadata. The GUI calls this on a
background thread so the operator never has to type a CLI command; the CLI
``train`` command is a thin wrapper around the same function.
"""
from __future__ import annotations

import importlib
from typing import Callable

# trainable key -> (trainer module, datasets to fetch, analyzer id)
TRAINABLE: dict[str, tuple[str, tuple[str, ...], str]] = {
    "url-risk": ("core.ai.training.url_risk_trainer",
                 ("urlhaus_recent", "openphish_feed", "majestic_million"),
                 "url_risk_ml"),
    "bot-handle": ("core.ai.training.handle_trainer", (), "bot_handle_ml"),
    "disposable-domain": ("core.ai.training.disposable_trainer",
                          ("disposable_email_domains", "majestic_million"),
                          "disposable_domain_ml"),
    "spam-text": ("core.ai.training.spam_text_trainer",
                  ("sms_spam_collection",), "spam_text_ml"),
}

# analyzer id -> trainable key (what the GUI knows the model as)
KEY_FOR_ANALYZER = {aid: key for key, (_, _, aid) in TRAINABLE.items()}


def train_model(key: str, *, download: bool = True,
                log: Callable[[str], None] = print) -> dict:
    """Fetch datasets (optional) → train → save. Returns the artifact meta.

    Raises ``KeyError`` for an unknown key and ``ValueError`` when there is
    not enough real data to train honestly.
    """
    mod_path, feeds, _aid = TRAINABLE[key]

    if download and feeds:
        from core.datasets.open_data_catalog import OpenDataCatalog
        cat = OpenDataCatalog()
        for ds in feeds:
            try:
                log(f"fetching dataset: {ds} …")
                cat.download(ds)
            except Exception as exc:
                log(f"  skipped {ds}: {exc}")

    trainer = importlib.import_module(mod_path)
    log("gathering real samples + training (held-out evaluation) …")
    meta = trainer.train_and_save()

    from core.ai.analyzers import trained_analyzers
    trained_analyzers.reset_cache()

    m = meta["metrics"]
    log(f"{meta['model']} trained — accuracy {m['accuracy']}, AUC {m['auc']} "
        f"on {m['test_samples']} held-out samples")
    return meta
