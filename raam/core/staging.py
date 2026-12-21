"""Cache staging lintas-provider + kebersihan file rclone.conf (RAAM.md §6.6, §11.2.c/m).

Copy lintas dua penyimpanan remote tidak punya jalur langsung — semua melewati
`~/.cache/raam/staging/` (mode 0700, berkas 0600). Aturan §11.2.m:
- berkas cache dihapus tepat setelah upload tujuan sukses;
- cache dibersihkan saat aplikasi start untuk berkas lebih tua dari 24 jam;
- direktori mode 0700, berkas 0600, tidak pernah di-backup.

`ensure_rclone_conf_mode()` menjalankan kewajiban §11.2.c: `rclone.conf` wajib
ber-mode 0600; bila lebih longgar, RAAM memperbaiki otomatis saat start.
"""

from __future__ import annotations

import os
import stat
import time
import uuid
from pathlib import Path

STAGING_DIRNAME = "staging"
DEFAULT_MAX_AGE_HOURS = 24.0


def default_staging_dir() -> Path:
    """Lokasi staging: $XDG_CACHE_HOME/raam/staging (default ~/.cache)."""
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "raam" / STAGING_DIRNAME


def default_rclone_conf_path() -> Path:
    """Lokasi konfigurasi rclone bawaan (§11.2.c)."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "rclone" / "rclone.conf"


def ensure_rclone_conf_mode(conf_path: Path | None = None) -> str | None:
    """Paksa mode 0600 pada rclone.conf; kembalikan peringatan bila gagal.

    None berarti aman (file tidak ada, atau berhasil diperbaiki ke 0600).
    Isi file tidak pernah dibaca atau ditampilkan (§11.2.c).
    """
    path = conf_path if conf_path is not None else default_rclone_conf_path()
    if not path.is_file():
        return None
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode == 0o600:
        return None
    try:
        os.chmod(path, 0o600)
        return None
    except OSError as exc:
        return (
            f"rclone.conf ber-mode {oct(mode)} (harusnya 0600) dan tidak bisa diperbaiki: "
            f"{exc}. Perbaiki manual dengan `chmod 600 {path}`."
        )


class StagingCache:
    """Folder staging sementara untuk copy lintas provider (§6.6)."""

    def __init__(self, base: Path | None = None) -> None:
        self._base = base if base is not None else default_staging_dir()

    @property
    def base(self) -> Path:
        """Direktori staging (belum tentu sudah dibuat)."""
        return self._base

    def ensure(self) -> Path:
        """Pastikan folder staging ada dengan mode 0700 (§11.2.m)."""
        self._base.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self._base, 0o700)
        except OSError:  # pragma: no cover - sistem tanpa chmod (jarang)
            pass
        return self._base

    def new_path(self, suffix: str = "") -> Path:
        """Path unik untuk satu berkas staging (belum dibuat)."""
        self.ensure()
        suffix = suffix if suffix.startswith(".") or suffix == "" else f".{suffix}"
        return self._base / f"{uuid.uuid4().hex}{suffix}"

    def write_file(self, data: bytes, suffix: str = "") -> Path:
        """Tulis berkas staging baru dengan mode 0600; kembalikan pathnya."""
        path = self.new_path(suffix)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        return path

    def save_to(self, path: Path | str, data: bytes) -> Path:
        """Tulis data ke path apa pun; berkas di dalam staging dipaksa 0600 (§11.2.m)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if self.contains(path):
            os.chmod(path, 0o600)
        return path

    def contains(self, path: Path | str) -> bool:
        """True bila path berada di dalam folder staging (penentu mode 0600)."""
        try:
            Path(path).resolve().relative_to(self._base.resolve())
        except ValueError:
            return False
        return True

    def discard(self, path: Path | str) -> None:
        """Hapus satu berkas staging (dipanggil tepat setelah upload sukses)."""
        Path(path).unlink(missing_ok=True)

    def cleanup(self, max_age_hours: float = DEFAULT_MAX_AGE_HOURS) -> int:
        """Hapus berkas staging lebih tua dari max_age (auto-cleanup §6.6.5).

        Dipanggil saat aplikasi start; mengembalikan jumlah berkas yang dihapus.
        """
        if not self._base.is_dir():
            return 0
        batas = time.time() - max_age_hours * 3600
        dihapus = 0
        for berkas in sorted(self._base.iterdir()):
            if not berkas.is_file():
                continue
            try:
                if berkas.stat().st_mtime < batas:
                    berkas.unlink()
                    dihapus += 1
            except OSError:  # pragma: no cover - berkas sempat dihapus lain thread
                continue
        return dihapus
