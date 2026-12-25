"""Repository initialization, working-tree scanning, and status computation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .commits import (
    DEFAULT_BRANCH,
    get_branch_ref_path,
    get_current_branch,
    get_head_files,
)
from .config import DEFAULT_USER_EMAIL, DEFAULT_USER_NAME, save_config
from .objects import hash_file
from .staging import load_index, save_index
from .utils import (
    MiniGitError,
    atomic_write_text,
    find_repo_root,
    get_commits_dir,
    get_head_file,
    get_heads_dir,
    get_minigit_dir,
    get_objects_dir,
    get_refs_dir,
    is_ignored_path,
)


@dataclass
class RepositoryStatus:
    """Structured comparison between HEAD, the staging index, and working tree."""

    branch: str
    staged_new: list[str] = field(default_factory=list)
    staged_modified: list[str] = field(default_factory=list)
    staged_deleted: list[str] = field(default_factory=list)
    unstaged_modified: list[str] = field(default_factory=list)
    unstaged_deleted: list[str] = field(default_factory=list)
    untracked: list[str] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        """Return True when there are no staged, unstaged, or untracked changes."""
        return not any((
            self.staged_new,
            self.staged_modified,
            self.staged_deleted,
            self.unstaged_modified,
            self.unstaged_deleted,
            self.untracked,
        ))

    @property
    def has_staged_changes(self) -> bool:
        """Return True if at least one change is staged."""
        return bool(self.staged_new or self.staged_modified or self.staged_deleted)


def init_repository(path: Path | None = None) -> tuple[Path, bool]:
    """Initialize a `.minigit` repository at `path` (default: current directory).

    Returns `(repo_root, created_new)`. If a repository already exists at `path`,
    returns `(repo_root, False)` without overwriting any existing data.
    """
    repo_root = (path or Path.cwd()).resolve()
    minigit_dir = get_minigit_dir(repo_root)

    if minigit_dir.exists():
        if not minigit_dir.is_dir():
            raise MiniGitError(
                f"Cannot initialize repository: '{minigit_dir}' exists and is not a directory."
            )
        return repo_root, False

    get_objects_dir(repo_root).mkdir(parents=True, exist_ok=True)
    get_commits_dir(repo_root).mkdir(parents=True, exist_ok=True)
    get_refs_dir(repo_root).mkdir(parents=True, exist_ok=True)
    get_heads_dir(repo_root).mkdir(parents=True, exist_ok=True)

    atomic_write_text(get_head_file(repo_root), f"{DEFAULT_BRANCH}\n")
    atomic_write_text(get_branch_ref_path(repo_root, DEFAULT_BRANCH), "")
    save_index(repo_root, {})
    save_config(
        repo_root,
        {
            "user": {
                "name": DEFAULT_USER_NAME,
                "email": DEFAULT_USER_EMAIL,
            }
        },
    )
    return repo_root, True


def require_repo(start_path: Path | None = None) -> Path:
    """Locate and return the enclosing MiniGit repository root."""
    return find_repo_root(start_path)


def scan_working_tree(repo_root: Path) -> dict[str, str]:
    """Hash all non-ignored files in the working tree into `{rel_posix: sha256}`."""
    root = repo_root.resolve()
    snapshot: dict[str, str] = {}
    for entry in sorted(root.rglob("*")):
        if not entry.is_file():
            continue
        try:
            rel = entry.resolve().relative_to(root).as_posix()
        except ValueError:
            # Skip symlinks resolving outside the repository
            continue
        if is_ignored_path(rel):
            continue
        _, digest = hash_file(entry)
        snapshot[rel] = digest
    return snapshot


def get_status(repo_root: Path) -> RepositoryStatus:
    """Compute repository status by comparing HEAD, index.json, and working tree."""
    branch = get_current_branch(repo_root)
    head_files = get_head_files(repo_root)
    staged = load_index(repo_root)
    working_files = scan_working_tree(repo_root)

    status = RepositoryStatus(branch=branch)

    # 1. Changes staged for the next commit (index vs HEAD)
    for rel_path in sorted(staged):
        staged_hash = staged[rel_path]
        head_hash = head_files.get(rel_path)

        if staged_hash is None:
            if head_hash is not None:
                status.staged_deleted.append(rel_path)
        elif head_hash is None:
            status.staged_new.append(rel_path)
        elif staged_hash != head_hash:
            status.staged_modified.append(rel_path)

    # 2. Changes not staged for commit (working tree vs expected baseline)
    tracked_or_staged = sorted(set(head_files) | set(staged))
    for rel_path in tracked_or_staged:
        if rel_path in staged:
            expected_hash = staged[rel_path]
            if expected_hash is None:
                # Deletion is already staged
                continue
        else:
            expected_hash = head_files[rel_path]

        actual_hash = working_files.get(rel_path)
        if actual_hash is None:
            status.unstaged_deleted.append(rel_path)
        elif actual_hash != expected_hash:
            status.unstaged_modified.append(rel_path)

    # 3. Untracked files (present in working tree, absent from both HEAD and index)
    for rel_path in sorted(working_files):
        if rel_path not in head_files and rel_path not in staged:
            status.untracked.append(rel_path)

    return status
