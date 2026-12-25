"""Tests for repository initialization and discovery."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from minigit.commits import get_current_branch
from minigit.repository import init_repository, require_repo
from minigit.utils import MiniGitError, RepositoryNotFoundError


class TestInit(unittest.TestCase):
    def test_init_creates_expected_structure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            returned_root, created = init_repository(root)
            self.assertTrue(created)
            self.assertEqual(returned_root, root)
            self.assertTrue((root / ".minigit").is_dir())
            self.assertTrue((root / ".minigit" / "objects").is_dir())
            self.assertTrue((root / ".minigit" / "commits").is_dir())
            self.assertTrue((root / ".minigit" / "refs" / "heads").is_dir())
            self.assertTrue((root / ".minigit" / "HEAD").is_file())
            self.assertTrue((root / ".minigit" / "index.json").is_file())
            self.assertTrue((root / ".minigit" / "config.json").is_file())
            self.assertEqual(get_current_branch(root), "main")

    def test_reinit_preserves_existing_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_repository(root)
            marker = root / ".minigit" / "objects" / "keep_me"
            marker.write_bytes(b"data")

            _, created = init_repository(root)
            self.assertFalse(created)
            self.assertEqual(marker.read_bytes(), b"data")

    def test_init_fails_when_minigit_is_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / ".minigit").write_text("not a directory", encoding="utf-8")
            with self.assertRaises(MiniGitError):
                init_repository(root)

    def test_require_repo_finds_root_from_nested_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            init_repository(root)
            nested = root / "a" / "b" / "c"
            nested.mkdir(parents=True)
            self.assertEqual(require_repo(nested), root)

    def test_require_repo_raises_outside_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prev = Path.cwd()
            try:
                os.chdir(tmp)
                with self.assertRaises(RepositoryNotFoundError):
                    require_repo()
            finally:
                os.chdir(prev)


if __name__ == "__main__":
    unittest.main()
