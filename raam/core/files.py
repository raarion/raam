import mimetypes
import os
from pathlib import Path

from . import progress
from .config import ARCHIVE_EXTS, HOME, TEXT_EXTS


def human_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024:
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


def is_archive(path: Path) -> bool:
    name = path.name.lower()
    return path.suffix.lower() in ARCHIVE_EXTS or name.endswith(
        (".tar.gz", ".tar.bz2", ".tar.xz")
    )


def unique_path(p: Path) -> Path:
    """Nama bebas: 'a.txt' -> 'a (1).txt'. Tidak pernah menimpa."""
    out, i = p, 1
    suffix = "" if p.is_dir() else p.suffix
    stem = p.name[: len(p.name) - len(suffix)]
    while os.path.lexists(out):
        out = p.with_name(f"{stem} ({i}){suffix}")
        i += 1
    return out


def valid_name(name: str) -> bool:
    return name not in (".", "..") and "/" not in name and "\0" not in name


class Cancelled(Exception):
    pass


def copy_stream(fin, fout, cancel):
    name = os.path.basename(str(getattr(fin, "name", "")))
    try:
        total = os.fstat(fin.fileno()).st_size
    except (OSError, AttributeError, ValueError):
        total = 0  # anggota arsip: ukuran tidak diketahui
    done = 0
    while chunk := fin.read(1024 * 1024):
        if cancel.is_set():
            raise Cancelled
        fout.write(chunk)
        done += len(chunk)
        state = progress.current()
        if state:
            state.detail, state.fraction = name, min(done / total, 1.0) if total else None


def is_text_file(path: Path) -> bool:
    if not path.is_file():  # FIFO/socket/device bisa membuat aplikasi hang
        return False
    if path.suffix.lower() in TEXT_EXTS or path.name in {"Makefile", "Dockerfile", "README"}:
        return True
    mime, _ = mimetypes.guess_type(str(path))
    if mime and (mime.startswith("text/") or mime in {"application/json", "application/xml", "application/javascript"}):
        return True
    try:
        with open(path, "rb") as fh:
            chunk = fh.read(2048)
        if not chunk:
            return True
        if b"\x00" in chunk:
            return False
        chunk.decode("utf-8")
        return True
    except Exception:
        return False


def get_desktop_apps():
    apps = {}
    for base in ("/usr/share/applications", str(HOME / ".local/share/applications")):
        if not os.path.isdir(base):
            continue
        for fname in sorted(os.listdir(base)):
            if not fname.endswith(".desktop"):
                continue
            fpath = Path(base) / fname
            label = fname[:-8]
            no_display = False
            try:
                for line in fpath.read_text(errors="ignore").splitlines():
                    if line.startswith("NoDisplay=true"):
                        no_display = True
                    elif line.startswith("Name=") and label == fname[:-8]:
                        label = line.split("=", 1)[1].strip()
            except Exception:
                pass
            if not no_display:
                apps.setdefault(fname, label)
    return sorted(apps.items(), key=lambda x: x[1].lower())
