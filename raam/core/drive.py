"""Tampilan Drive di bawah /@drive: isi server ditimpa draft, dikirim per item.

Draft per item (kunci = ID Drive, atau "new-…"): parent, name, old (nama di server, None jika baru),
data (sha isi baru), delete, folder, stamp (versi server saat pertama diubah)."""
from ..i18n import tr
import hashlib
import os
import tempfile
import uuid
from pathlib import Path

from . import progress
from .paths import data_path
from .drafts import Drafts, file_digest
from .online import DRIVE_MAX_BYTES, DRIVE_ROOT
from .storage import Conflict, Entry, StorageProvider


def safe_name(name, taken):
    """Drive mengizinkan "/" dan nama ganda; disk tidak."""
    name = name.replace("/", "∕")
    if name in ("", ".", ".."):
        name = "_"
    stem, ext = os.path.splitext(name)
    number, result = 2, name
    while result in taken:
        result = f"{stem} ({number}){ext}"
        number += 1
    return result


def _stamp(item):
    return f"{item.get('ModTime', '')}|{item['Size']}"


class OnlineDrive(StorageProvider):
    id = "drive-online"
    name = "Google Drive"
    capabilities = frozenset({"write", "delete"})

    def __init__(self, api, cache, drafts=None):
        self.api, self.cache = api, cache
        self.drafts = drafts or Drafts(data_path("drafts-drive"))
        self.server = {}  # ID folder ("" = akar) -> daftar item dari rclone
        self.sending = False

    @property
    def pending(self):
        return self.drafts.changes

    # ---- membaca ----
    def _children(self, folder):
        """{nama tampil: item gabungan server + draft}"""
        items = [] if folder.startswith("new-") else self.server.get(folder)
        if items is None:
            raise OSError(tr('Folder belum dimuat.'))
        found, seen = {}, set()

        def put(ident, name, is_dir, size, rev, real):
            shown = safe_name(name, found)
            found[shown] = {"id": ident, "dir": is_dir, "size": size, "rev": rev, "real": real, "parent": folder}

        for item in sorted(items, key=lambda i: i["ID"]):
            ident, draft = item["ID"], self.pending.get(item["ID"], {})
            seen.add(ident)
            if draft.get("delete"):
                continue
            size, rev = item["Size"], _stamp(item)
            if draft.get("data"):
                blob = self.drafts.blob(draft["data"])
                size, rev = (blob.stat().st_size if blob else 0), "draft|" + draft["data"]
            put(ident, draft.get("name", item["Name"]), item["IsDir"], 0 if item["IsDir"] else size,
                rev, item["Name"])
        for ident, draft in list(self.pending.items()):
            if draft["parent"] == folder and draft["old"] is None and ident not in seen:
                blob = self.drafts.blob(draft["data"]) if draft.get("data") else None
                put(ident, draft["name"], draft["folder"], blob.stat().st_size if blob else 0,
                    "draft|" + (draft.get("data") or ""), None)
        return found

    def _resolve(self, path, fetch=False):
        """Item untuk sebuah path. fetch=True boleh memakai jaringan."""
        parts = str(path)[len(DRIVE_ROOT):].strip("/")
        item = {"id": "", "dir": True, "size": 0, "rev": "", "real": "", "parent": None}
        for part in parts.split("/") if parts else []:
            if fetch:
                self._load(item["id"])
            found = self._children(item["id"])
            if part not in found:
                raise FileNotFoundError(tr('Tidak ditemukan: {}').format(part))
            item = found[part]
        return item

    def _load(self, folder):
        if folder not in self.server and not folder.startswith("new-"):
            self.server[folder] = self.api.list(folder)

    def load_list(self, path):
        """Jaringan: panggil dari thread latar."""
        item = self._resolve(path, fetch=True)
        if not item["dir"]:
            raise OSError(tr('Bukan folder.'))
        self._load(item["id"])

    def loaded(self, path):
        try:
            item = self._resolve(path)
        except OSError:
            return False
        return item["id"].startswith("new-") or item["id"] in self.server

    def _entry(self, name, path, item):
        return Entry(name, path, item["dir"], item["size"], 0, revision=item["rev"])

    def list(self, path):
        folder = self._resolve(path)["id"]
        return [self._entry(n, f"{path}/{n}", i) for n, i in self._children(folder).items()]

    def stat(self, path):
        path = str(path)
        return self._entry(path.rsplit("/", 1)[1], path, self._resolve(path))

    def _key(self, path):
        item = self._resolve(path)
        return hashlib.sha1(f"{item['id']}|{item['rev']}".encode()).hexdigest()

    def cached(self, path):
        name, item = str(path).rsplit("/", 1)[1], self._resolve(path)
        found = self.cache.get(self._key(path), name)
        if found or not item["rev"].startswith("draft|"):
            return found
        blob = self.drafts.blob(item["rev"][6:])
        return self.cache.put_file(self._key(path), name, blob) if blob else self.cache.put(self._key(path), name, b"")

    def load_file(self, path):
        item = self._resolve(path)
        if item["size"] > DRIVE_MAX_BYTES:
            raise OSError(tr('File lebih dari 5 GB; belum bisa diambil lewat RAAM.'))
        if self.cached(path):
            return
        self.cache.root.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.cache.root.parent, prefix="unduh-") as tmp:
            self.api.download(item["id"], tmp)
            files = [p for p in Path(tmp).iterdir() if p.is_file()]
            if len(files) != 1 or files[0].stat().st_size > DRIVE_MAX_BYTES:
                raise OSError(tr('Unduhan gagal atau file terlalu besar.'))
            self.cache.put_file(self._key(path), str(path).rsplit("/", 1)[1], files[0])

    def fetch(self, path):
        found = self.cached(path)
        if not found:
            raise OSError(tr('File belum diunduh.'))
        return str(found)

    def read(self, path):
        with open(self.fetch(path), "rb") as fh:
            return fh.read(), self.stat(path).revision

    def forget(self, prefix=DRIVE_ROOT):
        """Buang daftar server (draft tetap ada)."""
        if str(prefix) == DRIVE_ROOT:
            self.server.clear()
            return
        try:
            self.server.pop(self._resolve(prefix)["id"], None)
        except OSError:
            self.server.clear()

    # ---- draft ----
    def _editable(self, item):
        if self.sending:
            raise OSError(tr('Sedang mengirim draft. Tunggu selesai.'))
        if "\t" in item["id"]:
            raise OSError(tr('Pintasan Drive tidak bisa diubah dari RAAM.'))

    def _draft(self, item):
        """Draft untuk item yang sudah ada (dibuat jika belum)."""
        if item["id"] not in self.pending:
            server = next(i for i in self.server[item["parent"]] if i["ID"] == item["id"])
            self.pending[item["id"]] = {"parent": item["parent"], "name": server["Name"], "old": server["Name"],
                                        "data": None, "delete": False, "folder": server["IsDir"],
                                        "stamp": _stamp(server)}
        return self.pending[item["id"]]

    def _new(self, path, data, folder=False, source=None):
        parent_path, name = str(path).rsplit("/", 1)
        parent = self._resolve(parent_path)
        self._editable(parent)
        if name in self._children(parent["id"]):
            raise FileExistsError(tr('Sudah ada: {}').format(name))
        sha = None if folder else (self.drafts.put_file(source) if source else self.drafts.put_blob(data))
        self.pending["new-" + uuid.uuid4().hex] = {
            "parent": parent["id"], "name": name, "old": None, "folder": folder, "delete": False, "stamp": None, "data": sha}
        self.drafts.claim(sha)
        self.drafts.save()

    def create(self, path):
        self._new(path, b"")

    def add(self, path, data):
        self._new(path, data)

    def mkdir(self, path):
        self._new(path, None, folder=True)

    def add_file(self, path, source):
        self._new(path, None, source=source)

    def write(self, path, data, revision=None):
        item = self._resolve(path)
        self._editable(item)
        if revision is not None and item["rev"] != revision:
            raise Conflict(path)
        if item["dir"] or item["size"] < 0:
            raise OSError(tr('Google Docs/Sheets/Slides tidak bisa diedit dari RAAM.'))
        sha = self.drafts.put_blob(data)
        self._draft(item)["data"] = sha
        self.drafts.claim(sha)
        self.drafts.save()
        return self._resolve(path)["rev"]

    def rename(self, path, new_name):
        item = self._resolve(path)
        self._editable(item)
        if item["size"] < 0:
            raise OSError(tr('Ganti nama Google Docs/Sheets/Slides belum didukung.'))
        if new_name in self._children(item["parent"]):
            raise FileExistsError(tr('Nama sudah dipakai.'))
        self._draft(item)["name"] = new_name
        self.drafts.save()
        return f"{str(path).rsplit('/', 1)[0]}/{new_name}"

    def delete(self, path):
        item = self._resolve(path)
        self._editable(item)
        if item["id"].startswith("new-"):
            self.discard([item["id"]])
        else:
            self._draft(item).update(delete=True, data=None)
            self.drafts.save()

    def discard(self, idents):
        """Buang draft, termasuk isi folder baru yang ikut dibuang."""
        queue = list(idents)
        while queue:
            ident = queue.pop()
            self.pending.pop(ident, None)
            if ident.startswith("new-"):
                queue += [k for k, d in self.pending.items() if d["parent"] == ident]
        self.drafts.save()

    def describe(self, ident):
        d = self.pending[ident]
        if d["delete"]:
            return tr('Hapus (ke Sampah)'), d["old"]
        if d["old"] is None:
            return (tr('Folder baru') if d["folder"] else tr('File baru')), d["name"]
        parts = ([tr('Ganti nama')] if d["name"] != d["old"] else []) + ([tr('Ubah isi')] if d["data"] else [])
        name = f"{d['old']} → {d['name']}" if d["name"] != d["old"] else d["name"]
        return " + ".join(parts) or tr('Tanpa perubahan'), name

    # ---- mengirim (thread latar) ----
    def send(self, only=None, force=()):
        """Kirim draft satu per satu. Kembalikan {id: alasan} untuk yang bentrok (tidak dikirim)."""
        def order(ident):
            d, depth, parent = self.pending[ident], 0, self.pending[ident]["parent"]
            while parent in self.pending:
                depth, parent = depth + 1, self.pending[parent]["parent"]
            return (2 if d["delete"] else 0 if d["old"] is None else 1, depth)

        clashes = {}
        try:
            for ident in sorted(only if only is not None else list(self.pending), key=order):
                if ident not in self.pending:
                    continue
                if self.pending[ident]["parent"].startswith("new-"):
                    clashes[ident] = tr('folder induknya belum terkirim')
                    continue
                progress.step(self.describe(ident)[1])
                reason = self._send_one(ident, ident in force)
                if reason:
                    clashes[ident] = reason
        finally:
            self.server.clear()
        return clashes

    def _done(self, ident):
        self.pending.pop(ident, None)
        self.drafts.save()

    def _send_one(self, ident, force):
        d = self.pending[ident]
        parent = d["parent"]
        items = self.api.list(parent, hashes=True)
        named = {}
        for i in items:
            named.setdefault(i["Name"], []).append(i)
        blob = self.drafts.blob(d["data"]) if d["data"] else None
        if d["data"] and not blob:
            return tr('isi draft hilang')

        if d["old"] is None:
            same = named.get(d["name"], [])
            if d["folder"]:
                if not same:
                    self.api.mkdir(parent, d["name"])
                elif not (force and len(same) == 1 and same[0]["IsDir"]):
                    return tr('nama sudah ada di Drive')
                made = [i for i in self.api.list(parent) if i["Name"] == d["name"] and i["IsDir"]]
                if len(made) != 1:
                    return tr('folder baru tidak bisa dikenali')
                for child in self.pending.values():
                    if child["parent"] == ident:
                        child["parent"] = made[0]["ID"]
            else:
                if same:
                    md5 = file_digest(blob, "md5")
                    if len(same) == 1 and same[0].get("Hashes", {}).get("md5") == md5:
                        return self._done(ident)  # kiriman sebelumnya ternyata berhasil
                    if not (force and len(same) == 1 and not same[0]["IsDir"]):
                        return tr('nama sudah ada di Drive')
                self.api.upload(blob, parent, d["name"])
            return self._done(ident)

        server = next((i for i in items if i["ID"] == ident), None)
        if server is None:
            if d["delete"]:
                return self._done(ident)  # sudah tidak ada
            return tr('sudah tidak ada di folder itu')
        if len(named[server["Name"]]) > 1:
            return tr('ada nama kembar di folder itu; rapikan di Drive dulu')
        if _stamp(server) != d["stamp"] and server["Name"] == d["old"] and not server["IsDir"] and not force:
            return tr('berubah di Drive sejak kamu edit')
        if d["delete"]:
            self.api.trash(parent, server["Name"], server["IsDir"])
            return self._done(ident)
        current = server["Name"]
        if current != d["name"]:
            if d["name"] in named:
                return tr('nama tujuan sudah dipakai')
            self.api.rename(parent, current, d["name"])
            d["old"] = d["name"]  # jika unggah berikutnya gagal, jangan ganti nama dua kali
            self.drafts.save()
        if blob:
            self.api.upload(blob, parent, d["name"])
        self._done(ident)
