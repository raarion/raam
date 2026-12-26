"""Salin file dan folder antar penyimpanan. Hanya menyalin: sumber tidak disentuh, tujuan tidak ditimpa.

Tiga tahap: plan() dan stage() memakai jaringan (thread latar); write_online() hanya menulis draft
(thread GTK); write_local() boleh di thread latar."""
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .files import unique_path
from .online import MAX_ONLINE_BYTES, is_online

MAX_FILES = 2000
MAX_TOTAL = 500 * 1024 * 1024


@dataclass
class Item:
    rel: tuple  # bagian path relatif terhadap tujuan
    source: str
    is_dir: bool
    size: int = 0
    staged: str = ""


@dataclass
class Plan:
    items: list = field(default_factory=list)
    skipped: list = field(default_factory=list)

    @property
    def files(self):
        return [i for i in self.items if not i.is_dir]

    @property
    def total(self):
        return sum(max(i.size, 0) for i in self.files)


def plan(storage, online, sources, dest):
    """storage: Router. online: fungsi path -> penyedia online (punya load_list/load_file)."""
    result = Plan()
    dest = str(dest)

    def walk(path, rel):
        if len(result.items) >= MAX_FILES:
            raise OSError(f"Terlalu banyak item (lebih dari {MAX_FILES}).")
        name = rel[-1]
        if is_online(path):
            provider = online(path)
            entry = provider.stat(path)
        else:
            if os.path.islink(path) or not (os.path.isdir(path) or os.path.isfile(path)):
                result.skipped.append(f"{name} (symlink/file khusus)")
                return
            entry = storage.stat(path)
        if name == ".git":
            result.skipped.append(".git (data internal git)")
            return
        if not entry.is_dir:
            if is_online(dest) and entry.size > MAX_ONLINE_BYTES:
                result.skipped.append(f"{name} (lebih dari 50 MB)")
            else:
                result.items.append(Item(rel, path, False, entry.size))
            return
        result.items.append(Item(rel, path, True))
        if is_online(path):
            online(path).load_list(path)
        for child in sorted(storage.list(path), key=lambda e: e.name):
            walk(child.path, rel + (child.name,))

    for source in map(str, sources):
        if dest == source or dest.startswith(source.rstrip("/") + "/"):
            raise OSError("Folder tidak bisa disalin ke dalam dirinya sendiri.")
        if is_online(source):  # pastikan daftar induknya sudah dimuat
            online(source).load_list(source.rsplit("/", 1)[0])
        walk(source, (Path(source).name,))
    if result.total > MAX_TOTAL:
        raise OSError("Total lebih dari 500 MB; salin sebagian dulu.")
    return result


def stage(job, online, folder):
    """Pastikan setiap file tersedia di disk. File online disalin ke folder sementara."""
    total = 0
    for number, item in enumerate(job.files):
        if not is_online(item.source):
            item.staged = item.source
        else:
            provider = online(item.source)
            provider.load_file(item.source)
            item.staged = os.path.join(folder, str(number))
            shutil.copyfile(provider.fetch(item.source), item.staged)
        total += os.path.getsize(item.staged)
        if total > MAX_TOTAL:  # ukuran Google Docs baru diketahui setelah diunduh
            raise OSError("Total lebih dari 500 MB; salin sebagian dulu.")


def _free_name(name, taken):
    stem, ext = os.path.splitext(name)
    result, number = name, 2
    while taken(result):
        result, number = f"{stem} ({number}){ext}", number + 1
    return result


def _renamed(rel, roots):
    return (roots.get(rel[0], rel[0]),) + rel[1:]


def write_local(job, dest):
    roots = {}
    for item in job.items:
        if len(item.rel) == 1:
            roots[item.rel[0]] = unique_path(Path(dest) / item.rel[0]).name
        target = Path(dest).joinpath(*_renamed(item.rel, roots))
        if item.is_dir:
            target.mkdir()
        else:
            with open(item.staged, "rb") as src, open(target, "xb") as out:
                shutil.copyfileobj(src, out)


def write_online(job, provider, dest, needs_dirs):
    """needs_dirs: Drive butuh folder dibuat; git hanya untuk folder kosong."""
    dest, roots, errors = str(dest), {}, []

    def exists(name):
        return any(e.name == name for e in provider.list(dest))

    parents = {i.rel[:-1] for i in job.items}
    for item in job.items:
        try:
            if len(item.rel) == 1:
                roots[item.rel[0]] = _free_name(item.rel[0], exists)
            target = "/".join((dest, *_renamed(item.rel, roots)))
            if not item.is_dir:
                with open(item.staged, "rb") as fh:
                    data = fh.read(MAX_ONLINE_BYTES + 1)
                if len(data) > MAX_ONLINE_BYTES:
                    raise OSError("lebih dari 50 MB")
                provider.add(target, data)
            elif needs_dirs or item.rel not in parents:
                provider.mkdir(target)
        except OSError as exc:
            errors.append(f"{'/'.join(item.rel)}: {exc}")
    return errors
