"""Tests for fast-forward merges, 3-way merges, and conflict handling."""

from __future__ import annotations

import unittest

from minigit.branches import switch_branch
from minigit.commits import get_head_commit, read_commit
from minigit.merge import merge_branch
from minigit.utils import MiniGitError
from tests import MiniGitTestCase


class TestMerge(MiniGitTestCase):
    def test_fast_forward_merge_and_up_to_date(self) -> None:
        self.write_file("base.txt", "1")
        self.commit_all(["base.txt"], "Base")

        switch_branch(self.repo, "feat", create=True)
        self.write_file("feat.txt", "2")
        feat_id = self.commit_all(["feat.txt"], "Feat commit")

        switch_branch(self.repo, "main")
        result = merge_branch(self.repo, "feat")
        self.assertEqual(result.status, "fast_forward")
        self.assertEqual(get_head_commit(self.repo).id, feat_id)
        self.assertEqual((self.repo / "feat.txt").read_text(), "2")

        again = merge_branch(self.repo, "feat")
        self.assertEqual(again.status, "up_to_date")

    def test_clean_three_way_merge_creates_two_parent_commit(self) -> None:
        self.write_file("shared.txt", "base")
        self.write_file("delete_me.txt", "old")
        base_id = self.commit_all(["shared.txt", "delete_me.txt"], "Base")

        # Branch feat modifies shared.txt, adds feat.txt, deletes delete_me.txt
        switch_branch(self.repo, "feat", create=True)
        self.write_file("shared.txt", "from feat")
        self.write_file("feat.txt", "new feature")
        (self.repo / "delete_me.txt").unlink()
        feat_id = self.commit_all(["shared.txt", "feat.txt", "delete_me.txt"], "Feat edits")

        # Branch main adds main.txt
        switch_branch(self.repo, "main")
        self.write_file("main.txt", "main work")
        main_id = self.commit_all(["main.txt"], "Main edits")

        result = merge_branch(self.repo, "feat")
        self.assertEqual(result.status, "merged")
        self.assertEqual(result.ancestor_id, base_id)
        assert result.commit is not None
        merged_commit = read_commit(self.repo, result.commit.id)
        self.assertEqual(merged_commit.parents, [main_id, feat_id])

        self.assertEqual((self.repo / "shared.txt").read_text(), "from feat")
        self.assertEqual((self.repo / "feat.txt").read_text(), "new feature")
        self.assertEqual((self.repo / "main.txt").read_text(), "main work")
        self.assertFalse((self.repo / "delete_me.txt").exists())

    def test_merge_conflict_preserves_working_tree(self) -> None:
        self.write_file("conflict.txt", "base")
        self.commit_all(["conflict.txt"], "Base")

        switch_branch(self.repo, "feat", create=True)
        self.write_file("conflict.txt", "feat version")
        self.commit_all(["conflict.txt"], "Feat edit")

        switch_branch(self.repo, "main")
        self.write_file("conflict.txt", "main version")
        main_id = self.commit_all(["conflict.txt"], "Main edit")

        result = merge_branch(self.repo, "feat")
        self.assertEqual(result.status, "conflict")
        self.assertEqual(len(result.conflicts), 1)
        self.assertEqual(result.conflicts[0].path, "conflict.txt")
        self.assertEqual(result.conflicts[0].kind, "modify/modify")
        # Nothing overwritten or committed
        self.assertEqual((self.repo / "conflict.txt").read_text(), "main version")
        self.assertEqual(get_head_commit(self.repo).id, main_id)

    def test_add_add_and_modify_delete_conflicts(self) -> None:
        self.write_file("mod_del.txt", "base")
        self.commit_all(["mod_del.txt"], "Base")

        switch_branch(self.repo, "feat", create=True)
        self.write_file("same_name.txt", "feat")
        (self.repo / "mod_del.txt").unlink()
        self.commit_all(["same_name.txt", "mod_del.txt"], "Feat")

        switch_branch(self.repo, "main")
        self.write_file("same_name.txt", "main")
        self.write_file("mod_del.txt", "modified on main")
        self.commit_all(["same_name.txt", "mod_del.txt"], "Main")

        result = merge_branch(self.repo, "feat")
        self.assertEqual(result.status, "conflict")
        kinds = {c.path: c.kind for c in result.conflicts}
        self.assertEqual(kinds, {"same_name.txt": "add/add", "mod_del.txt": "modify/delete"})

    def test_merge_rejects_self_missing_and_dirty_repo(self) -> None:
        self.write_file("a.txt", "1")
        self.commit_all(["a.txt"], "Init")
        with self.assertRaises(MiniGitError):
            merge_branch(self.repo, "main")
        with self.assertRaises(MiniGitError):
            merge_branch(self.repo, "ghost")

        switch_branch(self.repo, "other", create=True)
        self.write_file("b.txt", "2")
        self.commit_all(["b.txt"], "Other")
        switch_branch(self.repo, "main")
        self.write_file("a.txt", "dirty")
        with self.assertRaises(MiniGitError):
            merge_branch(self.repo, "other")


if __name__ == "__main__":
    unittest.main()
