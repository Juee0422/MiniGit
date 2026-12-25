"""Tests for unified diffs, repository configuration, and end-to-end CLI."""

from __future__ import annotations

import io
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from minigit.cli import main as cli_main
from minigit.config import get_config_value, list_config, set_config_value
from minigit.diff import diff_staged, diff_working_tree
from minigit.staging import add_paths
from minigit.utils import MiniGitError
from tests import MiniGitTestCase


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestDiffConfigCLI(MiniGitTestCase):
    def _run_cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli_main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_diff_working_tree_and_staged(self) -> None:
        self.write_file("hello.txt", "line1\nline2\n")
        self.commit_all(["hello.txt"], "Initial")

        self.write_file("hello.txt", "line1\nline2 modified\n")
        wt_diff = diff_working_tree(self.repo)
        self.assertIn("-line2", wt_diff)
        self.assertIn("+line2 modified", wt_diff)
        self.assertEqual(diff_staged(self.repo), "")

        add_paths(self.repo, ["hello.txt"])
        staged_diff = diff_staged(self.repo)
        self.assertIn("-line2", staged_diff)
        self.assertIn("+line2 modified", staged_diff)

        # Binary diff message
        self.write_file("blob.bin", b"\x00\x01\x02")
        add_paths(self.repo, ["blob.bin"])
        self.assertIn("Binary files", diff_staged(self.repo))

    def test_config_set_get_list_and_validation(self) -> None:
        set_config_value(self.repo, "user.name", "Juee")
        set_config_value(self.repo, "user.email", "juee@example.com")
        self.assertEqual(get_config_value(self.repo, "user.name"), "Juee")
        self.assertEqual(get_config_value(self.repo, "user.email"), "juee@example.com")
        entries = list_config(self.repo)
        self.assertIn(("user.name", "Juee"), entries)
        with self.assertRaises(MiniGitError):
            set_config_value(self.repo, "badkey", "val")
        with self.assertRaises(MiniGitError):
            set_config_value(self.repo, "user.name", "   ")

    def test_cli_full_workflow(self) -> None:
        self.assertEqual(self._run_cli("config", "user.name", "Tester")[0], 0)
        self.assertEqual(self._run_cli("config", "user.email", "t@example.com")[0], 0)

        self.write_file("index.html", "<h1>v1</h1>\n")
        code, out, _ = self._run_cli("add", "index.html")
        self.assertEqual(code, 0)
        self.assertIn("Added 'index.html'", out)

        code, out, _ = self._run_cli("status")
        self.assertEqual(code, 0)
        self.assertIn("new file:   index.html", out)

        code, out, _ = self._run_cli("commit", "-m", "Initial website")
        self.assertEqual(code, 0)
        self.assertIn("[main ", out)

        self.write_file("index.html", "<h1>v2</h1>\n")
        self._run_cli("add", "index.html")
        self._run_cli("commit", "-m", "Second version")

        code, out, _ = self._run_cli("log", "--oneline")
        self.assertEqual(code, 0)
        lines = [line for line in out.strip().splitlines() if line]
        self.assertEqual(len(lines), 2)
        first_commit_prefix = lines[1].split()[0]

        code, out, _ = self._run_cli("checkout", first_commit_prefix, "--", "index.html")
        self.assertEqual(code, 0)
        self.assertEqual((self.repo / "index.html").read_text(), "<h1>v1</h1>\n")

        # Merge conflict exits with non-zero status
        code, _, err = self._run_cli("merge", "no_such_branch")
        self.assertEqual(code, 1)
        self.assertIn("does not exist", err)

    def test_subprocess_entry_points_and_invalid_command(self) -> None:
        main_py = PROJECT_ROOT / "main.py"
        wrapper_py = PROJECT_ROOT / "minigit.py"

        res = subprocess.run(
            [sys.executable, str(main_py), "status"],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("nothing to commit, working tree clean", res.stdout)

        res_bad = subprocess.run(
            [sys.executable, str(wrapper_py), "unknowncmd"],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(res_bad.returncode, 0)
        self.assertIn("invalid choice", res_bad.stderr)


if __name__ == "__main__":
    unittest.main()
