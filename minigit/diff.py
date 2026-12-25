"""Unified diff generation for working tree and staged changes."""

from __future__ import annotations

import difflib
from pathlib import Path

from .commits import get_head_files
from .objects import hash_bytes, read_object
from .staging import load_index
from .utils import resolve_tracked_path


def _is_binary(data: bytes) -> bool:
    """Heuristically detect binary data using null bytes or invalid UTF-8."""
    if b"\x00" in data:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def _format_pair_diff(
    rel_path: str,
    old_data: bytes | None,
    new_data: bytes | None,
) -> str:
    """Format a unified diff between `old_data` and `new_data` for `rel_path`."""
    if old_data == new_data:
        return ""

    old_label = "/dev/null" if old_data is None else f"a/{rel_path}"
    new_label = "/dev/null" if new_data is None else f"b/{rel_path}"

    old_bytes = b"" if old_data is None else old_data
    new_bytes = b"" if new_data is None else new_data

    header = f"diff --minigit a/{rel_path} b/{rel_path}\n"
    if _is_binary(old_bytes) or _is_binary(new_bytes):
        return f"{header}Binary files {old_label} and {new_label} differ\n"

    old_lines = old_bytes.decode("utf-8").splitlines(keepends=True)
    new_lines = new_bytes.decode("utf-8").splitlines(keepends=True)

    diff_lines = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=old_label,
            tofile=new_label,
        )
    )
    if not diff_lines:
        return ""

    # Ensure clean trailing newline after each hunk block
    rendered = "".join(
        line if line.endswith("\n") else f"{line}\n\\ No newline at end of file\n"
        for line in diff_lines
    )
    return f"{header}{rendered}"


def diff_working_tree(repo_root: Path) -> str:
    """Compare current working-tree files against the latest commit (`HEAD`)."""
    head_files = get_head_files(repo_root)
    chunks: list[str] = []

    for rel_path in sorted(head_files):
        head_hash = head_files[rel_path]
        abs_path = resolve_tracked_path(repo_root, rel_path)
        if abs_path.is_file():
            new_data = abs_path.read_bytes()
            if hash_bytes(new_data) == head_hash:
                continue
        else:
            new_data = None

        old_data = read_object(repo_root, head_hash, verify=True)
        chunk = _format_pair_diff(rel_path, old_data, new_data)
        if chunk:
            chunks.append(chunk)

    return "".join(chunks)


def diff_staged(repo_root: Path) -> str:
    """Compare staged changes (`index.json`) against the latest commit (`HEAD`)."""
    head_files = get_head_files(repo_root)
    staged = load_index(repo_root)
    chunks: list[str] = []

    for rel_path in sorted(staged):
        staged_hash = staged[rel_path]
        head_hash = head_files.get(rel_path)

        if staged_hash == head_hash:
            continue

        old_data = read_object(repo_root, head_hash, verify=True) if head_hash else None
        new_data = (
            read_object(repo_root, staged_hash, verify=True)
            if staged_hash is not None
            else None
        )
        chunk = _format_pair_diff(rel_path, old_data, new_data)
        if chunk:
            chunks.append(chunk)

    return "".join(chunks)
