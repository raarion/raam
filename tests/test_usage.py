import tempfile
import unittest
from pathlib import Path

from raam.core import git, usage


class UsageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        server = self.root / "s.git"
        git.run(self.root, "init", "--bare", "-b", "main", str(server))
        self.ws = self.root / "ws"
        self.repo = git.clone(str(server), self.ws / "u/r")
        git.run(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / ".gitignore").write_text(".env\n")
        git.sync(self.repo, "awal", "u")

    def risks(self):
        return " ".join(usage.workspaces(self.ws)[0].risks)

    def test_every_kind_of_loss_is_reported(self):
        self.assertEqual(self.risks(), "")
        (self.repo / ".env").write_text("rahasia")
        self.assertIn("diabaikan", self.risks())
        (self.repo / "a").write_text("a")
        self.assertIn("belum di-commit", self.risks())
        git.run(self.repo, "add", "a")
        git.run(self.repo, "-c", "user.name=u", "-c", "user.email=u@x", "commit", "-m", "lokal")
        self.assertIn("commit belum dikirim", self.risks())

    def test_remove_only_inside_workspace(self):
        with self.assertRaises(OSError):
            usage.remove_workspace(self.root / "s.git", self.ws)
        usage.remove_workspace(self.repo, self.ws)
        self.assertEqual(usage.workspaces(self.ws), [])

    def test_cache_setting(self):
        path = self.root / "set.json"
        self.assertEqual(usage.load_cache_mb(path), 200)
        usage.save_cache_mb(500, path)
        self.assertEqual(usage.load_cache_mb(path), 500)


if __name__ == "__main__":
    unittest.main()
