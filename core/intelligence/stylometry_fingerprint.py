"""
ONIX — Writing-Style Fingerprint & Arabic Orthographic-Error Signature
======================================================================

Forensic-linguistics, local-only and keyless. Feed a lot of text (posts/
messages) by one author and ONIX derives:

  * a **style fingerprint** — average word/sentence length, lexical diversity,
    punctuation + emoji rhythm, top vocabulary (built on ``StylometryEngine``);
  * an **Arabic orthographic-error signature** — the *recurring* mistakes that
    act like a personal handwriting: dropping hamza (كتابة "ان/انا/الى" بدل
    "أن/أنا/إلى"), writing ى as ي ("علي" بدل "على"), letter elongation
    ("جداااا"), Arabizi digits (3=ع، 7=ح)…  These are stable across accounts, so
    they help tie an anonymous account back to a known author.

Nothing here is fabricated: every number is counted from the supplied text, and
when a signal isn't present it is reported as 0 — never invented.
"""
from __future__ import annotations

import re
from collections import Counter

from core.agents.intelligence.stylometry_engine import StylometryEngine

# Words that REQUIRE hamza — counted in both correct and hamza-dropped forms so
# we can measure how systematically an author omits hamza (a strong signature).
_HAMZA_PAIRS = [
    ("أن", "ان"), ("إن", "ان"), ("أنا", "انا"), ("أنت", "انت"),
    ("إلى", "الى"), ("أو", "او"), ("أي", "اي"), ("أكثر", "اكثر"),
    ("أول", "اول"), ("أيضا", "ايضا"), ("إذا", "اذا"), ("أخرى", "اخرى"),
    ("أحمد", "احمد"), ("إنه", "انه"), ("أكيد", "اكيد"), ("أصلا", "اصلا"),
]
# Words where ى (alif maqsura) is standard — the ي spelling is the characteristic
# error ("على" -> "علي"). ("علي" is also a name, so this is a tendency signal.)
_MAQSURA_PAIRS = [
    ("على", "علي"), ("إلى", "الي"), ("حتى", "حتي"), ("متى", "متي"),
    ("لدى", "لدي"), ("مدى", "مدي"), ("أعلى", "اعلي"), ("مستوى", "مستوي"),
]
_HAMZA_MARKS = "أإآؤئء"
_ARABIC = re.compile(r"[؀-ۿ]")


def _count_variants(text: str, pairs) -> tuple[int, int]:
    """(correct_hits, error_hits) for a list of (correct, error) word pairs."""
    correct = err = 0
    for good, bad in pairs:
        correct += len(re.findall(rf"(?<!\w){re.escape(good)}(?!\w)", text))
        err += len(re.findall(rf"(?<!\w){re.escape(bad)}(?!\w)", text))
    return correct, err


def arabic_error_signature(text: str) -> dict:
    """Counted Arabic orthographic-error signals (all real counts, never faked)."""
    arabic_chars = len(_ARABIC.findall(text))
    if arabic_chars < 20:
        return {"arabic": False, "arabic_chars": arabic_chars}

    h_ok, h_err = _count_variants(text, _HAMZA_PAIRS)
    m_ok, m_err = _count_variants(text, _MAQSURA_PAIRS)
    hamza_marks = sum(text.count(c) for c in _HAMZA_MARKS)
    bare_alef = text.count("ا")

    signals = []
    hamza_drop_rate = round(h_err / max(1, h_ok + h_err), 3)
    if h_err and hamza_drop_rate >= 0.4:
        signals.append(f"drops hamza ({h_err}× — e.g. 'ان/انا/الى' for 'أن/أنا/إلى')")
    maqsura_rate = round(m_err / max(1, m_ok + m_err), 3)
    if m_err and maqsura_rate >= 0.4:
        signals.append(f"writes ى as ي ({m_err}× — e.g. 'علي' for 'على')")

    elong = re.findall(r"([؀-ۿ])\1{2,}", text)  # جدااا، حلوووو
    if elong:
        signals.append(f"letter elongation ({len(elong)}× — e.g. 'جدااا')")
    arabizi = len(re.findall(r"(?<=[؀-ۿ])[2357]|[2357](?=[؀-ۿ])", text))
    if arabizi:
        signals.append(f"Arabizi digits ({arabizi}× — 3=ع/7=ح)")
    kashida = text.count("ـ")
    if kashida:
        signals.append(f"kashida/tatweel ({kashida}×)")

    return {
        "arabic": True,
        "arabic_chars": arabic_chars,
        "hamza_drop_rate": hamza_drop_rate,
        "hamza_dropped": h_err,
        "alef_maqsura_to_ya": m_err,
        "alef_maqsura_rate": maqsura_rate,
        "hamza_marks_used": hamza_marks,
        "elongation": len(elong),
        "arabizi": arabizi,
        "kashida": kashida,
        "signature": signals,
    }


