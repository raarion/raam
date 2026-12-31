import os
import tempfile
import time
import unittest
from pathlib import Path

try:
    from raam.app import Gtk, RaamWindow
except (ImportError, ValueError):
    Gtk = None


@unittest.skipUnless(Gtk and os.environ.get("DISPLAY"), "butuh GTK dan layar")
class AutoRefreshTest(unittest.TestCase):
    def setUp(self):
        app = Gtk.Application(application_id="org.raarion.raam.autorefresh")
        app.register()
        self.w = w = RaamWindow(app)
        self.addCleanup(w.destroy)
        w.present()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for i in range(80):
            (self.dir / f"f{i:02}.bin").write_bytes(b"x")
        w.show_view("local")
        w.navigate(self.dir)
        self.pump(0.5)
        self.cleared = []
        w.file_store.connect("row-deleted", lambda *_: self.cleared.append(1))

    def pump(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            Gtk.main_iteration_do(False)
            time.sleep(0.005)

    def rows(self):
        return {r[2]: r[4] for r in self.w.file_store}

    def test_hidden_file_writes_do_not_refresh(self):
        changed = []
        self.w.file_store.connect("row-changed", lambda *_: changed.append(1))
        for n in range(3):
            (self.dir / ".log").write_text(str(n))
            self.pump(0.7)
        self.assertEqual((self.cleared, changed), ([], []))

    def test_changes_update_rows_and_keep_scroll_and_selection(self):
        w = self.w
        selection = w.file_view.get_selection()
        selection.select_path(40)
        kept = w.get_selected_paths()
        adjustment = w.file_view.get_parent().get_vadjustment()
        adjustment.set_value(adjustment.get_upper() / 2)
        self.pump(0.2)
        self.assertGreater(adjustment.get_value(), 0)

        def top():
            return w.file_store[w.file_view.get_visible_range()[0]][2]

        first = top()

        (self.dir / "f00.bin").write_bytes(b"x" * 100)
        (self.dir / "baru.bin").write_bytes(b"y")
        self.pump(2)
        self.assertEqual(self.rows()["f00.bin"], 100)
        self.assertIn("baru.bin", self.rows())
        self.assertEqual(self.cleared, [])

        (self.dir / ".tmp").write_bytes(b"z" * 7)
        os.replace(self.dir / ".tmp", self.dir / "f01.bin")
        (self.dir / "f79.bin").unlink()
        self.pump(2)
        self.assertEqual(self.rows()["f01.bin"], 7)
        self.assertNotIn("f79.bin", self.rows())
        self.assertEqual(len(self.cleared), 1)  # hanya baris yang dihapus
        self.assertEqual(w.get_selected_paths(), kept)
        self.assertEqual(top(), first)
        self.assertIn("80 item", w.status_label.get_text())


if __name__ == "__main__":
    unittest.main()
