"""
ONIX — Authenticity & Coordination Analyzer (sockpuppet / disinfo signals)
==========================================================================

Pure, keyless detection of *inauthentic behaviour* over a collected interaction
bundle (the same ``{posts, comments, interactions}`` shape produced by
``core.collectors.social_interactions``). It computes real, defensible signals —
no black box, no API:

  * **Bot-likeness of the subject** — content duplication ratio, posting-cadence
    regularity (low variance between events is machine-like), and URL / mention
    saturation.
  * **Coordination among the people interacting with the subject** — bursts where
    many *different* accounts act inside the same tight time window (brigading),
    handle "farms" (templated ``name123 / name124`` sequences or digit-heavy
    handles), and one-way reply rings (accounts that only ever push toward the
    subject, never reciprocated).

Everything is derived from timestamps, text and handles already in the bundle, so
it is a pure function (no I/O) and trivially testable. Verdicts are thresholded
and explained, never asserted.
"""
from __future__ import annotations

import datetime as _dt
import re
from collections import Counter, defaultdict

_WS = re.compile(r"\s+")
_URL = re.compile(r"https?://", re.IGNORECASE)
_FARM = re.compile(r"^([a-z][a-z_.\-]*?)(\d{2,})$")


def _parse_iso(value):
    if not value:
        return None
    s = str(value).replace("Z", "+00:00")
    for cut in (None, 19, 10):
        try:
            return _dt.datetime.fromisoformat(s if cut is None else s[:cut])
        except Exception:
            continue
    return None


def _digit_ratio(s: str) -> float:
    s = s or ""
    return sum(c.isdigit() for c in s) / len(s) if s else 0.0


def content_duplication(texts) -> tuple[float, int]:
    """Fraction of (sufficiently long) texts that are exact duplicates."""
    norm = [_WS.sub(" ", str(t or "").strip().lower()) for t in texts]
    norm = [t for t in norm if len(t) >= 10]
    if len(norm) < 3:
        return 0.0, len(norm)
    return round(1 - len(set(norm)) / len(norm), 3), len(norm)


def cadence_regularity(timestamps) -> float | None:
    """Coefficient of variation of inter-event gaps. Low (<~0.5) = machine-like."""
    ts = sorted(t for t in (_parse_iso(x) for x in timestamps) if t)
    if len(ts) < 4:
        return None
    gaps = [(ts[i + 1] - ts[i]).total_seconds() for i in range(len(ts) - 1)]
    gaps = [g for g in gaps if g >= 0]
    if len(gaps) < 3:
        return None
    mean = sum(gaps) / len(gaps)
    if mean <= 0:
        return None
    var = sum((g - mean) ** 2 for g in gaps) / len(gaps)
    return round((var ** 0.5) / mean, 3)


