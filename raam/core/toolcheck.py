"""Deteksi alat eksternal git & gh + versi minimal (RENCANA §5, §14 Fase 2).

Versi minimal: git >= 2.23, gh >= 2.0. Semua pemanggilan subprocess memakai
daftar argumen + shell=False (gate Fase 2b) dengan timeout, dan output yang
gagal disanitasi lewat redact_secrets (gate Fase 2a).
"""

from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from raam.core.errors import RaamError
from raam.core.security import redact_secrets

MIN_GIT = (2, 23)
MIN_GH = (2, 0)
MIN_RCLONE = (1, 60)
TIMEOUT_SECONDS = 10

Runner = Callable[..., subprocess.CompletedProcess]

# Cocok untuk "git version 2.43.0", "gh version 2.62.0 (2024-10-07)", dst.
_VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")


@dataclass(frozen=True)
class ToolInfo:
    """Hasil deteksi satu alat eksternal."""

    name: str
    path: str
    version: tuple[int, int, int]
    version_text: str


def _proc_text(data: object) -> str:
    """Normalisasi stdout/stderr subprocess yang bisa bytes atau str."""
    if data is None:
        return ""
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    return str(data)


def parse_version(text: str) -> tuple[int, int, int] | None:
    """Ambil (major, minor, patch) dari output `--version`; None bila tidak ada."""
    match = _VERSION_RE.search(text)
    if match is None:
        return None
    major, minor = int(match.group(1)), int(match.group(2))
    patch = int(match.group(3) or 0)
    return major, minor, patch


def _version_label(info_version: tuple[int, int, int]) -> str:
    return f"{info_version[0]}.{info_version[1]}.{info_version[2]}"


def detect_tool(
    name: str,
    argv: list[str],
    minimum: tuple[int, int],
    runner: Runner = subprocess.run,
) -> ToolInfo:
    """Deteksi satu alat: ada, bisa jalan, dan versinya >= minimum.

    Pesan error memakai pola tiga komponen §11.4.f.
    """
    try:
        proc = runner(
            argv,
            capture_output=True,
            shell=False,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RaamError(
            f"Perintah '{name}' tidak ditemukan",
            f"alat wajib {name} belum terpasang di sistem",
            f"pasang {name} (mis. `sudo apt install {name}`) lalu jalankan RAAM lagi.",
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise RaamError(
            f"Perintah '{name}' tidak merespons",
            f"{name} tidak selesai dalam {TIMEOUT_SECONDS} detik",
            f"periksa instalasi {name} lalu coba lagi.",
        ) from exc

    if proc.returncode != 0:
        detail = redact_secrets(_proc_text(proc.stderr).strip())
        raise RaamError(
            f"Perintah '{name}' gagal dijalankan",
            detail or f"{name} keluar dengan kode {proc.returncode}",
            f"periksa instalasi {name} lalu coba lagi.",
        )

    text = _proc_text(proc.stdout)
    version = parse_version(text)
    if version is None:
        raise RaamError(
            f"Versi {name} tidak bisa dibaca",
            f"output '{text.strip()}' tidak memuat nomor versi",
            f"pastikan {name} terpasang dari sumber resmi, lalu coba lagi.",
        )
    if version < (minimum[0], minimum[1], 0):
        minimum_text = _version_label((minimum[0], minimum[1], 0))
        raise RaamError(
            f"Versi {name} terlalu lama ({_version_label(version)})",
            f"RAAM butuh {name} minimal {minimum_text} (RENCANA §5)",
            f"perbarui {name} ke versi {minimum_text} atau lebih baru.",
        )
    return ToolInfo(
        name=name,
        path=shutil.which(name) or argv[0],
        version=version,
        version_text=text.strip().splitlines()[0] if text.strip() else _version_label(version),
    )


def check_tools(runner: Runner = subprocess.run) -> tuple[ToolInfo, ToolInfo]:
    """Deteksi git dan gh sekaligus; lempar RaamError pada alat pertama bermasalah.

    Mengembalikan (info_git, info_gh). Dipanggil async dari MainWindow saat
    aplikasi mulai, dan sebelum operasi GitHub penting.
    """
    git_info = detect_tool("git", ["git", "--version"], MIN_GIT, runner)
    gh_info = detect_tool("gh", ["gh", "--version"], MIN_GH, runner)
    return git_info, gh_info


def check_rclone(runner: Runner = subprocess.run) -> ToolInfo:
    """Deteksi rclone minimal 1.60 (RENCANA §5, §14 Fase 3).

    Terpisah dari check_tools() agar alur GitHub tetap jalan pada mesin yang
    belum memasang rclone; hasilnya dipakai tombol/menu Drive.
    """
    return detect_tool("rclone", ["rclone", "version"], MIN_RCLONE, runner)
