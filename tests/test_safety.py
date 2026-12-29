import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from raam.core import identity, paths
from raam.core.drafts import Drafts

ROOT = Path(__file__).resolve().parent.parent


class SafetyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.old = self.home / ".local/share/raam"
        env = mock.patch.dict(os.environ, {"HOME": str(self.home), "XDG_DATA_HOME": ""})
        env.start()
        self.addCleanup(env.stop)

    def _old_draft(self):
        (self.old / "drafts").mkdir(parents=True)
        (self.old / "drafts/drafts.json").write_text('{"a/b": {}}')

    def test_migration_moves_and_never_overwrites(self):
        self._old_draft()
        new = paths.data_path("drafts")
        self.assertEqual(new, self.home / ".local/share/raam-data/drafts")
        self.assertTrue((new / "drafts.json").is_file())
        self._old_draft()  # versi lama dijalankan lagi
        self.assertEqual(paths.data_path("drafts"), new)
        self.assertEqual(paths.leftovers(), [self.old / "drafts"])

    def test_failed_migration_keeps_old_location(self):
        self._old_draft()
        with mock.patch("os.rename", side_effect=OSError):
            self.assertEqual(paths.data_path("drafts"), self.old / "drafts")

    def test_discard_keeps_blob_in_flight(self):
        drafts = Drafts(self.home / "d")
        drafts.stage("a/lama", "x", None, drafts.put_blob(b"lama"))
        drafts.save()
        old_sha = drafts.pending("a/lama")["x"]["sha"]
        sha = drafts.put_blob(b"baru")
        drafts.discard("a/lama")
        self.assertIsNone(drafts.blob(old_sha))
        self.assertIsNotNone(drafts.blob(sha))

    def test_name_falls_back_to_login(self):
        with mock.patch.object(identity.GLib, "get_real_name", return_value="Unknown"), \
                mock.patch.object(identity.GLib, "get_user_name", return_value="raa"):
            self.assertEqual(identity.display_name(), "raa")

    def test_uninstall_keeps_drafts(self):
        self._old_draft()
        paths_new = self.home / ".local/share/raam-data/drafts"
        paths_new.mkdir(parents=True)
        subprocess.run(["bash", str(ROOT / "install-raam.sh"), "--uninstall", "--yes"],
                       env={**os.environ, "HOME": str(self.home)}, check=True, capture_output=True)
        self.assertTrue((self.old / "drafts/drafts.json").is_file())
        self.assertTrue(paths_new.is_dir())
