"""Salin file dan folder antar penyimpanan. Hanya menyalin: sumber tidak disentuh, tujuan tidak ditimpa.

Tiga tahap: plan() dan stage() memakai jaringan (thread latar); write_online() hanya menulis draft
(thread GTK); write_local() boleh di thread latar."""
from ..i18n import tr
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .files import unique_path
from . import progress
from .online import DRIVE_MAX_BYTES, GITHUB_MAX_BYTES, is_drive, is_online

MAX_FILES = 10000
SPARE_BYTES = 200 * 1024 * 1024  # sisakan ruang kosong


def limit_for(dest):
    if not is_online(dest):
        return None
    return DRIVE_MAX_BYTES if is_drive(dest) else GITHUB_MAX_BYTES


def check_space(folder, needed):
    free = shutil.disk_usage(folder).free
    if needed + SPARE_BYTES > free:
        raise OSError(tr('Ruang disk tidak cukup: perlu {} MB, tersisa {} MB.').format(needed >> 20, free >> 20))


@dataclass
class Item:
    rel: tuple  # bagian path relatif terhadap tujuan
    source: str
    is_dir: bool
    size: int = 0
    staged: str = ""
    target: str = ""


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
            raise OSError(tr('Terlalu banyak item (lebih dari {}).').format(MAX_FILES))
        name = rel[-1]
        progress.step(name)
        if is_online(path):
            provider = online(path)
            entry = provider.stat(path)
        else:
            if os.path.islink(path) or not (os.path.isdir(path) or os.path.isfile(path)):
                result.skipped.append(tr('{} (symlink/file khusus)').format(name))
                return
            entry = storage.stat(path)
        if name == ".git":
            result.skipped.append(tr('.git (data internal git)'))
            return
        if not entry.is_dir:
            limit = limit_for(dest)
            if limit and entry.size > limit:
                result.skipped.append(tr('{} (lebih dari {} MB)').format(name, limit >> 20))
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
            raise OSError(tr('Folder tidak bisa disalin ke dalam dirinya sendiri.'))
        if is_online(source):  # pastikan daftar induknya sudah dimuat
            online(source).load_list(source.rsplit("/", 1)[0])
        walk(source, (Path(source).name,))
    return result


def stage(job, online, folder):
    """Pastikan setiap file tersedia di disk. File online disalin ke folder sementara."""
    for number, item in enumerate(job.files):
        progress.step(f"({number + 1}/{len(job.files)}) {item.rel[-1]}", number / len(job.files))
        if not is_online(item.source):
            item.staged = item.source
            continue
        provider = online(item.source)
        provider.load_file(item.source)
        item.staged = os.path.join(folder, str(number))
        try:
            os.link(provider.fetch(item.source), item.staged)
        except OSError:
            shutil.copyfile(provider.fetch(item.source), item.staged)


def free_name(name, taken):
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
        item.target = str(target)
        if item.is_dir:
            target.mkdir()
        else:
            _copy_file(item, target)


def _copy_file(item, target):
    with open(item.staged, "rb") as src, open(target, "xb") as out:
        try:
            while chunk := src.read(1024 * 1024):
                progress.step(item.rel[-1])
                out.write(chunk)
        except OSError:  # termasuk Batal: jangan tinggalkan file setengah jadi
            os.unlink(target)
            raise


def write_online(job, provider, dest, needs_dirs):
    """needs_dirs: Drive butuh folder dibuat; git hanya untuk folder kosong."""
    dest, roots, errors = str(dest), {}, []

    def exists(name):
        return any(e.name == name for e in provider.list(dest))

    parents = {i.rel[:-1] for i in job.items}
    for item in job.items:
        try:
            if len(item.rel) == 1:
                roots[item.rel[0]] = free_name(item.rel[0], exists)
            target = item.target = "/".join((dest, *_renamed(item.rel, roots)))
            if not item.is_dir:
                limit = limit_for(dest)
                if os.path.getsize(item.staged) > limit:
                    raise OSError(tr('lebih dari {} MB').format(limit >> 20))
                provider.add_file(target, item.staged)
            elif needs_dirs or item.rel not in parents:
                provider.mkdir(target)
        except OSError as exc:
            errors.append(f"{'/'.join(item.rel)}: {exc}")
    return errors
