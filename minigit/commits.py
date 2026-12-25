"""Commit model, deterministic hashing, persistence, and history traversal.

Educational note:
Real Git stores commits as zlib-compressed text objects inside `.git/objects/`
pointing to tree objects. MiniGit stores commits as readable JSON files inside
`.minigit/commits/<commit-id>.json`, where `<commit-id>` is the SHA-256 digest
of the commit's canonical JSON payload (excluding `id` itself).
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import get_author_string
from .objects import hash_bytes, object_exists
from .utils import (
    HEX_PREFIX_RE,
    MiniGitError,
    ObjectNotFoundError,
    atomic_write_text,
    get_commits_dir,
    get_head_file,
    get_heads_dir,
    read_json,
    utc_now_iso,
    validate_sha256,
)

DEFAULT_BRANCH = "main"


@dataclass(frozen=True)
class Commit:
    """Immutable representation of a MiniGit commit snapshot."""

    id: str
    author: str
    timestamp: str
    message: str
    parents: list[str]
    files: dict[str, str]

    def to_payload(self) -> dict[str, Any]:
        """Return the hashable commit payload (without `id`)."""
        return {
            "author": self.author,
            "files": dict(sorted(self.files.items())),
            "message": self.message,
            "parents": list(self.parents),
            "timestamp": self.timestamp,
        }

    def to_dict(self) -> dict[str, Any]:
        """Return the full serializable commit dictionary (including `id`)."""
        data = self.to_payload()
        data["id"] = self.id
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Commit":
        """Construct a Commit from a deserialized JSON dictionary."""
        required = {"id", "author", "timestamp", "message", "parents", "files"}
        missing = required - set(data.keys())
        if missing:
            raise MiniGitError(
                f"Invalid commit object: missing fields {sorted(missing)}."
            )
        return cls(
            id=str(data["id"]),
            author=str(data["author"]),
            timestamp=str(data["timestamp"]),
            message=str(data["message"]),
            parents=[str(p) for p in data["parents"]],
            files={str(k): str(v) for k, v in data["files"].items()},
        )


def compute_commit_id(payload: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 commit ID from a commit payload dict."""
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hash_bytes(canonical)


def get_commit_path(repo_root: Path, commit_id: str) -> Path:
    """Return the path to `.minigit/commits/<commit_id>.json`."""
    validated = validate_sha256(commit_id, label="commit ID")
    return get_commits_dir(repo_root) / f"{validated}.json"


def get_current_branch(repo_root: Path) -> str:
    """Read the current branch name from `.minigit/HEAD`."""
    head_file = get_head_file(repo_root)
    if not head_file.is_file():
        raise MiniGitError("Corrupted repository: '.minigit/HEAD' is missing.")
    value = head_file.read_text(encoding="utf-8").strip()
    if value.startswith("ref: refs/heads/"):
        return value.removeprefix("ref: refs/heads/").strip()
    if not value:
        raise MiniGitError("Corrupted repository: '.minigit/HEAD' is empty.")
    return value


def get_branch_ref_path(repo_root: Path, branch_name: str) -> Path:
    """Return the path to `.minigit/refs/heads/<branch_name>` safely."""
    heads_dir = get_heads_dir(repo_root).resolve()
    candidate = (heads_dir / branch_name).resolve()
    try:
        candidate.relative_to(heads_dir)
    except ValueError as exc:
        raise MiniGitError(f"Invalid branch name '{branch_name}'.") from exc
    if candidate == heads_dir:
        raise MiniGitError(f"Invalid branch name '{branch_name}'.")
    return candidate


def read_branch_commit(repo_root: Path, branch_name: str) -> str | None:
    """Return the commit ID pointed to by `branch_name`, or None if unborn."""
    ref_path = get_branch_ref_path(repo_root, branch_name)
    if not ref_path.is_file():
        return None
    value = ref_path.read_text(encoding="utf-8").strip()
    if not value:
        return None
    return validate_sha256(value, label=f"branch '{branch_name}' commit ID")


def write_branch_commit(repo_root: Path, branch_name: str, commit_id: str) -> None:
    """Update branch pointer to `commit_id` atomically."""
    validated = validate_sha256(commit_id, label="commit ID")
    ref_path = get_branch_ref_path(repo_root, branch_name)
    atomic_write_text(ref_path, f"{validated}\n")


