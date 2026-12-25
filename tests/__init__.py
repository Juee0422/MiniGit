"""Shared test helpers for MiniGit automated tests."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from minigit.commits import create_commit
from minigit.repository import init_repository
from minigit.staging import add_paths, clear_index, load_index


class MiniGitTestCase(unittest.TestCase):
    """Base TestCase that creates an isolated temporary MiniGit repository."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmpdir.name).resolve()
        self._prev_cwd = Path.cwd()
        os.chdir(self.repo)
        init_repository(self.repo)

    def tearDown(self) -> None:
        os.chdir(self._prev_cwd)
        self._tmpdir.cleanup()

    def write_file(self, rel_path: str, content: str | bytes) -> Path:
        """Create or overwrite a file inside the temporary repository."""
        path = self.repo / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        return path

    def commit_all(self, paths: list[str], message: str) -> str:
        """Stage `paths`, create a commit, clear index, and return commit ID."""
        add_paths(self.repo, paths)
        staged = load_index(self.repo)
        commit, _ = create_commit(self.repo, message, staged)
        clear_index(self.repo)
        return commit.id
