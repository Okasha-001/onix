import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)


class SemanticSearchEngine:
    INDEX_NAME = "onix_intelligence"
    MODEL_NAME = "all-MiniLM-L6-v2"

    def __init__(self, db_path: str = "data/semantic_search.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._model: Optional[SentenceTransformer] = None

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            self._model = SentenceTransformer(self.MODEL_NAME)
        return self._model

    def setup_index(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS semantic_documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT,
                    source TEXT,
                    title TEXT,
                    description TEXT,
                    content TEXT,
                    url TEXT,
                    status TEXT,
                    category TEXT,
                    confidence REAL,
                    timestamp TEXT,
                    raw TEXT,
                    embedding BLOB
                )
            """)
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS semantic_documents_fts USING fts5(
                    title, description, content, source, category,
                    content='semantic_documents',
                    content_rowid='id'
                )
            """)
            conn.execute("""
                CREATE TRIGGER IF NOT EXISTS semantic_documents_ai AFTER INSERT ON semantic_documents BEGIN
                    INSERT INTO semantic_documents_fts(rowid, title, description, content, source, category)
                    VALUES (new.id, new.title, new.description, new.content, new.source, new.category);
                END
            """)

    def index_results(self, query: str, results: list[dict]):
        model = self._get_model()
        self.setup_index()
        docs = [result for result in results if result.get("status") == "found"]
        texts = [
            f"{doc.get('title', '')} {doc.get('description', '')} {doc.get('content', '')}".strip()[:512]
            for doc in docs
        ]
        if not texts:
            return
        embeddings = model.encode(texts, convert_to_numpy=True, batch_size=16)
        rows = []
        for doc, embedding in zip(docs, embeddings):
            rows.append((
                query,
                doc.get("source", ""),
                doc.get("title", ""),
                doc.get("description", ""),
                doc.get("content", ""),
                doc.get("url", ""),
                doc.get("status", ""),
                doc.get("category", ""),
                float(doc.get("confidence", 0.5)),
                str(doc.get("timestamp", "")),
                json.dumps(doc, default=str),
                np.asarray(embedding, dtype=np.float32).tobytes(),
            ))
        with sqlite3.connect(self.db_path) as conn:
            conn.executemany("""
                INSERT INTO semantic_documents
                (query, source, title, description, content, url, status, category, confidence, timestamp, raw, embedding)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, rows)

    def hybrid_search(self, query: str, limit: int = 20,
                      filters: dict = None) -> list[dict]:
        self.setup_index()
        try:
            query_embedding = self._get_model().encode([query], convert_to_numpy=True)[0]
            keyword_results = self._keyword_search(query, limit, filters)
            semantic_results = self._semantic_search(query_embedding, limit, filters)
            merged: dict[str, dict] = {}
            for rank, doc in enumerate(keyword_results):
                key = doc.get("url") or str(doc["id"])
                doc["_search_score"] = doc.get("_search_score", 0) + (limit - rank) / max(limit, 1)
                doc["_search_method"] = "sqlite_fts5"
                merged[key] = doc
            for doc in semantic_results:
                key = doc.get("url") or str(doc["id"])
                current = merged.get(key, doc)
                current["_search_score"] = current.get("_search_score", 0) + float(doc.get("_semantic_score", 0))
                current["_search_method"] = "sqlite_fts5_faiss"
                merged[key] = current
            return sorted(merged.values(), key=lambda item: item.get("_search_score", 0), reverse=True)[:limit]
        except Exception as e:
            logger.error("Hybrid search error: %s", e)
            return []

    def _keyword_search(self, query: str, limit: int, filters: dict | None) -> list[dict]:
        clauses = ["semantic_documents_fts MATCH ?"]
        params: list = [query]
        if filters:
            if filters.get("source"):
                clauses.append("d.source = ?")
                params.append(filters["source"])
            if filters.get("category"):
                clauses.append("d.category = ?")
                params.append(filters["category"])
        params.append(limit)
        sql = f"""
            SELECT d.id, d.query, d.source, d.title, d.description, d.content, d.url,
                   d.status, d.category, d.confidence, d.timestamp, d.raw, bm25(semantic_documents_fts) AS rank
            FROM semantic_documents_fts
            JOIN semantic_documents d ON d.id = semantic_documents_fts.rowid
            WHERE {' AND '.join(clauses)}
            ORDER BY rank
            LIMIT ?
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            return [self._row_to_doc(row, -float(row["rank"])) for row in conn.execute(sql, params)]

    def _semantic_search(self, query_embedding: np.ndarray, limit: int, filters: dict | None) -> list[dict]:
        rows = self._load_embedding_rows(filters)
        if not rows:
            return []
        matrix = np.vstack([row["embedding"] for row in rows]).astype(np.float32)
        query_vector = np.asarray(query_embedding, dtype=np.float32).reshape(1, -1)
        matrix = self._normalize(matrix)
        query_vector = self._normalize(query_vector)
        try:
            import faiss
            index = faiss.IndexFlatIP(matrix.shape[1])
            index.add(matrix)
            scores, indices = index.search(query_vector, min(limit, len(rows)))
            pairs = [(int(idx), float(score)) for idx, score in zip(indices[0], scores[0]) if idx >= 0]
        except ImportError:
            scores = matrix @ query_vector[0]
            order = np.argsort(scores)[::-1][:limit]
            pairs = [(int(idx), float(scores[idx])) for idx in order]
        docs = []
        for idx, score in pairs:
            doc = dict(rows[idx]["doc"])
            doc["_semantic_score"] = score
            docs.append(doc)
        return docs

    def _load_embedding_rows(self, filters: dict | None) -> list[dict]:
        clauses = ["embedding IS NOT NULL"]
        params = []
        if filters:
            if filters.get("source"):
                clauses.append("source = ?")
                params.append(filters["source"])
            if filters.get("category"):
                clauses.append("category = ?")
                params.append(filters["category"])
        sql = f"SELECT * FROM semantic_documents WHERE {' AND '.join(clauses)}"
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = []
            for row in conn.execute(sql, params):
                rows.append({
                    "doc": self._row_to_doc(row, 0),
                    "embedding": np.frombuffer(row["embedding"], dtype=np.float32),
                })
            return rows

    def _row_to_doc(self, row, score: float) -> dict:
        doc = {
            "id": row["id"],
            "query": row["query"],
            "source": row["source"],
            "title": row["title"],
            "description": row["description"],
            "content": row["content"],
            "url": row["url"],
            "status": row["status"],
            "category": row["category"],
            "confidence": row["confidence"],
            "timestamp": row["timestamp"],
            "_search_score": score,
        }
        try:
            doc["raw"] = json.loads(row["raw"]) if row["raw"] else {}
        except json.JSONDecodeError:
            doc["raw"] = {}
        return doc

    def _normalize(self, matrix: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return matrix / norms
