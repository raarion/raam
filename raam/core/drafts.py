"""Perubahan online yang belum dikirim. Bukan cache: tidak pernah dibersihkan otomatis."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

from . import progress
from .paths import data_path


def blob_sha(data):
    """Sha yang sama dengan sha blob git."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def file_digest(path, algorithm, prefix=b""):
    digest = hashlib.new(algorithm, prefix)
    with open(path, "rb") as fh:
        while chunk := fh.read(1024 * 1024):
            progress.step(current_detail())
            digest.update(chunk)
    return digest.hexdigest()


def current_detail():
    state = progress.current()
    return state.detail if state else ""


def _atomic(path, data):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class Drafts:
    """changes[repo][path] = {"base": sha|None, "sha": sha|None, "mode", "type"}; sha None = hapus."""

    def __init__(self, root=None):
        self.root = Path(root) if root else data_path("drafts")
        self._lock = threading.RLock()
        self._fresh = set()  # blob sudah ditulis, belum dicatat di draft: jangan disapu
        self.damaged = None  # folder tempat daftar draft rusak diamankan
        try:
            data = json.loads((self.root / "drafts.json").read_text())
            if not (isinstance(data, dict) and all(isinstance(v, dict) for v in data.values())):
                raise ValueError("bentuk tidak dikenal")
        except FileNotFoundError:
            data = {}
        except ValueError:  # termasuk JSON dan UTF-8 yang rusak
            self.damaged, data = self._set_aside(), {}
        self.changes = data

    def _set_aside(self):
        """Amankan daftar yang rusak beserta isinya, agar tidak disapu penyimpanan berikutnya."""
        folder = Path(tempfile.mkdtemp(prefix=time.strftime("rusak-%Y%m%d-%H%M%S-"), dir=self.root))
        if (self.root / "blobs").is_dir():
            os.rename(self.root / "blobs", folder / "blobs")
        os.rename(self.root / "drafts.json", folder / "drafts.json")
        return folder

    def _prepare(self):
        (self.root / "blobs").mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)

    def save(self):
        with self._lock:
            self._prepare()
            data = json.dumps(self.changes)
            _atomic(self.root / "drafts.json", data.encode())
            self._sweep(data)

    def _sweep(self, data):
        """Hapus blob yang tidak dirujuk draft mana pun, agar disk tidak menumpuk."""
        keep = set(re.findall(r"[0-9a-f]{40}", data)) | self._fresh
        for blob in (self.root / "blobs").iterdir():
            if re.fullmatch(r"[0-9a-f]{40}", blob.name) and blob.name not in keep:
                blob.unlink(missing_ok=True)

    def claim(self, sha):
        """Dipanggil setelah blob tercatat di draft."""
        self._fresh.discard(sha)

    def put_blob(self, data):
        self._prepare()
        sha = blob_sha(data)
        with self._lock:
            self._fresh.add(sha)
            _atomic(self.root / "blobs" / sha, data)
        return sha

    def put_file(self, source):
        """Salin file ke draft secara bertahap (salinan, karena sumber bisa berubah)."""
        self._prepare()
        fd, tmp = tempfile.mkstemp(dir=self.root / "blobs")
        os.close(fd)
        try:
            shutil.copyfile(source, tmp)
            sha = file_digest(tmp, "sha1", b"blob %d\0" % os.path.getsize(tmp))
            with self._lock:
                self._fresh.add(sha)
                os.replace(tmp, self.root / "blobs" / sha)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return sha

    def blob(self, sha):
        path = self.root / "blobs" / sha
        return path if path.is_file() else None

    def stage(self, repo, path, server, sha, mode="100644", kind="blob"):
        """server: sha di server saat ini (None jika tidak ada)."""
        items = self.changes.setdefault(repo, {})
        base = items[path]["base"] if path in items else server
        if sha == base:
            items.pop(path, None)  # kembali seperti semula
        else:
            items[path] = {"base": base, "sha": sha, "mode": mode, "type": kind}
        if not items:
            del self.changes[repo]
        self.claim(sha)

    def settle(self, repo, sent):
        """Setelah terkirim: buang draft yang isinya sama; yang sudah berubah tetap disimpan."""
        with self._lock:
            items = self.changes.get(repo, {})
            for path, item in sent.items():
                now = items.get(path)
                if now is None:
                    continue
                if now["sha"] == item["sha"]:
                    del items[path]
                else:
                    now["base"] = item["sha"]  # server kini berisi yang terkirim
            if not items:
                self.changes.pop(repo, None)
            self.save()

    def pending(self, repo):
        return dict(self.changes.get(repo, {}))

    def discard(self, repo, paths=None):
        items = self.changes.get(repo, {})
        for path in list(items) if paths is None else paths:
            items.pop(path, None)
        if not items:
            self.changes.pop(repo, None)
        self.save()
