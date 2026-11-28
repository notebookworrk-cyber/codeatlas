"""Content hashing (sha256, streamed)."""

from __future__ import annotations

import hashlib

_CHUNK = 65536


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint_repository(root_path: str) -> str:
    """Stable fingerprint from canonical root path (not content)."""
    return hashlib.sha256(root_path.encode("utf-8", "surrogatepass")).hexdigest()[:32]
