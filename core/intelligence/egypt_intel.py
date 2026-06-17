"""Egypt-focused intelligence from local CSV catalogs."""
from __future__ import annotations

import csv
from pathlib import Path


class EgyptIntelEngine:
    def __init__(self, datasets_dir: str = "datasets"):
        self.datasets_dir = Path(datasets_dir)

    def analyze_phone(self, phone: str) -> dict:
        clean = "".join(c for c in phone if c.isdigit() or c == "+")
        results = {"phone": clean, "carrier": None, "region_hints": []}
        try:
            from core.intelligence.egyptian_mobile_operator import EgyptianMobileOperator
            op = EgyptianMobileOperator().identify(clean)
            if op:
                results["carrier"] = op
        except Exception:
            pass
        leak_path = self.datasets_dir / "Egypt_Leaks_2021.csv"
        if leak_path.exists():
            for row in self._search_csv(leak_path, clean, ["Phone", "phone"], limit=5):
                results["region_hints"].append(row)
        return {"status": "ok", **results}

    def lookup_isp(self, ip_or_asn: str) -> list[dict]:
        path = self.datasets_dir / "Egypt_ISP_ASN.csv"
        if not path.exists():
            return []
        return self._search_csv(path, ip_or_asn, list(self._headers(path)), limit=10)

    def _search_csv(self, path: Path, query: str, columns: list, limit: int = 10) -> list:
        q = query.lower()
        hits = []
        try:
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    blob = " ".join(str(row.get(c, "")) for c in columns).lower()
                    if q in blob:
                        hits.append(dict(row))
                        if len(hits) >= limit:
                            break
        except Exception:
            pass
        return hits

    @staticmethod
    def _headers(path: Path) -> list:
        with path.open("r", encoding="utf-8", errors="ignore") as f:
            return csv.DictReader(f).fieldnames or []
