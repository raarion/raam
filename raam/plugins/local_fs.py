"""Penyedia penyimpanan: file sistem lokal."""
from ..i18n import tr
import os
import shutil
import stat
import tempfile

from gi.repository import Gio, GLib

from ..core.storage import Conflict, Entry, StorageProvider


class LocalStorage(StorageProvider):
    id = "local"
    name = tr('File sistem')
    capabilities = frozenset({"local", "write", "delete", "trash"})

    def list(self, path):
        out = []
        with os.scandir(path) as entries:
            for e in entries:
                try:
                    st = e.stat(follow_symlinks=False)
                    is_dir = e.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                out.append(Entry(e.name, e.path, is_dir, st.st_size, st.st_mtime))
        return out

    def stat(self, path):
        st = os.stat(path)
        return Entry(os.path.basename(path), str(path), stat.S_ISDIR(st.st_mode),
                     st.st_size, st.st_mtime, st.st_mode)

    def normalize(self, path):
        return os.path.realpath(os.path.expanduser(path))

    def fetch(self, path):
        return str(path)  # sudah ada di disk

    def mkdir(self, path):
        os.mkdir(path)

    def create(self, path):
        with open(path, "xb"):
            pass

    def rename(self, path, new_name):
        target = os.path.join(os.path.dirname(path), new_name)
        if os.path.lexists(target):
            raise FileExistsError(tr('Nama sudah dipakai.'))
        os.rename(path, target)
        return target

    def read(self, path):
        # revision diambil sebelum membaca, supaya perubahan di tengah jalan tetap terdeteksi
        revision = os.stat(path).st_mtime_ns
        with open(path, "rb") as fh:
            return fh.read(), revision

    def write(self, path, data, revision=None):
        real = os.path.realpath(path)
        exists = os.path.exists(real)
        if revision is not None and (not exists or os.stat(real).st_mtime_ns != revision):
            raise Conflict(path)
        mode = stat.S_IMODE(os.stat(real).st_mode) if exists else 0o644
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(real), prefix=".raam-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, mode)
            os.replace(tmp, real)  # atomik: file lama utuh jika gagal
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return os.stat(real).st_mtime_ns

    def delete(self, path):
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.unlink(path)

    def trash(self, path):
        try:
            Gio.File.new_for_path(str(path)).trash(None)
        except GLib.Error as exc:
            raise OSError(exc.message) from exc


PLUGIN = {"id": "local_fs", "name": 'File sistem', "required": True,
          "description": 'Akses file di komputer ini.'}


def register(api):
    api.add_provider(LocalStorage())
