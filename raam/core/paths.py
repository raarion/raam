"""Lokasi data pengguna. Terpisah dari folder instalasi (~/.local/share/raam)."""
import os
from pathlib import Path


def _share():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def _empty(path):
    return path.is_dir() and not any(path.iterdir())


def data_path(name):
    """Path untuk `name`, sekaligus memindahkan data versi lama.

    Dipindah dengan rename (utuh atau tidak sama sekali). Jika gagal, lokasi lama tetap dipakai.
    Data yang sudah ada di lokasi baru tidak pernah ditimpa.
    """
    new = _share() / "raam-data" / name
    old = Path.home() / ".local" / "share" / "raam" / name
    if not old.exists() or (new.exists() and not _empty(new)):
        return new
    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(new.parent, 0o700)
        os.rename(old, new)
    except OSError:
        return old
    return new


def leftovers():
    """Draft lama yang tidak bisa digabung otomatis karena lokasi baru sudah terisi."""
    old = Path.home() / ".local" / "share" / "raam"
    found = []
    for name in ("drafts", "drafts-drive"):
        index = old / name / "drafts.json"
        if (index.is_file() and index.read_text().strip() not in ("", "{}")
                and data_path(name) != old / name):
            found.append(old / name)
    return found
