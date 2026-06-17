"""
ONIX Standards — Master Prompt v5.0 Compliance Layer
Shared utilities enforcing the 14 Commandments across all modules.
"""
from .ai_provenance import build_provenance
from .dfir_harness import validate_file, MAX_FILE_SIZE, MAGIC_BYTES

__all__ = ["build_provenance", "validate_file", "MAX_FILE_SIZE", "MAGIC_BYTES"]
