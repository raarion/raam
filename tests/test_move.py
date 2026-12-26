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
from raam.core.drafts import Drafts
from raam.core.drive import OnlineDrive
from raam.core import drivemove


class Drive:
    def __init__(self, broken=False):
        self.items, self.broken, self.moves = [], broken, []
        self.folders = {"": [{"ID": "d", "Name": "Arsip", "IsDir": True, "Size": -1, "ModTime": "1"},
                             {"ID": "f", "Name": "a.txt", "IsDir": False, "Size": 1, "ModTime": "1"}], "d": []}

    def remote(self):
        return "gdrive"

    def about(self):
        return {}

    def list(self, folder_id="", hashes=False):
        return self.folders.get(folder_id, [])

    def upload(self, local, parent, name):
        size = os.path.getsize(local) - (1 if self.broken else 0)
        self.folders.setdefault(parent, []).append(
            {"ID": name, "Name": name, "IsDir": False, "Size": size, "ModTime": "2"})

    def move(self, old, new):
        self.moves.append((old, new))


class DriveMoveTest(unittest.TestCase):
    def test_server_side_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Drive()
            drive = OnlineDrive(api, Cache(f"{tmp}/c"), Drafts(f"{tmp}/d"))
            drivemove.move(drive, ["/@drive/a.txt"], "/@drive/Arsip")
            self.assertEqual(api.moves, [("a.txt", "Arsip/a.txt")])


@unittest.skipUnless(Gtk and os.environ.get("DISPLAY"), "butuh GTK dan layar")
class MoveTest(unittest.TestCase):
    def run_move(self, broken):
        app = Gtk.Application(application_id="org.raarion.raam.move")
        app.register()
        w = RaamWindow(app)
        self.addCleanup(w.destroy)
        errors, trashed = [], []
        w._error, w._confirm = errors.append, lambda *a: True
        w.drive.api = Drive(broken)
        w.drive.drafts = Drafts(tempfile.mkdtemp())
        w.storage.local.trash = trashed.append
        source = Path(tempfile.mkdtemp()) / "pindah.txt"
        source.write_text("isi")
        w.show_view("local")
        w.cross_copy([source], Path("/@drive"), move=True)
        end = time.time() + 5
        Gtk.main_iteration_do(False)
        while w._busy or w._transfer:
            self.assertLess(time.time(), end)
            Gtk.main_iteration_do(False)
        self.assertFalse(w.progress_window.get_visible())
        return errors, trashed, str(source)

    def test_source_removed_only_after_verification(self):
        errors, trashed, source = self.run_move(broken=False)
        self.assertEqual((errors, trashed), ([], [source]))

    def test_broken_upload_keeps_source(self):
        errors, trashed, _ = self.run_move(broken=True)
        self.assertEqual(trashed, [])
        self.assertIn("diverifikasi", errors[0])


if __name__ == "__main__":
    unittest.main()
