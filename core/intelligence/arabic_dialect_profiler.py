"""
ONIX — Local Arabic Dialect Profiler & Keyword Weighting Engine
===============================================================
Provides pure local linguistic profiling capabilities. Analyzes written Arabic
texts (scraped posts, comments, chat dumps) against distinct colloquial
lexical dictionaries representing specific Arabic regions (Egypt, Gulf, Maghreb).
Computes weighted keyword occurrences to profile anonymous profile origins
locally without external APIs.
"""
import re
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class ArabicDialectProfiler:
    """Classifies written Arabic texts into regions based on colloquial word weights."""

    def __init__(self):
        # 1. Egyptian Dialect Lexicon
        self.egyptian_lexicon = {
            "إيه": 2.0, "جدع": 3.5, "باشا": 2.5, "برضه": 3.0, "أوي": 3.0,
            "كده": 1.5, "عايز": 2.0, "طب": 1.0, "دلوقتي": 4.0, "عشان": 1.5,
            "بقى": 2.0, "يا عم": 2.5, "كويس": 1.5, "عامل": 1.0, "إزاي": 3.5,
            "شفت": 1.5, "أصل": 1.0, "طبعاً": 1.0, "روح": 1.0, "فين": 2.5
        }

        # 2. Gulf Dialect Lexicon
        self.gulf_lexicon = {
            "وش": 2.5, "زين": 2.0, "شلون": 3.5, "وايد": 4.0, "سوى": 1.5,
            "ريال": 2.0, "الحين": 3.0, "ياخي": 2.5, "شخبار": 3.5, "عدل": 2.0,
            "شفتك": 1.5, "يبا": 3.0, "طال عمرك": 4.0, "شنو": 2.5, "عقب": 3.0,
            "صج": 3.5, "حيل": 3.0, "تكفى": 3.5, "وين": 1.5, "منهو": 3.0
        }

        # 3. Maghreb Dialect Lexicon
        self.maghreb_lexicon = {
            "بزاف": 4.5, "دابا": 4.5, "برشا": 4.0, "شكون": 4.0, "هدرة": 3.5,
            "مزيان": 4.0, "واخا": 4.5, "شنو": 1.5, "باش": 2.5, "ديال": 4.0,
            "شفتي": 1.5, "قاع": 2.5, "صافي": 3.0, "توموبيل": 4.5, "هكا": 3.0,
            "شحال": 3.5, "الدراري": 4.0, "فوقاش": 4.0, "بلا": 1.0, "حومة": 3.5
        }

    def profile_text(self, text: str) -> Dict[str, Any]:
        """
        Tokenizes written Arabic text and profiles it against colloquial lexicons.
        
        Returns:
            Dictionary containing dialect scores, probabilities, and estimated region.
        """
        result = {
            "egypt_score": 0.0,
            "gulf_score": 0.0,
            "maghreb_score": 0.0,
            "primary_dialect": "Standard Modern Arabic (Undetermined)",
            "confidence_pct": 0.0,
            "probabilities": {
                "Egypt": 0.0,
                "Gulf": 0.0,
                "Maghreb": 0.0
            }
        }

        if not text:
            return result

        # Simple cleaning and tokenization
        # Split on non-alphabetic characters
        words = re.findall(r"[\u0600-\u06FF]+", text)
        if not words:
            return result

        # Multi-word phrase matches (e.g. "يا عم", "طال عمرك")
        text_lower = text.lower()
        
        # 1. Score Egyptian matches
        egypt_weight = 0.0
        for keyword, weight in self.egyptian_lexicon.items():
            # Match word boundaries
            count = len(re.findall(rf"\b{keyword}\b", text_lower))
            egypt_weight += count * weight

        # 2. Score Gulf matches
        gulf_weight = 0.0
        for keyword, weight in self.gulf_lexicon.items():
            count = len(re.findall(rf"\b{keyword}\b", text_lower))
            gulf_weight += count * weight

        # 3. Score Maghreb matches
        maghreb_weight = 0.0
        for keyword, weight in self.maghreb_lexicon.items():
            count = len(re.findall(rf"\b{keyword}\b", text_lower))
            maghreb_weight += count * weight

        result["egypt_score"] = round(egypt_weight, 2)
        result["gulf_score"] = round(gulf_weight, 2)
        result["maghreb_score"] = round(maghreb_weight, 2)

        total_weight = egypt_weight + gulf_weight + maghreb_weight
        
        if total_weight > 0.0:
            p_egypt = egypt_weight / total_weight
            p_gulf = gulf_weight / total_weight
            p_maghreb = maghreb_weight / total_weight

            result["probabilities"]["Egypt"] = round(p_egypt * 100.0, 2)
            result["probabilities"]["Gulf"] = round(p_gulf * 100.0, 2)
            result["probabilities"]["Maghreb"] = round(p_maghreb * 100.0, 2)

            # Assign primary dialect
            max_prob = max(p_egypt, p_gulf, p_maghreb)
            result["confidence_pct"] = round(max_prob * 100.0, 2)

            if max_prob == p_egypt:
                result["primary_dialect"] = "Egyptian Arabic Dialect"
            elif max_prob == p_gulf:
                result["primary_dialect"] = "Gulf Arabic Dialect"
            else:
                result["primary_dialect"] = "Maghrebi Arabic Dialect"
        else:
            # Equidistributed default
            result["probabilities"]["Egypt"] = 33.33
            result["probabilities"]["Gulf"] = 33.33
            result["probabilities"]["Maghreb"] = 33.33
            result["confidence_pct"] = 0.0

        return result
