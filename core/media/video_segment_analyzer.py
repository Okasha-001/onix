"""
Local video segmentation + per-segment analysis (no paid APIs).

Splits a video into time-based or shot-based segments; each segment gets
keyframes + optional local emotion/OCR hooks when dependencies exist.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional


class VideoSegmentAnalyzer:
    """Split video and analyze each segment independently."""

    def __init__(
        self,
        segment_seconds: float = 30.0,
        use_shot_boundaries: bool = False,
        output_dir: str = "data/temp_segments",
    ):
        self.segment_seconds = max(5.0, float(segment_seconds))
        self.use_shot_boundaries = use_shot_boundaries
        self.output_dir = output_dir

    def analyze(
        self,
        video_path: str,
        progress_callback: Optional[Callable[[str, int, int], None]] = None,
    ) -> list[dict]:
        path = Path(video_path)
        if not path.exists():
            return [{
                "source": "Video Segment Analyzer",
                "status": "error",
                "title": "Video not found",
                "description": str(path),
            }]

        try:
            import cv2
        except ImportError:
            return [{
                "source": "Video Segment Analyzer",
                "status": "error",
                "title": "OpenCV required",
                "description": "Install opencv-python for local video segmentation.",
            }]

        os.makedirs(self.output_dir, exist_ok=True)
        segments = self._split_segments(str(path), cv2)
        total = max(1, len(segments))
        reports: list[dict] = []

        for idx, seg in enumerate(segments, start=1):
            if progress_callback:
                progress_callback(f"Segment {idx}/{total}", idx, total)

            frame_path = seg.get("keyframe_path")
            segment_report = {
                "source": "Video Segment Analyzer",
                "status": "found",
                "category": "video_segment",
                "title": f"Segment {idx}: {seg['start_sec']:.1f}s – {seg['end_sec']:.1f}s",
                "description": self._build_description(seg),
                "url": str(path),
                "confidence": 60,
                "raw_data": {
                    "video_path": str(path),
                    "segment_index": idx,
                    "start_sec": seg["start_sec"],
                    "end_sec": seg["end_sec"],
                    "keyframe_path": frame_path,
                    "observations": {},
                },
            }

            if frame_path and os.path.isfile(frame_path):
                segment_report["raw_data"]["observations"] = self._analyze_keyframe(frame_path)

            reports.append(segment_report)

        return reports

    def _split_segments(self, video_path: str, cv2) -> list[dict]:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return []

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = frame_count / fps if fps > 0 else 0.0

        if self.use_shot_boundaries:
            from core.media.video_shot_detector import VideoShotDetector
            keyframes = VideoShotDetector.detect_keyframes(
                video_path, output_dir=os.path.join(self.output_dir, "shots")
            )
            cap.release()
            return self._segments_from_keyframes(keyframes, duration)

        segments: list[dict] = []
        stem = Path(video_path).stem
        start = 0.0
        seg_idx = 0

        while start < duration:
            end = min(duration, start + self.segment_seconds)
            mid_sec = (start + end) / 2.0
            mid_frame = int(mid_sec * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, mid_frame)
            ret, frame = cap.read()
            seg_idx += 1
            kp = os.path.abspath(
                os.path.join(self.output_dir, f"{stem}_seg_{seg_idx:03d}.jpg")
            )
            if ret:
                cv2.imwrite(kp, frame)
            else:
                kp = ""

            segments.append({
                "start_sec": start,
                "end_sec": end,
                "keyframe_path": kp,
            })
            start = end

        cap.release()
        return segments

    @staticmethod
    def _segments_from_keyframes(keyframes: list[str], duration: float) -> list[dict]:
        if not keyframes:
            return [{"start_sec": 0.0, "end_sec": duration, "keyframe_path": ""}]
        segments = []
        for i, kp in enumerate(keyframes):
            segments.append({
                "start_sec": float(i),
                "end_sec": float(i + 1),
                "keyframe_path": kp,
            })
        return segments

    @staticmethod
    def _analyze_keyframe(frame_path: str) -> dict:
        obs: dict = {}
        try:
            from core.ai.safe_visual_observer import SafeVisualObserver
            card = SafeVisualObserver().observe(frame_path)
            if isinstance(card, dict):
                obs["visual"] = card.get("description") or card.get("title", "")
                obs["raw"] = card
        except Exception as exc:
            obs["visual_error"] = str(exc)

        try:
            import fer
            detector = fer.FER(mtcnn=False)
            result = detector.detect_emotions(frame_path)
            if result:
                top = max(result[0].get("emotions", {}).items(), key=lambda x: x[1])
                obs["emotion"] = {"label": top[0], "score": round(top[1], 3)}
        except Exception:
            pass

        return obs

    @staticmethod
    def _build_description(seg: dict) -> str:
        obs = seg.get("observations") or {}
        parts = [f"Duration window {seg['start_sec']:.1f}s–{seg['end_sec']:.1f}s"]
        if obs.get("emotion"):
            e = obs["emotion"]
            parts.append(f"observed emotion cue: {e['label']} ({e['score']})")
        if obs.get("visual"):
            parts.append(str(obs["visual"])[:200])
        return " | ".join(parts)
