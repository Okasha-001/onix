"""
ONIX — Deep EXIF & Metadata Analyzer
====================================
Extracts deep metadata from image files including:
  - Camera brand, model, lens details
  - Date and time taken
  - Software edits / alterations
  - Embedded GPS coordinates (converted to decimal degrees)
"""
import os
import logging
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS

logger = logging.getLogger(__name__)

class ExifAnalyzer:
    """Extracts and decodes EXIF metadata from image files."""

    @staticmethod
    def analyze(filepath: str) -> dict:
        """
        Analyze an image file and return its deep EXIF metadata.
        
        Args:
            filepath: Path to the image file
            
        Returns:
            Dict containing metadata and geolocation
        """
        result = {
            "status": "not_found",
            "metadata": {},
            "gps": None,
            "camera": {},
            "software": None,
            "timestamp": None,
        }

        if not filepath or not os.path.exists(filepath):
            logger.warning("File does not exist: %s", filepath)
            return result

        try:
            with Image.open(filepath) as img:
                result["status"] = "found"
                result["metadata"]["format"] = img.format
                result["metadata"]["mode"] = img.mode
                result["metadata"]["size"] = f"{img.width}x{img.height}"
                
                # Fetch raw EXIF
                exif_data = img._getexif()
                if not exif_data:
                    return result

                decoded = {}
                for tag, value in exif_data.items():
                    decoded_tag = TAGS.get(tag, tag)
                    decoded[decoded_tag] = value

                # Extract standard fields
                if "Make" in decoded or "Model" in decoded:
                    result["camera"] = {
                        "make": str(decoded.get("Make", "")).strip(),
                        "model": str(decoded.get("Model", "")).strip(),
                        "lens": str(decoded.get("LensModel", "Unknown")).strip(),
                    }

                result["software"] = decoded.get("Software")
                result["timestamp"] = decoded.get("DateTimeOriginal") or decoded.get("DateTime")

                # Extract GPS
                gps_info = decoded.get("GPSInfo")
                if gps_info:
                    gps_data = {}
                    for t in gps_info:
                        sub_tag = GPSTAGS.get(t, t)
                        gps_data[sub_tag] = gps_info[t]

                    lat = ExifAnalyzer._get_decimal_coordinates(
                        gps_data.get("GPSLatitude"), gps_data.get("GPSLatitudeRef")
                    )
                    lng = ExifAnalyzer._get_decimal_coordinates(
                        gps_data.get("GPSLongitude"), gps_data.get("GPSLongitudeRef")
                    )

                    if lat is not None and lng is not None:
                        result["gps"] = {
                            "lat": lat,
                            "lng": lng,
                            "altitude": float(gps_data.get("GPSAltitude", 0.0)) if "GPSAltitude" in gps_data else None,
                        }

                # Store all decodable text fields in general metadata
                for k, v in decoded.items():
                    if k not in ["GPSInfo", "MakerNote", "UserComment"] and isinstance(v, (str, int, float)):
                        result["metadata"][k] = v

        except Exception as e:
            logger.exception("Error extracting EXIF from %s: %s", filepath, e)
            result["status"] = "error"
            result["error"] = str(e)

        return result

    @staticmethod
    def _get_decimal_coordinates(coord, ref) -> float:
        """Convert GPS degree/minute/seconds to decimal degrees."""
        if not coord or not ref:
            return None

        try:
            # Degrees, minutes, seconds
            d = float(coord[0])
            m = float(coord[1])
            s = float(coord[2])

            decimal = d + (m / 60.0) + (s / 3600.0)
            if ref in ["S", "W"]:
                decimal = -decimal
            return decimal
        except Exception:
            return None
