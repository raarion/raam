"""Penyedia penyimpanan GitHub (REST API). Path: "" = daftar repo, "pemilik/repo/folder/file"."""
from ..i18n import tr
import base64
import json
import urllib.error
import urllib.request
from urllib.parse import quote, unquote

from ..core.storage import Conflict, Entry, StorageProvider

PLUGIN = {"id": "github", "name": "GitHub", "description": 'Jelajah, edit, unggah, dan buat repo.'}
API = "https://api.github.com"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # token tidak boleh ikut terbawa ke alamat lain


class GitHubError(OSError):
    def __init__(self, status, message):
        super().__init__(f"GitHub {status}: {message}")
        self.status = status


class GitHubStorage(StorageProvider):
    id = "github"
    name = "GitHub"
    capabilities = frozenset({"write", "delete", "create_repo"})

    def __init__(self):
        self.token = None
        self.user = None
        self._opener = urllib.request.build_opener(_NoRedirect)

    def _request(self, method, url, body=None):
        req = urllib.request.Request(API + url, method=method,
                                     data=None if body is None else json.dumps(body).encode())
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2026-03-10")
        req.add_header("User-Agent", "RAAM")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with self._opener.open(req, timeout=30) as res:
                raw = res.read()
        except urllib.error.HTTPError as exc:
            try:
                message = json.load(exc)["message"]
            except (ValueError, KeyError):
                message = exc.reason
            raise GitHubError(exc.code, message) from exc
        except urllib.error.URLError as exc:
            raise OSError(tr('Tidak bisa menghubungi GitHub: {}').format(exc.reason)) from exc
        return json.loads(raw) if raw else None

    def connect(self, token):
        self.token = token.strip()
        try:
            self.user = self._request("GET", "/user")["login"]
        except OSError:
            self.disconnect()
            raise
        return self.user

    def disconnect(self):
        self.token = self.user = None

    @staticmethod
    def _split(path):
        parts = path.strip("/").split("/")
        if len(parts) < 2 or any(p in ("", ".", "..") for p in parts):
            raise ValueError(tr('path tidak valid: {!r}').format(path))
        name = parts[1].partition("@")[0]  # "repo@branch": branch dibaca oleh branch_of
        return f"/repos/{quote(parts[0])}/{quote(name)}", "/".join(parts[2:])

    @staticmethod
    def branch_of(path):
        """Branch yang diminta di path, atau None untuk branch di path, atau branch utama."""
        parts = path.strip("/").split("/")
        return unquote(parts[1].partition("@")[2]) or None if len(parts) > 1 else None

    def branches(self, full):
        """(branch utama, [semua branch])."""
        repo, _ = self._split(full)
        default = self._request("GET", repo)["default_branch"]
        names, page = [], 1
        while True:
            batch = self._request("GET", f"{repo}/branches?per_page=100&page={page}")
            names += [b["name"] for b in batch]
            if len(batch) < 100:
                return default, names
            page += 1

    def create_branch(self, full, name):
        """Branch baru dari commit terakhir branch di `full`."""
        repo, _ = self._split(full)
        head = self.tree(full)[1]
        if not head:
            raise OSError(tr('Repo masih kosong. Gunakan Simpan offline untuk commit pertama.'))
        self._request("POST", f"{repo}/git/refs", {"ref": f"refs/heads/{name}", "sha": head})

    def _contents(self, path):
        repo, sub = self._split(path)
        if self.branch_of(path):  # Contents API di sini hanya untuk branch utama
            raise ValueError(tr('path tidak valid: {!r}').format(path))
        return f"{repo}/contents/{quote(sub)}"

    def list(self, path):
        if not path:
            repos, page = [], 1
            while True:
                batch = self._request("GET", f"/user/repos?per_page=100&sort=pushed&page={page}")
                repos += [Entry(r["full_name"], r["full_name"], True, r.get("size", 0) * 1024, 0) for r in batch]
                if len(batch) < 100:
                    return repos
                page += 1
        try:
            data = self._request("GET", self._contents(path))
        except GitHubError as exc:
            if exc.status == 404 and len(path.split("/")) == 2 and "empty" in str(exc):
                return []  # repo baru yang masih kosong
            raise
        if not isinstance(data, list):
            raise OSError(tr('Bukan folder.'))
        return [Entry(i["name"], f"{path}/{i['name']}", i["type"] == "dir", i["size"], 0, revision=i["sha"])
                for i in data]

    def read(self, path):
        info = self._request("GET", self._contents(path))
        if isinstance(info, list) or info.get("type") != "file":
            raise OSError(tr('Hanya file biasa yang bisa dibuka.'))
        if info.get("encoding") != "base64":  # file > 1 MB diambil lewat blob
            repo, _ = self._split(path)
            info = self._request("GET", f"{repo}/git/blobs/{info['sha']}")
        return base64.b64decode(info["content"]), info["sha"]

    def blob(self, path, sha):
        repo, _ = self._split(path)
        return base64.b64decode(self._request("GET", f"{repo}/git/blobs/{quote(sha)}")["content"])

    def tree(self, full):
        """(branch, head, {path: (sha, ukuran, mode, jenis)}) untuk branch utama."""
        repo, _ = self._split(full)
        branch = self.branch_of(full) or self._request("GET", repo)["default_branch"]
        try:
            head = self._request("GET", f"{repo}/git/ref/heads/{quote(branch)}")["object"]["sha"]
        except GitHubError as exc:
            if exc.status == 409:  # repo belum punya commit
                return branch, None, {}
            raise
        root = self._request("GET", f"{repo}/git/commits/{head}")["tree"]["sha"]
        data = self._request("GET", f"{repo}/git/trees/{root}?recursive=1")
        if data.get("truncated"):
            raise OSError(tr('Repo terlalu besar untuk mode online. Gunakan Simpan offline.'))
        return branch, head, {i["path"]: (i["sha"], i.get("size", 0), i["mode"], i["type"])
                              for i in data["tree"] if i["type"] != "tree"}

    def commit(self, full, changes, message, read_blob):
        """Semua perubahan menjadi satu commit. Menolak jika server berubah di path yang sama."""
        repo, _ = self._split(full)
        branch, head, files = self.tree(full)
        if not head:
            raise OSError(tr('Repo masih kosong. Gunakan Simpan offline untuk commit pertama.'))
        todo, clash = {}, []
        for path, item in changes.items():
            current = files[path][0] if path in files else None
            if current == item["sha"]:
                continue  # sudah ada di server, misalnya kiriman sebelumnya sempat berhasil
            if current != item["base"]:
                clash.append(path)
            todo[path] = item
        if clash:
            raise OSError(tr('Berubah di GitHub sejak kamu edit: ') + ", ".join(clash[:8])
                          + tr('. Buang draft itu di Tinjau draft, lalu ulangi.'))
        if not todo:
            return
        known = {f[0] for f in files.values()}
        tree = []
        for path, item in todo.items():
            sha = item["sha"]
            if sha and sha not in known:
                data = read_blob(sha)
                sha = self._request("POST", f"{repo}/git/blobs",
                                    {"content": base64.b64encode(data).decode(), "encoding": "base64"})["sha"]
            tree.append({"path": path, "mode": item["mode"], "type": item["type"], "sha": sha})
        base = self._request("GET", f"{repo}/git/commits/{head}")["tree"]["sha"]
        new_tree = self._request("POST", f"{repo}/git/trees", {"base_tree": base, "tree": tree})["sha"]
        new = self._request("POST", f"{repo}/git/commits",
                            {"message": message, "tree": new_tree, "parents": [head]})["sha"]
        # force=False: gagal jika ada commit lain di sela-sela; draft tetap tersimpan
        self._request("PATCH", f"{repo}/git/refs/heads/{quote(branch)}", {"sha": new, "force": False})

    def write(self, path, data, revision=None, create=False):
        """create=True: hanya file baru; GitHub menolak jika sudah ada."""
        if revision is None and not create:
            revision = self.read(path)[1]
        body = {"message": tr('{} {} lewat RAAM').format('Update' if revision else 'Add', path.split('/', 2)[2]),
                "content": base64.b64encode(data).decode()}
        if revision:
            body["sha"] = revision
        try:
            res = self._request("PUT", self._contents(path), body)
        except GitHubError as exc:
            if exc.status == 409 or (exc.status == 422 and "sha" in str(exc)):
                raise Conflict(path) from exc
            raise
        return res["content"]["sha"]

    def delete(self, path):
        sha = self._request("GET", self._contents(path))["sha"]
        self._request("DELETE", self._contents(path), {"message": tr('Hapus file lewat RAAM'), "sha": sha})

    def create_repo(self, name, private=True):
        return self._request("POST", "/user/repos",
                             {"name": name, "private": private, "auto_init": True})["full_name"]


def register(api):
    api.add_provider(GitHubStorage())
