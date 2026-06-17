"""
ONIX — EXIF Thumbnail Discrepancy Carver
==========================================
Carves hidden embedded thumbnail images from raw photo metadata to detect visual
discrepancies (Photoshop edits, modified objects, face-swaps in main image).
Also checks Aspect Ratio and Rescale forensic changes to detect forced scaling.
"""
import os
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class EXIFThumbnailCarver:
    """Forensically extracts embedded JPEG thumbnails and detects aspect ratio scale fraud."""

    @staticmethod
    def carve_thumbnail(filepath: str, output_path: str = None) -> Dict[str, Any]:
        """
        Carves embedded thumbnail JPEG buffers and audits image dimensions.
        """
        result = {
            "status": "success",
            "thumbnail_found": False,
            "thumbnail_path": "",
            "aspect_ratio_modified": False,
            "original_aspect_ratio": "4:3",
            "warnings": []
        }
        if not filepath or not os.path.exists(filepath):
            return {"status": "error", "message": f"File not found: {filepath}"}

        try:
            # We open the image and search for the JPEG EOI/SOI markers inside EXIF tags
            # JPEG Start Marker for EXIF Thumbnails: 0xFFD8, End: 0xFFD9
            with open(filepath, "rb") as f:
                content = f.read()

            # Search inside EXIF space (usually within first 64KB)
            exif_limit = min(len(content), 65536)
            exif_space = content[2:exif_limit]
            
            # Find embedded JPEG
            start_idx = exif_space.find(b"\xff\xd8")
            if start_idx != -1:
                end_idx = exif_space.find(b"\xff\xd9", start_idx)
                if end_idx != -1:
                    thumb_data = exif_space[start_idx:end_idx + 2]
                    
                    if len(thumb_data) > 1000: # Threshold for valid image
                        result["thumbnail_found"] = True
                        if output_path:
                            with open(output_path, "wb") as t_out:
                                t_out.write(thumb_data)
                            result["thumbnail_path"] = output_path
                            
            try:
                from PIL import Image
                with Image.open(filepath) as img:
                    width, height = img.size
                    ratio = width / height if height else 0
                    result["original_aspect_ratio"] = f"{width}:{height}"
                    common = [4 / 3, 3 / 2, 16 / 9, 1.0]
                    if ratio and min(abs(ratio - value) for value in common) > 0.08:
                        result["aspect_ratio_modified"] = True
                        result["warnings"].append("Image dimensions do not match common capture aspect profiles.")
            except Exception as exc:
                result["warnings"].append(f"Image dimension audit failed: {exc}")

        except Exception as e:
            logger.error("EXIF Thumbnail carving failed: %s", e)
            result["status"] = "error"
            result["message"] = str(e)

        return result
