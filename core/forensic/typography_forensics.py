"""
ONIX — Typography Forensics & Font-Forgery Profiler
===================================================
Forensically inspects PDF typography structures to extract embedded fonts
and checks them against known font-creation dates to detect historical document forgery.
"""
import re
import os
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class TypographyForensics:
    """Audits document typography fonts to detect timeline inconsistencies (Font-forgery)."""

    # Static index of popular font release dates
    FONT_RELEASE_DATES = {
        "calibri": 2007,
        "aptos": 2023,
        "helvetica_neue": 1983,
        "consolas": 2007,
        "arial": 1982,
        "times_new_roman": 1932,
        "cambria": 2007
    }

    @staticmethod
    def audit_fonts(filepath: str, claimed_year: int) -> Dict[str, Any]:
        """
        Extracts embedded fonts and flags timeline discrepancies.
        """
        result = {
            "status": "success",
            "embedded_fonts": [],
            "forgery_detected": False,
            "discrepancies": []
        }
        if not filepath or not os.path.exists(filepath):
            return {"status": "error", "message": f"File not found: {filepath}"}

        try:
            with open(filepath, "rb") as f:
                content = f.read()
            content_str = content.decode("utf-8", errors="ignore")

            # PDF embedded font pattern: /BaseFont /FontName
            matches = re.findall(r"/BaseFont\s*/([a-zA-Z0-9_\-\+]+)", content_str)
            fonts = list(set(matches))
            result["embedded_fonts"] = fonts

            for font in fonts:
                font_clean = font.lower()
                # Clean prefix tags (e.g. ABCDEF+Calibri -> calibri)
                if "+" in font_clean:
                    font_clean = font_clean.split("+")[1]
                
                # Check for timeline inconsistencies
                if font_clean in TypographyForensics.FONT_RELEASE_DATES:
                    release_year = TypographyForensics.FONT_RELEASE_DATES[font_clean]
                    if release_year > claimed_year:
                        result["forgery_detected"] = True
                        result["discrepancies"].append({
                            "font": font,
                            "release_year": release_year,
                            "claimed_year": claimed_year,
                            "msg": (
                                f"Typography Timeline Discrepancy: Font '{font}' was released in {release_year}, "
                                f"but the document claims to have been created in {claimed_year}. "
                                f"Suggests back-dated document forgery."
                            )
                        })

        except Exception as e:
            logger.error("Typography forensics failed: %s", e)

        return result
