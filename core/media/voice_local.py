"""Local speech-to-text (optional Whisper) + simple audio metrics."""
from __future__ import annotations

from pathlib import Path


class VoiceLocalAnalyzer:
    def transcribe(self, audio_or_video_path: str) -> dict:
        path = Path(audio_or_video_path)
        if not path.exists():
            return {"status": "error", "error": "file not found"}

        transcript = ""
        method = "none"
        try:
            import whisper
            model = whisper.load_model("base")
            result = model.transcribe(str(path), fp16=False)
            transcript = (result.get("text") or "").strip()
            method = "whisper_local"
        except ImportError:
            method = "unavailable"
        except Exception as exc:
            return {"status": "error", "error": str(exc), "hint": "pip install openai-whisper"}

        tone_notes = []
        if transcript:
            try:
                from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
                sia = SentimentIntensityAnalyzer()
                scores = sia.polarity_scores(transcript)
                tone_notes.append(f"VADER compound sentiment: {scores['compound']:.2f}")
            except Exception:
                pass

        return {
            "status": "ok" if transcript else "partial",
            "method": method,
            "transcript": transcript[:5000],
            "tone_notes": tone_notes,
            "disclaimer": "Transcript is machine-generated; verify manually.",
        }