def build_fingerprint(texts: list[str]) -> dict:
    """Full writing fingerprint for one author from many texts."""
    texts = [str(t) for t in (texts or []) if str(t).strip()]
    style = StylometryEngine.extract_features(texts)
    joined = "\n".join(texts)
    ar = arabic_error_signature(joined)

    # a compact, human readable fingerprint line
    bits = [
        f"avg word {style['avg_word_length']}",
        f"avg sentence {style['avg_sentence_length']} words",
        f"lexical diversity {style['lexical_diversity']}",
    ]
    if style.get("emoji_density"):
        bits.append(f"emoji {style['emoji_density']}/word")
    if ar.get("signature"):
        bits.append("Arabic signature: " + "; ".join(ar["signature"]))

    return {
        "texts": len(texts),
        "total_words": style.get("total_words", 0),
        "style": style,
        "arabic_signature": ar,
        "fingerprint": " · ".join(bits),
        "top_vocab": list(style.get("top_vocab", {}).keys())[:12],
    }


def closest_author(target_texts: list[str],
                   candidates: dict[str, list[str]]) -> dict:
    """Rank candidate authors by stylometric (+semantic, if available) similarity
    to the target's writing. Returns the ranking and the closest match.

    ``candidates``: {name -> [texts]}.
    """
    target_profile = StylometryEngine.extract_features(
        [str(t) for t in (target_texts or []) if str(t).strip()])
    target_sig = arabic_error_signature("\n".join(str(t) for t in (target_texts or [])))

    # optional real-AI semantic signal (MiniLM embeddings) — used when the model
    # is downloaded; otherwise we rely on stylometry alone (still honest).
    sem = None
    try:
        from core.ai import semantic_engine as _se
        if _se.available():
            sem = _se
    except Exception:
        sem = None

    ranking = []
    for name, texts in (candidates or {}).items():
        texts = [str(t) for t in (texts or []) if str(t).strip()]
        if not texts:
            continue
        style_sim = StylometryEngine.compute_similarity(
            target_profile, StylometryEngine.extract_features(texts))  # 0..100
        sig_sim = _signature_similarity(target_sig,
                                        arabic_error_signature("\n".join(texts)))
        sem_sim = None
        if sem is not None:
            try:
                sem_sim = round(sem.mean_cross_similarity(
                    [str(t) for t in (target_texts or []) if str(t).strip()],
                    texts) * 100, 1)
            except Exception:
                sem_sim = None
        # blend: semantic (if any) + stylometry + Arabic-signature
        parts = [style_sim, sig_sim] + ([sem_sim] if sem_sim is not None else [])
        score = round(sum(parts) / len(parts), 1)
        ranking.append({"author": name, "score": score, "style_sim": style_sim,
                        "signature_sim": sig_sim, "semantic_sim": sem_sim})

    ranking.sort(key=lambda r: r["score"], reverse=True)
    best = ranking[0] if ranking else None
    margin = round(ranking[0]["score"] - ranking[1]["score"], 1) if len(ranking) > 1 else None
    return {"ranking": ranking, "closest": best, "margin": margin,
            "semantic_used": sem is not None}


def _signature_similarity(a: dict, b: dict) -> float:
    """0..100 similarity of two Arabic orthographic signatures."""
    if not (a.get("arabic") and b.get("arabic")):
        return 50.0  # neutral when not enough Arabic to compare
    keys = ["hamza_drop_rate", "alef_maqsura_rate"]
    dist = sum(abs(a.get(k, 0) - b.get(k, 0)) for k in keys) / len(keys)
    base = max(0.0, 1.0 - dist)  # rates already 0..1
    # reward shared rare habits (elongation / arabizi present in both or neither)
    for k in ("elongation", "arabizi", "kashida"):
        if bool(a.get(k)) == bool(b.get(k)):
            base += 0.05
    return round(min(1.0, base) * 100, 1)
