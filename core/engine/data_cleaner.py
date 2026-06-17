"""
ONIX — Data Cleaner
Normalize, deduplicate, and clean raw search results.
Uses source+url composite key for deduplication to avoid dropping
results that share an empty URL (e.g. MX Records, SPF, Disposable checks).
"""
import re
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class DataCleaner:
    def clean_results(self, results: list[dict]) -> list[dict]:
        cleaned = []
        seen_keys = set()
        for r in results:
            url = r.get("url", "")
            source = r.get("source", "")
            # Use source+url for web results, but keep row-level identity for
            # local datasets that often have no URL and multiple matching rows.
            if url:
                key = f"{source}::{url}"
            else:
                raw = r.get("raw_data", {}) if isinstance(r.get("raw_data"), dict) else {}
                row_key = ""
                if raw.get("dataset") or raw.get("row"):
                    row_key = f"{raw.get('dataset', '')}::{raw.get('row', '')}"
                key = f"{source}::{row_key or r.get('title', '') or r.get('description', '')[:120]}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            r["title"] = self._clean_text(r.get("title", ""))
            r["description"] = self._clean_text(r.get("description", ""))
            if r.get("content"):
                r["content"] = self._clean_text(r["content"])
            cleaned.append(r)
        return cleaned

    def _clean_text(self, text: str) -> str:
        if not text:
            return ""
        text = re.sub(r'\s+', ' ', text).strip()
        # Remove control characters but keep all printable unicode
        text = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', text)
        return text

    def normalize_dates(self, date_str: str) -> str:
        formats = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%B %d, %Y", "%d %B %Y"]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        return date_str
