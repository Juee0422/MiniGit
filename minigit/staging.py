"""Staging index management (`.minigit/index.json`) and `minigit add` logic.

Educational note:
MiniGit uses a simplified *delta* staging index that records only the files
staged since the latest commit (`HEAD`):
- `{ "path/to/file": "<sha256>" }` for staged additions/modifications.
- `{ "path/to/file": null }` for staged deletions.
The index is cleared to `{}` after every successful commit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .commits import get_head_files
from .objects import hash_file, store_object
from .utils import (
    MiniGitError,
    get_index_file,
    is_ignored_path,
    normalize_repo_path,
    read_json,
    validate_sha256,
    write_json,
)


@dataclass
class AddResult:
    """Summary of a `minigit add` operation."""

    staged: list[tuple[str, str, bool]] = field(default_factory=list)  # (path, hash, is_new_obj)
    deleted: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)


def load_index(repo_root: Path) -> dict[str, str | None]:
    """Load the staging index mapping `{relative_posix_path: sha256_or_None}`."""
    data = read_json(get_index_file(repo_root), default={})
    if not isinstance(data, dict):
        raise MiniGitError("Invalid index.json format; expected a JSON object.")

    validated: dict[str, str | None] = {}
    for key, value in data.items():
        if value is None:
            validated[str(key)] = None
        else:
            validated[str(key)] = validate_sha256(str(value), label=f"staged hash for '{key}'")
    return validated


def save_index(repo_root: Path, index: dict[str, str | None]) -> None:
    """Persist the staging index atomically."""
    write_json(get_index_file(repo_root), dict(sorted(index.items())))


def clear_index(repo_root: Path) -> None:
    """Reset the staging index to empty after a successful commit."""
    save_index(repo_root, {})


def _collect_dir_files(repo_root: Path, directory: Path) -> list[tuple[str, Path]]:
    """Recursively collect all non-ignored files inside `directory`."""
    root = repo_root.resolve()
    collected: list[tuple[str, Path]] = []
    for entry in sorted(directory.rglob("*")):
        if not entry.is_file():
            continue
        try:
            rel = entry.resolve().relative_to(root).as_posix()
        except ValueError:
            # Skip symlinks resolving outside the repository root
            continue
        if is_ignored_path(rel):
            continue
        collected.append((rel, entry))
    return collected


def add_paths(
    repo_root: Path,
    raw_paths: list[str],
    *,
    cwd: Path | None = None,
) -> AddResult:
    """Stage one or more files, directories (recursively), or tracked deletions."""
    if not raw_paths:
        raise MiniGitError("No paths specified. Usage: minigit add <path>...")

    index = load_index(repo_root)
    head_files = get_head_files(repo_root)
    result = AddResult()

    def stage_existing_file(rel_path: str, abs_path: Path) -> None:
        data, _ = hash_file(abs_path)
        object_id, is_new = store_object(repo_root, data)
        if head_files.get(rel_path) == object_id:
            # Matches HEAD again: drop any stale staged entry
            index.pop(rel_path, None)
            result.unchanged.append(rel_path)
            return
        if index.get(rel_path) == object_id:
            result.unchanged.append(rel_path)
            return
        index[rel_path] = object_id
        result.staged.append((rel_path, object_id, is_new))

    for raw_path in raw_paths:
        rel_path, abs_path = normalize_repo_path(
            repo_root, raw_path, cwd=cwd, allow_root=True
        )

        if abs_path.is_dir():
            files = _collect_dir_files(repo_root, abs_path)
            for file_rel, file_abs in files:
                stage_existing_file(file_rel, file_abs)

            # Also stage deletions of tracked files that resided inside this directory
            prefix = "" if rel_path == "." else f"{rel_path}/"
            for tracked in sorted(head_files):
                if tracked.startswith(prefix) and not (repo_root / tracked).exists():
                    if index.get(tracked) is not None or tracked not in index:
                        index[tracked] = None
                        result.deleted.append(tracked)
            continue

        if abs_path.is_file():
            stage_existing_file(rel_path, abs_path)
            continue

        # Path does not exist on disk — allow staging deletion if tracked in HEAD
        if rel_path in head_files:
            if rel_path not in index or index[rel_path] is not None:
                index[rel_path] = None
                result.deleted.append(rel_path)
            else:
                result.unchanged.append(rel_path)
            continue

        raise MiniGitError(f"Path '{raw_path}' does not exist.")

    save_index(repo_root, index)
    return result
