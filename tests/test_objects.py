"""Tests for SHA-256 content-addressed object storage."""

from __future__ import annotations

import hashlib
import unittest

from minigit.objects import hash_bytes, object_path, read_object, store_object
from minigit.utils import MiniGitError, ObjectCorruptedError, ObjectNotFoundError
from tests import MiniGitTestCase


class TestObjects(MiniGitTestCase):
    def test_hash_bytes_matches_sha256(self) -> None:
        payload = b"Hello MiniGit\n"
        self.assertEqual(hash_bytes(payload), hashlib.sha256(payload).hexdigest())

    def test_identical_content_deduplicates(self) -> None:
        id1, created1 = store_object(self.repo, b"same bytes")
        id2, created2 = store_object(self.repo, b"same bytes")
        self.assertEqual(id1, id2)
        self.assertTrue(created1)
        self.assertFalse(created2)
        objects = list((self.repo / ".minigit" / "objects").iterdir())
        self.assertEqual(len(objects), 1)

    def test_modified_content_produces_new_object_id(self) -> None:
        id1, _ = store_object(self.repo, b"version 1")
        id2, created2 = store_object(self.repo, b"version 2")
        self.assertNotEqual(id1, id2)
        self.assertTrue(created2)

    def test_binary_round_trip(self) -> None:
        binary = bytes(range(256))
        object_id, _ = store_object(self.repo, binary)
        self.assertEqual(read_object(self.repo, object_id), binary)

    def test_missing_object_raises(self) -> None:
        missing = "a" * 64
        with self.assertRaises(ObjectNotFoundError):
            read_object(self.repo, missing)

    def test_corrupted_object_detected(self) -> None:
        object_id, _ = store_object(self.repo, b"original")
        object_path(self.repo, object_id).write_bytes(b"tampered")
        with self.assertRaises(ObjectCorruptedError):
            read_object(self.repo, object_id, verify=True)

    def test_invalid_hash_rejected_prevents_traversal(self) -> None:
        with self.assertRaises(MiniGitError):
            object_path(self.repo, "../../etc/passwd")


if __name__ == "__main__":
    unittest.main()
