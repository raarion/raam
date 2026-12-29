"""Cache file online: privat, hanya baca, dan dibatasi ukurannya."""
from ..i18n import tr
import os
import shutil
import tempfile
from pathlib import Path

LIMIT = 200 * 1024 * 1024


class Cache:
    def __init__(self, root=None, limit=LIMIT):
        self.root = Path(root) if root else Path.home() / ".cache" / "raam" / "files"
        self.limit = limit

    def path(self, key, name):
        if name in ("", ".", "..") or "/" in name or not key.isalnum():
            raise OSError(tr('Nama file tidak aman: {!r}').format(name))
        return self.root / key / name

    def get(self, key, name):
        target = self.path(key, name)
        if target.is_file():
            os.utime(target)  # tandai baru dipakai
            return target
        return None

    def put(self, key, name, data):
        target = self.path(key, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        fd, tmp = tempfile.mkstemp(dir=target.parent)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, 0o400)  # aplikasi lain tidak mengira ini file asli yang bisa diedit
        os.replace(tmp, target)
        self.prune(keep=target)
        return target

    def put_file(self, key, name, source):
        """Masukkan file di disk tanpa memuatnya ke memori. Hard link jika bisa."""
        target = self.path(key, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        tmp = target.parent / f".{name[:40]}.tmp"
        tmp.unlink(missing_ok=True)
        try:
            os.link(source, tmp)
        except OSError:
            shutil.copyfile(source, tmp)
        os.chmod(tmp, 0o400)
        os.replace(tmp, target)
        self.prune(keep=target)
        return target

    def files(self):
        return [p for p in self.root.glob("*/*") if p.is_file()]

    def size(self):
        return sum(p.stat().st_size for p in self.files())

    def prune(self, keep=None):
        total = self.size()
        for old in sorted(self.files(), key=lambda p: p.stat().st_mtime_ns):
            if total <= self.limit:
                break
            if old != keep:
                total -= old.stat().st_size
                old.unlink()

    def clear(self):
        shutil.rmtree(self.root, ignore_errors=True)
