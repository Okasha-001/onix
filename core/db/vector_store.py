"""
ONIX — Vector Store (RAG Memory)
Semantic search and long-term memory using vector embeddings.
Local-first with optional Qdrant integration.
"""
import json
import math
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class VectorStore:
    """
    Vector embedding store for semantic search (RAG).
    
    Uses a local implementation by default (no external dependencies).
    Can optionally connect to Qdrant for production-scale vector search.
    
    Purpose: Gives the AI system "long-term memory" across investigations,
    enabling it to find relevant past data based on meaning, not just keywords.
    """

    def __init__(self, storage_dir: Path = None, use_qdrant: bool = False):
        from core.config.settings import DATA_DIR
        self.storage_dir = storage_dir or (DATA_DIR / "vector_store")
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self._vectors_file = self.storage_dir / "vectors.json"
        self._vectors: list[dict] = []
        self._use_qdrant = use_qdrant
        self._qdrant_client = None
        self._load_vectors()

        if use_qdrant:
            self._init_qdrant()

    def _init_qdrant(self):
        """Initialize Qdrant vector database connection."""
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import VectorParams, Distance
            self._qdrant_client = QdrantClient(path=str(self.storage_dir / "qdrant_data"))
            # Create collection if not exists
            try:
                self._qdrant_client.create_collection(
                    collection_name="onix",
                    vectors_config=VectorParams(size=384, distance=Distance.COSINE),
                )
            except Exception:
                pass  # Collection already exists
        except ImportError:
            self._use_qdrant = False

    def _load_vectors(self):
        """Load vectors from local JSON store."""
        if self._vectors_file.exists():
            try:
                self._vectors = json.loads(self._vectors_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, Exception):
                self._vectors = []

    def _save_vectors(self):
        """Save vectors to local JSON store."""
        self._vectors_file.write_text(
            json.dumps(self._vectors, default=str, indent=1), encoding="utf-8"
        )

    # ═══════════════════════════════════════════
    # Embedding Generation
    # ═══════════════════════════════════════════

    def _generate_embedding(self, text: str) -> list[float]:
        """
        Generate a vector embedding for text.
        Uses sentence-transformers if available, falls back to TF-IDF-like local method.
        """
        use_transformers = str(os.getenv("ONIX_USE_SENTENCE_TRANSFORMERS", "0")).strip() in {"1", "true", "yes"}
        if not use_transformers:
            return self._local_embedding(text)
        try:
            from sentence_transformers import SentenceTransformer
            if not hasattr(self, '_model'):
                self._model = SentenceTransformer('all-MiniLM-L6-v2')
            embedding = self._model.encode(text).tolist()
            return embedding
        except ImportError:
            return self._local_embedding(text)

    def _local_embedding(self, text: str, dim: int = 384) -> list[float]:
        """
        Generate a simple hash-based embedding (fallback when no ML model available).
        Uses character n-gram hashing to create a fixed-size vector.
        Not as good as real embeddings but provides basic semantic similarity.
        """
        text = text.lower().strip()
        vector = [0.0] * dim

        # Character 3-grams
        for i in range(len(text) - 2):
            ngram = text[i:i+3]
            h = int(hashlib.md5(ngram.encode()).hexdigest(), 16)
            idx = h % dim
            vector[idx] += 1.0

        # Word-level hashing
        for word in text.split():
            h = int(hashlib.md5(word.encode()).hexdigest(), 16)
            idx = h % dim
            vector[idx] += 2.0

        # Normalize
        magnitude = math.sqrt(sum(v * v for v in vector))
        if magnitude > 0:
            vector = [v / magnitude for v in vector]

        return vector

    # ═══════════════════════════════════════════
    # Store & Search
    # ═══════════════════════════════════════════

    def store(self, text: str, metadata: dict = None, category: str = "general") -> str:
        """Store text with its vector embedding."""
        embedding = self._generate_embedding(text)
        doc_id = hashlib.sha256(f"{text}:{datetime.now().isoformat()}".encode()).hexdigest()[:16]

        record = {
            "id": doc_id,
            "text": text,
            "embedding": embedding,
            "metadata": metadata or {},
            "category": category,
            "stored_at": datetime.now(timezone.utc).isoformat(),
        }

        self._vectors.append(record)
        self._save_vectors()

        if self._qdrant_client:
            try:
                from qdrant_client.models import PointStruct
                self._qdrant_client.upsert(
                    collection_name="onix",
                    points=[PointStruct(
                        id=int(doc_id[:8], 16),
                        vector=embedding,
                        payload={"text": text, "metadata": metadata or {}, "category": category},
                    )],
                )
            except Exception:
                pass

        return doc_id

    def search_similar(self, query: str, top_k: int = 5,
                       category: str = None) -> list[dict]:
        """Search for semantically similar stored items."""
        query_embedding = self._generate_embedding(query)

        if self._qdrant_client:
            try:
                results = self._qdrant_client.search(
                    collection_name="onix",
                    query_vector=query_embedding,
                    limit=top_k,
                )
                return [
                    {
                        "text": r.payload.get("text", ""),
                        "score": r.score,
                        "metadata": r.payload.get("metadata", {}),
                        "category": r.payload.get("category", ""),
                    }
                    for r in results
                ]
            except Exception:
                pass

        # Local cosine similarity search
        scored = []
        for record in self._vectors:
            if category and record.get("category") != category:
                continue
            score = self._cosine_similarity(query_embedding, record["embedding"])
            scored.append({
                "text": record["text"],
                "score": round(score, 4),
                "metadata": record.get("metadata", {}),
                "category": record.get("category", ""),
                "stored_at": record.get("stored_at", ""),
            })

        scored.sort(key=lambda x: -x["score"])
        return scored[:top_k]

    def get_context(self, query: str, top_k: int = 3) -> str:
        """Get relevant context for RAG (Retrieval-Augmented Generation)."""
        results = self.search_similar(query, top_k=top_k)
        if not results:
            return ""
        context_parts = []
        for r in results:
            if r["score"] > 0.1:  # Minimum similarity threshold
                context_parts.append(f"[Relevance: {r['score']:.2f}] {r['text']}")
        return "\n\n".join(context_parts)

    def _cosine_similarity(self, vec_a: list[float], vec_b: list[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        if len(vec_a) != len(vec_b):
            return 0.0
        dot = sum(a * b for a, b in zip(vec_a, vec_b))
        mag_a = math.sqrt(sum(a * a for a in vec_a))
        mag_b = math.sqrt(sum(b * b for b in vec_b))
        if mag_a == 0 or mag_b == 0:
            return 0.0
        return dot / (mag_a * mag_b)

    # ═══════════════════════════════════════════
    # Management
    # ═══════════════════════════════════════════

    def get_stats(self) -> dict:
        """Get vector store statistics."""
        categories = {}
        for v in self._vectors:
            cat = v.get("category", "general")
            categories[cat] = categories.get(cat, 0) + 1

        return {
            "total_vectors": len(self._vectors),
            "categories": categories,
            "storage_path": str(self.storage_dir),
            "backend": "qdrant" if self._qdrant_client else "local_json",
        }

    def clear(self):
        """Clear all stored vectors."""
        self._vectors = []
        self._save_vectors()
