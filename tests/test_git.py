import tempfile
import unittest
from pathlib import Path

from raam.core import git


class GitTest(unittest.TestCase):
    """Siklus penuh memakai repo 'server' lokal."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.server = self.root / "server.git"
        git.run(self.root, "init", "--bare", "-b", "main", str(self.server))
        self.a = git.clone(str(self.server), self.root / "ws/u/a")
        git.run(self.a, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.a / "f.txt").write_text("1\n")
        git.sync(self.a, "awal", "u")
        self.b = git.clone(str(self.server), self.root / "ws/u/b")

    def test_folder_rename_delete_round_trip(self):
        (self.a / "dir").mkdir()
        (self.a / "f.txt").rename(self.a / "dir" / "g.txt")
        git.sync(self.a, "pindah", "u")
        git.pull(self.b)
        self.assertTrue((self.b / "dir/g.txt").exists())
        self.assertFalse((self.b / "f.txt").exists())

    def test_conflict_loses_nothing(self):
        (self.a / "f.txt").write_text("dari a\n")
        git.sync(self.a, "a", "u")
        (self.b / "f.txt").write_text("dari b\n")
        with self.assertRaises(git.GitError):
            git.sync(self.b, "b", "u")
        self.assertEqual((self.b / "f.txt").read_text(), "dari b\n")
        git.switch(self.b, "punyaku", create=True)
        git.sync(self.b, "b", "u")
        self.assertIn("punyaku", git.run(self.server, "branch"))

    def test_find_repo_only_in_workspace(self):
        self.assertEqual(git.find_repo(self.a, self.root / "ws"), self.a)
        self.assertIsNone(git.find_repo(self.a, self.root / "lain"))


if __name__ == "__main__":
    unittest.main()
