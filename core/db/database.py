"""
ONIX — Database Engine
SQLAlchemy engine, session management, and auto-creation.
Thread-safe singleton pattern using threading.Lock to prevent
race conditions when multiple background tasks access the database.
"""
import threading
import logging
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager
from core.config.settings import DB_URL
from core.db.models import Base

logger = logging.getLogger(__name__)

_engine = None
_SessionFactory = None
# Reentrant: get_session_factory() holds this lock and then calls get_engine(),
# which acquires it again on the same thread. A plain Lock would self-deadlock.
_lock = threading.RLock()


def get_engine():
    global _engine
    if _engine is None:
        with _lock:
            # Double-checked locking pattern
            if _engine is None:
                _engine = create_engine(
                    DB_URL,
                    echo=False,
                    pool_pre_ping=True,       # auto-reconnect stale connections
                    pool_recycle=1800,         # recycle connections every 30 min
                )
                if DB_URL.startswith("sqlite"):
                    @event.listens_for(_engine, "connect")
                    def _configure_sqlite(dbapi_connection, connection_record):
                        cursor = dbapi_connection.cursor()
                        cursor.execute("PRAGMA foreign_keys=ON")
                        cursor.execute("PRAGMA journal_mode=WAL")
                        cursor.execute("PRAGMA synchronous=NORMAL")
                        cursor.close()
                Base.metadata.create_all(_engine)
                _ensure_case_columns(_engine)
                logger.info("Database engine initialized: %s", DB_URL)
    return _engine


def get_session_factory():
    global _SessionFactory
    if _SessionFactory is None:
        with _lock:
            if _SessionFactory is None:
                _SessionFactory = sessionmaker(bind=get_engine())
    return _SessionFactory


@contextmanager
def get_session():
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db():
    engine = get_engine()
    Base.metadata.create_all(engine)
    _ensure_case_columns(engine)
    _create_fts_tables(engine)


def _ensure_case_columns(engine):
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in tables or "case_id" not in table.c:
                continue
            columns = {column["name"] for column in inspector.get_columns(table.name)}
            if "case_id" not in columns:
                conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN case_id INTEGER"))


def _create_fts_tables(engine):
    """
    Create FTS5 virtual tables for fast full-text search.
    These are SQLite-specific and provide blazing-fast text search
    across evidence, entities, and investigation data.
    """
    fts_statements = [
        # Full-text search across evidence cards
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS evidence_fts USING fts5(
            uuid, title, description, source_platform, evidence_type,
            raw_data_text,
            content='evidence_cards',
            content_rowid='id'
        )
        """,
        # Full-text search across results
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS results_fts USING fts5(
            source, url, title, description, content,
            content='results',
            content_rowid='id'
        )
        """,
    ]
    try:
        from sqlalchemy import text
        with engine.connect() as conn:
            for stmt in fts_statements:
                try:
                    conn.execute(text(stmt.strip()))
                except Exception:
                    # FTS table may already exist or SQLite may not support FTS5
                    pass
            conn.commit()
    except Exception as e:
        logger.warning("FTS5 table creation skipped: %s", e)
