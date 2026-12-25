"""Tests for file restoration (`restore` and `checkout <commit> -- <file>`)."""

from __future__ import annotations

import unittest

from minigit.branches import restore_file
from minigit.objects import object_path
from minigit.staging import add_paths, load_index
from minigit.utils import MiniGitError, ObjectNotFoundError
from tests import MiniGitTestCase


class TestRestore(MiniGitTestCase):
    def test_restore_deleted_file_with_exact_binary_content(self) -> None:
        raw = b"\x89PNG\r\n\x1a\n\x00\xff\xfe"
        self.write_file("img.bin", raw)
        self.commit_all(["img.bin"], "Add binary")

        (self.repo / "img.bin").unlink()
        result = restore_file(self.repo, "img.bin")
        self.assertEqual(result.status, "restored")
        self.assertEqual((self.repo / "img.bin").read_bytes(), raw)

    def test_restore_refuses_to_overwrite_uncommitted_without_force(self) -> None:
        self.write_file("note.txt", "committed")
        self.commit_all(["note.txt"], "Init")

        self.write_file("note.txt", "unsaved edits")
        with self.assertRaises(MiniGitError):
            restore_file(self.repo, "note.txt")
        self.assertEqual((self.repo / "note.txt").read_text(), "unsaved edits")

        add_paths(self.repo, ["note.txt"])
        with self.assertRaises(MiniGitError):
            restore_file(self.repo, "note.txt")

        result = restore_file(self.repo, "note.txt", force=True)
        self.assertEqual(result.status, "restored")
        self.assertEqual((self.repo / "note.txt").read_text(), "committed")
        self.assertEqual(load_index(self.repo), {})

    def test_restore_from_previous_commit(self) -> None:
        self.write_file("doc.txt", "version 1")
        c1_id = self.commit_all(["doc.txt"], "v1")
        self.write_file("doc.txt", "version 2")
        self.commit_all(["doc.txt"], "v2")

        # Clean working tree matching HEAD -> allowed to roll back to c1
        result = restore_file(self.repo, "doc.txt", source=c1_id[:7])
        self.assertEqual(result.status, "restored")
        self.assertEqual((self.repo / "doc.txt").read_text(), "version 1")

    def test_restore_missing_file_in_commit_and_missing_object(self) -> None:
        self.write_file("a.txt", "hello")
        c1_id = self.commit_all(["a.txt"], "Init")

        with self.assertRaises(MiniGitError):
            restore_file(self.repo, "never_existed.txt", source=c1_id)

        # Simulate deleted object in object store
        obj_hash = list((self.repo / ".minigit" / "objects").iterdir())[0].name
        object_path(self.repo, obj_hash).unlink()
        (self.repo / "a.txt").unlink()
        with self.assertRaises(ObjectNotFoundError):
            restore_file(self.repo, "a.txt")


if __name__ == "__main__":
    unittest.main()
