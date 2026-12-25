"""Content-addressed SHA-256 object storage for MiniGit.

Educational note:
Unlike real Git (which prefixes objects with `"<type> <size>\\0"` and
compresses them with zlib inside sharded folders), MiniGit hashes raw file
bytes with SHA-256 and stores them uncompressed at `.minigit/objects/<hash>`.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from .utils import (
    ObjectCorruptedError,
    ObjectNotFoundError,
    atomic_write_bytes,
    get_objects_dir,
    validate_sha256,
)


def hash_bytes(data: bytes) -> str:
    """Calculate the lowercase hexadecimal SHA-256 digest of `data`."""
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path) -> tuple[bytes, str]:
    """Read `path` in binary mode and return `(raw_bytes, sha256_hex)`."""
    data = path.read_bytes()
    return data, hash_bytes(data)


def object_path(repo_root: Path, object_id: str) -> Path:
    """Return the filesystem path for a validated object hash."""
    validated = validate_sha256(object_id, label="object hash")
    return get_objects_dir(repo_root) / validated


def object_exists(repo_root: Path, object_id: str) -> bool:
    """Return True if an object with hash `object_id` is stored."""
    return object_path(repo_root, object_id).is_file()


def store_object(repo_root: Path, data: bytes) -> tuple[str, bool]:
    """Store `data` in the object database.

    Returns `(object_id, created_new)`. If an object with the same hash already
    exists, it is not rewritten (deduplication).
    """
    object_id = hash_bytes(data)
    target = object_path(repo_root, object_id)
    if target.is_file():
        return object_id, False

    atomic_write_bytes(target, data)
    return object_id, True


def read_object(repo_root: Path, object_id: str, *, verify: bool = True) -> bytes:
    """Read and optionally integrity-check an object from `.minigit/objects`."""
    target = object_path(repo_root, object_id)
    if not target.is_file():
        raise ObjectNotFoundError(f"Object '{object_id}' not found in object store.")

    data = target.read_bytes()
    if verify:
        actual = hash_bytes(data)
        if actual != object_id:
            raise ObjectCorruptedError(
                f"Object '{object_id}' is corrupted (actual hash: '{actual}')."
            )
    return data