def get_head_commit_id(repo_root: Path) -> str | None:
    """Return the latest commit ID on the current branch, or None if no commits."""
    branch = get_current_branch(repo_root)
    return read_branch_commit(repo_root, branch)


def read_commit(repo_root: Path, commit_id: str, *, verify: bool = True) -> Commit:
    """Load and optionally verify a commit object by its full SHA-256 ID."""
    path = get_commit_path(repo_root, commit_id)
    if not path.is_file():
        raise ObjectNotFoundError(f"Commit '{commit_id}' not found.")
    data = read_json(path)
    if not isinstance(data, dict):
        raise MiniGitError(f"Corrupted commit file for '{commit_id}'.")
    commit = Commit.from_dict(data)
    if verify:
        expected_id = compute_commit_id(commit.to_payload())
        if commit.id != commit_id or expected_id != commit_id:
            raise MiniGitError(f"Commit '{commit_id}' failed integrity verification.")
    return commit


def get_head_commit(repo_root: Path) -> Commit | None:
    """Return the Commit object at HEAD, or None if the branch has no commits."""
    commit_id = get_head_commit_id(repo_root)
    if commit_id is None:
        return None
    return read_commit(repo_root, commit_id)


def get_head_files(repo_root: Path) -> dict[str, str]:
    """Return the `{path: sha256}` snapshot mapping of HEAD (or `{}` if unborn)."""
    commit = get_head_commit(repo_root)
    return dict(commit.files) if commit else {}


def list_all_commit_ids(repo_root: Path) -> list[str]:
    """Return all commit IDs present in `.minigit/commits/`."""
    commits_dir = get_commits_dir(repo_root)
    if not commits_dir.is_dir():
        return []
    return sorted(
        path.stem for path in commits_dir.glob("*.json") if path.is_file()
    )


