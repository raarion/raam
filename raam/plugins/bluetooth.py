from ..i18n import tr
import shutil
import subprocess

PLUGIN = {"id": "bluetooth", "name": 'Kirim lewat Bluetooth', "description": 'Memakai blueman-sendto.'}


def send(window, paths):
    try:
        subprocess.Popen(["blueman-sendto", *[str(p) for p in paths]])
    except OSError as exc:
        window._error(tr('Gagal menjalankan blueman-sendto: {}').format(exc))


def register(api):
    api.add_action(tr('Kirim lewat Bluetooth'), send,
                   lambda paths: bool(paths) and shutil.which("blueman-sendto") is not None)
