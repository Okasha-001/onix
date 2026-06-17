"""
ONIX Standards — DFIR File Parser Harness
Commandment 5: DFIR & Forensic Parser Hardening

All external-file parsers (PCAP, PDF, ZIP, images, binaries) MUST call
validate_file() before reading any content.  This enforces:

  1. Size limit (100 MB hard cap)
  2. Path traversal prevention
  3. Magic-bytes type validation
"""
import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_FILE_SIZE: int = 100 * 1024 * 1024  # 100 MB

# Maps a human-readable type key → tuple of accepted magic-byte prefixes.
MAGIC_BYTES: dict[str, tuple[bytes, ...]] = {
    "jpeg": (b"\xff\xd8\xff",),
    "png":  (b"\x89PNG\r\n\x1a\n",),
    "gif":  (b"GIF87a", b"GIF89a"),
    "bmp":  (b"BM",),
    "webp": (b"RIFF",),          # RIFF....WEBP checked separately if needed
    "pdf":  (b"%PDF",),
    "pcap": (b"\xa1\xb2\xc3\xd4", b"\xd4\xc3\xb2\xa1", b"\x0a\x0d\x0d\x0a"),
    "zip":  (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    "exe":  (b"MZ",),
    "elf":  (b"\x7fELF",),
    "tar":  (b"ustar",),
    "gz":   (b"\x1f\x8b",),
    "7z":   (b"7z\xbc\xaf\x27\x1c",),
    "rar":  (b"Rar!",),
    "doc":  (b"\xd0\xcf\x11\xe0",),
    "docx": (b"PK\x03\x04",),    # DOCX is a ZIP variant
}


def validate_file(
    filepath: "str | Path",
    allowed_types: "list[str] | None" = None,
    allowed_base: "str | Path | None" = None,
) -> Path:
    """
    Validate a file path for safe forensic parsing.

    Checks performed (in order):
        1. Path traversal — file must be inside ``allowed_base`` if given
        2. Existence
        3. Size limit — must be ≤ MAX_FILE_SIZE (100 MB)
        4. Magic bytes — header must match one of ``allowed_types``

    Args:
        filepath: Path to the file to validate
        allowed_types: Optional list of type keys (from MAGIC_BYTES).
            If None, the magic-bytes check is skipped.
        allowed_base: If provided, the file must resolve to a path
            under this directory.  Prevents path-traversal attacks.

    Returns:
        Resolved, validated Path object.

    Raises:
        ValueError: On any security or size violation
        FileNotFoundError: If the file does not exist
    """
    filepath = Path(filepath).resolve()

    # ── 1. Path traversal prevention ──────────────────────────────────────
    if allowed_base is not None:
        allowed_base_resolved = Path(allowed_base).resolve()
        try:
            filepath.relative_to(allowed_base_resolved)
        except ValueError:
            logger.error(
                "path_traversal_detected path=%s allowed_base=%s",
                filepath,
                allowed_base_resolved,
            )
            raise ValueError(
                f"Path traversal detected: '{filepath}' is outside '{allowed_base_resolved}'"
            )

    # ── 2. Existence ───────────────────────────────────────────────────────
    if not filepath.exists():
        raise FileNotFoundError(f"File not found: {filepath}")

    if not filepath.is_file():
        raise ValueError(f"Not a regular file: {filepath}")

    # ── 3. Size limit ─────────────────────────────────────────────────────
    size = os.path.getsize(filepath)
    if size > MAX_FILE_SIZE:
        logger.error(
            "file_size_exceeded path=%s size=%d limit=%d",
            filepath,
            size,
            MAX_FILE_SIZE,
        )
        raise ValueError(
            f"File too large: {size:,} bytes (hard limit is {MAX_FILE_SIZE:,} bytes / 100 MB)"
        )

    # ── 4. Magic bytes validation ──────────────────────────────────────────
    if allowed_types:
        with open(filepath, "rb") as fh:
            header = fh.read(16)

        matched_type = None
        for ft in allowed_types:
            magics = MAGIC_BYTES.get(ft, ())
            if any(header.startswith(m) for m in magics):
                matched_type = ft
                break

        if matched_type is None:
            logger.error(
                "invalid_magic_bytes path=%s header_hex=%s allowed_types=%s",
                filepath,
                header.hex(),
                allowed_types,
            )
            raise ValueError(
                f"File '{filepath.name}' does not match expected type(s) {allowed_types} "
                f"(header: {header[:8].hex()})"
            )

    logger.debug("file_validated path=%s size=%d", filepath, size)
    return filepath
