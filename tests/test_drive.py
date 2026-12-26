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
from raam.core.drive import OnlineDrive


def item(name, ident, size=4, folder=False):
    return {"Name": name, "ID": ident, "Size": -1 if folder else size, "IsDir": folder, "ModTime": "t"}


class FakeDrive:
    tree = {"": [item("Arsip", "d1", folder=True), item("a.txt", "f1"), item("a.txt", "f2")],
            "d1": [item("x/y.md", "f3")]}

    def remote(self):
        return "gdrive"

    def list(self, folder_id=""):
        return self.tree[folder_id]

    def download(self, file_id, folder):
        Path(folder, "unduhan").write_text(file_id)

    def about(self):
        return {"used": 1, "total": 10}


class DriveCoreTest(unittest.TestCase):
    def test_duplicates_slashes_and_download_by_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            drive = OnlineDrive(FakeDrive(), Cache(tmp), Drafts(f"{tmp}/d"))
            drive.load_list("/@drive/Arsip")
            self.assertEqual([e.name for e in drive.list("/@drive/Arsip")], ["x∕y.md"])
            self.assertEqual(sorted(e.name for e in drive.list("/@drive")), ["Arsip", "a (2).txt", "a.txt"])
            drive.load_file("/@drive/a (2).txt")
            self.assertEqual(drive.read("/@drive/a (2).txt")[0], b"f2")


@unittest.skipUnless(Gtk and os.environ.get("DISPLAY"), "butuh GTK dan layar")
class DrivePanelTest(unittest.TestCase):
    def pump(self, until):
        end = time.time() + 5
        while not until():
            self.assertLess(time.time(), end, "waktu habis")
            Gtk.main_iteration_do(False)

    def test_browse_drafts_and_save_choices(self):
        app = Gtk.Application(application_id="org.raarion.raam.drive")
        app.register()
        w = RaamWindow(app)
        self.addCleanup(w.destroy)
        errors = []
        w._error = errors.append
        w._confirm = lambda *a: True
        w._ask = lambda *a, **k: "pesan"
        w.drive.api = FakeDrive()
        w.drive.drafts = Drafts(tempfile.mkdtemp())
        w.drive.cache = w.online.cache = Cache(tempfile.mkdtemp())
        w.show_view("local")
        w.navigate(Path("/@drive"))
        self.pump(lambda: str(w.current_path) == "/@drive")
        self.assertTrue(w.drivebar.get_visible())
        self.assertFalse(w.onlinebar.get_visible())
        w.update_preview(Path("/@drive/a.txt"))
        self.pump(lambda: w.editor_file == Path("/@drive/a.txt"))
        w.editor_buf.insert(w.editor_buf.get_end_iter(), "!")
        w.save_editor_file()
        w._ask = lambda *a, **k: "Baru"
        w.new_folder()
        w.delete_permanently([Path("/@drive/a (2).txt")])
        self.assertEqual(sorted(r[2] for r in w.file_store), ["Arsip", "Baru", "a.txt"])
        self.assertIn("3 draft", w.drive_label.get_text())
        self.assertEqual(errors, [])
        w._ask = lambda *a, **k: "pesan"

        api = w.plugins.providers["github"]
        api.user = "u"
        server = {"a.md": b"halo"}
        api.tree = lambda full: ("main", "h", {p: (blob_sha(d), len(d), "100644", "blob") for p, d in server.items()})
        api.blob = lambda path, sha: server["a.md"]
        api.commit = lambda full, changes, msg, read: server.update({p: read(i["sha"]) for p, i in changes.items()})
        w.online.drafts = Drafts(tempfile.mkdtemp())
        w.browse_online("u/r")
        self.pump(lambda: str(w.current_path) == "/@github/u/r")
        w.update_preview(Path("/@github/u/r/a.md"))
        self.pump(lambda: w.editor_file == Path("/@github/u/r/a.md"))
        self.assertEqual(w.btn_save_edit.get_label(), "Simpan ke…")
        w.editor_buf.insert(w.editor_buf.get_end_iter(), "!")
        w.apply_save(3)
        self.pump(lambda: not w._busy and server["a.md"] == b"halo!")
        self.assertEqual(w.online.drafts.changes, {})
        downloads = Path.home() / "Downloads"
        target = (downloads if downloads.is_dir() else Path.home()) / "a.md"
        self.assertEqual(target.read_bytes(), b"halo!")
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
