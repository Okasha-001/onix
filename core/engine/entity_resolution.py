"""
ONIX — Probabilistic Entity Resolution
يربط الـ entities من مصادر مختلفة بدقة حقيقية
"""
from rapidfuzz import fuzz, process
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
import re
import hashlib
import logging

logger = logging.getLogger(__name__)


class EntityResolver:
    """
    يحل مشكلة ربط نفس الشخص/الكيان عبر مصادر مختلفة.
    يستخدم ثلاث طبقات من المطابقة:
    1. Exact matching (سريع)
    2. Fuzzy string matching (متوسط)
    3. Semantic embedding matching (دقيق)
    """

    def __init__(self, fuzzy_threshold: float = 85.0,
                 semantic_threshold: float = 0.80):
        self.fuzzy_threshold = fuzzy_threshold
        self.semantic_threshold = semantic_threshold
        self._model = None

    def _get_model(self):
        if self._model is None:
            self._model = SentenceTransformer("all-MiniLM-L6-v2")
        return self._model

    def normalize_name(self, name: str) -> str:
        """تطبيع الاسم للمقارنة."""
        if not name:
            return ""
        name = name.lower().strip()
        name = re.sub(r'[_.\-]+', ' ', name)
        name = re.sub(r'\s+', ' ', name)
        name = re.sub(r'[^a-z0-9\s\u0600-\u06ff]', '', name)
        return name.strip()

    def match_score(self, name1: str, name2: str) -> dict:
        """
        حساب درجة التطابق بين اسمين.
        
        Returns:
            {
                "score": 0.0-1.0,
                "method": "exact|fuzzy|semantic",
                "match": True/False,
                "details": {...}
            }
        """
        n1 = self.normalize_name(name1)
        n2 = self.normalize_name(name2)

        if not n1 or not n2:
            return {"score": 0.0, "method": "empty", "match": False}

        # Tier 1: Exact match
        if n1 == n2:
            return {"score": 1.0, "method": "exact", "match": True,
                    "details": {"normalized_1": n1, "normalized_2": n2}}

        # Tier 2: Fuzzy matching
        fuzzy_scores = {
            "ratio": fuzz.ratio(n1, n2) / 100,
            "partial_ratio": fuzz.partial_ratio(n1, n2) / 100,
            "token_sort": fuzz.token_sort_ratio(n1, n2) / 100,
            "token_set": fuzz.token_set_ratio(n1, n2) / 100,
        }
        best_fuzzy = max(fuzzy_scores.values())

        if best_fuzzy >= (self.fuzzy_threshold / 100):
            return {
                "score": best_fuzzy,
                "method": "fuzzy",
                "match": True,
                "details": fuzzy_scores,
            }

        # Tier 3: Semantic matching (للحالات الصعبة)
        if best_fuzzy > 0.4:  # لا داعي للـ semantic لو الـ fuzzy منخفض جداً
            model = self._get_model()
            embeddings = model.encode([n1, n2], convert_to_numpy=True)
            semantic_score = float(cosine_similarity([embeddings[0]], [embeddings[1]])[0][0])

            combined = max(best_fuzzy, semantic_score)
            match = combined >= self.semantic_threshold

            return {
                "score": round(combined, 4),
                "method": "semantic",
                "match": match,
                "details": {
                    "fuzzy_best": best_fuzzy,
                    "semantic": round(semantic_score, 4),
                },
            }

        return {
            "score": round(best_fuzzy, 4),
            "method": "fuzzy",
            "match": False,
            "details": fuzzy_scores,
        }

    def cluster_identities(self, entities: list[dict]) -> list[list[dict]]:
        """
        تجميع الـ entities التي تمثل نفس الشخص في clusters.
        
        Input:  [{"name": "...", "source": "...", ...}, ...]
        Output: [[group1_entities], [group2_entities], ...]
        """
        if not entities:
            return []

        clusters = []
        used = set()

        for i, entity in enumerate(entities):
            if i in used:
                continue

            cluster = [entity]
            used.add(i)

            for j, other in enumerate(entities):
                if j in used:
                    continue
                result = self.match_score(
                    entity.get("name", ""),
                    other.get("name", "")
                )
                if result["match"]:
                    cluster.append(other)
                    used.add(j)

            clusters.append(cluster)

        return clusters

    def deduplicate_results(self, results: list[dict]) -> list[dict]:
        """
        إزالة التكرار من نتائج البحث مع الحفاظ على أفضل نتيجة.
        """
        seen_urls = set()
        seen_names = []
        deduplicated = []

        for result in results:
            url = result.get("url", "")
            name = result.get("extra", {}).get("display_name", "")

            # URL deduplication
            if url and url in seen_urls:
                continue
            if url:
                seen_urls.add(url)

            # Name deduplication
            is_duplicate = False
            for seen_name in seen_names:
                match = self.match_score(name, seen_name)
                if match["match"] and match["score"] > 0.9:
                    is_duplicate = True
                    break

            if not is_duplicate:
                if name:
                    seen_names.append(name)
                deduplicated.append(result)

        return deduplicated