def resolve_commit_id(repo_root: Path, reference: str) -> str:
    """Resolve `HEAD`, a branch name, a full commit ID, or a unique hash prefix."""
    ref = reference.strip()
    if not ref:
        raise MiniGitError("Commit reference cannot be empty.")

    if ref == "HEAD":
        head_id = get_head_commit_id(repo_root)
        if head_id is None:
            raise MiniGitError("Repository has no commits yet.")
        return head_id

    # Try branch name first
    branch_path = get_heads_dir(repo_root) / ref
    if branch_path.is_file():
        branch_id = read_branch_commit(repo_root, ref)
        if branch_id is None:
            raise MiniGitError(f"Branch '{ref}' has no commits yet.")
        return branch_id

    # Exact SHA-256 commit ID
    if len(ref) == 64 and HEX_PREFIX_RE.match(ref):
        if get_commit_path(repo_root, ref).is_file():
            return ref
        raise ObjectNotFoundError(f"Commit '{ref}' not found.")

    # Unique short hex prefix
    if HEX_PREFIX_RE.match(ref):
        matches = [cid for cid in list_all_commit_ids(repo_root) if cid.startswith(ref)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise MiniGitError(
                f"Ambiguous commit prefix '{ref}' matches {len(matches)} commits."
            )

    raise ObjectNotFoundError(f"Unknown commit or branch reference '{reference}'.")


def write_commit(
    repo_root: Path,
    *,
    message: str,
    files: dict[str, str],
    parents: list[str],
    author: str | None = None,
    timestamp: str | None = None,
) -> Commit:
    """Create, verify, and atomically write a new Commit object."""
    cleaned_message = message.strip()
    if not cleaned_message:
        raise MiniGitError("Commit message cannot be empty.")

    # Ensure every referenced blob exists before committing
    for rel_path, object_id in files.items():
        if not object_exists(repo_root, object_id):
            raise ObjectNotFoundError(
                f"Cannot create commit: missing object '{object_id}' for '{rel_path}'."
            )

    for parent_id in parents:
        if not get_commit_path(repo_root, parent_id).is_file():
            raise ObjectNotFoundError(
                f"Cannot create commit: parent commit '{parent_id}' not found."
            )

    payload: dict[str, Any] = {
        "author": author if author is not None else get_author_string(repo_root),
        "files": dict(sorted(files.items())),
        "message": cleaned_message,
        "parents": list(parents),
        "timestamp": timestamp if timestamp is not None else utc_now_iso(),
    }
    commit_id = compute_commit_id(payload)
    commit = Commit(
        id=commit_id,
        author=payload["author"],
        timestamp=payload["timestamp"],
        message=payload["message"],
        parents=payload["parents"],
        files=payload["files"],
    )

    commit_file = get_commit_path(repo_root, commit_id)
    if not commit_file.is_file():
        serialized = (
            json.dumps(commit.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)
            + "\n"
        )
        atomic_write_text(commit_file, serialized)
    return commit


def create_commit(
    repo_root: Path,
    message: str,
    staged: dict[str, str | None],
    *,
    allow_empty: bool = False,
) -> tuple[Commit, int]:
    """Create a commit on the current branch from staged changes.

    Returns `(commit, changed_file_count)`.
    Note: The caller is responsible for clearing the staging index after commit.
    """
    branch = get_current_branch(repo_root)
    parent_id = read_branch_commit(repo_root, branch)
    parent_files = read_commit(repo_root, parent_id).files if parent_id else {}

    if not staged and not allow_empty:
        raise MiniGitError(
            "Nothing to commit (use 'minigit add <file>' to stage changes)."
        )

    new_files = dict(parent_files)
    changed_count = 0

    for rel_path, object_id in staged.items():
        if object_id is None:
            if rel_path in new_files:
                del new_files[rel_path]
                changed_count += 1
        else:
            if new_files.get(rel_path) != object_id:
                new_files[rel_path] = object_id
                changed_count += 1

    if changed_count == 0 and not allow_empty:
        raise MiniGitError("Nothing to commit; staged files match the latest commit.")

    parents = [parent_id] if parent_id else []
    commit = write_commit(
        repo_root,
        message=message,
        files=new_files,
        parents=parents,
    )
    write_branch_commit(repo_root, branch, commit.id)
    return commit, changed_count


def get_commit_history(repo_root: Path, start_id: str | None = None) -> list[Commit]:
    """Return reachable commits ordered newest-first by timestamp (BFS from `start_id`)."""
    tip = start_id if start_id is not None else get_head_commit_id(repo_root)
    if tip is None:
        return []

    visited: set[str] = set()
    commits: list[Commit] = []
    queue: deque[str] = deque([tip])

    while queue:
        cid = queue.popleft()
        if cid in visited:
            continue
        visited.add(cid)
        commit = read_commit(repo_root, cid)
        commits.append(commit)
        for parent_id in commit.parents:
            if parent_id not in visited:
                queue.append(parent_id)

    # Preserve newest-first ordering even with merge branches
    commits.sort(key=lambda c: c.timestamp, reverse=True)
    return commits


def get_ancestor_distances(repo_root: Path, start_id: str) -> dict[str, int]:
    """Map every ancestor commit ID (including `start_id`) to its shortest distance."""
    distances: dict[str, int] = {start_id: 0}
    queue: deque[tuple[str, int]] = deque([(start_id, 0)])

    while queue:
        cid, dist = queue.popleft()
        commit = read_commit(repo_root, cid)
        for parent_id in commit.parents:
            if parent_id not in distances:
                distances[parent_id] = dist + 1
                queue.append((parent_id, dist + 1))

    return distances


def is_ancestor(repo_root: Path, ancestor_id: str, descendant_id: str) -> bool:
    """Return True if `ancestor_id` is reachable by following parents from `descendant_id`."""
    return ancestor_id in get_ancestor_distances(repo_root, descendant_id)


def find_common_ancestor(repo_root: Path, commit_a: str, commit_b: str) -> str | None:
    """Find the closest common ancestor (simplified LCA) of two commits."""
    ancestors_a = get_ancestor_distances(repo_root, commit_a)
    ancestors_b = get_ancestor_distances(repo_root, commit_b)
    common = set(ancestors_a) & set(ancestors_b)
    if not common:
        return None
    return min(common, key=lambda cid: (ancestors_a[cid] + ancestors_b[cid], cid))
