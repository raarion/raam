"""Perencana copy/paste lintas-provider (RAAM.md §6.6, §14 Fase 3).

Empat arah kontrak Fase 3:
1. Lokal -> Drive   : 1 draft `upload` (src_path = berkas lokal);
2. Drive -> Lokal   : 1 draft `download` (dst_path = path lokal tujuan);
3. Drive -> GitHub  : 2 draft — `download` ke staging lalu `commit` ke clone;
4. GitHub -> Drive  : 2 draft — `download` (gh api raw) ke staging lalu `upload`.

Remote <-> remote selalu melewati `~/.cache/raam/staging/` (mode 0700, berkas
0600, dihapus tepat setelah dipakai — §11.2.m). Arah lain (GitHub -> Lokal,
Lokal -> GitHub) ditolak dengan pesan yang mengarah ke alur yang benar.

Input tidak sah (path traversal, dst.) -> ValueError (ditampilkan dialog tanpa
crash); kesalahan alur (clone belum ada, dst.) -> RaamError tiga komponen.
"""

from __future__ import annotations

import json
from pathlib import Path

from raam.core.draft_queue import (
    KIND_DIR,
    KIND_FILE,
    OP_COMMIT,
    OP_DOWNLOAD,
    OP_UPLOAD,
    DraftOp,
    DraftQueue,
)
from raam.core.errors import RaamError
from raam.core.staging import StagingCache
from raam.core.validators import validate_rclone_path
from raam.providers.github import parse_repo_path

DST_LOCAL = "local"
DST_GITHUB = "github"
DST_GDRIVE = "gdrive"

_STAGING_SRC = "staging"


def _basename(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1]


def _kind_payload(is_dir: bool) -> bytes | None:
    return KIND_DIR if is_dir else KIND_FILE


def plan_copy(
    queue: DraftQueue,
    staging: StagingCache,
    src_provider_id: str,
    src_path: str,
    src_is_dir: bool,
    dst_provider_id: str,
    dst_dir: str,
    github: object | None = None,
    dst_name: str | None = None,
) -> list[DraftOp]:
    """Susun antrean draft untuk satu salinan; kembalikan entri yang dibuat."""
    nama = dst_name or _basename(src_path)
    if not nama:
        raise ValueError("Nama tujuan kosong — isi nama berkas tujuan.")

    if src_provider_id == dst_provider_id:
        raise ValueError("Sumber dan tujuan sama — pilih penyimpanan lain sebagai tujuan salinan.")

    # -- 1. Lokal -> Drive ---------------------------------------------------------
    if src_provider_id == DST_LOCAL and dst_provider_id == DST_GDRIVE:
        dst_rel = _norm_drive(dst_dir, nama)
        op_id = queue.enqueue(
            DST_GDRIVE,
            OP_UPLOAD,
            src_path=src_path,
            src_provider=DST_LOCAL,
            dst_path=dst_rel,
            payload=_kind_payload(src_is_dir),
        )
        return _ops(queue, [op_id])

    # -- 2. Drive -> Lokal ----------------------------------------------------------
    if src_provider_id == DST_GDRIVE and dst_provider_id == DST_LOCAL:
        sumber_bersih = validate_rclone_path("gdrive", src_path).removeprefix("gdrive:")
        tujuan = Path(dst_dir) / nama
        op_id = queue.enqueue(
            DST_GDRIVE,
            OP_DOWNLOAD,
            src_path=sumber_bersih,
            src_provider=DST_GDRIVE,
            dst_path=str(tujuan),
            payload=_kind_payload(src_is_dir),
        )
        return _ops(queue, [op_id])

    # -- 3. Drive -> GitHub (via staging + commit ke clone, §6.6 arah 3) --------------
    if src_provider_id == DST_GDRIVE and dst_provider_id == DST_GITHUB:
        return _drive_ke_github(queue, staging, src_path, src_is_dir, dst_dir, nama, github)

    # -- 4. GitHub -> Drive (via staging, §6.6 arah 4) --------------------------------
    if src_provider_id == DST_GITHUB and dst_provider_id == DST_GDRIVE:
        return _github_ke_drive(queue, staging, src_path, src_is_dir, dst_dir, nama)

    # -- arah lain: arahkan ke alur yang benar ----------------------------------------
    if src_provider_id == DST_GITHUB and dst_provider_id == DST_LOCAL:
        raise ValueError(
            "Salin GitHub -> lokal memakai alur clone — buka menu GitHub -> Clone Repo, "
            "lalu kerjakan berkasnya di folder clone."
        )
    if src_provider_id == DST_LOCAL and dst_provider_id == DST_GITHUB:
        raise ValueError(
            "Salin ke GitHub memakai alur commit — clone repo, taruh berkas di folder "
            "clone, lalu menu GitHub -> Commit & Push."
        )
    raise ValueError(
        f"Arah salinan {src_provider_id} -> {dst_provider_id} tidak didukung — "
        "pilih tujuan Lokal, GitHub, atau Google Drive."
    )


