"""
ONIX — Fuzzy String Alias Matcher
=================================
Provides pure local linguistic string matching capabilities. Implements Levenshtein
Distance and Jaro-Winkler Similarity algorithms in pure, optimized Python.
Calculates text closeness percentages to find target alias variations (e.g. mohamed_tarek
vs moh_tarek) without external API dependencies.
"""
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class FuzzyAliasMatcher:
    """Computes linguistic string distances to correlate target alias variations."""

    @staticmethod
    def levenshtein_distance(s1: str, s2: str) -> int:
        """
        Computes the minimum edit distance (Levenshtein) between two strings.
        """
        if len(s1) < len(s2):
            return FuzzyAliasMatcher.levenshtein_distance(s2, s1)

        if len(s2) == 0:
            return len(s1)

        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row

        return previous_row[-1]

    @staticmethod
    def jaro_winkler_similarity(s1: str, s2: str, p: float = 0.1) -> float:
        """
        Computes the Jaro-Winkler similarity index between two strings.
        
        Args:
            s1: First string.
            s2: Second string.
            p: Constant scaling factor for prefix matching (default 0.1, must not exceed 0.25).
            
        Returns:
            Similarity float in the range [0.0, 1.0].
        """
        s1 = s1.strip().lower()
        s2 = s2.strip().lower()
        
        if s1 == s2:
            return 1.0
            
        len1 = len(s1)
        len2 = len(s2)
        
        # Max distance characters can be apart to be matched
        match_bound = max(0, (max(len1, len2) // 2) - 1)
        
        s1_matches = [False] * len1
        s2_matches = [False] * len2
        
        matches = 0
        transpositions = 0
        
        # Count matches
        for i in range(len1):
            start = max(0, i - match_bound)
            end = min(len2, i + match_bound + 1)
            for j in range(start, end):
                if not s2_matches[j] and s1[i] == s2[j]:
                    s1_matches[i] = True
                    s2_matches[j] = True
                    matches += 1
                    break
                    
        if matches == 0:
            return 0.0
            
        # Count transpositions
        k = 0
        for i in range(len1):
            if s1_matches[i]:
                while not s2_matches[k]:
                    k += 1
                if s1[i] != s2[k]:
                    transpositions += 1
                k += 1
                
        transpositions = transpositions // 2
        
        # Jaro Similarity
        jaro = (matches / len1 + matches / len2 + (matches - transpositions) / matches) / 3.0
        
        # Winkler prefix bonus (up to first 4 matching characters)
        prefix_len = 0
        for i in range(min(4, min(len1, len2))):
            if s1[i] == s2[i]:
                prefix_len += 1
            else:
                break
                
        return jaro + prefix_len * p * (1.0 - jaro)

    @staticmethod
    def match_aliases(name1: str, name2: str) -> Dict[str, Any]:
        """
        Compares two alias names using multiple algorithms and scores similarity.
        
        Returns:
            Dictionary containing Lev distance, Jaro-Winkler similarity, and a final percentage.
        """
        clean1 = name1.strip().lower()
        clean2 = name2.strip().lower()
        
        lev_dist = FuzzyAliasMatcher.levenshtein_distance(clean1, clean2)
        max_len = max(1, len(clean1), len(clean2))
        
        # Convert Lev distance to similarity percentage
        lev_similarity = (max_len - lev_dist) / max_len
        
        jw_similarity = FuzzyAliasMatcher.jaro_winkler_similarity(clean1, clean2)
        
        # Combined weighted similarity score
        combined_score = (lev_similarity * 0.4) + (jw_similarity * 0.6)
        similarity_pct = round(combined_score * 100.0, 2)

        return {
            "name_a": name1,
            "name_b": name2,
            "levenshtein_distance": lev_dist,
            "levenshtein_similarity": round(lev_similarity * 100.0, 2),
            "jaro_winkler_similarity": round(jw_similarity * 100.0, 2),
            "similarity_pct": similarity_pct,
            "is_match": similarity_pct >= 75.0
        }
