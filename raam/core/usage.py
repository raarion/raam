"""Pemakaian disk oleh RAAM dan pemeriksaan sebelum menghapus salinan offline."""
from ..i18n import tr
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import git

SETTINGS = Path.home() / ".config" / "raam" / "settings.json"


def load_cache_mb(path=SETTINGS):
    try:
        return max(50, min(2000, int(json.loads(Path(path).read_text())["cache_mb"])))
    except (OSError, ValueError, KeyError, TypeError):
        return 200


def save_cache_mb(value, path=SETTINGS):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"cache_mb": int(value)}))


def folder_size(path):
    total = 0
    for root, dirs, files in os.walk(path):  # tidak mengikuti symlink folder
        for name in files + [d for d in dirs if os.path.islink(os.path.join(root, d))]:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


@dataclass
class Workspace:
    name: str
    path: Path
    size: int
    risks: list  # hal yang akan hilang jika dihapus


def risks(repo):
    try:
        status = git.run(repo, "status", "--porcelain", "--ignored", "--untracked-files=normal").splitlines()
        ignored = sum(line.startswith("!!") for line in status)
        checks = (
            (len(status) - ignored, tr('file belum di-commit')),
            (len(git.run(repo, "log", "--branches", "HEAD", "--not", "--remotes", "--oneline",
                         check=False).stdout.splitlines()), tr('commit belum dikirim')),
            (len(git.run(repo, "stash", "list").splitlines()), "stash"),
            (ignored, tr('item diabaikan .gitignore (tidak ada di GitHub)')),
        )
        return [f"{n} {label}" for n, label in checks if n]
    except OSError:
        return [tr('status tidak bisa diperiksa')]


def workspaces(root=git.WORKSPACE):
    found = []
    for path in sorted(Path(root).glob("*/*")):
        if path.is_symlink() or not path.is_dir():
            continue
        name = f"{path.parent.name}/{path.name}"
        if path.name.startswith(".unduh-"):
            found.append(Workspace(name, path, folder_size(path), []))  # sisa unduhan yang gagal
        elif (path / ".git").is_dir():
            found.append(Workspace(name, path, folder_size(path), risks(path)))
    return found


def remove_workspace(path, root=git.WORKSPACE):
    path, root = Path(path), Path(root)
    if path.is_symlink() or path.parent.parent != root:
        raise OSError(tr('Hanya salinan di ruang kerja RAAM yang bisa dihapus.'))
    shutil.rmtree(path)
    if not any(path.parent.iterdir()):
        path.parent.rmdir()
