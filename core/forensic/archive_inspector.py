"""
ONIX — Forensic Zip/RAR Archive Inspector
==========================================
Inspects the central directory layout of ZIP archives locally using in-memory zipfile logic.
Extracts inner file hierarchies, modifications times, and sizes without extraction risks.
"""
import zipfile
import os
import logging
from datetime import datetime
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class ArchiveInspector:
    """Forensically inspects compressed file packages in-memory to prevent disk execution risk."""

    @staticmethod
    def inspect_zip(filepath: str) -> List[Dict[str, Any]]:
        """
        Parses a ZIP archive in memory and extracts its index file structural logs.
        
        Returns:
            List of dictionaries representing archived document nodes and EXIF timestamps.
        """
        records = []
        if not filepath or not os.path.exists(filepath):
            return records

        try:
            with zipfile.ZipFile(filepath, "r") as z:
                # Iterate through ZipInfo central records
                for info in z.infolist():
                    # Parse modification date tuples (year, month, day, hour, min, sec)
                    dt_tuple = info.date_time
                    dt_obj = datetime(*dt_tuple)
                    
                    records.append({
                        "filename": info.filename,
                        "file_size_bytes": info.file_size,
                        "compress_size_bytes": info.compress_size,
                        "modification_date": dt_obj.isoformat(),
                        "is_directory": info.is_dir(),
                        "compression_type": info.compress_type
                    })

        except Exception as e:
            logger.warning("ZIP inspection failed for file '%s': %s", filepath, e)

        return records
