"""
ONIX — Acoustic Forensic Voiceprinting Engine
=============================================
Provides pure local audio forensics capabilities. Decodes standard PCM WAV files
to extract speech and acoustic features (pitch estimation, zero-crossing rates,
spectral centroid approximation, and silence ratios), constructs voiceprint
feature vectors, and matches them using cosine similarity metrics.
"""
import wave
import struct
import math
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class VoiceprintAnalyzer:
    """Acoustic forensics engine for WAV audio signature profiling and matching."""

    @staticmethod
    def extract_voiceprint(wav_path: str) -> Dict[str, Any]:
        """
        Parses a PCM WAV file and extracts forensic acoustic features.
        
        Returns:
            Dictionary containing:
                - status: 'success' or 'error'
                - features: Dict containing numeric voiceprint features
                - vector: List[float] normalized vector representation
        """
        try:
            with wave.open(wav_path, "rb") as wf:
                num_channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                frame_rate = wf.getframerate()
                num_frames = wf.getnframes()
                
                if num_frames == 0:
                    return {"status": "error", "message": "Empty WAV file"}
                    
                # Read raw frames
                raw_data = wf.readframes(num_frames)
                
            # Decode frames based on sample size (support 16-bit PCM mono/stereo)
            samples = []
            fmt = "<h" if sample_width == 2 else "<b"
            bytes_per_sample = sample_width * num_channels
            
            # Subsample if audio is too large to save memory/execution time
            step = max(1, len(raw_data) // (200000 * bytes_per_sample)) * bytes_per_sample
            for i in range(0, len(raw_data) - bytes_per_sample, step):
                # Take first channel sample
                val = struct.unpack_from(fmt, raw_data, i)[0]
                # Normalize sample to [-1.0, 1.0]
                norm_val = val / 32768.0 if sample_width == 2 else val / 128.0
                samples.append(norm_val)

            if not samples:
                return {"status": "error", "message": "No sample frames decoded"}

            # ─── Feature 1: Zero-Crossing Rate (ZCR) ───
            zcr = 0
            for s in range(1, len(samples)):
                if (samples[s] >= 0 and samples[s-1] < 0) or (samples[s] < 0 and samples[s-1] >= 0):
                    zcr += 1
            zcr_rate = zcr / len(samples)

            # ─── Feature 2: RMS Energy & Silence Ratio ───
            square_sum = 0
            silence_frames = 0
            silence_threshold = 0.02
            for s in samples:
                square_sum += s * s
                if abs(s) < silence_threshold:
                    silence_frames += 1
                    
            rms = math.sqrt(square_sum / len(samples))
            silence_ratio = silence_frames / len(samples)

            # ─── Feature 3: Pitch Estimate (Autocorrelation) ───
            # Finds fundamental period in wave cycles
            max_offset = min(len(samples) // 2, 500)
            best_corr = -1
            best_lag = 0
            
            # Precompute squares of all samples
            squares = [s ** 2 for s in samples]
            
            # Prefix sums of squares for O(1) norm calculation
            prefix_squares = [0.0] * (len(samples) + 1)
            for idx, sq in enumerate(squares):
                prefix_squares[idx + 1] = prefix_squares[idx] + sq
                
            for lag in range(20, max_offset): # Focus on voice range (80Hz - 400Hz candidates)
                corr = 0.0
                for i in range(len(samples) - lag):
                    corr += samples[i] * samples[i + lag]
                
                norm_a = prefix_squares[len(samples) - lag]
                norm_b = prefix_squares[len(samples)] - prefix_squares[lag]
                
                norm = math.sqrt(norm_a * norm_b)
                if norm > 0:
                    r = corr / norm
                    if r > best_corr:
                        best_corr = r
                        best_lag = lag
                        
            pitch_hz = frame_rate / best_lag if best_lag > 0 else 120.0

            # ─── Feature 4: Spectral Centroid Estimate (using time-domain derivative) ───
            # High centroid = high frequency content (more sibilants/noise)
            diff_sum = 0
            for i in range(1, len(samples)):
                diff_sum += (samples[i] - samples[i-1]) ** 2
            spectral_centroid_est = math.sqrt(diff_sum / len(samples)) * frame_rate / (2 * math.pi)

            # ─── Vector Construction ───
            # Normalize vector elements for cosine matching
            vector = [
                zcr_rate * 10,
                rms * 5,
                silence_ratio,
                pitch_hz / 500.0,
                spectral_centroid_est / 8000.0
            ]
            
            # Return full features
            return {
                "status": "success",
                "features": {
                    "channels": num_channels,
                    "frame_rate": frame_rate,
                    "zcr_rate": round(zcr_rate, 4),
                    "rms_energy": round(rms, 4),
                    "silence_ratio": round(silence_ratio, 4),
                    "estimated_pitch_hz": round(pitch_hz, 2),
                    "spectral_centroid_est": round(spectral_centroid_est, 2)
                },
                "vector": vector
            }

        except Exception as e:
            logger.exception("Voiceprint extraction failed: %s", e)
            return {"status": "error", "message": str(e)}

    @staticmethod
    def compute_similarity(vector_a: List[float], vector_b: List[float]) -> float:
        """
        Computes the Cosine Similarity between two voiceprint vectors, yielding a matching percentage.
        """
        if not vector_a or not vector_b or len(vector_a) != len(vector_b):
            return 0.0
            
        dot_product = sum(a * b for a, b in zip(vector_a, vector_b))
        norm_a = math.sqrt(sum(a * a for a in vector_a))
        norm_b = math.sqrt(sum(b * b for b in vector_b))
        
        if norm_a == 0 or norm_b == 0:
            return 0.0
            
        similarity = dot_product / (norm_a * norm_b)
        # Convert to percentage [0.0, 100.0]
        return round(max(0.0, min(100.0, similarity * 100.0)), 2)
