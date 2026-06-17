"""
ONIX — Deep mode: face corroboration over the closeness tree
============================================================

"وكمان deep يشوف الصور والوجوه" — for the top peers of a closeness tree this
downloads their public avatar (SSRF-guarded) and runs the **real** ArcFace
face-match model against an operator-supplied target photo. A confirmed face
match on a peer's profile picture is powerful corroboration that the accounts
orbit the same person.

Honesty rules carried over from ``face_analyzers``:
  * optional dependency (insightface/onnxruntime) — when missing, the sweep
    reports exactly that and changes nothing;
  * the operator supplies the reference photo; ONIX never scrapes face
    databases;
  * scores come straight from the model with its thresholds, never invented.

Pure-ish: network only for the avatar downloads; injectable ``download_fn``
keeps tests offline.
"""
from __future__ import annotations

import logging
import os
import tempfile
from typing import Callable

logger = logging.getLogger(__name__)

MAX_AVATAR_BYTES = 5 * 1024 * 1024


def _download_avatar(url: str, dest_dir: str) -> str:
    """SSRF-guarded best-effort avatar download. Returns local path or ''. """
    try:
        from core.security.ssrf_guard import is_safe_url
        ok, why = is_safe_url(url)
        if not ok:
            logger.debug("face_sweep avatar blocked url=%s why=%s", url, why)
            return ""
        import httpx
        r = httpx.get(url, timeout=12, follow_redirects=True,
                      headers={"User-Agent": "ONIX-OSINT/2.0"})
        if r.status_code != 200 or len(r.content) > MAX_AVATAR_BYTES:
            return ""
        ext = ".jpg"
        ctype = r.headers.get("content-type", "")
        if "png" in ctype:
            ext = ".png"
        elif "webp" in ctype:
            ext = ".webp"
        fd, path = tempfile.mkstemp(suffix=ext, dir=dest_dir)
        with os.fdopen(fd, "wb") as f:
            f.write(r.content)
        return path
    except Exception as exc:
        logger.debug("face_sweep avatar failed url=%s err=%s", url, exc)
        return ""


def face_sweep(tree: dict, target_photo: str, max_peers: int = 8,
               download_fn: Callable[[str, str], str] | None = None) -> dict:
    """Attach face-match corroboration to the tree's top peers (in place).

    Adds ``peer["face"] = {"checked": bool, "same_person": bool|None,
    "similarity": float|None, "note": str}`` and a tree-level note when the
    face model is unavailable. Returns the same tree for chaining.
    """
    tree = tree or {}
    peers = tree.get("peers") or []
    notes = tree.setdefault("notes", [])

    if not target_photo or not os.path.isfile(target_photo):
        notes.append("Deep mode skipped: target photo not found.")
        return tree

    from core.ai.analyzers import AnalyzerRegistry
    matcher = AnalyzerRegistry.get("face_match")
    if not matcher or not matcher.available():
        notes.append("Deep mode unavailable: install the free face stack "
                     "(insightface + onnxruntime) to compare avatars.")
        return tree

    download = download_fn or _download_avatar
    tmpdir = tempfile.mkdtemp(prefix="onix_face_sweep_")
    checked = matched = 0
    for peer in peers[:max_peers]:
        avatar = str(peer.get("avatar") or "")
        if not avatar:
            peer["face"] = {"checked": False, "same_person": None,
                            "similarity": None, "note": "no public avatar"}
            continue
        local = download(avatar, tmpdir)
        if not local:
            peer["face"] = {"checked": False, "same_person": None,
                            "similarity": None, "note": "avatar not downloadable"}
            continue
        result = AnalyzerRegistry.run("face_match", {"a": target_photo, "b": local})
        raw = (result or {}).get("raw_data") or {}
        if raw.get("available") is False or result.get("status") == "error":
            notes.append("Deep mode stopped: " + str(result.get("title") or ""))
            break
        similarity = raw.get("similarity")
        verdict = str(raw.get("verdict") or "")
        same = (verdict == "same person") if verdict else (
            similarity >= 0.5 if isinstance(similarity, (int, float)) else None)
        peer["face"] = {"checked": True,
                        "same_person": bool(same) if same is not None else None,
                        "similarity": (round(float(similarity), 3)
                                       if isinstance(similarity, (int, float)) else None),
                        "note": str(result.get("title") or "")[:120]}
        checked += 1
        if peer["face"]["same_person"]:
            matched += 1

    tree.setdefault("face_sweep", {})
    tree["face_sweep"] = {"checked": checked, "matched": matched,
                          "max_peers": max_peers}
    return tree
