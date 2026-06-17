"""
ONIX — Model audit: actually RUN every analyzer and report the truth
====================================================================

"الموديل ده شغال ولا لأ؟" — answered by execution, not by claims. For every
registered analyzer this runs its declared offline example
(``model_inputs.SPECS``) and classifies the outcome:

* ``ok``     — ran and produced a real analysis result.
* ``gated``  — works as designed but needs an optional free dependency /
               one-time model download / local training first (honest state,
               not a failure).
* ``weak``   — ran without error but the example produced no signal
               (status "unknown") — the model or its example needs attention.
* ``error``  — raised or returned an error result. A real failure.

CLI: ``python -m core.cli models --audit`` (add ``--network`` to also run the
models whose example hits the live network).
"""
from __future__ import annotations

import datetime as _dt
import os
import struct
import tempfile
import zlib
from typing import Any

_GATED_MARKERS = (
    "not installed", "download needed", "not trained", "not downloaded",
    "model pack", "one-time model download",
)


def _tiny_png(path: str) -> None:
    """Write a minimal valid 8x8 grey PNG (no deps) for image-model smoke runs."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    w = h = 8
    raw = b"".join(b"\x00" + b"\x80" * (w * 3) for _ in range(h))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def _tiny_wav(path: str) -> None:
    """Write a 0.1s silent 16-bit mono WAV (no deps) for audio-model smoke runs."""
    sr, n = 8000, 800
    data = b"\x00\x00" * n
    hdr = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt "
           + struct.pack("<IHHIIHH", 16, 1, 1, sr, sr * 2, 2, 16)
           + b"data" + struct.pack("<I", len(data)))
    with open(path, "wb") as f:
        f.write(hdr + data)


def _media_payload(kind: str, tmpdir: str) -> Any:
    img = os.path.join(tmpdir, "onix_audit.png")
    if kind in ("image", "two_images"):
        if not os.path.exists(img):
            _tiny_png(img)
        return {"a": img, "b": img} if kind == "two_images" else img
    if kind == "audio":
        wav = os.path.join(tmpdir, "onix_audit.wav")
        if not os.path.exists(wav):
            _tiny_wav(wav)
        return wav
    return None


def _classify(result: dict) -> str:
    status = str(result.get("status") or "")
    if status == "error":
        return "error"
    text = (str(result.get("title") or "") + " "
            + str(result.get("description") or "")).lower()
    raw = result.get("raw_data") or {}
    if (any(m in text for m in _GATED_MARKERS)
            or raw.get("available") is False or raw.get("trained") is False):
        return "gated"
    if status == "unknown":
        return "weak"
    return "ok"


def audit_models(network: bool = False) -> list[dict]:
    """Run every analyzer on its declared example. Returns one row per model."""
    from core.ai.analyzers import AnalyzerRegistry
    from core.ai.analyzers.model_inputs import input_spec_for

    rows: list[dict] = []
    tmpdir = tempfile.mkdtemp(prefix="onix_model_audit_")
    for meta in AnalyzerRegistry.list_models():
        mid = meta["id"]
        spec = input_spec_for(mid)
        row = {"id": mid, "name": meta["name"], "kind": meta["kind"],
               "input": spec.kind, "available": meta["available"],
               "network": spec.network, "verdict": "", "detail": ""}
        if spec.network and not network:
            row["verdict"] = "skipped"
            row["detail"] = "example hits the live network (rerun with --network)"
            rows.append(row)
            continue
        payload = _media_payload(spec.kind, tmpdir) or spec.example
        try:
            result = AnalyzerRegistry.run(mid, payload)
            row["verdict"] = _classify(result if isinstance(result, dict) else {})
            row["detail"] = str((result or {}).get("title") or "")[:140]
        except Exception as exc:  # registry catches, but belt-and-braces
            row["verdict"] = "error"
            row["detail"] = str(exc)[:140]
        rows.append(row)
    return rows


def summarize_audit(rows: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    return {"total": len(rows), "by_verdict": counts}


def write_audit_markdown(rows: list[dict], path: str = "docs/MODEL_AUDIT.md") -> str:
    """Render the audit as a committed, human-readable report."""
    s = summarize_audit(rows)
    icons = {"ok": "✅", "gated": "🔒", "weak": "⚠️", "error": "❌", "skipped": "🌐"}
    lines = [
        "# ONIX Model Audit — every analyzer, actually executed",
        "",
        f"Generated by `python -m core.cli models --audit` on "
        f"{_dt.date.today().isoformat()}.",
        "",
        f"**{s['total']} models** — "
        + " · ".join(f"{icons.get(k, k)} {k}: {v}"
                     for k, v in sorted(s["by_verdict"].items())),
        "",
        "| verdict | model | kind | input | result on its own example |",
        "|---|---|---|---|---|",
    ]
    order = {"error": 0, "weak": 1, "skipped": 2, "gated": 3, "ok": 4}
    for r in sorted(rows, key=lambda r: (order.get(r["verdict"], 9), r["id"])):
        lines.append(
            f"| {icons.get(r['verdict'], '')} {r['verdict']} | `{r['id']}` "
            f"| {r['kind']} | {r['input']} | {r['detail'].replace('|', '/')} |")
    lines += [
        "",
        "Legend: **ok** ran and produced real output · **gated** needs an optional "
        "free dependency / one-time model download / local training (works once "
        "enabled) · **weak** ran but its example produced no signal · **error** "
        "real failure · **skipped** example needs live network "
        "(`--network` runs them).",
        "",
    ]
    text = "\n".join(lines)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path
