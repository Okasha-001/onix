"""
ONIX — Advanced Entity Resolution
يقوم بربط الكيانات المختلفة اعتماداً على Identity, Infrastructure, Behavioral correlation.
"""
from typing import Dict, Any, List, Set, Tuple
import logging
from core.processing.data_normalizer import DataNormalizer
from core.ai.embedding_engine import LocalEmbeddingEngine

try:
    from rapidfuzz import fuzz
    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    RAPIDFUZZ_AVAILABLE = False

logger = logging.getLogger(__name__)


class EntityResolutionEngine:
    """
    محرك متقدم للربط بين الكيانات المتباعدة وتوحيدها.
    يستخدم Fuzzy Matching و Semantic Embeddings لاكتشاف التطابق الخفي.
    """

    def __init__(self):
        self.normalizer = DataNormalizer()
        self.embedder = LocalEmbeddingEngine(use_cache=True)
        # قاعدة البيانات المحلية في الذاكرة (Knowledge Graph مصغر)
        self.resolved_clusters: List[Dict[str, Any]] = []

    def resolve_entities(self, new_entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        يستقبل كيانات جديدة، ويدمجها في الـ Clusters الحالية إذا تطابقت، أو ينشئ Cluster جديد.
        """
        for entity in new_entities:
            # تنظيف وتوحيد أولاً
            norm_entity = self.normalizer.normalize_record(entity)
            
            best_match_cluster_idx = -1
            highest_score = 0.0
            match_reason = ""
            
            # محاولة الإيجاد في المجموعات الحالية
            for i, cluster in enumerate(self.resolved_clusters):
                score, reason = self._compute_similarity_score(norm_entity, cluster)
                if score > highest_score:
                    highest_score = score
                    best_match_cluster_idx = i
                    match_reason = reason
                    
            # Threshold للدمج
            if highest_score > 0.75:
                self._merge_into_cluster(norm_entity, self.resolved_clusters[best_match_cluster_idx], highest_score, match_reason)
            else:
                self._create_new_cluster(norm_entity)
                
        return self.resolved_clusters

    def _compute_similarity_score(self, entity: Dict[str, Any], cluster: Dict[str, Any]) -> Tuple[float, str]:
        """
        حساب درجة التشابه بين الكيان والمجموعة بالاعتماد على خصائص متعددة.
        """
        scores = []
        reasons = []
        
        # 1. Identity Correlation (Exact Matches on strong identifiers)
        strong_identifiers = ["email", "phone"]
        for key in strong_identifiers:
            if key in entity and key in cluster.get("identities", {}):
                if entity[key] == cluster["identities"][key]:
                    return 1.0, f"Exact match on {key}"
                    
        # 2. Username Similarity (Fuzzy)
        if "username" in entity and RAPIDFUZZ_AVAILABLE:
            cluster_usernames = cluster.get("usernames", set())
            for cu in cluster_usernames:
                sim = fuzz.ratio(entity["username"], cu) / 100.0
                if sim > 0.85:
                    scores.append(sim)
                    reasons.append(f"High username similarity: {entity['username']} ~ {cu}")
                    
        # 3. Behavioral / Bio Similarity (Semantic)
        if "bio" in entity or "description" in entity:
            text = entity.get("bio", entity.get("description", ""))
            cluster_texts = cluster.get("texts", [])
            for ct in cluster_texts:
                try:
                    sim = self.embedder.semantic_similarity(text, ct)
                    if sim > 0.80: # دلالة على نفس الأسلوب أو الوصف
                        scores.append(sim)
                        reasons.append("High semantic similarity in bio/description")
                except Exception:
                    pass
                    
        # 4. Infrastructure Overlap
        if "domain" in entity and "domains" in cluster:
            if entity["domain"] in cluster["domains"]:
                scores.append(0.8) # Strong indicator
                reasons.append("Shared domain infrastructure")
                
        if not scores:
            return 0.0, ""
            
        final_score = max(scores) # الأخذ بأقوى رابط
        return final_score, " | ".join(reasons)

    def _merge_into_cluster(self, entity: Dict[str, Any], cluster: Dict[str, Any], score: float, reason: str):
        """دمج كيان جديد داخل مجموعة حالية وتحديث خصائص المجموعة."""
        cluster["evidence_count"] += 1
        
        # توثيق سبب الانضمام
        cluster["merge_history"].append({
            "entity_id": entity.get("id", "unknown"),
            "score": score,
            "reason": reason,
            "timestamp": entity.get("timestamp", "")
        })
        
        # دمج الـ Sets
        if "username" in entity:
            cluster.setdefault("usernames", set()).add(entity["username"])
        if "domain" in entity:
            cluster.setdefault("domains", set()).add(entity["domain"])
        if "bio" in entity:
            cluster.setdefault("texts", []).append(entity["bio"])
            
        # تحديث المصادر
        if "source" in entity:
            cluster.setdefault("sources", set()).add(entity["source"])

    def _create_new_cluster(self, entity: Dict[str, Any]):
        """إنشاء مجموعة (Cluster) جديدة لكيان غير مرتبط بأي شيء حالي."""
        new_cluster = {
            "cluster_id": f"cluster_{len(self.resolved_clusters)}",
            "identities": {},
            "usernames": set(),
            "domains": set(),
            "texts": [],
            "sources": set(),
            "evidence_count": 1,
            "merge_history": []
        }
        
        if "email" in entity:
            new_cluster["identities"]["email"] = entity["email"]
        if "phone" in entity:
            new_cluster["identities"]["phone"] = entity["phone"]
        if "username" in entity:
            new_cluster["usernames"].add(entity["username"])
        if "domain" in entity:
            new_cluster["domains"].add(entity["domain"])
        if "bio" in entity:
            new_cluster["texts"].append(entity["bio"])
        if "source" in entity:
            new_cluster["sources"].add(entity["source"])
            
        self.resolved_clusters.append(new_cluster)

    def get_resolved_profiles(self) -> List[Dict[str, Any]]:
        """استخراج البروفايلات بعد الدمج (تحويل الـ Sets إلى Lists للـ JSON)."""
        profiles = []
        for cluster in self.resolved_clusters:
            # Only return clusters with meaningful correlations (>1 evidence)
            if cluster["evidence_count"] > 1 or cluster["identities"]:
                profile = cluster.copy()
                profile["usernames"] = list(profile["usernames"])
                profile["domains"] = list(profile["domains"])
                profile["sources"] = list(profile["sources"])
                profiles.append(profile)
        return profiles
