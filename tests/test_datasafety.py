import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    from raam.app import Gtk, RaamWindow
except (ImportError, ValueError):
    Gtk = None

from raam.core.cache import Cache
from raam.core.drafts import Drafts, blob_sha
from raam.core.online import OnlineGitHub
from tests.test_drafts import R, Server


class SendRaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = Server()
        self.online = OnlineGitHub(self.server, Cache(f"{tmp.name}/c"), Drafts(f"{tmp.name}/d"))
        self.online.load_list(R)
        self.online.write(f"{R}/a.txt", b"versi 1")

    def during_commit(self, action):
        request = self.server._request

        def hooked(method, url, body=None):
            if method == "PATCH":
                action()
            return request(method, url, body)

        self.server._request = hooked

    def test_edit_during_send_is_refused(self):
        refused = []

        def edit():
            try:
                self.online.write(f"{R}/a.txt", b"versi 2")
            except OSError as exc:
                refused.append(exc)

        self.during_commit(edit)
        self.online.send("u/r", "pesan")
        self.assertEqual(len(refused), 1)
        self.assertFalse(self.online.sending)

    def test_draft_changed_during_send_survives_and_can_be_sent(self):
        drafts = self.online.drafts

        def race():  # perubahan yang lolos dari penjaga
            drafts.stage("u/r", "a.txt", blob_sha(b"a"), drafts.put_blob(b"versi 2"))
            drafts.save()

        self.during_commit(race)
        self.online.send("u/r", "pesan")
        item = drafts.pending("u/r")["a.txt"]
        self.assertEqual((item["base"], item["sha"]), (blob_sha(b"versi 1"), blob_sha(b"versi 2")))
        self.assertEqual(drafts.blob(item["sha"]).read_bytes(), b"versi 2")
        self.during_commit(lambda: None)
        self.online.load_list(R)
        self.online.send("u/r", "lagi")
        self.assertEqual(self.server.files["a.txt"], blob_sha(b"versi 2"))
        self.assertEqual(drafts.changes, {})


class DamagedDraftsTest(unittest.TestCase):
    def test_damaged_index_is_set_aside_with_its_blobs(self):
        for bad in (b"{rusak", b"", b"[]", b'{"a/b": 1}', b"\xff\xfe"):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                sha = Drafts(root).put_blob(b"penting")
                (root / "drafts.json").write_bytes(bad)
                drafts = Drafts(root)
                self.assertEqual(drafts.changes, {})
                drafts.save()  # sapuan tidak boleh menyentuh isi lama
                self.assertEqual((drafts.damaged / "drafts.json").read_bytes(), bad)
                self.assertEqual((drafts.damaged / "blobs" / sha).read_bytes(), b"penting")


@unittest.skipUnless(Gtk and os.environ.get("DISPLAY"), "butuh GTK dan layar")
class WindowTest(unittest.TestCase):
    def window(self):
        app = Gtk.Application(application_id="org.raarion.raam.datasafety")
        app.register()
        w = RaamWindow(app)
        self.addCleanup(w.destroy)
        self.errors = []
        w._error, w._confirm = self.errors.append, lambda *a: True
        return w

    def pump(self, until):
        end = time.time() + 5
        while not until():
            self.assertLess(time.time(), end, "waktu habis")
            Gtk.main_iteration_do(False)

    def test_move_into_open_repo_reloads_the_view(self):
        w = self.window()
        api = w.plugins.providers["github"]
        api.user = "u"
        files = {}
        api.tree = lambda full: ("main", "h", dict(files))
        api.commit = lambda full, changes, message, read: files.update(
            {p: (i["sha"], 1, i["mode"], i["type"]) for p, i in changes.items()})
        w.online.cache = Cache(tempfile.mkdtemp())
        w.online.drafts = Drafts(tempfile.mkdtemp())
        w.storage.local.trash = lambda path: None
        source = Path(tempfile.mkdtemp()) / "x.txt"
        source.write_text("x")
        w.show_view("local")
        w.browse_online("u/r")
        self.pump(lambda: str(w.current_path) == "/@github/u/r")
        w.cross_copy([source], Path("/@github/u/r"), move=True)
        self.pump(lambda: not w._busy and not w._transfer)
        self.assertEqual([r[2] for r in w.file_store], ["x.txt"])
        self.assertIn("1 file", w.status_label.get_text())
        self.assertEqual(self.errors, [])

    def test_failed_reload_after_send_reports_and_recovers(self):
        w = self.window()
        api = w.plugins.providers["github"]
        api.user = "u"
        api.tree = lambda full: ("main", "h", {})
        w.online.drafts = Drafts(tempfile.mkdtemp())
        w.show_view("local")
        w.browse_online("u/r")
        self.pump(lambda: str(w.current_path) == "/@github/u/r")

        def offline(full):
            raise OSError("putus")

        api.tree = offline
        w.online.forget(str(w.current_path))
        w.refresh()  # tidak boleh melempar
        self.pump(lambda: not w._busy)
        self.assertEqual(self.errors, ["putus"])
        api.tree = lambda full: ("main", "h", {"a": ("0" * 40, 1, "100644", "blob")})
        w.refresh()
        self.pump(lambda: not w._busy)
        self.assertEqual([r[2] for r in w.file_store], ["a"])

    def test_opens_with_damaged_drafts_and_tells_the_user(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("drafts", "drafts-drive"):
                root = Path(tmp) / "raam-data" / name
                root.mkdir(parents=True)
                (root / "drafts.json").write_text("{rusak")
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}):
                w = self.window()
            self.assertEqual(len(w.damaged_drafts()), 2)
            self.pump(lambda: self.errors)
            self.assertIn("rusak-", self.errors[0])


if __name__ == "__main__":
    unittest.main()
