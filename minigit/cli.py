"""Command-line interface for MiniGit built with `argparse`."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import __version__
from .branches import (
    create_branch,
    list_branches,
    restore_file,
    switch_branch,
)
from .commits import (
    create_commit,
    get_commit_history,
    get_current_branch,
)
from .config import get_config_value, list_config, set_config_value
from .diff import diff_staged, diff_working_tree
from .merge import merge_branch
from .repository import get_status, init_repository, require_repo
from .staging import add_paths, clear_index, load_index
from .utils import MiniGitError, short_hash


def _cmd_init(_args: argparse.Namespace) -> int:
    repo_root, created = init_repository()
    if created:
        print(f"Initialized empty MiniGit repository in '{repo_root / '.minigit'}'.")
    else:
        print(f"Reinitialized check: MiniGit repository already exists in '{repo_root / '.minigit'}'.")
    return 0


def _cmd_add(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    result = add_paths(repo_root, args.paths)

    for rel_path, object_id, is_new in result.staged:
        detail = "new object" if is_new else "existing object reused"
        print(f"Added '{rel_path}' to staging area ({short_hash(object_id)}, {detail}).")
    for rel_path in result.deleted:
        print(f"Staged deletion of '{rel_path}'.")
    if result.unchanged and not result.staged and not result.deleted:
        for rel_path in result.unchanged:
            print(f"'{rel_path}' is already up to date.")
    return 0


def _cmd_status(_args: argparse.Namespace) -> int:
    repo_root = require_repo()
    status = get_status(repo_root)

    print(f"On branch {status.branch}")
    if status.is_clean:
        print("nothing to commit, working tree clean")
        return 0

    if status.has_staged_changes:
        print("\nChanges to be committed:")
        for path in status.staged_new:
            print(f"  new file:   {path}")
        for path in status.staged_modified:
            print(f"  modified:   {path}")
        for path in status.staged_deleted:
            print(f"  deleted:    {path}")

    if status.unstaged_modified or status.unstaged_deleted:
        print("\nChanges not staged for commit:")
        for path in status.unstaged_modified:
            print(f"  modified:   {path}")
        for path in status.unstaged_deleted:
            print(f"  deleted:    {path}")

    if status.untracked:
        print("\nUntracked files:")
        for path in status.untracked:
            print(f"  {path}")

    return 0


def _cmd_commit(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    staged = load_index(repo_root)
    branch = get_current_branch(repo_root)
    commit, changed_count = create_commit(
        repo_root,
        args.message,
        staged,
        allow_empty=args.allow_empty,
    )
    clear_index(repo_root)
    noun = "file" if changed_count == 1 else "files"
    print(f"[{branch} {short_hash(commit.id)}] {commit.message}")
    print(f" {changed_count} {noun} changed.")
    return 0


def _cmd_log(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    commits = get_commit_history(repo_root)
    if not commits:
        print("No commits yet.")
        return 0

    if args.oneline:
        for commit in commits:
            print(f"{short_hash(commit.id)} {commit.message}")
        return 0

    for idx, commit in enumerate(commits):
        if idx > 0:
            print()
        print(f"commit {commit.id}")
        if commit.parents:
            parent_str = " ".join(short_hash(p) for p in commit.parents)
            label = "Merge" if len(commit.parents) > 1 else "Parent"
            print(f"{label}: {parent_str}")
        print(f"Author: {commit.author}")
        print(f"Date:   {commit.timestamp}")
        print(f"\n    {commit.message}")
    return 0


def _cmd_restore(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    result = restore_file(
        repo_root,
        args.filename,
        source=args.source,
        force=args.force,
    )
    if result.status == "unchanged":
        print(f"'{result.path}' already matches commit {short_hash(result.commit_id)}.")
    else:
        print(f"Restored '{result.path}' from commit {short_hash(result.commit_id)}.")
    return 0


def _cmd_checkout(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    result = restore_file(
        repo_root,
        args.filename,
        source=args.commit,
        force=args.force,
    )
    if result.status == "unchanged":
        print(f"'{result.path}' already matches commit {short_hash(result.commit_id)}.")
    else:
        print(f"Checked out '{result.path}' from commit {short_hash(result.commit_id)}.")
    return 0


def _cmd_branch(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    if args.name is None:
        branches, current = list_branches(repo_root)
        for name in branches:
            prefix = "* " if name == current else "  "
            print(f"{prefix}{name}")
        return 0

    commit_id = create_branch(repo_root, args.name)
    print(f"Created branch '{args.name}' at {short_hash(commit_id)}.")
    return 0


def _cmd_switch(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    result = switch_branch(repo_root, args.branch, create=args.create)
    if result.already_on_branch:
        print(f"Already on '{result.branch}'.")
    elif result.created:
        print(f"Switched to a new branch '{result.branch}'.")
    else:
        print(
            f"Switched to branch '{result.branch}' "
            f"({result.updated_files} updated, {result.removed_files} removed)."
        )
    return 0


def _cmd_merge(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    result = merge_branch(repo_root, args.branch)

    if result.status == "up_to_date":
        print("Already up to date.")
        return 0

    if result.status == "fast_forward":
        assert result.commit is not None
        print(
            f"Fast-forward merge '{result.target_branch}' into '{result.current_branch}' "
            f"({short_hash(result.commit.id)}: {result.updated_files} updated, "
            f"{result.removed_files} removed)."
        )
        return 0

    if result.status == "merged":
        assert result.commit is not None
        print(
            f"Merged branch '{result.target_branch}' into '{result.current_branch}' "
            f"as commit {short_hash(result.commit.id)}."
        )
        print(
            f" ({result.updated_files} updated, {result.removed_files} removed)."
        )
        return 0

    # Conflict case — nothing overwritten
    print(
        f"Merge conflict: could not merge '{result.target_branch}' into "
        f"'{result.current_branch}'."
    )
    print("Your working tree was left unchanged. Conflicting files:")
    for conflict in result.conflicts:
        ours_str = short_hash(conflict.ours_hash) if conflict.ours_hash else "deleted"
        theirs_str = short_hash(conflict.theirs_hash) if conflict.theirs_hash else "deleted"
        print(
            f"  - {conflict.path} ({conflict.kind}: "
            f"{result.current_branch}={ours_str}, {result.target_branch}={theirs_str})"
        )
    print("Resolve the conflicts manually, commit the result, and try again.")
    return 1


def _cmd_diff(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    output = diff_staged(repo_root) if args.staged else diff_working_tree(repo_root)
    if output:
        print(output, end="")
    return 0


def _cmd_config(args: argparse.Namespace) -> int:
    repo_root = require_repo()
    if args.list:
        entries = list_config(repo_root)
        for key, value in entries:
            print(f"{key}={value}")
        return 0

    if args.key is None:
        raise MiniGitError(
            "Usage: minigit config <key> [<value>] or minigit config --list"
        )

    if args.value is None:
        value = get_config_value(repo_root, args.key)
        if value is None:
            raise MiniGitError(f"Config key '{args.key}' is not set.")
        print(value)
        return 0

    set_config_value(repo_root, args.key, args.value)
    print(f"Set {args.key} = {args.value}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build and return the top-level `argparse.ArgumentParser`."""
    parser = argparse.ArgumentParser(
        prog="minigit",
        description="MiniGit — a simplified, educational version control system in Python.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"minigit {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", metavar="<command>")
    subparsers.required = True

    # init
    p_init = subparsers.add_parser("init", help="Initialize a new MiniGit repository.")
    p_init.set_defaults(func=_cmd_init)

    # add
    p_add = subparsers.add_parser("add", help="Stage files or directories for commit.")
    p_add.add_argument("paths", nargs="+", help="Files or directories to stage.")
    p_add.set_defaults(func=_cmd_add)

    # status
    p_status = subparsers.add_parser("status", help="Show the working tree status.")
    p_status.set_defaults(func=_cmd_status)

    # commit
    p_commit = subparsers.add_parser("commit", help="Record staged changes to the repository.")
    p_commit.add_argument("-m", "--message", required=True, help="Commit message.")
    p_commit.add_argument(
        "--allow-empty",
        action="store_true",
        help="Allow creating a commit with no file changes.",
    )
    p_commit.set_defaults(func=_cmd_commit)

    # log
    p_log = subparsers.add_parser("log", help="Show commit history.")
    p_log.add_argument(
        "--oneline",
        action="store_true",
        help="Show each commit on a single line.",
    )
    p_log.set_defaults(func=_cmd_log)

    # restore
    p_restore = subparsers.add_parser(
        "restore",
        help="Restore a file from HEAD or a specified commit.",
    )
    p_restore.add_argument("filename", help="File path to restore.")
    p_restore.add_argument(
        "--source",
        default="HEAD",
        help="Commit ID, prefix, or branch to restore from (default: HEAD).",
    )
    p_restore.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Overwrite uncommitted or staged changes.",
    )
    p_restore.set_defaults(func=_cmd_restore)

    # checkout <commit> -- <filename>
    p_checkout = subparsers.add_parser(
        "checkout",
        help="Restore a file from a specific commit (use: checkout <commit> -- <filename>).",
    )
    p_checkout.add_argument("commit", help="Commit ID, prefix, or branch name.")
    p_checkout.add_argument("filename", help="File path to restore.")
    p_checkout.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Overwrite uncommitted or staged changes.",
    )
    p_checkout.set_defaults(func=_cmd_checkout)

    # branch
    p_branch = subparsers.add_parser("branch", help="List or create branches.")
    p_branch.add_argument("name", nargs="?", help="Name of the new branch to create.")
    p_branch.set_defaults(func=_cmd_branch)

    # switch
    p_switch = subparsers.add_parser("switch", help="Switch branches.")
    p_switch.add_argument(
        "-c",
        "--create",
        action="store_true",
        help="Create the branch before switching to it.",
    )
    p_switch.add_argument("branch", help="Target branch name.")
    p_switch.set_defaults(func=_cmd_switch)

    # merge
    p_merge = subparsers.add_parser("merge", help="Merge another branch into the current branch.")
    p_merge.add_argument("branch", help="Branch to merge into the current branch.")
    p_merge.set_defaults(func=_cmd_merge)

    # diff
    p_diff = subparsers.add_parser(
        "diff",
        help="Show unified diff of working tree or staged changes vs HEAD.",
    )
    p_diff.add_argument(
        "--staged",
        action="store_true",
        help="Compare staged changes against HEAD instead of working tree.",
    )
    p_diff.set_defaults(func=_cmd_diff)

    # config
    p_config = subparsers.add_parser("config", help="Read or write repository configuration.")
    p_config.add_argument("--list", action="store_true", help="List all config entries.")
    p_config.add_argument("key", nargs="?", help="Configuration key (e.g., user.name).")
    p_config.add_argument("value", nargs="?", help="Value to set for the key.")
    p_config.set_defaults(func=_cmd_config)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the MiniGit CLI."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        return int(args.func(args))
    except MiniGitError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
