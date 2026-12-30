import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

import gi

from raam.core.plugins import PluginManager

PLUGIN = Path(__file__).resolve().parent.parent / "contrib" / "terminal_panel.py"

try:
    gi.require_version("Vte", "2.91")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, Vte
    assert Vte
    HAS_VTE = True
except (ValueError, ImportError):
    HAS_VTE = False


def wait(check, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if check():
            return True
        time.sleep(0.02)
    return False


@unittest.skipUnless(HAS_VTE, "VTE tidak terpasang")
class TerminalPanelTest(unittest.TestCase):
    def test_install_follow_and_close(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        manager = PluginManager()
        manager.user_dir = Path(tmp) / "plugins"
        manager.state_file = Path(tmp) / "state.json"
        manager.state = {}
        manager.install(PLUGIN)
        manager.load()
        panel = next(p for p in manager.panels if p.title == "Terminal")

        class Host(Gtk.Window):
            current_path = Path(tmp)
            panel_widget = None

        host = Host()
        widget = panel.factory(host)
        host.add(widget)
        host.show_all()
        self.addCleanup(host.destroy)
        self.assertTrue(wait(lambda: widget.pid))
        pid = widget.pid
        folder = Path(tmp) / "spasi dan 'kutip'"
        folder.mkdir()
        wait(lambda: False, 1)  # tunggu prompt
        widget.follow(folder)
        self.assertTrue(wait(lambda: os.readlink(f"/proc/{pid}/cwd") == str(folder.resolve())))
        widget.term.feed_child(b"sleep 30\n")
        self.assertTrue(wait(widget.busy))
        widget.close()

        def gone():
            try:
                return Path(f"/proc/{pid}/stat").read_text().split()[2] == "Z"
            except FileNotFoundError:
                return True

        self.assertTrue(wait(gone))
