"""Google Drive lewat rclone. Penghapusan selalu ke Sampah Drive."""
import json
import shutil
import subprocess

PLUGIN = {"id": "gdrive", "name": "Google Drive", "description": "Jelajah dan kelola Drive lewat rclone."}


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
            raise OSError("rclone terlalu lama, dihentikan.") from exc
        if res.returncode:
            last = (res.stderr.strip().splitlines() or ["rclone gagal"])[-1]
            raise OSError(f"Google Drive: {last[:300]}")
        return res.stdout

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
            raise OSError("Remote Google Drive belum ada. Jalankan: rclone config")
        return f"{self.remote()}:"

    @staticmethod
    def _scope(folder_id):
        return ["--drive-root-folder-id", folder_id] if folder_id else []

    def list(self, folder_id="", hashes=False):
        extra = ["--hash"] if hashes else []
        return json.loads(self._run("lsjson", self._target(), *extra, *self._scope(folder_id)))

    # ---- menulis: nama selalu relatif terhadap ID folder induk ----
    def upload(self, local, parent, name):
        self._run("copyto", "--ignore-times", str(local), self._target() + name, *self._scope(parent))

    def mkdir(self, parent, name):
        self._run("mkdir", self._target() + name, *self._scope(parent))

    def rename(self, parent, old, new):
        self._run("moveto", self._target() + old, self._target() + new, *self._scope(parent))

    def trash(self, parent, name, folder):
        self._run("purge" if folder else "deletefile", "--drive-use-trash=true",
                  self._target() + name, *self._scope(parent))

    def download(self, file_id, folder):
        """Unduh satu file berdasarkan ID ke folder (nama ganda di Drive tidak membingungkan)."""
        self._run("backend", "copyid", self._target(), file_id, f"{folder}/")

    def about(self):
        return json.loads(self._run("about", "--json", self._target(), timeout=60))


def register(api):
    api.add_provider(RcloneDrive())
