"""
ONIX — Invisible Layer & Hidden Text Document Forensics
======================================================
Provides pure local document forensics capabilities. Parses raw text stream operators
inside document containers (PDF) to audit text rendering instructions:
  - Detects "Zero-Font Hidden Text" (font size operators less than 0.5 Tf).
  - Detects "White-on-White Text" (non-stroke color operator '1 1 1 rg' or '1 1 1 RG'
    rendering text identical to standard white document canvas background).
"""
import os
import re
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class HiddenTextDetector:
    """Audits PDF layout streams to find hidden text layers and zero-font structures."""

    @staticmethod
    def scan_for_hidden_text(filepath: str) -> Dict[str, Any]:
        """
        Parses a PDF file stream to extract visually invisible or hidden text layers.
        
        Args:
            filepath: Path to the PDF file.
            
        Returns:
            Dictionary containing audit status, hidden layers found, and text extracts.
        """
        result = {
            "status": "success",
            "filepath": filepath,
            "filename": os.path.basename(filepath),
            "hidden_layers_detected": False,
            "zero_font_strings": [],
            "white_text_strings": [],
            "warnings": []
        }

        if not os.path.exists(filepath):
            return {"status": "error", "message": f"File not found: {filepath}"}

        try:
            with open(filepath, "rb") as f:
                content_bytes = f.read()

            content_str = content_bytes.decode("utf-8", errors="ignore")

            # ─── 1. Scan for Zero-Font Sizing ───
            # PDF Tf operator syntax: /FontName [fontSize] Tf
            # Matches font sizes like 0, 0.01, 0.1, 0.3, 0.4
            zero_font_matches = re.finditer(r"/([a-zA-Z0-9_\-+]+)\s+([0-9\.]+)\s+Tf\s*(.*?)\s*Tj", content_str, re.DOTALL)
            for match in zero_font_matches:
                font_name = match.group(1)
                font_size = float(match.group(2))
                text_payload_raw = match.group(3)

                if font_size < 0.5:
                    # Zero-font hidden text!
                    clean_text = HiddenTextDetector._clean_pdf_text_payload(text_payload_raw)
                    if clean_text:
                        result["hidden_layers_detected"] = True
                        result["zero_font_strings"].append({
                            "font": font_name,
                            "size": font_size,
                            "text": clean_text
                        })

            # ─── 2. Scan for White-on-White Text (rg/RG operators) ───
            # PDF RGB fill color syntax: [r] [g] [b] rg (values are 0.0 to 1.0)
            # White text: 1 1 1 rg or 1.0 1.0 1.0 rg (or very near: > 0.98)
            # Look for color operators followed by text operators
            color_matches = re.finditer(
                r"([0-9\.]+)\s+([0-9\.]+)\s+([0-9\.]+)\s+[rR][gG]\s*(.*?)\s*(?:Tj|TJ)",
                content_str,
                re.DOTALL
            )
            for match in color_matches:
                r = float(match.group(1))
                g = float(match.group(2))
                b = float(match.group(3))
                text_payload_raw = match.group(4)

                # Check if color is virtually white (all channels > 0.98)
                if r > 0.98 and g > 0.98 and b > 0.98:
                    clean_text = HiddenTextDetector._clean_pdf_text_payload(text_payload_raw)
                    if clean_text:
                        result["hidden_layers_detected"] = True
                        result["white_text_strings"].append({
                            "color_rgb": (r, g, b),
                            "text": clean_text
                        })

            # Compile warnings
            if result["zero_font_strings"]:
                result["warnings"].append(
                    f"Invisible Sizing Threat: Detected {len(result['zero_font_strings'])} zero-font text blocks "
                    f"rendered at sizes smaller than 0.5px. Exposes hidden codes/words."
                )
            if result["white_text_strings"]:
                result["warnings"].append(
                    f"White-on-White Canvas Threat: Detected {len(result['white_text_strings'])} white-on-white text "
                    f"operators matching document canvas background. Exposes data smuggling channels."
                )

        except Exception as e:
            logger.exception("Hidden text document audit failed: %s", e)
            result["status"] = "error"
            result["message"] = str(e)

        return result

    @staticmethod
    def _clean_pdf_text_payload(raw_payload: str) -> str:
        """Cleans and extracts ASCII characters from a raw PDF Tj/TJ block."""
        # Find string inside parentheses: (My Text)
        match = re.search(r"\((.*?)\)", raw_payload)
        if match:
            return match.group(1).strip()
        # Find hex block: <4D792054657874>
        hex_match = re.search(r"<(.*?)>", raw_payload)
        if hex_match:
            try:
                hex_str = hex_match.group(1).replace(" ", "")
                return bytes.fromhex(hex_str).decode("ascii", errors="ignore").strip()
            except ValueError as exc:
                logger.debug("Invalid PDF hex payload ignored: %s", exc)
        return ""
