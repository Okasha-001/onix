"""Cross-case entity overlap detection (local DB only)."""
from __future__ import annotations


class CrossCaseMemory:
    def __init__(self, current_case_id: int = 1):
        self.current_case_id = current_case_id

    def find_overlaps(self, text: str, email: str = "", phone: str = "") -> list[dict]:
        needles = [t.strip().lower() for t in (text, email, phone) if t and len(t.strip()) > 3]
        if not needles:
            return []
        overlaps = []
        try:
            from core.db.repository import Repository
            repo = Repository()
            cases = repo.get_investigation_cases()
            for case in cases:
                cid = case.get("id")
                if cid == self.current_case_id:
                    continue
                cards = repo.get_evidence_cards(case_id=cid)
                for card in cards:
                    blob = " ".join(
                        str(card.get(k, "")) for k in ("title", "description", "source_url")
                    ).lower()
                    raw = card.get("raw_data") or {}
                    if isinstance(raw, dict):
                        blob += " " + str(raw).lower()
                    for needle in needles:
                        if needle in blob:
                            overlaps.append({
                                "case_id": cid,
                                "case_title": case.get("title", f"Case {cid}"),
                                "evidence_uuid": card.get("uuid"),
                                "matched": needle,
                                "msg": f"Match '{needle}' in case #{cid} evidence",
                            })
                            break
        except Exception:
            pass
        return overlaps[:25]
