"""
ONIX — Office Document Hidden Metadata Stripper & Revision Carver
==================================================================
Unpacks XML document streams inside office files (DOCX/XLSX) in memory.
Carves deleted revision streams, hidden metadata values, and digital watermarks.
"""
import zipfile
import re
import os
import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

class OfficeDocumentStripper:
    """Forensically scans DOCX/XLSX zip directories to carve revision XML histories and OLE objects."""

    @staticmethod
    def carve_revisions(filepath: str) -> Dict[str, Any]:
        """
        Parses core Office document XML streams to recover metadata and deleted text traces.
        """
        result = {
            "status": "success",
            "has_hidden_revisions": False,
            "deleted_texts": [],
            "ole_objects": [],
            "is_watermarked": False,
            "watermark_signatures": []
        }
        if not filepath or not os.path.exists(filepath):
            return {"status": "error", "message": f"File not found: {filepath}"}

        try:
            with zipfile.ZipFile(filepath, "r") as z:
                # 1. Check for OLE embedded objects (OLE objects contain external hidden files)
                for f in z.namelist():
                    if "embeddings" in f or "oleObject" in f:
                        result["ole_objects"].append(os.path.basename(f))
                        
                # 2. Parse main text XML stream for tracking modifications (w:del tag)
                # Word stores deleted text directly inside w:del tags inside document.xml
                if "word/document.xml" in z.namelist():
                    doc_xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
                    
                    # Match <w:delText>deleted text</w:delText> or <w:del>...</w:del>
                    del_matches = re.findall(r"<w:delText[^>]*>(.*?)</w:delText>", doc_xml)
                    if del_matches:
                        result["has_hidden_revisions"] = True
                        result["deleted_texts"] = [t.strip() for t in del_matches if t.strip()]

                    # Check for watermark signatures in document layout
                    watermark_matches = re.findall(r"watermark|CONFIDENTIAL|SECRET", doc_xml, re.IGNORECASE)
                    if watermark_matches:
                        result["is_watermarked"] = True
                        result["watermark_signatures"] = list(set(watermark_matches))

        except Exception as e:
            logger.warning("Office metadata carving failed for '%s': %s", filepath, e)
            result["status"] = "error"

        return result
