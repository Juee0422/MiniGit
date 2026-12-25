"""Tests for staging index updates, recursive adds, validation, and status."""

from __future__ import annotations

import unittest

from minigit.repository import get_status
from minigit.staging import add_paths, load_index
from minigit.utils import InvalidPathError, MiniGitError
from tests import MiniGitTestCase


class TestStaging(MiniGitTestCase):
    def test_add_single_and_multiple_files(self) -> None:
        self.write_file("a.txt", "alpha")
        self.write_file("b.txt", "beta")
        result = add_paths(self.repo, ["a.txt", "b.txt"])
        self.assertEqual(len(result.staged), 2)
        index = load_index(self.repo)
        self.assertIn("a.txt", index)
        self.assertIn("b.txt", index)

    def test_add_directory_recursively_skips_ignored(self) -> None:
        self.write_file("src/app.py", "print('hi')\n")
        self.write_file("src/sub/util.py", "x = 1\n")
        self.write_file("src/__pycache__/app.cpython-313.pyc", b"\x00\x01")
        add_paths(self.repo, ["src"])
        index = load_index(self.repo)
        self.assertEqual(sorted(index.keys()), ["src/app.py", "src/sub/util.py"])

    def test_identical_files_share_single_object(self) -> None:
        self.write_file("one.txt", "duplicate content")
        self.write_file("two.txt", "duplicate content")
        add_paths(self.repo, ["one.txt", "two.txt"])
        index = load_index(self.repo)
        self.assertEqual(index["one.txt"], index["two.txt"])
        objects = list((self.repo / ".minigit" / "objects").iterdir())
        self.assertEqual(len(objects), 1)

    def test_update_staged_file_updates_index_hash(self) -> None:
        self.write_file("notes.txt", "draft 1")
        add_paths(self.repo, ["notes.txt"])
        first_hash = load_index(self.repo)["notes.txt"]

        self.write_file("notes.txt", "draft 2")
        add_paths(self.repo, ["notes.txt"])
        second_hash = load_index(self.repo)["notes.txt"]
        self.assertNotEqual(first_hash, second_hash)

    def test_status_detects_all_states(self) -> None:
        self.write_file("tracked.txt", "v1")
        self.write_file("to_delete.txt", "bye")
        self.write_file("keep.txt", "same")
        self.commit_all(["tracked.txt", "to_delete.txt", "keep.txt"], "Initial")

        self.assertTrue(get_status(self.repo).is_clean)

        # Modify + stage
        self.write_file("tracked.txt", "v2")
        add_paths(self.repo, ["tracked.txt"])
        # Modify again without staging
        self.write_file("tracked.txt", "v3")
        # New staged file
        self.write_file("new_staged.txt", "fresh")
        add_paths(self.repo, ["new_staged.txt"])
        # Untracked file
        self.write_file("untracked.txt", "who am I")
        # Deleted unstaged file
        (self.repo / "to_delete.txt").unlink()

        status = get_status(self.repo)
        self.assertFalse(status.is_clean)
        self.assertEqual(status.staged_new, ["new_staged.txt"])
        self.assertEqual(status.staged_modified, ["tracked.txt"])
        self.assertEqual(status.unstaged_modified, ["tracked.txt"])
        self.assertEqual(status.unstaged_deleted, ["to_delete.txt"])
        self.assertEqual(status.untracked, ["untracked.txt"])

    def test_stage_deletion_of_tracked_file(self) -> None:
        self.write_file("gone.txt", "temporary")
        self.commit_all(["gone.txt"], "Add gone.txt")
        (self.repo / "gone.txt").unlink()
        add_paths(self.repo, ["gone.txt"])
        status = get_status(self.repo)
        self.assertEqual(status.staged_deleted, ["gone.txt"])
        self.assertEqual(status.unstaged_deleted, [])

    def test_missing_file_raises(self) -> None:
        with self.assertRaises(MiniGitError):
            add_paths(self.repo, ["does_not_exist.txt"])

    def test_path_traversal_and_internal_metadata_blocked(self) -> None:
        with self.assertRaises(InvalidPathError):
            add_paths(self.repo, ["../outside.txt"])
        with self.assertRaises(InvalidPathError):
            add_paths(self.repo, [".minigit/HEAD"])


if __name__ == "__main__":
    unittest.main()
