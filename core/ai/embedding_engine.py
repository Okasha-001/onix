"""
ONIX — Local Embedding Engine
محرك للبحث الدلالي المحلي بالكامل بدون APIs خارجية
يستخدم sentence-transformers للـ Text Embeddings
"""
import numpy as np
import logging
from typing import List, Union, Dict
import hashlib
import json
import os

try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False

logger = logging.getLogger(__name__)


class LocalEmbeddingEngine:
    """
    محرك Embeddings محلي 100%:
    - Model: all-MiniLM-L6-v2 (صغير، سريع جداً للبحث باللغة الإنجليزية)
    - أو يمكن ترقيته لـ multilingual-e5-small
    - يدعم الـ Caching لتقليل زمن المعالجة المتكررة
    """

    DEFAULT_MODEL = "all-MiniLM-L6-v2"
    CACHE_DIR = "data/embeddings_cache"

    def __init__(self, model_name: str = DEFAULT_MODEL, use_cache: bool = True):
        self.model_name = model_name
        self._model = None
        self.use_cache = use_cache
        
        if self.use_cache:
            os.makedirs(self.CACHE_DIR, exist_ok=True)

    def _get_model(self):
        """تحميل النموذج كسول (Lazy Loading) لحفظ الذاكرة."""
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            raise RuntimeError("sentence-transformers is not installed. Please run: pip install sentence-transformers")
            
        if self._model is None:
            logger.info(f"Loading local embedding model: {self.model_name}...")
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def _get_cache_path(self, text: str) -> str:
        """إنشاء مسار ملف الكاش للنص."""
        text_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()
        return os.path.join(self.CACHE_DIR, f"{text_hash}.npy")

    def encode(self, texts: Union[str, List[str]], batch_size: int = 32) -> np.ndarray:
        """
        توليد Embeddings لقائمة من النصوص أو نص واحد.
        يدعم الكاشنق.
        """
        is_single = isinstance(texts, str)
        if is_single:
            texts = [texts]

        embeddings = []
        texts_to_encode = []
        indices_to_encode = []

        # فحص الكاش أولاً
        if self.use_cache:
            for i, text in enumerate(texts):
                cache_path = self._get_cache_path(text)
                if os.path.exists(cache_path):
                    try:
                        emb = np.load(cache_path)
                        embeddings.append(emb)
                        continue
                    except Exception:
                        pass # تجاهل خطأ الكاش
                
                # إذا لم يكن في الكاش
                embeddings.append(None)
                texts_to_encode.append(text)
                indices_to_encode.append(i)
        else:
            texts_to_encode = texts
            embeddings = [None] * len(texts)
            indices_to_encode = list(range(len(texts)))

        # توليد ما لم يتم إيجاده في الكاش
        if texts_to_encode:
            model = self._get_model()
            new_embeddings = model.encode(texts_to_encode, batch_size=batch_size, convert_to_numpy=True)
            
            for emb, idx, text in zip(new_embeddings, indices_to_encode, texts_to_encode):
                embeddings[idx] = emb
                # حفظ في الكاش
                if self.use_cache:
                    try:
                        np.save(self._get_cache_path(text), emb)
                    except Exception as e:
                        logger.warning(f"Failed to cache embedding: {e}")

        # دمج المصفوفة النهائية
        result = np.vstack(embeddings)
        return result[0] if is_single else result

    def semantic_similarity(self, text1: str, text2: str) -> float:
        """
        حساب التشابه الدلالي (Cosine Similarity) بين نصين.
        """
        from numpy.linalg import norm
        
        emb1 = self.encode(text1)
        emb2 = self.encode(text2)
        
        # Cosine Similarity = (A . B) / (||A|| * ||B||)
        similarity = np.dot(emb1, emb2) / (norm(emb1) * norm(emb2))
        return float(similarity)

    def find_nearest(self, query: str, corpus: List[str], top_k: int = 5) -> List[Dict[str, Union[str, float]]]:
        """
        البحث عن أقرب النصوص المطابقة في مجموعة نصوص محلياً.
        مفيد للـ Semantic Search المصغر داخل الذاكرة.
        """
        if not corpus:
            return []
            
        query_emb = self.encode(query)
        corpus_embs = self.encode(corpus)
        
        from numpy.linalg import norm
        # حساب مصفوفة الـ Cosine Similarity
        similarities = np.dot(corpus_embs, query_emb) / (norm(corpus_embs, axis=1) * norm(query_emb))
        
        # ترتيب النتائج
        top_indices = np.argsort(similarities)[::-1][:top_k]
        
        results = []
        for idx in top_indices:
            results.append({
                "text": corpus[idx],
                "score": float(similarities[idx]),
                "index": int(idx)
            })
            
        return results
