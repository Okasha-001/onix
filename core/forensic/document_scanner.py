"""
ONIX — Forensic Document Tree & Metadata Scanner
=================================================
Provides pure local document forensics capabilities. Parses binary file structures
of documents (PDF, office XML structures) to inspect their metadata blocks,
extract author real names, creation/modification times, local user directory
paths, and flags anomalies (e.g. clock tampering and forged metadata).
"""
import os
import re
import logging
from datetime import datetime
from typing import Dict, Any

logger = logging.getLogger(__name__)

class DocumentForensicScanner:
    """Forensic metadata scanner and file structure auditor for PDFs and Office documents."""

    @staticmethod
    def scan_document(filepath: str) -> Dict[str, Any]:
        """
        Parses a document binary structure to extract forensic metadata and path signatures.
        
        Returns:
            Dictionary containing metadata fields, local computer paths found, and anomaly reports.
        """
        result = {
            "status": "success",
            "filepath": filepath,
            "filename": os.path.basename(filepath),
            "size_bytes": 0,
            "metadata": {},
            "local_paths": [],
            "anomalies": []
        }

        if not os.path.exists(filepath):
            return {"status": "error", "message": f"File not found: {filepath}"}

        try:
            result["size_bytes"] = os.path.getsize(filepath)
            
            # Read binary file content
            with open(filepath, "rb") as f:
                content_bytes = f.read(1024 * 1024) # Scan first 1MB for performance

            content_str = content_bytes.decode("utf-8", errors="ignore")

            # ─── PDF Binary Metadata Parsing ───
            if filepath.lower().endswith(".pdf"):
                # Search for PDF /Info dictionary blocks
                # PDF timestamps are stored as D:YYYYMMDDHHmmSSOHH'mm'
                author_match = re.search(r"/Author\s*\((.*?)\)", content_str)
                creator_match = re.search(r"/Creator\s*\((.*?)\)", content_str)
                producer_match = re.search(r"/Producer\s*\((.*?)\)", content_str)
                created_match = re.search(r"/CreationDate\s*\(D:(.*?)\)", content_str)
                modified_match = re.search(r"/ModDate\s*\(D:(.*?)\)", content_str)

                if author_match:
                    result["metadata"]["author"] = author_match.group(1).strip()
                if creator_match:
                    result["metadata"]["creator"] = creator_match.group(1).strip()
                if producer_match:
                    result["metadata"]["producer"] = producer_match.group(1).strip()
                if created_match:
                    result["metadata"]["creation_date_raw"] = created_match.group(1)
                    # Parse standard PDF format: YYYYMMDDHHMMSS
                    c_date = DocumentForensicScanner._parse_pdf_date(created_match.group(1))
                    if c_date:
                        result["metadata"]["creation_date"] = c_date.isoformat()
                if modified_match:
                    result["metadata"]["modification_date_raw"] = modified_match.group(1)
                    m_date = DocumentForensicScanner._parse_pdf_date(modified_match.group(1))
                    if m_date:
                        result["metadata"]["modification_date"] = m_date.isoformat()

            # ─── Office (DOCX/XLSX) Binary Metadata Parsing ───
            elif filepath.lower().endswith((".docx", ".xlsx", ".pptx")):
                # Search in XML core properties: <dc:creator>, <cp:lastModifiedBy>, <dcterms:created>, <dcterms:modified>
                creator_match = re.search(r"<dc:creator>(.*?)</dc:creator>", content_str)
                modifiedby_match = re.search(r"<cp:lastModifiedBy>(.*?)</cp:lastModifiedBy>", content_str)
                created_match = re.search(r"<dcterms:created[^>]*>(.*?)</dcterms:created>", content_str)
                modified_match = re.search(r"<dcterms:modified[^>]*>(.*?)</dcterms:modified>", content_str)

                if creator_match:
                    result["metadata"]["author"] = creator_match.group(1).strip()
                if modifiedby_match:
                    result["metadata"]["last_modifier"] = modifiedby_match.group(1).strip()
                if created_match:
                    result["metadata"]["creation_date"] = created_match.group(1).strip()
                if modified_match:
                    result["metadata"]["modification_date"] = modified_match.group(1).strip()

            # ─── Extract Embedded Local Computer Directories ───
            # Scans for paths matching user folder profiles: C:/Users/name/... or /home/name/...
            win_paths = re.findall(r"[a-zA-Z]:\\[Uu]sers\\[a-zA-Z0-9_\-\. ]+\\[a-zA-Z0-9_\-\.\\ ]+", content_str)
            linux_paths = re.findall(r"/[hH]ome/[a-zA-Z0-9_\-\.]+/[a-zA-Z0-9_\-\./]+", content_str)
            
            found_paths = set(win_paths + linux_paths)
            result["local_paths"] = list(found_paths)

            # ─── Clock Tampering & Anachronism Detection ───
            # Verify if internal metadata creation time is younger than operating system creation time
            os_ctime = os.path.getctime(filepath)
            os_cdate = datetime.fromtimestamp(os_ctime)
            
            internal_cdate_str = result["metadata"].get("creation_date")
            if internal_cdate_str:
                try:
                    # Parse simplified ISO string
                    internal_cdate = datetime.fromisoformat(internal_cdate_str.replace("Z", "+00:00")).replace(tzinfo=None)
                    # If internal creation date is significantly newer than the file OS system birth, flag discrepancy
                    if (internal_cdate - os_cdate).total_seconds() > 3600.0 * 24.0: # more than 24 hours newer
                        result["anomalies"].append({
                            "type": "chrono_anachronism",
                            "severity": "high",
                            "msg": (
                                f"Clock Tampering Detected: Document internal creation date ({internal_cdate}) "
                                f"is newer than the OS file system storage timestamp ({os_cdate}) by "
                                f"{(internal_cdate - os_cdate).days} days. Suggests forged metadata or an alibi forge."
                            )
                        })
                except Exception as exc:
                    result["anomalies"].append({
                        "type": "metadata_date_parse_error",
                        "severity": "low",
                        "msg": str(exc),
                    })

        except Exception as e:
            logger.exception("Document scanning failed: %s", e)
            result["status"] = "error"
            result["message"] = str(e)

        return result

    @staticmethod
    def _parse_pdf_date(date_str: str) -> Any:
        """Parses standard PDF datetime format: YYYYMMDDHHMMSS."""
        try:
            # Clean string
            clean = re.sub(r"[^0-9]", "", date_str)
            if len(clean) >= 8:
                year = int(clean[0:4])
                month = int(clean[4:6])
                day = int(clean[6:8])
                hour = int(clean[8:10]) if len(clean) >= 10 else 0
                minute = int(clean[10:12]) if len(clean) >= 12 else 0
                second = int(clean[12:14]) if len(clean) >= 14 else 0
                return datetime(year, month, day, hour, minute, second)
        except Exception as exc:
            logger.debug("PDF date parse failed for '%s': %s", date_str, exc)
        return None
