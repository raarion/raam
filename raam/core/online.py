"""GitHub online sebagai penyimpanan di bawah /@github, dan router untuk panel utama.

Metode load_* memakai jaringan (panggil dari thread latar). Metode lain hanya membaca yang
sudah dimuat, sehingga aman dipanggil dari thread GTK."""
from ..i18n import tr
from urllib.parse import quote, unquote
from .drafts import Drafts
from .storage import Conflict, Entry, StorageProvider

ROOT = "/@github"
DRIVE_ROOT = "/@drive"
GITHUB_MAX_BYTES = 100 * 1024 * 1024  # batas GitHub untuk file di dalam repo
DRIVE_MAX_BYTES = 5 * 1024 ** 3  # pengaman disk


def is_drive(path):
    return str(path) == DRIVE_ROOT or str(path).startswith(DRIVE_ROOT + "/")


def is_online(path):
    return is_drive(path) or str(path) == ROOT or str(path).startswith(ROOT + "/")


def with_branch(key, branch=None):
    """"pemilik/repo[@...]" menjadi kunci untuk branch itu (None = branch utama)."""
    base = key.partition("@")[0]
    return f"{base}@{quote(branch, safe='')}" if branch else base


def describe(key):
    base, _, branch = key.partition("@")
    return f"{base} (branch {unquote(branch)})" if branch else base


