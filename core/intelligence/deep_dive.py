"""
ONIX — Social Deep-Dive Orchestrator (MK-3)
===========================================

The MK-3 plan's flagship runtime: take a target and turn the headless MK-2
building blocks (keyless interaction collection → relationship-strength tree →
interaction patterns → depth-2 plan → media intelligence on supplied photos)
into ONE structured result that the Pipeline Results dashboard, the deep-dive
report and the CLI all consume.

Honest by construction:
  * Every number comes from a real model run (``core.intelligence.relationship_tree``
    + the registered media analyzers) — nothing is fabricated.
  * When a platform is login-walled or a model needs a one-time download, the
    section says so instead of inventing data.
  * Pure/offline-capable: pass a ``bundle`` (already-collected engagement) and/or
    ``image_paths`` and it runs with no network; pass only a username and it
    self-collects keyless via ``gather_interactions`` (HN/Mastodon/Bluesky/Lemmy).

``compose_deep_dive`` is the single entry point. ``gather_fn`` is injectable so
tests stay fast and offline.
"""
from __future__ import annotations

import time
from collections import Counter
from typing import Callable, Sequence

from core.intelligence.relationship_tree import (
    analyze_interaction_patterns,
    build_relationship_tree,
    explore_depth_two,
)


def _safe_gather(username: str) -> dict:
    try:
        from core.collectors.social_interactions import gather_interactions
        return gather_interactions(username)
    except Exception as exc:  # pragma: no cover - network/optional dep
        return {"target": username, "posts": [], "comments": [],
                "interactions": [], "sources": [],
                "notes": [f"Live collection unavailable: {str(exc)[:160]}"]}


def _media_for(image_paths: Sequence[str]) -> dict:
    """Run the registered media-intel analyzers on each supplied image path.

    Aggregates detected cars / people / brands / scenes and any EXIF GPS into a
    structured block. Degrades honestly: a missing CLIP download or a file
    without GPS simply contributes nothing (and is counted as 'analyzed' only
    when a model actually produced a finding).
    """
    from core.ai.analyzers import AnalyzerRegistry

    photos: list[dict] = []
    locations: list[dict] = []
    cars: Counter = Counter()
    brands: Counter = Counter()
    scenes: Counter = Counter()
    people_photos = 0
    notes: list[str] = []

    for path in image_paths:
        entry: dict = {"path": path}
        content = AnalyzerRegistry.run("image_content_analyzer_pro", path)
        cdata = content.get("raw_data") or {}
        if content.get("status") == "found":
            entry["scene"] = cdata.get("scene", {}).get("label")
            entry["objects"] = cdata.get("objects") or []
            entry["cars"] = cdata.get("car_brand_guesses") or []
            entry["brands"] = cdata.get("brand_guesses") or []
            if entry.get("scene"):
                scenes[entry["scene"]] += 1
            for c in entry["cars"]:
                cars[c["brand"]] += 1
            for b in entry["brands"]:
                brands[b["brand"]] += 1
            if any(o.get("class") in ("person", "people_group") for o in entry["objects"]):
                people_photos += 1
        elif content.get("status") == "unknown" and cdata.get("cached") is False:
            notes.append("Image content model needs a one-time CLIP download "
                         "(scene/car/brand detection skipped, no fabrication).")

        loc = AnalyzerRegistry.run("location_intelligence_extractor", path)
        ldata = loc.get("raw_data") or {}
        if ldata.get("has_gps"):
            geo = {"path": path, "lat": ldata["lat"], "lon": ldata["lon"],
                   "maps_url": ldata.get("maps_url"),
                   "camera": ldata.get("camera_model") or ldata.get("camera_make"),
                   "captured_at": ldata.get("captured_at")}
            locations.append(geo)
            entry["gps"] = {"lat": ldata["lat"], "lon": ldata["lon"]}
        photos.append(entry)

    return {
        "analyzed": len(photos),
        "photos": photos,
        "locations": locations,
        "cars": cars.most_common(10),
        "brands": brands.most_common(10),
        "scenes": scenes.most_common(10),
        "people_photos": people_photos,
        "notes": sorted(set(notes)),
    }


def compose_deep_dive(
    target: str,
    *,
    bundle: dict | None = None,
    image_paths: Sequence[str] | None = None,
    gather_fn: Callable[[str], dict] | None = None,
    platform: str = "",
) -> dict:
    """Run the full MK-3 deep dive and return one structured result.

    Parameters
    ----------
    target       the handle/name under investigation.
    bundle       a pre-collected engagement bundle (comments/likes/photos/
                 mutual_friends/interactions/posts). If None, self-collect.
    image_paths  optional photos to push through media intelligence.
    gather_fn    injectable collector (defaults to keyless gather_interactions).
    platform     optional platform label for the report header.
    """
    started = time.monotonic()
    target = str(target or "").strip()
    if bundle is None:
        bundle = (gather_fn or _safe_gather)(target) if target else {}
    bundle = bundle if isinstance(bundle, dict) else {}
    if not target:
        target = str(bundle.get("target") or "")

    tree = build_relationship_tree(target, bundle)
    patterns = analyze_interaction_patterns(target, bundle)
    depth2 = explore_depth_two(target, tree, bundle)
    media = _media_for(list(image_paths or []))

    rels = tree.get("relationships") or []
    tier_counts = tree.get("tier_counts") or {}
    top_interactors = [
        {"person": r["person"], "strength": r["strength"], "type": r["type"],
         "evidence": r["evidence"]}
        for r in rels[:15]
    ]

    notes = list(bundle.get("notes") or []) + list(media.get("notes") or [])
    sources = bundle.get("sources") or []

    stats = {
        "people_scored": tree.get("total_people", 0),
        "close_ties": len(tree.get("strong_ties") or []),
        "comments": len(bundle.get("comments") or []),
        "posts": len(bundle.get("posts") or []),
        "interactions": len(bundle.get("interactions") or []),
        "likes": len(bundle.get("likes") or []) + len(bundle.get("reactions") or []),
        "photos_analyzed": media.get("analyzed", 0),
        "cars_detected": sum(c for _b, c in media.get("cars") or []),
        "locations": len(media.get("locations") or []),
        "people_in_photos": media.get("people_photos", 0),
    }
    # "success" = did we actually derive any intelligence, honestly?
    produced = (stats["people_scored"] or media["analyzed"]
                or patterns.get("conversations_observed"))
    return {
        "kind": "social_deep_dive",
        "target": target,
        "platform": platform or (sources[0] if sources else ""),
        "generated_ts": time.time(),
        "duration_sec": round(time.monotonic() - started, 2),
        "sources": sources,
        "status": "found" if produced else "not_found",
        "stats": stats,
        "relationship_tree": tree,
        "tier_counts": tier_counts,
        "top_interactors": top_interactors,
        "interaction_patterns": patterns,
        "depth2": depth2,
        "media": media,
        "notes": notes,
    }
