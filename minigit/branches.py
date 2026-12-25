"""Branch management, safe switching, and file restoration for MiniGit."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .commits import (
    get_branch_ref_path,
    get_current_branch,
    get_head_commit,
    get_head_files,
    read_branch_commit,
    read_commit,
    resolve_commit_id,
    write_branch_commit,
)
from .objects import hash_file, read_object
from .staging import load_index, save_index
from .utils import (
    MiniGitError,
    atomic_write_bytes,
    atomic_write_text,
    get_head_file,
    get_heads_dir,
    normalize_repo_path,
    remove_empty_parent_dirs,
    resolve_tracked_path,
)

INVALID_BRANCH_CHARS_RE = re.compile(r"[\s~^:?*\[\\\x00-\x1f\x7f]")


@dataclass
class SwitchResult:
    """Summary of switching branches."""

    branch: str
    created: bool
    already_on_branch: bool = False
    updated_files: int = 0
    removed_files: int = 0


@dataclass
class RestoreResult:
    """Summary of restoring a file from a commit."""

    path: str
    commit_id: str
    status: str  # "restored" | "unchanged"


def validate_branch_name(name: str) -> str:
    """Validate that `name` is a safe, readable branch name."""
    if not name:
        raise MiniGitError("Branch name cannot be empty.")
    if name == "HEAD":
        raise MiniGitError("Invalid branch name: 'HEAD' is reserved.")
    if name.startswith("-") or name.startswith("/") or name.endswith("/"):
        raise MiniGitError(f"Invalid branch name '{name}'.")
    if name.startswith(".") or name.endswith(".") or name.endswith(".lock"):
        raise MiniGitError(f"Invalid branch name '{name}'.")
    if ".." in name or "//" in name:
        raise MiniGitError(f"Invalid branch name '{name}'.")
    if INVALID_BRANCH_CHARS_RE.search(name):
        raise MiniGitError(
            f"Invalid branch name '{name}': contains forbidden characters."
        )
    parts = name.split("/")
    if any(not p or p.startswith(".") for p in parts):
        raise MiniGitError(f"Invalid branch name '{name}'.")
    return name


def list_branches(repo_root: Path) -> tuple[list[str], str]:
    """Return `(sorted_branch_names, current_branch_name)`."""
    heads_dir = get_heads_dir(repo_root).resolve()
    current = get_current_branch(repo_root)
    names: set[str] = set()
    if heads_dir.is_dir():
        for entry in heads_dir.rglob("*"):
            if entry.is_file() and not entry.name.endswith(".tmp"):
                rel = entry.resolve().relative_to(heads_dir).as_posix()
                names.add(rel)
    names.add(current)
    return sorted(names), current


def branch_exists(repo_root: Path, branch_name: str) -> bool:
    """Return True if `.minigit/refs/heads/<branch_name>` exists."""
    return get_branch_ref_path(repo_root, branch_name).is_file()


def create_branch(repo_root: Path, branch_name: str) -> str:
    """Create a new branch pointing at the current HEAD commit."""
    name = validate_branch_name(branch_name)
    ref_path = get_branch_ref_path(repo_root, name)
    if ref_path.exists():
        raise MiniGitError(f"Branch '{name}' already exists.")

    head_commit = get_head_commit(repo_root)
    if head_commit is None:
        raise MiniGitError(
            f"Cannot create branch '{name}': repository has no commits yet. "
            "Use 'minigit switch -c <branch>' or make an initial commit first."
        )

    write_branch_commit(repo_root, name, head_commit.id)
    return head_commit.id


def apply_snapshot_to_worktree(
    repo_root: Path,
    current_files: dict[str, str],
    target_files: dict[str, str],
) -> tuple[int, int]:
    """Safely transition the working tree from `current_files` to `target_files`.

    Preloads and integrity-checks every required object before touching disk so
    a missing/corrupted object cannot leave the working tree half-updated.
    Returns `(updated_count, removed_count)`.
    """
    # 1. Pre-read and validate all target objects that need to be written
    to_write: list[tuple[Path, bytes]] = []
    for rel_path, target_hash in sorted(target_files.items()):
        abs_path = resolve_tracked_path(repo_root, rel_path)
        if abs_path.is_file():
            _, current_disk_hash = hash_file(abs_path)
            if current_disk_hash == target_hash:
                continue
        data = read_object(repo_root, target_hash, verify=True)
        to_write.append((abs_path, data))

    # 2. Identify files to remove (tracked in current, absent from target)
    to_remove: list[Path] = []
    for rel_path in sorted(current_files):
        if rel_path not in target_files:
            to_remove.append(resolve_tracked_path(repo_root, rel_path))

    # 3. Apply removals
    removed_count = 0
    for abs_path in to_remove:
        if abs_path.is_file():
            abs_path.unlink()
            remove_empty_parent_dirs(abs_path, repo_root)
            removed_count += 1

    # 4. Apply writes atomically
    for abs_path, data in to_write:
        atomic_write_bytes(abs_path, data)

    return len(to_write), removed_count


def _check_switch_safety(
    repo_root: Path,
    current_files: dict[str, str],
    target_files: dict[str, str],
) -> None:
    """Abort if switching branches would overwrite or conflict with local work."""
    staged = load_index(repo_root)
    if staged:
        staged_list = ", ".join(sorted(staged))
        raise MiniGitError(
            "Cannot switch branches with staged changes: "
            f"{staged_list}. Commit or clear staged changes first."
        )

    conflicts: list[str] = []
    affected_paths = sorted(set(current_files) | set(target_files))
    for rel_path in affected_paths:
        cur_hash = current_files.get(rel_path)
        tgt_hash = target_files.get(rel_path)
        if cur_hash == tgt_hash:
            continue

        abs_path = resolve_tracked_path(repo_root, rel_path)
        if cur_hash is None:
            # Untracked file would be overwritten by target branch
            if abs_path.exists():
                conflicts.append(rel_path)
        else:
            # Tracked file modified in working tree
            if abs_path.is_file():
                _, disk_hash = hash_file(abs_path)
                if disk_hash != cur_hash:
                    conflicts.append(rel_path)

    if conflicts:
        joined = ", ".join(conflicts)
        raise MiniGitError(
            "Cannot switch branches: your local changes to the following files "
            f"would be overwritten: {joined}. Commit or restore them first."
        )


def switch_branch(
    repo_root: Path,
    branch_name: str,
    *,
    create: bool = False,
) -> SwitchResult:
    """Switch HEAD to `branch_name`, optionally creating it first (`-c`)."""
    name = validate_branch_name(branch_name)
    current_branch = get_current_branch(repo_root)

    if create:
        ref_path = get_branch_ref_path(repo_root, name)
        if ref_path.exists():
            raise MiniGitError(f"Branch '{name}' already exists.")
        head_commit = get_head_commit(repo_root)
        if head_commit is not None:
            write_branch_commit(repo_root, name, head_commit.id)
        else:
            atomic_write_text(ref_path, "")
        atomic_write_text(get_head_file(repo_root), f"{name}\n")
        return SwitchResult(branch=name, created=True)

    if not branch_exists(repo_root, name):
        raise MiniGitError(
            f"Branch '{name}' does not exist. "
            f"Use 'minigit switch -c {name}' to create it."
        )

    if name == current_branch:
        return SwitchResult(branch=name, created=False, already_on_branch=True)

    current_files = get_head_files(repo_root)
    target_commit_id = read_branch_commit(repo_root, name)
    target_files = read_commit(repo_root, target_commit_id).files if target_commit_id else {}

    _check_switch_safety(repo_root, current_files, target_files)
    updated, removed = apply_snapshot_to_worktree(repo_root, current_files, target_files)
    atomic_write_text(get_head_file(repo_root), f"{name}\n")

    return SwitchResult(
        branch=name,
        created=False,
        updated_files=updated,
        removed_files=removed,
    )


def restore_file(
    repo_root: Path,
    raw_path: str,
    *,
    source: str = "HEAD",
    force: bool = False,
    cwd: Path | None = None,
) -> RestoreResult:
    """Restore a single file's exact binary content from `source` commit/ref.

    Refuses to overwrite uncommitted local changes or staged edits unless
    `force=True`.
    """
    rel_path, abs_path = normalize_repo_path(repo_root, raw_path, cwd=cwd)
    commit_id = resolve_commit_id(repo_root, source)
    commit = read_commit(repo_root, commit_id)

    if rel_path not in commit.files:
        raise MiniGitError(
            f"Path '{rel_path}' did not exist in commit '{commit_id[:7]}'."
        )

    target_hash = commit.files[rel_path]
    target_bytes = read_object(repo_root, target_hash, verify=True)

    # Check if working file already matches target
    if abs_path.is_file():
        _, disk_hash = hash_file(abs_path)
        if disk_hash == target_hash:
            return RestoreResult(path=rel_path, commit_id=commit_id, status="unchanged")

    if not force:
        index = load_index(repo_root)
        if rel_path in index:
            raise MiniGitError(
                f"Refusing to restore '{rel_path}': file has staged changes. "
                "Re-run with '--force' to discard staged and local changes."
            )

        if abs_path.is_file():
            head_files = get_head_files(repo_root)
            head_hash = head_files.get(rel_path)
            _, disk_hash = hash_file(abs_path)
            if head_hash is None:
                raise MiniGitError(
                    f"Refusing to overwrite untracked file '{rel_path}'. "
                    "Re-run with '--force' if you are sure you want to replace it."
                )
            if disk_hash != head_hash:
                cmd = (
                    f"minigit restore --force {rel_path}"
                    if source == "HEAD"
                    else f"minigit checkout --force {source} -- {rel_path}"
                )
                raise MiniGitError(
                    f"Refusing to overwrite uncommitted changes in '{rel_path}'. "
                    f"Re-run '{cmd}' to discard local changes."
                )

    atomic_write_bytes(abs_path, target_bytes)

    if force and source == "HEAD":
        index = load_index(repo_root)
        if rel_path in index:
            index.pop(rel_path, None)
            save_index(repo_root, index)

    return RestoreResult(path=rel_path, commit_id=commit_id, status="restored")
