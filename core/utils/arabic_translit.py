"""
ONIX — Arabic Transliteration
=============================

Rule-based Arabic -> Latin romanization for *any* name, with an
Egyptian-dialect bias (jim -> "g", qaf -> "q"/"k"). It produces a primary
spelling plus a bounded set of plausible alternates, because the same Arabic
name is romanized many ways online (Mohamed / Mohammed / Muhammad).

A curated dictionary of well-known names still takes priority elsewhere; this
module is the fallback that means an unknown name is never left un-romanized.
"""
from __future__ import annotations

import re

# Diacritics, tatweel and other marks to strip before mapping.
_TASHKEEL = re.compile(
    "[ؐ-ًؚ-ٰٟۖ-ۭـ]"
)

# Best single romanization per letter.
_PRIMARY = {
    "ا": "a", "أ": "a", "إ": "i", "آ": "a", "ب": "b", "ت": "t", "ث": "th",
    "ج": "g", "ح": "h", "خ": "kh", "د": "d", "ذ": "z", "ر": "r", "ز": "z",
    "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "ع": "a",
    "غ": "gh", "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n",
    "ه": "h", "و": "o", "ي": "y", "ى": "a", "ة": "a", "ء": "", "ئ": "y",
    "ؤ": "w",
}

# Letters with common alternate spellings (primary first, then alternates).
_OPTIONS = {
    "ج": ["g", "j"],
    "ق": ["q", "k"],
    "خ": ["kh", "k"],
    "ث": ["th", "s"],
    "ذ": ["z", "dh"],
    "و": ["o", "ou"],
    "ي": ["y", "i"],
    "ع": ["a", ""],
    "ة": ["a", ""],
    "إ": ["i", "e"],
}


class ArabicTransliterator:
    """Rule-based Arabic -> Latin with bounded spelling variants."""

    def is_arabic(self, text: str) -> bool:
        return bool(re.search(r"[؀-ۿ]", text or ""))

    def transliterate(self, word: str) -> str:
        """Return the single primary romanization of one Arabic word."""
        w = self._normalize(word)
        out = "".join(_PRIMARY.get(ch, ch) for ch in w)
        return out.capitalize()

    def variants(self, word: str, max_variants: int = 6) -> list[str]:
        """Return up to ``max_variants`` plausible romanizations of a word."""
        w = self._normalize(word)
        if not w:
            return []

        option_lists = [
            _OPTIONS.get(ch, [_PRIMARY.get(ch, ch)])[:2] for ch in w
        ]

        combos = [""]
        cap = max_variants * 6  # keep the working set bounded
        for opts in option_lists:
            nxt: list[str] = []
            for prefix in combos:
                for opt in opts:
                    nxt.append(prefix + opt)
                    if len(nxt) >= cap:
                        break
                if len(nxt) >= cap:
                    break
            combos = nxt

        out: list[str] = []
        seen: set[str] = set()
        for c in combos:
            label = c.capitalize()
            if label and label.lower() not in seen:
                seen.add(label.lower())
                out.append(label)
            if len(out) >= max_variants:
                break
        return out

    def name_variants(self, full_name: str, max_total: int = 20) -> list[str]:
        """Romanize a multi-word name into combined Latin spellings."""
        parts = [p for p in self._normalize_spaces(full_name).split() if p]
        if not parts:
            return []
        per_word = [self.variants(p, max_variants=3) or [p] for p in parts]

        combos = [""]
        for word_opts in per_word:
            nxt = []
            for prefix in combos:
                for opt in word_opts:
                    nxt.append((prefix + " " + opt).strip())
                    if len(nxt) >= max_total:
                        break
                if len(nxt) >= max_total:
                    break
            combos = nxt
        # dedupe, preserve order
        out, seen = [], set()
        for c in combos:
            if c and c.lower() not in seen:
                seen.add(c.lower())
                out.append(c)
        return out[:max_total]

    # ------------------------------------------------------------------ #
    @staticmethod
    def _normalize(word: str) -> str:
        return _TASHKEEL.sub("", (word or "").strip())

    @staticmethod
    def _normalize_spaces(text: str) -> str:
        return _TASHKEEL.sub("", " ".join((text or "").split()))
