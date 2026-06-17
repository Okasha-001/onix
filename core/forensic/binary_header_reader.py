"""
ONIX — PE/ELF Binary Structural Header Reader
==============================================
Forensically parses static executable headers (Windows PE .exe and Linux ELF)
to extract compilation timestamps and architectures without executing the binary.
"""
import struct
import os
import logging
from datetime import datetime, timezone
from typing import Dict, Any

logger = logging.getLogger(__name__)

class BinaryHeaderReader:
    """Forensic binary static analyzer for PE/ELF headers."""

    @staticmethod
    def audit_binary(filepath: str) -> Dict[str, Any]:
        """
        Parses executable binary structure to extract headers.
        
        Returns:
            Dict containing binary details, compile timestamp, and architecture.
        """
        result = {
            "status": "success",
            "filepath": filepath,
            "filename": os.path.basename(filepath),
            "size_bytes": 0,
            "format": "Unknown Format",
            "architecture": "Unknown Architecture",
            "compile_date": "",
            "is_malicious_obfuscation_suspected": False
        }
        if not filepath or not os.path.exists(filepath):
            return {"status": "error", "message": f"File not found: {filepath}"}

        try:
            result["size_bytes"] = os.path.getsize(filepath)
            
            with open(filepath, "rb") as f:
                magic = f.read(4)
                
            if len(magic) < 4:
                return result

            if magic[0:2] == b"MZ":
                with open(filepath, "rb") as f:
                    f.seek(0x3C)
                    pe_offset_bytes = f.read(4)
                    if len(pe_offset_bytes) == 4:
                        pe_offset = struct.unpack("<I", pe_offset_bytes)[0]
                        f.seek(pe_offset)
                        pe_sig = f.read(4)
                        if pe_sig == b"PE\x00\x00":
                            result["format"] = "Windows PE Executable (.EXE)"
                            file_header = f.read(20)
                            if len(file_header) == 20:
                                machine = struct.unpack("<H", file_header[0:2])[0]
                                timestamp = struct.unpack("<I", file_header[4:8])[0]
                                if machine == 0x8664:
                                    result["architecture"] = "64-bit (x64)"
                                elif machine == 0x014C:
                                    result["architecture"] = "32-bit (x86)"
                                elif machine == 0xAA64:
                                    result["architecture"] = "ARM64"
                                elif machine == 0x01C0:
                                    result["architecture"] = "ARM"
                                dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
                                result["compile_date"] = dt.isoformat()
                        else:
                            result["status"] = "invalid"
                            result["format"] = "Invalid PE: MZ without PE signature"

            elif magic == b"\x7fELF":
                result["format"] = "Linux ELF Executable"
                with open(filepath, "rb") as f:
                    f.seek(4)
                    elf_class = f.read(1)[0]
                    endian = f.read(1)[0]
                    if elf_class == 1:
                        result["architecture"] = "32-bit"
                    elif elf_class == 2:
                        result["architecture"] = "64-bit"
                    result["endianness"] = "little" if endian == 1 else "big" if endian == 2 else "unknown"
                result["compile_date"] = ""
            else:
                result["status"] = "unsupported"

        except Exception as e:
            result["status"] = "error"
            result["message"] = str(e)
            logger.error("Static binary header audit failed: %s", e)

        return result
