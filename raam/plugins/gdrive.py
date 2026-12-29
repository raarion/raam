"""Google Drive lewat rclone. Penghapusan selalu ke Sampah Drive."""
from ..i18n import tr
import json
import re
import shutil
import subprocess
import threading

from ..core import progress

PLUGIN = {"id": "gdrive", "name": "Google Drive", "description": 'Jelajah dan kelola Drive lewat rclone.'}


class RcloneDrive:
    id = "gdrive"
    name = "Google Drive"

    def __init__(self):
        self._remote = None

    def _run(self, *args, timeout=600):
        try:
            res = subprocess.run(["rclone", *args], capture_output=True, text=True,
                                 errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise OSError(tr('rclone terlalu lama, dihentikan.')) from exc
        if res.returncode:
            last = (res.stderr.strip().splitlines() or [tr('rclone gagal')])[-1]
            raise OSError(f"Google Drive: {last[:300]}")
        return res.stdout

    def _transfer(self, *args):
        """Perintah panjang: tanpa batas waktu, melaporkan persen, bisa dibatalkan."""
        state = progress.current()
        proc = subprocess.Popen(["rclone", *args, "--stats=1s", "--stats-one-line", "-v"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                text=True, errors="replace")
        finished = threading.Event()

        def watch():
            while state and not finished.wait(0.3):
                if state.cancel.is_set():
                    proc.terminate()
                    return

        threading.Thread(target=watch, daemon=True).start()
        last = tr('rclone gagal')
        try:
            for line in proc.stderr:
                percent = re.search(r"(\d+)%", line)
                if percent and state:
                    state.fraction = min(100, int(percent.group(1))) / 100
                elif "ERROR" in line or "Failed" in line:
                    last = line.strip()
            code = proc.wait()
        finally:
            finished.set()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stderr.close()
        if state:
            state.fraction = None
            state.check()
        if code:
            raise OSError(f"Google Drive: {last[-300:]}")

    def remote(self):
        """Nama remote bertipe drive, atau None jika belum disetel."""
        if not self._remote and shutil.which("rclone"):
            try:
                rows = [line.split() for line in self._run("listremotes", "--long", timeout=15).splitlines()]
            except OSError:
                return None
            names = [r[0].rstrip(":") for r in rows if len(r) > 1 and r[1] == "drive"]
            self._remote = "gdrive" if "gdrive" in names else (names[0] if names else None)
        return self._remote

    def _target(self):
        if not self.remote():
            raise OSError(tr('Remote Google Drive belum ada. Jalankan: rclone config'))
        return f"{self.remote()}:"

    @staticmethod
    def _scope(folder_id):
        return ["--drive-root-folder-id", folder_id] if folder_id else []

    def list(self, folder_id="", hashes=False):
        extra = ["--hash"] if hashes else []
        return json.loads(self._run("lsjson", self._target(), *extra, *self._scope(folder_id)))

    # ---- menulis: nama selalu relatif terhadap ID folder induk ----
    def upload(self, local, parent, name):
        self._transfer("copyto", "--ignore-times", str(local), self._target() + name, *self._scope(parent))

    def mkdir(self, parent, name):
        self._run("mkdir", self._target() + name, *self._scope(parent))

    def rename(self, parent, old, new):
        self._run("moveto", self._target() + old, self._target() + new, *self._scope(parent))

    def move(self, old, new):
        self._transfer("moveto", self._target() + old, self._target() + new)

    def trash(self, parent, name, folder):
        self._run("purge" if folder else "deletefile", "--drive-use-trash=true",
                  self._target() + name, *self._scope(parent))

    def download(self, file_id, folder):
        """Unduh satu file berdasarkan ID ke folder (nama ganda di Drive tidak membingungkan)."""
        self._transfer("backend", "copyid", self._target(), file_id, f"{folder}/")

    def about(self):
        return json.loads(self._run("about", "--json", self._target(), timeout=60))


def register(api):
    api.add_provider(RcloneDrive())
