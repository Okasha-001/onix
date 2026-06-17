"""
ONIX — JPEG Marker Hex Header Checker
=====================================
Provides pure local digital forensics capabilities on image files.
Opens files in raw binary mode to audit standard JPEG hex markers:
  - Validates Start of Image (SOI): 0xFFD8
  - Validates End of Image (EOI): 0xFFD9
  - Scans for "Trailing Bytes" occurring after the legal EOI boundary
    (steganography blocks, embedded zip files, hidden txt payloads).
"""
import os
import re
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class JPEGHexChecker:
    """Forensic binary analyzer for auditing JPEG markers and hidden payload streams."""

    @staticmethod
    def audit_jpeg(filepath: str) -> Dict[str, Any]:
        """
        Performs a deep binary hex audit on a target JPEG image.
        
        Args:
            filepath: Path to the image file.
            
        Returns:
            Dictionary containing binary status, magic bytes matches, and steganography alerts.
        """
        result = {
            "status": "success",
            "filepath": filepath,
            "filename": os.path.basename(filepath),
            "size_bytes": 0,
            "is_valid_jpeg": False,
            "soi_marker": "",
            "eoi_marker": "",
            "has_trailing_payload": False,
            "trailing_payload_size_bytes": 0,
            "extracted_text_signatures": [],
            "warnings": []
        }

        if not os.path.exists(filepath):
            return {"status": "error", "message": f"File not found: {filepath}"}

        try:
            result["size_bytes"] = os.path.getsize(filepath)
            
            with open(filepath, "rb") as f:
                content = f.read()

            if len(content) < 4:
                result["warnings"].append("File size too small to represent a valid image structure.")
                return result

            # 1. Inspect SOI (Start of Image) marker: first 2 bytes must be 0xFFD8
            soi_bytes = content[0:2]
            soi_hex = soi_bytes.hex().upper()
            result["soi_marker"] = soi_hex
            
            if soi_bytes == b"\xff\xd8":
                result["is_valid_jpeg"] = True
            else:
                result["warnings"].append(f"Invalid JPEG Header: Start of Image (SOI) is '{soi_hex}', expected 'FFD8'.")

            # 2. Search for EOI (End of Image) marker: 0xFFD9
            # In a normal JPEG, the file ends with 0xFFD9. If 0xFFD9 occurs earlier, there is trailing data.
            eoi_index = content.find(b"\xff\xd9")
            
            if eoi_index == -1:
                result["is_valid_jpeg"] = False
                result["warnings"].append("Invalid JPEG Structure: End of Image (EOI) marker 'FFD9' not found in file.")
                return result

            result["eoi_marker"] = "FFD9"

            # 3. Audit trailing payload (steganography check)
            # Trailing data begins exactly after 0xFFD9 (eoi_index + 2)
            eoi_end_index = eoi_index + 2
            
            if eoi_end_index < len(content):
                # Extra data detected!
                result["has_trailing_payload"] = True
                trailing_data = content[eoi_end_index:]
                result["trailing_payload_size_bytes"] = len(trailing_data)

                # Extract any ASCII readable strings from the trailing payload (3+ readable chars)
                readable_strings = re.findall(b"[a-zA-Z0-9_\\-\\.\\@\\:\\/ ]{3,100}", trailing_data)
                cleaned_strings = []
                for s in readable_strings:
                    try:
                        decoded = s.decode("ascii").strip()
                        if decoded:
                            cleaned_strings.append(decoded)
                    except Exception:
                        continue
                
                result["extracted_text_signatures"] = list(set(cleaned_strings))[:10] # limit to top 10

                result["warnings"].append(
                    f"Forensic Steganography Threat: Detected {len(trailing_data)} trailing bytes "
                    f"appended after the EOI image marker. Indicates hidden data payloads "
                    f"or embedded file packages (Zip/Steg)."
                )
            else:
                logger.info("JPEG Hex Checker: File %s is clean (no trailing bytes)", result["filename"])

        except Exception as e:
            logger.exception("JPEG hex audit failed: %s", e)
            result["status"] = "error"
            result["message"] = str(e)

        return result
