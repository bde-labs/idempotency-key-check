import tempfile
import unittest
from pathlib import Path

from idempotency_key_check.hygiene import tree_problem

ROOT = Path(__file__).resolve().parent.parent


class HygieneTests(unittest.TestCase):
    def test_git_index_nul_is_ignored(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            git_dir = root / ".git"
            git_dir.mkdir()
            (git_dir / "index").write_bytes(b"\0")
            (root / "README.md").write_text("ok\n", encoding="utf-8")
            self.assertIsNone(tree_problem(root))

    def test_project_file_nul_fails(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            (root / "bad.txt").write_bytes(b"a\0b")
            self.assertEqual(tree_problem(root), "Unexpected NUL")
