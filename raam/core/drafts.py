"""Perubahan online yang belum dikirim. Bukan cache: tidak pernah dibersihkan otomatis."""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from . import progress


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
        self.root = Path(root) if root else Path.home() / ".local" / "share" / "raam" / "drafts"
        try:
            self.changes = json.loads((self.root / "drafts.json").read_text())
        except FileNotFoundError:
            self.changes = {}

    def _prepare(self):
        (self.root / "blobs").mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)

    def save(self):
        self._prepare()
        _atomic(self.root / "drafts.json", json.dumps(self.changes).encode())

    def put_blob(self, data):
        self._prepare()
        sha = blob_sha(data)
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

    def pending(self, repo):
        return dict(self.changes.get(repo, {}))

    def discard(self, repo, paths=None):
        items = self.changes.get(repo, {})
        for path in list(items) if paths is None else paths:
            items.pop(path, None)
        if not items:
            self.changes.pop(repo, None)
        self.save()
        if not self.changes:
            shutil.rmtree(self.root / "blobs", ignore_errors=True)
