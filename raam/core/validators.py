"""Validasi input: nama entri dan path relatif (RAAM.md §11.2, §6.2).

Semua pesan kesalahan mengikuti pola tiga komponen §11.4.f.
"""

from __future__ import annotations

import re

_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_REMOTE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
# Karakter kontrol 0x00-0x1f dan DEL — tidak boleh masuk argv rclone (§11.2.d).
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def validate_entry_name(name: str) -> str:
    """Validasi nama berkas/folder untuk rename/mkdir.

    Mengembalikan nama apa adanya bila sah; selain itu ValueError.
    """
    if not name or name.strip() == "":
        raise ValueError("Nama kosong — nama tidak boleh hanya spasi — isi nama berkas/folder.")
    if name in (".", ".."):
        raise ValueError(
            f"Nama '{name}' tidak sah — '.' dan '..' adalah nama khusus — " "gunakan nama lain."
        )
    if "/" in name or "\\" in name:
        raise ValueError(
            f"Nama '{name}' mengandung pemisah path — "
            "nama tidak boleh berisi '/' atau '\\' — "
            "gunakan nama berkas saja tanpa folder."
        )
    if "\x00" in name:
        raise ValueError("Nama tidak sah — mengandung karakter NUL — hapus karakter tak terlihat.")
    return name


def validate_relative_path(path: str) -> str:
    """Validasi path relatif (untuk provider remote: GitHub/Drive).

    Aturan: absolut ditolak, segmen '..' ditolak (§11.2.d), NUL ditolak.
    Mengembalikan path ternormalisasi dengan pemisah '/'.
    """
    if not path or path.strip() == "":
        raise ValueError("Path kosong — path relatif tidak boleh kosong.")
    if "\x00" in path:
        raise ValueError("Path tidak sah — mengandung karakter NUL.")
    normalized = path.replace("\\", "/").strip("/")
    if path.startswith("/") or (len(path) > 1 and path[1] == ":"):
        raise ValueError(
            f"Path '{path}' absolut — konteks remote memakai path relatif — "
            "hilangkan awalan '/' atau huruf drive."
        )
    segments = [s for s in normalized.split("/") if s not in ("", ".")]
    if any(s == ".." for s in segments):
        raise ValueError(
            f"Path '{path}' memuat '..' — dilarang untuk menghindari path traversal "
            "(§11.2.d) — tulis path tujuan secara eksplisit."
        )
    return "/".join(segments)


def validate_repo_name(name: str) -> str:
    """Validasi nama repositori GitHub (dipakai Fase 2; huruf, angka, . _ -)."""
    if not _REPO_NAME_RE.fullmatch(name):
        raise ValueError(
            f"Nama repo '{name}' tidak sah — hanya huruf, angka, '.', '_', '-' "
            "maksimal 100 karakter — contoh: 'raam-app' atau 'skrip_2026'."
        )
    return name


def validate_remote_name(name: str) -> str:
    """Validasi nama remote rclone (Fase 3, §9.1): huruf/angka/._- tanpa ':'."""
    if name in (".", ".."):
        raise ValueError(
            f"Nama remote '{name}' tidak sah — '.' dan '..' adalah nama khusus — "
            "gunakan nama lain, mis. 'gdrive'."
        )
    if not _REMOTE_NAME_RE.fullmatch(name):
        raise ValueError(
            f"Nama remote '{name}' tidak sah — hanya huruf, angka, '.', '_', '-' "
            "tanpa ':' atau '/' — contoh: 'gdrive' atau 'drive-pribadi'."
        )
    return name


def validate_rclone_path(remote: str, path: str) -> str:
    """Validasi path rclone 'remote:path' — anti '..' dan karakter kontrol (§11.2.d).

    Gate Fase 3c: path seperti 'gdrive:../../etc/passwd' wajib ditolak.
    Mengembalikan path ternormalisasi selalu berawalan 'remote:'; path kosong
    berarti akar remote.
    """
    validate_remote_name(remote)
    if _CONTROL_RE.search(path):
        raise ValueError(
            f"Path '{path}' tidak sah — mengandung karakter kontrol — "
            "tulis path tujuan dengan karakter biasa."
        )
    teks = path.strip()
    awalan = f"{remote}:"
    if teks == "":
        return awalan
    relatif = teks[len(awalan) :] if teks.startswith(awalan) else teks
    if relatif.startswith("/"):
        raise ValueError(
            f"Path '{path}' absolut — konteks remote memakai path relatif — "
            "hilangkan awalan '/'."
        )
    normalized = validate_relative_path(relatif)
    return f"{awalan}{normalized}"
