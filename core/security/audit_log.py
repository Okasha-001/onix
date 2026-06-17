"""
ONIX — Audit Logger
Log all user actions to database and file
"""
import logging
from datetime import datetime
from pathlib import Path
from core.config.settings import LOG_PATH


_logger = None

def get_logger():
    global _logger
    if _logger is None:
        _logger = logging.getLogger("onix.audit")
        _logger.setLevel(logging.INFO)
        handler = logging.FileHandler(str(LOG_PATH), encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        ))
        _logger.addHandler(handler)
    return _logger


def log_action(action: str, details: str = ""):
    logger = get_logger()
    logger.info(f"{action} | {details}")
    try:
        from core.db.repository import Repository
        repo = Repository()
        repo.log_action(action, details)
    except Exception:
        pass
