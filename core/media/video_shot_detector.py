"""
ONIX — Forensic Video Shot-Detection & Keyframe Ingestor
=========================================================
Provides pure local video forensics capabilities. Decodes video files frame-by-frame,
downsamples frames to calculate pixel intensity changes, detects shot boundaries
(scene changes) without GPU load, and extracts full-resolution keyframes for
ingestion into downstream forensics agents (EXIF, ELA, OCR, etc.).
"""
import os
import logging
from pathlib import Path
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class VideoShotDetector:
    """Forensic video scene-change boundary detector and keyframe extractor."""

    @staticmethod
    def detect_keyframes(video_path: str, output_dir: str = "data/temp_keyframes",
                         threshold: float = 25.0, sample_interval: int = 10) -> List[str]:
        """
        Analyzes a video file to detect scene shifts and saves keyframes.
        
        Args:
            video_path: Path to the input video file.
            output_dir: Directory where keyframes will be saved.
            threshold: Pixel intensity shift percentage threshold.
            sample_interval: Number of frames to skip for low CPU load.
            
        Returns:
            List of absolute paths to extracted keyframe images.
        """
        keyframe_paths = []
        os.makedirs(output_dir, exist_ok=True)
        video_name = Path(video_path).stem

        # Try to import cv2 for local video processing
        try:
            import cv2
        except ImportError:
            logger.error("OpenCV is required for real video shot detection.")
            return []

        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                logger.error("Failed to open video file: %s", video_path)
                return []

            frame_count = 0
            prev_gray = None
            extracted_count = 0
            
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                    
                # Skip frames to reduce CPU load
                if frame_count % sample_interval == 0:
                    # Convert to grayscale and downsample to 64x64 for lightning-fast diffing
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    small_gray = cv2.resize(gray, (64, 64))
                    
                    if prev_gray is not None:
                        # Compute absolute difference
                        diff = cv2.absdiff(small_gray, prev_gray)
                        mean_diff = float(diff.mean())
                        
                        # Check if average pixel intensity change exceeds threshold (out of 255)
                        if mean_diff > threshold:
                            extracted_count += 1
                            kp = os.path.abspath(os.path.join(output_dir, f"{video_name}_scene_{extracted_count}.jpg"))
                            # Save full-resolution frame as keyframe
                            cv2.imwrite(kp, frame)
                            keyframe_paths.append(kp)
                            logger.info("Shot boundary detected at frame %d, saved keyframe: %s", frame_count, kp)
                            
                    prev_gray = small_gray
                    
                frame_count += 1
                
            cap.release()
            
            # If video is extremely short and no keyframes detected, save first and last frame
            if not keyframe_paths:
                cap = cv2.VideoCapture(video_path)
                ret, frame = cap.read()
                if ret:
                    kp = os.path.abspath(os.path.join(output_dir, f"{video_name}_scene_start.jpg"))
                    cv2.imwrite(kp, frame)
                    keyframe_paths.append(kp)
                cap.release()

        except Exception as e:
            logger.exception("Error during video shot detection: %s", e)

        return keyframe_paths
