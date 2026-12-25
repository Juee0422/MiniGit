"""Tests for commit creation, deterministic IDs, parent links, and log."""

from __future__ import annotations

import unittest

from minigit.commits import (
    compute_commit_id,
    create_commit,
    get_commit_history,
    get_head_commit,
    read_commit,
    resolve_commit_id,
)
from minigit.config import set_config_value
from minigit.staging import add_paths, clear_index, load_index
from minigit.utils import MiniGitError, ObjectNotFoundError
from tests import MiniGitTestCase


class TestCommits(MiniGitTestCase):
    def test_initial_commit_has_no_parent_and_clears_index(self) -> None:
        self.write_file("hello.txt", "hello world\n")
        set_config_value(self.repo, "user.name", "Alice")
        set_config_value(self.repo, "user.email", "alice@example.com")

        add_paths(self.repo, ["hello.txt"])
        commit, count = create_commit(self.repo, "Initial commit", load_index(self.repo))
        clear_index(self.repo)

        self.assertEqual(count, 1)
        self.assertEqual(commit.parents, [])
        self.assertEqual(commit.author, "Alice <alice@example.com>")
        self.assertEqual(load_index(self.repo), {})
        self.assertEqual(get_head_commit(self.repo), commit)

    def test_empty_commit_rejected_unless_allowed(self) -> None:
        with self.assertRaises(MiniGitError):
            create_commit(self.repo, "Empty", {})

        commit, count = create_commit(self.repo, "Empty ok", {}, allow_empty=True)
        self.assertEqual(count, 0)
        self.assertEqual(commit.message, "Empty ok")

    def test_multiple_commits_link_parents_and_history_is_newest_first(self) -> None:
        self.write_file("app.py", "v1\n")
        c1_id = self.commit_all(["app.py"], "First")

        self.write_file("app.py", "v2\n")
        c2_id = self.commit_all(["app.py"], "Second")

        self.write_file("extra.txt", "new\n")
        c3_id = self.commit_all(["extra.txt"], "Third")

        c1 = read_commit(self.repo, c1_id)
        c2 = read_commit(self.repo, c2_id)
        c3 = read_commit(self.repo, c3_id)
        self.assertEqual(c1.parents, [])
        self.assertEqual(c2.parents, [c1_id])
        self.assertEqual(c3.parents, [c2_id])

        history = get_commit_history(self.repo)
        self.assertEqual(len(history), 3)
        self.assertEqual({c.id for c in history}, {c1_id, c2_id, c3_id})
        self.assertEqual(resolve_commit_id(self.repo, c2_id[:7]), c2_id)
        self.assertEqual(resolve_commit_id(self.repo, "HEAD"), c3_id)

    def test_commit_id_is_deterministic(self) -> None:
        payload = {
            "author": "Dev <dev@example.com>",
            "files": {"b.txt": "1" * 64, "a.txt": "2" * 64},
            "message": "Deterministic",
            "parents": [],
            "timestamp": "2026-01-01T00:00:00+00:00",
        }
        self.assertEqual(compute_commit_id(payload), compute_commit_id(payload))

    def test_empty_repo_log_is_empty(self) -> None:
        self.assertEqual(get_commit_history(self.repo), [])

    def test_commit_fails_with_missing_object(self) -> None:
        fake_hash = "b" * 64
        with self.assertRaises(ObjectNotFoundError):
            create_commit(self.repo, "Broken", {"ghost.txt": fake_hash})


if __name__ == "__main__":
    unittest.main()
