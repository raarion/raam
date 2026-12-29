from ..i18n import tr
import shutil
import subprocess

from ..core.config import TERMINAL

PLUGIN = {"id": "terminal", "name": 'Buka Terminal', "description": 'Buka terminal di folder aktif.'}


def open_terminal(window, paths):
    path = paths[0] if paths else window.current_path
    folder = str(path if path.is_dir() else path.parent)
    for term in (TERMINAL, "x-terminal-emulator", "xfce4-terminal", "gnome-terminal", "konsole", "xterm"):
        if shutil.which(term):
            subprocess.Popen([term], cwd=folder)
            return
    window._error(tr('Terminal tidak ditemukan. Atur variabel TERMINAL.'))


def register(api):
    api.add_action(tr('Buka Terminal di sini'), open_terminal)
