"""Simplified 3-way branch merging with conflict detection for MiniGit.

Educational limitations compared with real Git:
- MiniGit merges at the *whole-file* level (not line-by-line hunks). If both
  branches change the same file differently, it reports a conflict and leaves
  your working tree untouched so nothing is overwritten silently.
- MiniGit uses shortest combined-distance Lowest Common Ancestor (LCA) rather
  than recursive virtual-base merges for criss-cross histories.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .branches import apply_snapshot_to_worktree, branch_exists
from .commits import (
    Commit,
    find_common_ancestor,
    get_current_branch,
    is_ancestor,
    read_branch_commit,
    read_commit,
    write_branch_commit,
    write_commit,
)
from .objects import hash_file
from .staging import clear_index, load_index
from .utils import MiniGitError, resolve_tracked_path


@dataclass
class MergeConflict:
    """Description of a file-level conflict between two branches."""

    path: str
    kind: str  # "modify/modify" | "add/add" | "modify/delete" | "delete/modify"
    base_hash: str | None
    ours_hash: str | None
    theirs_hash: str | None


@dataclass
class MergeResult:
    """Outcome of a `minigit merge <branch>` operation."""

    status: str  # "up_to_date" | "fast_forward" | "merged" | "conflict"
    current_branch: str
    target_branch: str
    commit: Commit | None = None
    conflicts: list[MergeConflict] = field(default_factory=list)
    updated_files: int = 0
    removed_files: int = 0
    ancestor_id: str | None = None


def _ensure_clean_worktree(
    repo_root: Path,
    ours_files: dict[str, str],
    theirs_files: dict[str, str],
) -> None:
    """Refuse to merge if staged or uncommitted tracked changes exist."""
    staged = load_index(repo_root)
    if staged:
        raise MiniGitError(
            "Cannot merge with staged changes: "
            f"{', '.join(sorted(staged))}. Commit or restore them first."
        )

    dirty: list[str] = []
    for rel_path, expected_hash in sorted(ours_files.items()):
        abs_path = resolve_tracked_path(repo_root, rel_path)
        if not abs_path.is_file():
            dirty.append(f"{rel_path} (deleted)")
            continue
        _, disk_hash = hash_file(abs_path)
        if disk_hash != expected_hash:
            dirty.append(f"{rel_path} (modified)")

    for rel_path in sorted(theirs_files):
        if rel_path not in ours_files:
            abs_path = resolve_tracked_path(repo_root, rel_path)
            if abs_path.exists():
                dirty.append(f"{rel_path} (untracked, would be overwritten)")

    if dirty:
        raise MiniGitError(
            "Cannot merge because local changes would be affected: "
            f"{', '.join(dirty)}."
        )


def _classify_conflict(
    path: str,
    base_hash: str | None,
    ours_hash: str | None,
    theirs_hash: str | None,
) -> MergeConflict:
    """Classify the type of conflict for clearer user feedback."""
    if base_hash is None:
        kind = "add/add"
    elif ours_hash is None:
        kind = "delete/modify"
    elif theirs_hash is None:
        kind = "modify/delete"
    else:
        kind = "modify/modify"
    return MergeConflict(
        path=path,
        kind=kind,
        base_hash=base_hash,
        ours_hash=ours_hash,
        theirs_hash=theirs_hash,
    )


def merge_branch(repo_root: Path, target_branch: str) -> MergeResult:
    """Merge `target_branch` into the current branch.

    Handles up-to-date, fast-forward, clean 3-way merge (creating a two-parent
    merge commit), and non-destructive conflict reporting.
    """
    current_branch = get_current_branch(repo_root)
    if target_branch == current_branch:
        raise MiniGitError(f"Cannot merge branch '{target_branch}' into itself.")

    if not branch_exists(repo_root, target_branch):
        raise MiniGitError(f"Branch '{target_branch}' does not exist.")

    ours_id = read_branch_commit(repo_root, current_branch)
    theirs_id = read_branch_commit(repo_root, target_branch)

    if theirs_id is None:
        raise MiniGitError(f"Branch '{target_branch}' has no commits to merge.")

    ours_files = read_commit(repo_root, ours_id).files if ours_id else {}
    theirs_files = read_commit(repo_root, theirs_id).files

    _ensure_clean_worktree(repo_root, ours_files, theirs_files)

    # Case 1: Current branch is unborn — fast-forward directly to target
    if ours_id is None:
        updated, removed = apply_snapshot_to_worktree(repo_root, {}, theirs_files)
        write_branch_commit(repo_root, current_branch, theirs_id)
        return MergeResult(
            status="fast_forward",
            current_branch=current_branch,
            target_branch=target_branch,
            commit=read_commit(repo_root, theirs_id),
            updated_files=updated,
            removed_files=removed,
        )

    # Case 2: Already up to date
    if ours_id == theirs_id or is_ancestor(repo_root, theirs_id, ours_id):
        return MergeResult(
            status="up_to_date",
            current_branch=current_branch,
            target_branch=target_branch,
        )

    # Case 3: Fast-forward merge
    if is_ancestor(repo_root, ours_id, theirs_id):
        updated, removed = apply_snapshot_to_worktree(
            repo_root, ours_files, theirs_files
        )
        write_branch_commit(repo_root, current_branch, theirs_id)
        return MergeResult(
            status="fast_forward",
            current_branch=current_branch,
            target_branch=target_branch,
            commit=read_commit(repo_root, theirs_id),
            updated_files=updated,
            removed_files=removed,
            ancestor_id=ours_id,
        )

    # Case 4: 3-way merge via common ancestor
    ancestor_id = find_common_ancestor(repo_root, ours_id, theirs_id)
    base_files = read_commit(repo_root, ancestor_id).files if ancestor_id else {}

    merged_files: dict[str, str] = {}
    conflicts: list[MergeConflict] = []

    all_paths = sorted(set(base_files) | set(ours_files) | set(theirs_files))
    for path in all_paths:
        b = base_files.get(path)
        o = ours_files.get(path)
        t = theirs_files.get(path)

        if o == t:
            if o is not None:
                merged_files[path] = o
        elif o == b:
            # Only target branch changed this file (add, modify, or delete)
            if t is not None:
                merged_files[path] = t
        elif t == b:
            # Only current branch changed this file (add, modify, or delete)
            if o is not None:
                merged_files[path] = o
        else:
            conflicts.append(_classify_conflict(path, b, o, t))

    if conflicts:
        # Leave working tree and branch refs untouched on conflict
        return MergeResult(
            status="conflict",
            current_branch=current_branch,
            target_branch=target_branch,
            conflicts=conflicts,
            ancestor_id=ancestor_id,
        )

    updated, removed = apply_snapshot_to_worktree(
        repo_root, ours_files, merged_files
    )
    merge_commit = write_commit(
        repo_root,
        message=f"Merge branch '{target_branch}' into {current_branch}",
        files=merged_files,
        parents=[ours_id, theirs_id],
    )
    write_branch_commit(repo_root, current_branch, merge_commit.id)
    clear_index(repo_root)

    return MergeResult(
        status="merged",
        current_branch=current_branch,
        target_branch=target_branch,
        commit=merge_commit,
        updated_files=updated,
        removed_files=removed,
        ancestor_id=ancestor_id,
    )
