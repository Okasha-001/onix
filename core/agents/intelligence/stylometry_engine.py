"""
ONIX — Stylometry & Author Profiling Engine
===========================================
Extracts writing style features (stylometrics) from texts local-only.
Computes writing profile indicators:
  - Average word length, sentence length
  - Lexical diversity (unique words / total words)
  - Punctuation frequencies (exclamations, questions, ellipses, emojis)
  - Character/Word n-gram frequency distributions
Computes a similarity score against a target reference style.
"""
import re
import math
import logging
from collections import Counter
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

class StylometryEngine:
    """Analyzes text style fingerprints to identify authors across anonymous accounts."""

    @staticmethod
    def extract_features(texts: List[str]) -> Dict[str, Any]:
        """
        Extract stylistic writing features from a collection of texts.
        """
        if not texts:
            return {
                "avg_word_length": 0,
                "avg_sentence_length": 0,
                "lexical_diversity": 0,
                "punctuation_density": {},
                "emojis_count": 0,
                "vocabulary": {}
            }

        combined_text = " ".join(texts)
        words = re.findall(r'\b\w+\b', combined_text.lower())
        total_words = len(words)
        
        # 1. Average word length
        avg_word_len = sum(len(w) for w in words) / max(1, total_words)

        # 2. Average sentence length (simple heuristic splitting on . ! ?)
        sentences = re.split(r'[\.\!\?]+', combined_text)
        sentences = [s.strip() for s in sentences if s.strip()]
        avg_sent_len = total_words / max(1, len(sentences))

        # 3. Lexical Diversity (Type-Token Ratio)
        unique_words = set(words)
        lexical_div = len(unique_words) / max(1, total_words)

        # 4. Punctuation densities
        puncs = ["!", "?", "...", ",", ";", ":", "-"]
        punc_counts = Counter(combined_text)
        punc_density = {}
        for p in puncs:
            count = combined_text.count(p) if p != "..." else len(re.findall(r'\.\.\.', combined_text))
            punc_density[p] = count / max(1, total_words)

        # 5. Emoji density
        # Basic emoji capture regex
        emojis = re.findall(r'[\U00010000-\U0010ffff]', combined_text)
        emoji_density = len(emojis) / max(1, total_words)

        # 6. Top vocabulary tokens (TF)
        word_counts = Counter(words)
        top_vocab = {k: v / max(1, total_words) for k, v in word_counts.most_common(30)}

        return {
            "avg_word_length": round(avg_word_len, 2),
            "avg_sentence_length": round(avg_sent_len, 2),
            "lexical_diversity": round(lexical_div, 3),
            "punctuation_density": punc_density,
            "emoji_density": round(emoji_density, 3),
            "top_vocab": top_vocab,
            "total_words": total_words
        }

    @staticmethod
    def compute_similarity(profile_a: Dict[str, Any], profile_b: Dict[str, Any]) -> float:
        """
        Compute stylistic cosine similarity between two profiles.
        
        Returns:
            Similarity percentage (0.0 to 100.0)
        """
        try:
            # 1. Feature comparison
            scores = []
            
            # Word length similarity (normalized delta)
            len_diff = abs(profile_a["avg_word_length"] - profile_b["avg_word_length"])
            scores.append(max(0.0, 1.0 - (len_diff / 5.0))) # Delta > 5 = 0% similarity
            
            # Sentence length similarity
            sent_diff = abs(profile_a["avg_sentence_length"] - profile_b["avg_sentence_length"])
            scores.append(max(0.0, 1.0 - (sent_diff / 25.0))) # Delta > 25 = 0% similarity
            
            # Lexical diversity similarity
            div_diff = abs(profile_a["lexical_diversity"] - profile_b["lexical_diversity"])
            scores.append(max(0.0, 1.0 - (div_diff / 0.5)))
            
            # 2. Punctuation vector Cosine Similarity
            punc_a = profile_a.get("punctuation_density", {})
            punc_b = profile_b.get("punctuation_density", {})
            all_keys = set(punc_a.keys()) | set(punc_b.keys())
            
            dot_product = 0.0
            norm_a = 0.0
            norm_b = 0.0
            
            for k in all_keys:
                va = punc_a.get(k, 0.0)
                vb = punc_b.get(k, 0.0)
                dot_product += va * vb
                norm_a += va * va
                norm_b += vb * vb
                
            punc_sim = 1.0
            if norm_a > 0 and norm_b > 0:
                punc_sim = dot_product / (math.sqrt(norm_a) * math.sqrt(norm_b))
            scores.append(punc_sim)

            # 3. Vocabulary overlap (Jaccard similarity of top vocabulary)
            vocab_a = set(profile_a.get("top_vocab", {}).keys())
            vocab_b = set(profile_b.get("top_vocab", {}).keys())
            
            if vocab_a or vocab_b:
                vocab_sim = len(vocab_a & vocab_b) / max(1, len(vocab_a | vocab_b))
                scores.append(vocab_sim)
            else:
                scores.append(1.0)

            # Weight calculations
            weights = [0.15, 0.15, 0.10, 0.35, 0.25] # Punctuation & Vocab are strong stylometric anchors
            final_score = sum(s * w for s, w in zip(scores, weights))
            
            return round(final_score * 100.0, 1)

        except Exception as e:
            logger.error("Error computing stylometric similarity: %s", e)
            return 50.0 # Default fallback
