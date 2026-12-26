import os
import tempfile
import time
import unittest
from pathlib import Path

try:
    from raam.app import Gtk, RaamWindow
except (ImportError, ValueError):
    Gtk = None

from raam.core.cache import Cache
from raam.core.drafts import Drafts, blob_sha


class CacheTest(unittest.TestCase):
    def test_limit_permissions_and_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Cache(f"{tmp}/c", limit=10)
            cache.put("a1", "x", b"123456")
            os.utime(cache.path("a1", "x"), ns=(1, 1))
            new = cache.put("b2", "y", b"123456")
            self.assertIsNone(cache.get("a1", "x"))  # yang lama dibuang
            self.assertEqual(new.stat().st_mode & 0o777, 0o400)
            with self.assertRaises(OSError):
                cache.put("c3", "..", b"")


@unittest.skipUnless(Gtk and os.environ.get("DISPLAY"), "butuh GTK dan layar")
class OnlinePanelTest(unittest.TestCase):
    def pump(self, until):
        end = time.time() + 5
        while not until():
            self.assertLess(time.time(), end, "waktu habis")
            Gtk.main_iteration_do(False)

    def test_browse_edit_as_draft(self):
        app = Gtk.Application(application_id="org.raarion.raam.online")
        app.register()
        w = RaamWindow(app)
        self.addCleanup(w.destroy)
        errors = []
        w._error = errors.append
        w._confirm = lambda *a: True
        api = w.plugins.providers["github"]
        api.user = "u"
        sha = blob_sha(b"halo")
        api.tree = lambda full: ("main", "h", {"a.md": (sha, 4, "100644", "blob")})
        api.blob = lambda path, s: b"halo"
        sent = []
        api.commit = lambda full, changes, message, read: sent.append((full, sorted(changes), message))
        w.online.cache = Cache(tempfile.mkdtemp())
        w.online.drafts = Drafts(tempfile.mkdtemp())

        local = Path(tempfile.mkdtemp()) / "l.txt"
        local.write_text("lokal\n")
        w.show_view("local")
        w.update_preview(local)
        w.editor_buf.insert(w.editor_buf.get_end_iter(), "ubah\n")
        w.browse_online("u/r")
        self.pump(lambda: str(w.current_path) == "/@github/u/r")
        w.save_editor_file()  # editor masih memegang file lokal
        self.assertEqual(local.read_text(), "lokal\nubah\n")

        remote = Path("/@github/u/r/a.md")
        w.update_preview(remote)
        self.pump(lambda: w.editor_file == remote)
        w.editor_buf.insert(w.editor_buf.get_end_iter(), " dunia")
        w.save_editor_file()
        w._ask = lambda *a, **k: "baru.txt"
        w.new_file()
        w.upload([local])
        self.pump(lambda: not w._busy)
        w.transfer([local], Path("/@github/u/r"), "cut")  # memindahkan ke GitHub ditolak
        self.assertEqual(sorted(r[2] for r in w.file_store), ["a.md", "baru.txt", "l.txt"])
        self.assertIn("3 draft", w.online_label.get_text())
        self.assertTrue(local.exists())
        self.assertEqual(sent, [])
        w._ask = lambda *a, **k: "pesan"
        w.send_drafts()
        self.pump(lambda: sent and not w._busy)
        self.assertEqual(sent, [("u/r", ["a.md", "baru.txt", "l.txt"], "pesan")])
        self.assertEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
