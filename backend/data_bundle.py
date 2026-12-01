"""Reject incomplete or modified data snapshots before loading coaching data."""
import hashlib
from pathlib import Path


def text_sha256(content: bytes) -> str:
    """Git may check out these JSON/Markdown files with LF or CRLF on Windows."""
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def verify_bundle(root: Path, version: dict):
    for relative, expected in version.get("artifacts_sha256", {}).items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise RuntimeError(f"Incomplete TFT data bundle: {relative}. Run scripts/update_data.py again.")
        if text_sha256(path.read_bytes()) != expected:
            raise RuntimeError(f"TFT data bundle checksum mismatch: {relative}. Run scripts/update_data.py again.")