def temporal_coordination(interactions, window_sec: int = 300, min_peers: int = 3):
    """Time windows in which >= min_peers distinct accounts act on the subject."""
    buckets: dict[int, set] = defaultdict(set)
    for ev in interactions:
        if ev.get("direction") != "in":
            continue
        dt = _parse_iso(ev.get("when"))
        peer = ev.get("peer")
        if not dt or not peer:
            continue
        buckets[int(dt.timestamp() // window_sec)].add(peer)
    synced = [{"window_start": k * window_sec, "peers": sorted(p)}
              for k, p in buckets.items() if len(p) >= min_peers]
    synced.sort(key=lambda b: len(b["peers"]), reverse=True)
    return synced


def handle_farms(handles):
    """Templated handle clusters (shared alpha stem + numeric suffixes)."""
    stems: dict[str, list] = defaultdict(list)
    for h in handles:
        m = _FARM.match((h or "").lower())
        if m:
            stems[m.group(1)].append(int(m.group(2)))
    return {stem: sorted(nums) for stem, nums in stems.items() if len(nums) >= 2}


def analyze_authenticity(bundle: dict | None) -> dict:
    """Compute bot-likeness + coordination signals for one interaction bundle."""
    bundle = bundle if isinstance(bundle, dict) else {}
    target = (bundle.get("target") or "").strip()
    posts = bundle.get("posts") or []
    comments = bundle.get("comments") or []
    interactions = [i for i in (bundle.get("interactions") or []) if isinstance(i, dict)]

    # --- subject bot-likeness ------------------------------------------------ #
    texts = [p.get("text") for p in posts] + [c.get("text") for c in comments]
    dup_ratio, dup_n = content_duplication(texts)
    all_ts = ([p.get("timestamp") for p in posts] + [c.get("timestamp") for c in comments]
              + [i.get("when") for i in interactions])
    cv = cadence_regularity(all_ts)
    link_ratio = (round(sum(bool(_URL.search(str(p.get("text", "")))) for p in posts) / len(posts), 3)
                  if posts else 0.0)
    mention_ratio = (round(sum(bool(p.get("mentions")) for p in posts) / len(posts), 3)
                     if posts else 0.0)

    bot_flags = []
    bot_score = 0
    if dup_n >= 3 and dup_ratio >= 0.3:
        bot_score += int(dup_ratio * 40); bot_flags.append(f"content duplication {int(dup_ratio*100)}%")
    if cv is not None and cv < 0.5:
        bot_score += int((0.5 - cv) * 60); bot_flags.append(f"machine-like cadence (cv={cv})")
    if link_ratio >= 0.7:
        bot_score += 15; bot_flags.append(f"URL saturation {int(link_ratio*100)}%")
    if mention_ratio >= 0.7:
        bot_score += 15; bot_flags.append(f"mention saturation {int(mention_ratio*100)}%")
    bot_score = min(bot_score, 100)
    bot_verdict = "likely automated" if bot_score >= 60 else "some automation signals" if bot_score >= 30 else "human-like"

    # --- coordination among interacting accounts ----------------------------- #
    peers = sorted({i.get("peer") for i in interactions if i.get("peer")})
    synced = temporal_coordination(interactions)
    farms = handle_farms(peers)
    digit_heavy = [h for h in peers if _digit_ratio(h) >= 0.4]
    # one-way pushers: peers that only ever reply *to* the subject (never out from subject reciprocation)
    dir_by_peer: dict[str, set] = defaultdict(set)
    for i in interactions:
        if i.get("peer"):
            dir_by_peer[i["peer"]].add(i.get("direction"))
    one_way_in = sorted(p for p, ds in dir_by_peer.items() if ds == {"in"})

    coord_flags = []
    coord_score = 0
    if synced:
        coord_score += min(len(synced) * 15, 45)
        coord_flags.append(f"{len(synced)} synchronized burst(s) (>=3 accounts in <=5min)")
    if farms:
        coord_score += min(sum(len(v) for v in farms.values()) * 8, 30)
        coord_flags.append(f"{len(farms)} handle farm(s): " + ", ".join(f"{k}*" for k in list(farms)[:3]))
    if digit_heavy:
        coord_score += min(len(digit_heavy) * 5, 15)
        coord_flags.append(f"{len(digit_heavy)} digit-heavy handle(s)")
    if len(one_way_in) >= 3:
        coord_score += 10
        coord_flags.append(f"{len(one_way_in)} one-way pushers")
    coord_score = min(coord_score, 100)
    coord_verdict = ("likely coordinated" if coord_score >= 50
                     else "possible coordination" if coord_score >= 25 else "no coordination signal")

    overall = max(bot_score, coord_score)
    return {
        "target": target,
        "bot": {"score": bot_score, "verdict": bot_verdict, "flags": bot_flags,
                "duplication_ratio": dup_ratio, "cadence_cv": cv,
                "link_ratio": link_ratio, "mention_ratio": mention_ratio,
                "samples_considered": dup_n},
        "coordination": {"score": coord_score, "verdict": coord_verdict, "flags": coord_flags,
                         "synchronized_bursts": synced[:10], "handle_farms": farms,
                         "digit_heavy_handles": digit_heavy[:20], "one_way_pushers": one_way_in[:20]},
        "overall": {"suspicion": overall,
                    "verdict": ("HIGH" if overall >= 60 else "MEDIUM" if overall >= 30 else "LOW"),
                    "peers_examined": len(peers)},
    }