class OnlineGitHub(StorageProvider):
    """Tampilan = pohon di server ditimpa draft."""
    id = "github-online"
    name = "GitHub (online)"
    capabilities = frozenset({"write", "delete"})

    def __init__(self, api, cache, drafts=None):
        self.api, self.cache = api, cache
        self.drafts = drafts or Drafts()
        self.repos = {}  # "pemilik/repo" -> (branch, head, files)
        self.sending = False

    @staticmethod
    def rel(path):
        return str(path)[len(ROOT):].strip("/")

    def split(self, path):
        parts = self.rel(path).split("/")
        return "/".join(parts[:2]), "/".join(parts[2:])

    def loaded(self, path):
        return self.split(path)[0] in self.repos

    def load_list(self, path):
        repo = self.split(path)[0]
        if repo not in self.repos:
            self.repos[repo] = self.api.tree(repo)

    def files(self, repo):
        """{path: (sha, ukuran, mode, jenis)} setelah draft diterapkan."""
        if repo not in self.repos:
            raise OSError(tr('Repo belum dimuat. Tekan Segarkan.'))
        files = dict(self.repos[repo][2])
        for path, item in self.drafts.pending(repo).items():
            if item["sha"] is None:
                files.pop(path, None)
            else:
                blob = self.drafts.blob(item["sha"])
                known = next((f for f in self.repos[repo][2].values() if f[0] == item["sha"]), None)
                size = blob.stat().st_size if blob else (known[1] if known else 0)
                files[path] = (item["sha"], size, item["mode"], item["type"])
        return files

    def list(self, path):
        repo, sub = self.split(path)
        prefix = sub + "/" if sub else ""
        out = {}
        for name, (sha, size, _mode, _kind) in self.files(repo).items():
            if not name.startswith(prefix):
                continue
            head, _, rest = name[len(prefix):].partition("/")
            out[head] = Entry(head, f"{path}/{head}", bool(rest), 0 if rest else size, 0,
                              revision="" if rest else sha)
        if sub and not out:
            raise FileNotFoundError(tr('Tidak ditemukan: {}').format(sub))
        return list(out.values())

    def stat(self, path):
        path = str(path)
        repo, sub = self.split(path)
        name = path.rsplit("/", 1)[1]
        if not sub:
            return Entry(name, path, True, 0, 0)
        files = self.files(repo)
        if sub in files:
            return Entry(name, path, False, files[sub][1], 0, revision=files[sub][0])
        if any(f.startswith(sub + "/") for f in files):
            return Entry(name, path, True, 0, 0)
        raise FileNotFoundError(tr('Tidak ditemukan: {}').format(sub))

    def load_file(self, path):
        entry = self.stat(path)
        if entry.size > GITHUB_MAX_BYTES:
            raise OSError(tr('File lebih dari 100 MB. Simpan repo offline untuk membukanya.'))
        if not self.cached(path):
            data = self.api.blob(self.rel(path), entry.revision)
            self.cache.put(entry.revision, entry.name, data)

    def cached(self, path):
        entry = self.stat(path)
        blob = self.drafts.blob(entry.revision)
        if not blob:
            return self.cache.get(entry.revision, entry.name)
        # salin ke cache supaya nama dan ekstensinya benar
        return self.cache.get(entry.revision, entry.name) or self.cache.put_file(
            entry.revision, entry.name, blob)

    def fetch(self, path):
        found = self.cached(path)
        if not found:
            raise OSError(tr('File belum diunduh.'))
        return str(found)

    def read(self, path):
        with open(self.fetch(path), "rb") as fh:
            return fh.read(), self.stat(path).revision

    def forget(self, prefix=ROOT):
        if str(prefix) == ROOT:
            self.repos.clear()
        else:
            self.repos.pop(self.split(prefix)[0], None)

    # ---- perubahan: semuanya hanya masuk draft ----
    def _target(self, path):
        if self.sending:
            raise OSError(tr('Sedang mengirim draft. Tunggu selesai.'))
        repo, sub = self.split(path)
        if not sub or ".git" in sub.split("/") or ".." in sub.split("/"):
            raise OSError(tr('Path tidak bisa diubah.'))
        return repo, sub

    def _stage(self, repo, path, sha, mode="100644", kind="blob"):
        server = self.repos[repo][2].get(path)
        self.drafts.stage(repo, path, server[0] if server else None, sha, mode, kind)

    def _exists(self, path):
        try:
            self.stat(path)
            return True
        except FileNotFoundError:
            return False

    def _new(self, path, data):
        repo, sub = self._target(path)
        if self._exists(path):
            raise FileExistsError(tr('Sudah ada: {}').format(sub))
        self._stage(repo, sub, self.drafts.put_blob(data))
        self.drafts.save()

    def create(self, path):
        self._new(path, b"")

    def add(self, path, data):
        """Unggah: hanya file baru, tidak pernah menimpa."""
        self._new(path, data)

    def add_file(self, path, source):
        repo, sub = self._target(path)
        if self._exists(path):
            raise FileExistsError(tr('Sudah ada: {}').format(sub))
        self._stage(repo, sub, self.drafts.put_file(source))
        self.drafts.save()

    def mkdir(self, path):
        if self._exists(path):
            raise FileExistsError(tr('Sudah ada.'))
        self._new(f"{path}/.gitkeep", b"")  # git tidak menyimpan folder kosong

    def write(self, path, data, revision=None):
        repo, sub = self._target(path)
        old = self.files(repo).get(sub)
        if revision is not None and (not old or old[0] != revision):
            raise Conflict(path)
        if old and old[2] in ("120000", "160000"):
            raise OSError(tr('Symlink dan submodule tidak bisa diedit.'))
        sha = self.drafts.put_blob(data)
        self._stage(repo, sub, sha, old[2] if old else "100644")
        self.drafts.save()
        return sha

    def _under(self, repo, sub):
        found = {p: f for p, f in self.files(repo).items() if p == sub or p.startswith(sub + "/")}
        if not found:
            raise FileNotFoundError(tr('Tidak ditemukan: {}').format(sub))
        return found

    def delete(self, path):
        repo, sub = self._target(path)
        for name, (_sha, _size, mode, kind) in self._under(repo, sub).items():
            self._stage(repo, name, None, mode, kind)
        self.drafts.save()

    def rename(self, path, new_name):
        repo, sub = self._target(path)
        target = f"{str(path).rsplit('/', 1)[0]}/{new_name}"
        new_sub = self._target(target)[1]
        if self._exists(target):
            raise FileExistsError(tr('Nama sudah dipakai.'))
        for name, (sha, _size, mode, kind) in self._under(repo, sub).items():
            self._stage(repo, new_sub + name[len(sub):], sha, mode, kind)
            self._stage(repo, name, None, mode, kind)
        self.drafts.save()
        return target

    def move(self, path, folder):
        """Pindah antar folder dalam satu repo (draft, tanpa mengunduh isi)."""
        repo, sub = self._target(path)
        dest = self.split(folder)[1]
        if dest == sub or dest.startswith(sub + "/"):
            raise OSError(tr('Folder tidak bisa dipindahkan ke dalam dirinya sendiri.'))
        name = sub.rsplit("/", 1)[-1]
        new = f"{dest}/{name}" if dest else name
        if self._exists(f"{folder}/{name}"):
            raise FileExistsError(tr('{} sudah ada di tujuan.').format(name))
        for old, (sha, _size, mode, kind) in self._under(repo, sub).items():
            self._stage(repo, new + old[len(sub):], sha, mode, kind)
            self._stage(repo, old, None, mode, kind)
        self.drafts.save()

    def send(self, repo, message, paths=None):
        """Dipanggil dari thread latar. paths=None berarti semua draft repo."""
        def read_blob(sha):
            blob = self.drafts.blob(sha)
            if not blob:
                raise OSError(tr('Isi draft hilang. Buang draft itu lalu ulangi.'))
            return blob.read_bytes()

        changes = self.drafts.pending(repo)
        if paths is not None:
            changes = {p: changes[p] for p in paths if p in changes}
        was, self.sending = self.sending, True  # tolak perubahan selama pengiriman
        try:
            self.api.commit(repo, changes, message, read_blob)
            self.drafts.settle(repo, changes)
            self.repos.pop(repo, None)
        finally:
            self.sending = was


class Router(StorageProvider):
    """Memilih penyedia dari path, sehingga file lokal tidak pernah salah kirim."""
    id = "router"
    name = "Router"

    def __init__(self, local, online):
        self.local, self.online, self.drive = local, online, None
        self.capabilities = local.capabilities

    def _for(self, path):
        if is_drive(path):
            return self.drive
        return self.online if is_online(path) else self.local


def _forward(method):
    return lambda self, path, *a, **k: getattr(self._for(path), method)(path, *a, **k)


for _m in "list stat is_dir normalize fetch read write mkdir create rename delete trash".split():
    setattr(Router, _m, _forward(_m))
Router.__abstractmethods__ = frozenset()
