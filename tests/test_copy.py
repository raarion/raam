"""Salin antar penyimpanan: lokal -> Drive -> GitHub -> lokal, semuanya tiruan."""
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


class Drive:
    def remote(self):
        return "gdrive"

    def list(self, folder_id="", hashes=False):
        return []

    def about(self):
        return {}


@unittest.skipUnless(Gtk and os.environ.get("DISPLAY"), "butuh GTK dan layar")
class CrossCopyTest(unittest.TestCase):
    def pump(self, w):
        end = time.time() + 5
        Gtk.main_iteration_do(False)
        while w._busy or w._transfer:
            self.assertLess(time.time(), end, "waktu habis")
            Gtk.main_iteration_do(False)

    def test_round_trip_without_overwriting(self):
        app = Gtk.Application(application_id="org.raarion.raam.copy")
        app.register()
        w = RaamWindow(app)
        self.addCleanup(w.destroy)
        errors = []
        w._error = errors.append
        w._confirm = lambda *a: True
        w.drive.api = Drive()
        w.drive.drafts = Drafts(tempfile.mkdtemp())
        w.online.drafts = Drafts(tempfile.mkdtemp())
        w.drive.cache = w.online.cache = Cache(tempfile.mkdtemp() + "/c")
        api = w.plugins.providers["github"]
        api.user = "u"
        api.tree = lambda full: ("main", "h", {"a.txt": (blob_sha(b"lama"), 4, "100644", "blob")})
        w.show_view("local")

        base = Path(tempfile.mkdtemp())
        src = base / "proyek"
        (src / "sub").mkdir(parents=True)
        (src / "kosong").mkdir()
        (src / ".git").mkdir()
        (src / "sub" / "b.txt").write_text("isi b")
        (src / "a.txt").write_text("isi a")
        os.symlink("/etc/passwd", src / "tautan")

        w.cross_copy([src], Path("/@drive"))
        self.pump(w)
        self.assertEqual(sorted(e.name for e in w.drive.list("/@drive/proyek")), ["a.txt", "kosong", "sub"])

        w.set_clipboard([Path("/@drive/proyek")], "copy")
        w.cross_copy(w.clipboard, Path("/@github/u/r"))
        self.pump(w)
        files = sorted(w.online.files("u/r"))
        self.assertEqual(files, ["a.txt", "proyek/a.txt", "proyek/kosong/.gitkeep", "proyek/sub/b.txt"])

        out = base / "hasil"
        (out / "proyek").mkdir(parents=True)  # nama sudah ada: tidak boleh ditimpa
        w.cross_copy([Path("/@github/u/r/proyek")], out)
        self.pump(w)
        copies = [p for p in out.iterdir() if p.name != "proyek"]
        self.assertEqual(len(copies), 1)
        self.assertEqual((copies[0] / "sub" / "b.txt").read_text(), "isi b")
        self.assertEqual(list((out / "proyek").iterdir()), [])
        self.assertEqual(errors, [])
        self.assertTrue((src / "a.txt").exists())

        sent = []
        sizes = {}
        w.drive.api.upload = lambda local, parent, name: (sent.append(name),
                                                          sizes.update({name: os.path.getsize(local)}))
        w.drive.api.list = lambda parent="", hashes=False: [
            {"ID": n, "Name": n, "IsDir": False, "Size": s, "ModTime": "1"} for n, s in sizes.items()]
        w._ask_copy = lambda text, job, dest: setattr(job, "draft", False) or True
        before = len(w.drive.pending)
        w.cross_copy([src / "a.txt"], Path("/@drive"))  # kirim langsung
        self.pump(w)
        self.assertEqual((sent, len(w.drive.pending), errors), (["a.txt"], before, []))
        self.assertFalse(w.transferbar.get_visible())
        del w._ask_copy

        w.set_clipboard([Path("/@drive/proyek")], "cut")
        w.cross_copy([Path("/@drive/proyek")], Path("/@drive/proyek/sub"))
        self.pump(w)
        self.assertEqual(len(errors), 1)  # ke dalam dirinya sendiri


if __name__ == "__main__":
    unittest.main()
