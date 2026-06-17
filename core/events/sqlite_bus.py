"""
SQLite-backed event persistence for replay / audit (Phase 4).
"""
from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.config.settings import DATA_DIR

logger = logging.getLogger(__name__)


class SQLiteEventStore:
    def __init__(self, db_path: Path | None = None):
        self._path = db_path or (DATA_DIR / "events.db")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    payload TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def append(self, topic: str, payload: dict[str, Any] | None = None) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO events (topic, payload, created_at) VALUES (?, ?, ?)",
                (topic, json.dumps(payload or {}, default=str), now),
            )
            conn.commit()
            return int(cur.lastrowid)

    def fetch(self, topic: str | None = None, limit: int = 100) -> list[dict]:
        query = "SELECT id, topic, payload, created_at FROM events"
        params: list[Any] = []
        if topic:
            query += " WHERE topic = ?"
            params.append(topic)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        out = []
        for row in rows:
            try:
                payload = json.loads(row[2]) if row[2] else {}
            except Exception:
                payload = {}
            out.append({
                "id": row[0],
                "topic": row[1],
                "payload": payload,
                "created_at": row[3],
            })
        return list(reversed(out))