def _drive_ke_github(
    queue: DraftQueue,
    staging: StagingCache,
    src_path: str,
    src_is_dir: bool,
    dst_dir: str,
    nama: str,
    github: object | None,
) -> list[DraftOp]:
    """Drive -> GitHub: download ke staging, lalu commit ke folder clone."""
    validate_rclone_path("gdrive", src_path)
    if src_is_dir:
        raise RaamError(
            "Salin folder ke GitHub belum didukung",
            "commit folder lintas provider perlu satu commit per berkas",
            "pilih berkas satu per satu, atau pakai alur Clone -> Edit -> Commit & Push.",
        )
    ref = parse_repo_path(dst_dir)
    if not ref.is_repo:
        raise ValueError(
            f"Path tujuan '{dst_dir}' belum menunjuk repo — "
            "format: owner/repo@branch/folder (mis. raarion/raam@main/docs)."
        )
    clone = None
    if github is not None and hasattr(github, "clone_dir"):
        clone = github.clone_dir(dst_dir)
    if clone is None or not Path(clone).is_dir():
        raise RaamError(
            f"Clone {ref.owner}/{ref.repo} belum ada",
            "salinan ke GitHub dieksekusi lewat folder clone lokal",
            "buka menu GitHub -> Clone Repo dulu, lalu ulangi salinannya.",
        )
    staging_file = staging.new_path(suffix=_suffix(nama))
    op1 = queue.enqueue(
        DST_GDRIVE,
        OP_DOWNLOAD,
        src_path=src_path,
        src_provider=DST_GDRIVE,
        dst_path=str(staging_file),
    )
    payload = json.dumps(
        {
            "clone": str(clone),
            "message": f"RAAM: salin {nama} dari Google Drive",
            "is_dir": False,
        }
    ).encode()
    op2 = queue.enqueue(
        DST_GITHUB,
        OP_COMMIT,
        src_path=str(staging_file),
        src_provider=_STAGING_SRC,
        dst_path=_join_rel(ref.directory or "", nama),
        payload=payload,
    )
    return _ops(queue, [op1, op2])


def _github_ke_drive(
    queue: DraftQueue,
    staging: StagingCache,
    src_path: str,
    src_is_dir: bool,
    dst_dir: str,
    nama: str,
) -> list[DraftOp]:
    """GitHub -> Drive: download raw ke staging, lalu upload ke Drive."""
    ref = parse_repo_path(src_path)
    if not ref.is_repo or not ref.directory:
        raise ValueError(
            f"Path sumber '{src_path}' bukan berkas repo — "
            "format: owner/repo@branch/folder/berkas.ext."
        )
    if src_is_dir:
        raise RaamError(
            "Salin folder dari GitHub belum didukung",
            "download folder dari GitHub perlu satu unduhan per berkas",
            "pilih berkas satu per satu, atau clone repo lewat menu GitHub.",
        )
    dst_rel = _norm_drive(dst_dir, nama)
    staging_file = staging.new_path(suffix=_suffix(nama))
    op1 = queue.enqueue(
        DST_GITHUB,
        OP_DOWNLOAD,
        src_path=src_path,
        src_provider=DST_GITHUB,
        dst_path=str(staging_file),
    )
    op2 = queue.enqueue(
        DST_GDRIVE,
        OP_UPLOAD,
        src_path=str(staging_file),
        src_provider=_STAGING_SRC,
        dst_path=dst_rel,
        payload=None,
    )
    return _ops(queue, [op1, op2])


def _norm_drive(dst_dir: str, nama: str) -> str:
    """Path drive relatif ternormalisasi (gate 3c): 'a//b' + nama -> 'a/b/nama'."""
    return validate_rclone_path("gdrive", _join_rel(dst_dir, nama)).removeprefix("gdrive:")


def _join_rel(dir_path: str, name: str) -> str:
    """Gabung folder relatif + nama (gaya Drive/GitHub, tanpa slash ganda)."""
    dir_bersih = dir_path.strip("/")
    return f"{dir_bersih}/{name}" if dir_bersih else name


def _suffix(nama: str) -> str:
    """Ekstensi berkas untuk berkas staging; kosong bila tidak ada."""
    bagian = nama.rsplit(".", 1)
    return f".{bagian[1]}" if len(bagian) == 2 and bagian[0] else ""


def _ops(queue: DraftQueue, ids: list[int]) -> list[DraftOp]:
    hasil: list[DraftOp] = []
    for op_id in ids:
        op = queue.get(op_id)
        if op is not None:
            hasil.append(op)
    return hasil
