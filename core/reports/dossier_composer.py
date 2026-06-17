"""Generate bilingual dossier HTML/PDF into case data lake."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from core.case.case_data_lake import CaseDataLake
from core.reports.structured_report_composer import StructuredReportComposer


class DossierComposer:
    def __init__(self, case_id: int):
        self.case_id = case_id
        self.lake = CaseDataLake(case_id)

    def build(self, query: str = "", theme: str = "executive") -> dict:
        from core.db.repository import Repository
        repo = Repository()
        evidence = repo.get_evidence_cards(case_id=self.case_id)
        results = []
        for card in evidence:
            raw = card.get("raw_data") or {}
            results.append({
                "source": card.get("source_platform", "Evidence"),
                "status": "found",
                "title": card.get("title", ""),
                "description": card.get("description", ""),
                "url": card.get("source_url", ""),
                "raw_data": raw,
            })

        composer = StructuredReportComposer(case_id=self.case_id)
        report = composer.compose(
            results=results,
            evidence=evidence,
            title=f"Case {self.case_id} Dossier — {query or 'Investigation'}",
            theme=theme,
        )

        html = self._render_html(report, query)
        html_path = self.lake.save_report(
            f"dossier_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.html",
            html,
            html=True,
        )
        json_path = self.lake.save_report(
            f"dossier_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json",
            json.dumps(report, indent=2, ensure_ascii=False, default=str),
        )
        self.lake.update_dossier({"last_dossier_html": str(html_path), "query": query})

        return {
            "status": "ok",
            "html_path": str(html_path),
            "json_path": str(json_path),
            "report": report,
        }

    def _render_html(self, report: dict, query: str) -> str:
        sections = report.get("sections", {})
        parts = [
            "<!DOCTYPE html><html><head><meta charset='utf-8'>",
            "<style>body{font-family:Segoe UI,Arial;background:#0b1016;color:#e2e8f0;padding:24px}",
            "h1{color:#2dd4bf}h2{color:#38bdf8;border-bottom:1px solid #334155}",
            "pre{background:#111827;padding:12px;border-radius:8px;overflow:auto}</style></head><body>",
            f"<h1>{report.get('title', 'Dossier')}</h1>",
            f"<p>Query: {query} | Generated: {report.get('generated_at', '')}</p>",
        ]
        for key, section in sections.items():
            parts.append(f"<h2>{key.replace('_', ' ').title()}</h2>")
            parts.append(f"<pre>{json.dumps(section, indent=2, ensure_ascii=False)[:8000]}</pre>")
        parts.append("</body></html>")
        return "\n".join(parts)
