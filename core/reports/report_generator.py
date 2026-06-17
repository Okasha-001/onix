"""
Investigation report generator.

The UI and MCP layer pass plain dictionaries, while the older ReconEngine passes
dataclass-like objects. This generator accepts both and writes a real report
artifact to the configured reports directory.
"""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from core.config.settings import REPORTS_DIR


class ReportGenerator:
    def generate(
        self,
        case_name: str,
        query: str = "",
        search_type: str = "export",
        results: list | None = None,
        analysis: dict | None = None,
        fmt: str = "html",
    ) -> dict:
        """Generate a report and return preview, path, and rendered outputs."""
        results = list(results or [])
        fmt = (fmt or "html").lower().strip()
        if fmt == "txt":
            fmt = "text"
        normalized = [self._normalize_result(r) for r in results]
        report_data = {
            "case": case_name or "ONIX Intelligence Report",
            "query": query or "",
            "search_type": search_type or "export",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "results_count": len(normalized),
            "found_count": sum(1 for r in normalized if r.get("status") == "found"),
            "verified_count": sum(1 for r in normalized if r.get("verification") in {"verified", "local_authorized", "platform_verified", "identity_resolution"}),
            "manual_review_count": sum(1 for r in normalized if r.get("verification") == "manual_review"),
            "sources_checked": sorted({r.get("source", "") for r in normalized if r.get("source")}),
            "results": normalized,
            "analysis": analysis or {},
        }

        outputs = {
            "json": json.dumps(report_data, ensure_ascii=False, indent=2, default=str),
            "html": self._render_html(report_data),
            "text": self._render_text(report_data),
            "md": self._render_markdown(report_data),
            "csv": self._render_csv(report_data),
        }

        selected_fmt = fmt if fmt in {"json", "html", "text", "md", "csv", "pdf"} else "html"
        if selected_fmt == "pdf":
            try:
                outputs["pdf"] = self._render_pdf(report_data)
            except ImportError:
                selected_fmt = "html"
                outputs["pdf_error"] = "reportlab is not installed; generated HTML instead."

        path = self._write_output(report_data["case"], selected_fmt, outputs[selected_fmt])
        return {
            "title": report_data["case"],
            "format": selected_fmt,
            "path": str(path),
            "preview": outputs["text"],
            "json": outputs["json"],
            "html": outputs["html"],
            "text": outputs["text"],
            "md": outputs["md"],
            "csv": outputs["csv"],
            **({"pdf": outputs["pdf"]} if "pdf" in outputs else {}),
            **({"pdf_error": outputs["pdf_error"]} if "pdf_error" in outputs else {}),
        }

    def _normalize_result(self, result: Any) -> dict:
        if isinstance(result, dict):
            data = dict(result)
        else:
            data = {}
            for key in (
                "source", "url", "title", "description", "content", "status",
                "response_time", "status_code", "category", "country",
                "verification", "confidence", "evidence", "raw_data", "extra",
            ):
                value = getattr(result, key, None)
                if value is not None:
                    data[key] = value

        status = data.get("status", "unknown")
        if hasattr(status, "value"):
            status = status.value
        data["status"] = str(status or "unknown")
        data.setdefault("source", "Unknown")
        data.setdefault("title", data.get("url") or data.get("source") or "Untitled result")
        data.setdefault("description", "")
        data.setdefault("url", "")
        return data

    def _write_output(self, title: str, fmt: str, content: str | bytes) -> Path:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        ext = "txt" if fmt == "text" else fmt
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", title).strip("_")[:60] or "onix_report"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = REPORTS_DIR / f"{slug}_{timestamp}.{ext}"
        mode = "wb" if isinstance(content, (bytes, bytearray)) else "w"
        if mode == "wb":
            path.write_bytes(content)
        else:
            path.write_text(str(content), encoding="utf-8")
        return path

    def _render_text(self, data: dict) -> str:
        lines = [
            f"ONIX Intelligence Report: {data['case']}",
            f"Generated: {data['generated_at']}",
            f"Query: {data['query'] or '-'}",
            f"Type: {data['search_type']}",
            "",
            f"Results: {data['results_count']} | Found: {data['found_count']} | Verified: {data['verified_count']} | Manual review: {data['manual_review_count']}",
            "",
            "Results",
        ]
        for idx, result in enumerate(data["results"], start=1):
            confidence = result.get("confidence")
            conf_text = f" | confidence={confidence}%" if confidence not in (None, "") else ""
            lines.extend([
                f"{idx}. [{result.get('status', 'unknown')}] {result.get('source', 'Unknown')}: {result.get('title', '')}{conf_text}",
                f"   URL: {result.get('url') or '-'}",
                f"   Verification: {result.get('verification') or 'unverified'}",
            ])
            if result.get("description"):
                lines.append(f"   Notes: {str(result.get('description'))[:400]}")
        return "\n".join(lines)

    def _render_markdown(self, data: dict) -> str:
        rows = [
            f"# ONIX Intelligence Report: {data['case']}",
            f"- Generated: `{data['generated_at']}`",
            f"- Query: `{data['query'] or '-'}`",
            f"- Search type: `{data['search_type']}`",
            f"- Results: `{data['results_count']}` | Found: `{data['found_count']}` | Verified: `{data['verified_count']}`",
            "",
            "## Results",
        ]
        for result in data["results"]:
            rows.append(f"- **{result.get('source', 'Unknown')}** [{result.get('status', 'unknown')}]: {result.get('title', '')}")
            if result.get("url"):
                rows.append(f"  {result['url']}")
        return "\n".join(rows)

    def _render_csv(self, data: dict) -> str:
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=["source", "status", "verification", "confidence", "title", "url", "description"],
            extrasaction="ignore",
        )
        writer.writeheader()
        for result in data["results"]:
            writer.writerow(result)
        return buffer.getvalue()

    def _render_html(self, data: dict) -> str:
        result_cards = []
        for result in data["results"]:
            status = result.get("status", "unknown")
            color = {
                "found": "#22c55e",
                "not_found": "#64748b",
                "unknown": "#f59e0b",
                "warning": "#f59e0b",
                "error": "#ef4444",
            }.get(status, "#94a3b8")
            result_cards.append(f"""
            <section class="result" style="border-left-color:{color}">
              <div class="meta">
                <strong>{escape(str(result.get('source', 'Unknown')))}</strong>
                <span>{escape(status)}</span>
              </div>
              <h3>{escape(str(result.get('title', '')))}</h3>
              <p>{escape(str(result.get('description', ''))[:800])}</p>
              <p class="url">{escape(str(result.get('url', '')))}</p>
              <small>verification: {escape(str(result.get('verification', 'unverified')))} | confidence: {escape(str(result.get('confidence', '')))}</small>
            </section>
            """)

        return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>ONIX Intelligence Report - {escape(data['case'])}</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #0f172a; color: #e2e8f0; }}
    main {{ max-width: 1080px; margin: 0 auto; padding: 32px; }}
    header {{ border-bottom: 2px solid #06b6d4; padding-bottom: 18px; margin-bottom: 18px; }}
    h1 {{ margin: 0 0 8px; color: #f8fafc; }}
    .stats {{ display: flex; flex-wrap: wrap; gap: 10px; margin: 18px 0; }}
    .stat {{ background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 10px 14px; }}
    .result {{ background: #111827; border: 1px solid #334155; border-left: 4px solid #94a3b8; border-radius: 8px; padding: 14px; margin: 10px 0; }}
    .meta {{ display: flex; justify-content: space-between; color: #94a3b8; }}
    .url {{ color: #67e8f9; word-break: break-all; }}
    small {{ color: #94a3b8; }}
  </style>
</head>
<body>
<main>
  <header>
    <h1>ONIX Intelligence Report</h1>
    <div>Case: <strong>{escape(data['case'])}</strong></div>
    <div>Query: <strong>{escape(data['query'] or '-')}</strong> | Type: {escape(data['search_type'])}</div>
    <div>Generated: {escape(data['generated_at'])}</div>
  </header>
  <div class="stats">
    <div class="stat">Total: <strong>{data['results_count']}</strong></div>
    <div class="stat">Found: <strong>{data['found_count']}</strong></div>
    <div class="stat">Verified: <strong>{data['verified_count']}</strong></div>
    <div class="stat">Manual review: <strong>{data['manual_review_count']}</strong></div>
  </div>
  {''.join(result_cards)}
</main>
</body>
</html>"""

    def _render_pdf(self, data: dict) -> bytes:
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas

        buffer = io.BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=letter)
        width, height = letter
        y = height - 48
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawString(48, y, "ONIX Intelligence Report")
        y -= 24
        pdf.setFont("Helvetica", 10)
        for line in [
            f"Case: {data['case']}",
            f"Query: {data['query'] or '-'}",
            f"Generated: {data['generated_at']}",
            f"Results: {data['results_count']} | Found: {data['found_count']} | Verified: {data['verified_count']}",
        ]:
            pdf.drawString(48, y, line[:110])
            y -= 16
        y -= 8
        for idx, result in enumerate(data["results"], start=1):
            if y < 80:
                pdf.showPage()
                y = height - 48
                pdf.setFont("Helvetica", 10)
            title = f"{idx}. [{result.get('status', 'unknown')}] {result.get('source', 'Unknown')}: {result.get('title', '')}"
            pdf.drawString(48, y, title[:110])
            y -= 14
            if result.get("url"):
                pdf.drawString(64, y, str(result.get("url"))[:105])
                y -= 14
        pdf.save()
        return buffer.getvalue()
