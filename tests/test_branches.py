"""Tests for branch listing, creation, validation, and safe switching."""

from __future__ import annotations

import unittest

from minigit.branches import create_branch, list_branches, switch_branch
from minigit.staging import add_paths
from minigit.utils import MiniGitError
from tests import MiniGitTestCase


class TestBranches(MiniGitTestCase):
    def test_create_list_and_switch_branches(self) -> None:
        self.write_file("shared.txt", "base")
        self.write_file("only_main.txt", "main file")
        self.commit_all(["shared.txt", "only_main.txt"], "Initial")

        create_branch(self.repo, "feature/ui")
        branches, current = list_branches(self.repo)
        self.assertEqual(branches, ["feature/ui", "main"])
        self.assertEqual(current, "main")

        switch_branch(self.repo, "feature/ui")
        self.write_file("shared.txt", "feature version")
        self.write_file("nested/ui.html", "<h1>Hi</h1>")
        (self.repo / "only_main.txt").unlink()
        self.commit_all(["shared.txt", "nested/ui.html", "only_main.txt"], "UI work")

        # Switch back to main and verify working tree matches main snapshot
        switch_branch(self.repo, "main")
        self.assertEqual((self.repo / "shared.txt").read_text(), "base")
        self.assertEqual((self.repo / "only_main.txt").read_text(), "main file")
        self.assertFalse((self.repo / "nested" / "ui.html").exists())
        self.assertFalse((self.repo / "nested").exists())

        # Switch back to feature/ui
        switch_branch(self.repo, "feature/ui")
        self.assertEqual((self.repo / "shared.txt").read_text(), "feature version")
        self.assertFalse((self.repo / "only_main.txt").exists())
        self.assertTrue((self.repo / "nested" / "ui.html").is_file())

    def test_switch_create_works_before_first_commit(self) -> None:
        result = switch_branch(self.repo, "dev", create=True)
        self.assertTrue(result.created)
        branches, current = list_branches(self.repo)
        self.assertEqual(current, "dev")
        self.assertIn("dev", branches)

    def test_invalid_branch_names_rejected(self) -> None:
        self.write_file("a.txt", "1")
        self.commit_all(["a.txt"], "Init")
        for bad in ("", "HEAD", "-flag", "bad name", "a..b", "foo.lock", "/lead", "trail/"):
            with self.subTest(bad=bad):
                with self.assertRaises(MiniGitError):
                    create_branch(self.repo, bad)

    def test_create_branch_without_commits_rejected(self) -> None:
        with self.assertRaises(MiniGitError):
            create_branch(self.repo, "feature")

    def test_switch_blocked_on_uncommitted_or_staged_changes(self) -> None:
        self.write_file("a.txt", "v1")
        self.commit_all(["a.txt"], "Init")
        switch_branch(self.repo, "alt", create=True)
        self.write_file("a.txt", "v2")
        self.commit_all(["a.txt"], "Alt change")

        # Dirty working tree
        self.write_file("a.txt", "local edit")
        with self.assertRaises(MiniGitError):
            switch_branch(self.repo, "main")

        # Staged change
        add_paths(self.repo, ["a.txt"])
        with self.assertRaises(MiniGitError):
            switch_branch(self.repo, "main")


if __name__ == "__main__":
    unittest.main()
