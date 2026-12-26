"""Panel utama harus bisa bekerja dengan penyimpanan yang bukan disk. Butuh layar (xvfb-run)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from raam.app import Gtk, RaamWindow
except (ImportError, ValueError):
    Gtk = None

from raam.core.storage import Entry, StorageProvider


class Memory(StorageProvider):
    """Penyimpanan di memori: path-nya tidak ada di disk."""
    id = name = "memory"
    capabilities = frozenset({"write", "delete"})

    def __init__(self):
        self.items = {"/mem": None, "/mem/dir": None, "/mem/a.txt": b"halo\n"}  # None = folder
        self.tmp = tempfile.TemporaryDirectory()

    def stat(self, path):
        if path not in self.items:
            raise FileNotFoundError(path)
        data = self.items[path]
        return Entry(os.path.basename(path), path, data is None, len(data or b""), 0)

    def list(self, path):
        return [self.stat(p) for p in self.items if os.path.dirname(p) == path]

    def read(self, path):
        return self.items[path], 1

    def fetch(self, path):
        target = Path(self.tmp.name) / os.path.basename(path)
        target.write_bytes(self.items[path])
        return str(target)

    def write(self, path, data, revision=None):
        self.items[path] = data
        return 2

    def mkdir(self, path):
        self.items[path] = None

    def create(self, path):
        self.items[path] = b""

    def rename(self, path, new_name):
        new = f"{os.path.dirname(path)}/{new_name}"
        self.items[new] = self.items.pop(path)
        return new

    def delete(self, path):
        del self.items[path]


@unittest.skipUnless(Gtk and os.environ.get("DISPLAY"), "butuh GTK dan layar")
class PanelTest(unittest.TestCase):
    def test_panel_uses_only_the_provider(self):
        app = Gtk.Application(application_id="org.raarion.raam.test")
        app.register()
        window = RaamWindow(app)
        self.addCleanup(window.destroy)
        errors = []
        window._error = errors.append
        window._confirm = lambda *a: True
        store = window.storage = Memory()
        names = lambda: sorted(row[2] for row in window.file_store)

        window.navigate(Path("/mem"))
        self.assertEqual(names(), ["a.txt", "dir"])

        window.update_preview(Path("/mem/a.txt"))
        window.editor_buf.insert(window.editor_buf.get_end_iter(), "baru\n")
        window.save_editor_file()
        self.assertEqual(store.items["/mem/a.txt"], b"halo\nbaru\n")

        with mock.patch.object(window, "_ask", return_value="folder2"):
            window.new_folder()
        with mock.patch.object(window, "_ask", return_value="b.txt"):
            window.new_file()
        self.assertEqual(names(), ["a.txt", "b.txt", "dir", "folder2"])

        with mock.patch.object(window, "get_selected_paths", return_value=[Path("/mem/b.txt")]), \
                mock.patch.object(window, "_ask", return_value="c.txt"):
            window.rename_selected()
        self.assertIn("c.txt", names())

        window._run_task = lambda label, job, done=None: (job(window._cancel), window.refresh())
        window.move_to_trash([Path("/mem/c.txt")])  # tanpa Trash: hapus permanen
        self.assertNotIn("c.txt", names())
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
