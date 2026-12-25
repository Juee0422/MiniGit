"""Shared filesystem, validation, serialization, and error helpers for MiniGit."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MINIGIT_DIR_NAME = ".minigit"
OBJECTS_DIR_NAME = "objects"
COMMITS_DIR_NAME = "commits"
REFS_DIR_NAME = "refs"
HEADS_DIR_NAME = "heads"
HEAD_FILE_NAME = "HEAD"
INDEX_FILE_NAME = "index.json"
CONFIG_FILE_NAME = "config.json"

IGNORED_NAMES = frozenset({
    ".git",
    MINIGIT_DIR_NAME,
    "__pycache__",
    ".DS_Store",
})
IGNORED_SUFFIXES = (".pyc", ".pyo")

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
HEX_PREFIX_RE = re.compile(r"^[0-9a-f]{4,64}$")


class MiniGitError(Exception):
    """Base exception for expected, user-facing MiniGit errors."""


class RepositoryNotFoundError(MiniGitError):
    """Raised when a command runs outside an initialized MiniGit repository."""


class InvalidPathError(MiniGitError):
    """Raised when a path escapes the repository or targets internal metadata."""


class ObjectNotFoundError(MiniGitError):
    """Raised when a requested object or commit cannot be found."""


class ObjectCorruptedError(MiniGitError):
    """Raised when stored object data does not match its expected SHA-256 hash."""


def get_minigit_dir(repo_root: Path) -> Path:
    """Return the path to the `.minigit` directory for a repository root."""
    return repo_root / MINIGIT_DIR_NAME


def get_objects_dir(repo_root: Path) -> Path:
    """Return the path to `.minigit/objects`."""
    return get_minigit_dir(repo_root) / OBJECTS_DIR_NAME


def get_commits_dir(repo_root: Path) -> Path:
    """Return the path to `.minigit/commits`."""
    return get_minigit_dir(repo_root) / COMMITS_DIR_NAME


def get_refs_dir(repo_root: Path) -> Path:
    """Return the path to `.minigit/refs`."""
    return get_minigit_dir(repo_root) / REFS_DIR_NAME


def get_heads_dir(repo_root: Path) -> Path:
    """Return the path to `.minigit/refs/heads`."""
    return get_refs_dir(repo_root) / HEADS_DIR_NAME


def get_head_file(repo_root: Path) -> Path:
    """Return the path to `.minigit/HEAD`."""
    return get_minigit_dir(repo_root) / HEAD_FILE_NAME


def get_index_file(repo_root: Path) -> Path:
    """Return the path to `.minigit/index.json`."""
    return get_minigit_dir(repo_root) / INDEX_FILE_NAME


def get_config_file(repo_root: Path) -> Path:
    """Return the path to `.minigit/config.json`."""
    return get_minigit_dir(repo_root) / CONFIG_FILE_NAME


def find_repo_root(start_path: Path | None = None) -> Path:
    """Walk upward from `start_path` (default: cwd) to locate the repository root."""
    current = (start_path or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / MINIGIT_DIR_NAME).is_dir():
            return candidate
    raise RepositoryNotFoundError(
        "Not a MiniGit repository (or any parent directory). "
        "Run 'minigit init' to create one."
    )


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_write_bytes(target: Path, data: bytes) -> None:
    """Write bytes to `target` atomically via a temporary file and `os.replace`."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(data)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def atomic_write_text(target: Path, text: str) -> None:
    """Write UTF-8 text to `target` atomically."""
    atomic_write_bytes(target, text.encode("utf-8"))


def read_json(path: Path, default: Any = None) -> Any:
    """Read JSON from `path`, returning `default` if the file does not exist."""
    if not path.exists():
        return default
    try:
        raw = path.read_text(encoding="utf-8")
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MiniGitError(f"Corrupted JSON file '{path}': {exc}") from exc


def write_json(path: Path, data: Any) -> None:
    """Serialize `data` as readable, sorted JSON and write it atomically."""
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    atomic_write_text(path, text)


def validate_sha256(value: str, label: str = "object ID") -> str:
    """Validate that `value` is a 64-character lowercase hex SHA-256 string."""
    if not SHA256_RE.match(value):
        raise MiniGitError(f"Invalid {label}: '{value}'")
    return value


def is_ignored_path(rel_path: str) -> bool:
    """Return True if a repository-relative POSIX path should be ignored."""
    parts = rel_path.split("/")
    if any(part in IGNORED_NAMES for part in parts):
        return True
    return rel_path.endswith(IGNORED_SUFFIXES)


def normalize_repo_path(
    repo_root: Path,
    raw_path: str,
    *,
    cwd: Path | None = None,
    allow_root: bool = False,
) -> tuple[str, Path]:
    """Resolve `raw_path` and verify it stays strictly inside `repo_root`.

    Returns `(relative_posix_path, resolved_absolute_path)`.
    Raises `InvalidPathError` if the path escapes the repository or targets
    internal `.minigit/` or `.git/` metadata.
    """
    if not raw_path or "\x00" in raw_path:
        raise InvalidPathError(f"Invalid path: '{raw_path}'")

    root = repo_root.resolve()
    base = (cwd or Path.cwd()).resolve()
    candidate_input = Path(raw_path)

    if candidate_input.is_absolute():
        resolved = candidate_input.resolve()
    else:
        resolved = (base / candidate_input).resolve()

    try:
        rel = resolved.relative_to(root)
    except ValueError as exc:
        raise InvalidPathError(
            f"Path '{raw_path}' is outside the repository root '{root}'."
        ) from exc

    rel_posix = rel.as_posix()
    if rel_posix == ".":
        if allow_root:
            return ".", root
        raise InvalidPathError("Repository root is a directory, not a file.")

    first_part = rel.parts[0]
    if first_part in {MINIGIT_DIR_NAME, ".git"}:
        raise InvalidPathError(
            f"Refusing to access internal repository metadata '{rel_posix}'."
        )

    return rel_posix, resolved


def resolve_tracked_path(repo_root: Path, rel_posix: str) -> Path:
    """Validate a stored relative POSIX path and return its absolute Path."""
    if not rel_posix or "\x00" in rel_posix or rel_posix.startswith("/"):
        raise InvalidPathError(f"Invalid tracked path: '{rel_posix}'")

    root = repo_root.resolve()
    parts = Path(rel_posix).parts
    if any(part in {"", ".", ".."} for part in parts):
        raise InvalidPathError(f"Unsafe tracked path: '{rel_posix}'")
    if parts[0] in {MINIGIT_DIR_NAME, ".git"}:
        raise InvalidPathError(f"Refusing to write internal path: '{rel_posix}'")

    resolved = (root / rel_posix).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise InvalidPathError(
            f"Tracked path '{rel_posix}' escapes repository root."
        ) from exc
    return resolved


def remove_empty_parent_dirs(path: Path, stop_at: Path) -> None:
    """Remove empty parent directories of `path` up to (but excluding) `stop_at`."""
    stop = stop_at.resolve()
    current = path.parent.resolve()
    while current != stop:
        try:
            current.relative_to(stop)
        except ValueError:
            break
        try:
            current.rmdir()
        except OSError:
            break
        current = current.parent


def short_hash(digest: str, length: int = 7) -> str:
    """Return a shortened hash string for display."""
    return digest[:length]
