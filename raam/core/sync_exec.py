"""Eksekusi antrean draft: loop Sinkron berurutan + executor per op (§6.5, §9.3).

`execute_queue()` mengambil entri `pending` satu provider dan menjalankannya
SATU PER SATU sesuai urutan id (transaksi per item di DraftQueue); satu item
gagal tidak menghentikan antrean — statusnya jadi `failed` + pesan error
(sananitasi redact_secrets), sisanya lanjut (§6.5 alur 6).

`build_executors()` menyediakan fungsi eksekutor untuk setiap op_type:
- upload/download pada Drive memakai rclone (`copyto`/`copy`/`rcat`);
- download dari GitHub memakai `gh api` raw;
- commit menyalin berkas staging ke folder clone lalu git add/commit/push —
  inilah jalur "Drive -> GitHub" (§6.6 arah 3);
- berkas staging dihapus tepat setelah upload/commit sukses (§11.2.m).
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from raam.core.draft_queue import (
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_RUNNING,
    DraftOp,
    DraftQueue,
    payload_kind,
)
from raam.core.errors import RaamError
from raam.core.security import redact_secrets
from raam.core.staging import StagingCache

if TYPE_CHECKING:  # pragma: no cover - hanya anotasi tipe
    from raam.providers.gdrive import GDriveProvider
    from raam.providers.github import GithubProvider

Executor = Callable[[DraftOp], None]
ProgressFn = Callable[[int, int, DraftOp, str | None], None]


def execute_queue(
    queue: DraftQueue,
    provider_id: str,
    executors: dict[str, Executor],
    on_progress: ProgressFn | None = None,
) -> tuple[int, int]:
    """Eksekusi antrean satu provider berurutan; kembalikan (sukses, gagal).

    on_progress(posisi, total, op, error) dipanggil tepat setelah setiap item
    selesai (error None berarti sukses) — bahan teks progress SyncDialog.
    """
    ops = queue.pending(provider_id)
    total = len(ops)
    sukses = 0
    gagal = 0
    for posisi, op in enumerate(ops, start=1):
        queue.mark(op.id, STATUS_RUNNING)
        error: str | None = None
        try:
            eksekutor = executors.get(op.op_type)
            if eksekutor is None:
                raise RaamError(
                    f"Operasi '{op.op_type}' tidak dikenal",
                    "tidak ada executor untuk jenis operasi ini",
                    "perbarui RAAM ke versi terbaru, atau batalkan entri ini di dialog Sinkron.",
                )
            eksekutor(op)
            queue.mark(op.id, STATUS_DONE)
            sukses += 1
        except Exception as exc:  # noqa: BLE001 - satu item gagal, antrean tetap jalan
            error = exc.message() if isinstance(exc, RaamError) else redact_secrets(str(exc))
            queue.mark(op.id, STATUS_FAILED, error=error)
            gagal += 1
        if on_progress is not None:
            on_progress(posisi, total, op, error)
    return sukses, gagal


def _payload_info(op: DraftOp) -> dict[str, object]:
    """Parse payload JSON (delete/rename/commit); payload lain -> {}."""
    if not op.payload:
        return {}
    try:
        data = json.loads(op.payload.decode("utf-8"))
        return dict(data) if isinstance(data, dict) else {}
    except (ValueError, UnicodeDecodeError):
        return {}


def build_executors(
    gdrive: GDriveProvider,
    github: GithubProvider | None = None,
    staging: StagingCache | None = None,
) -> dict[str, Executor]:
    """Peta op_type -> fungsi eksekutor, terikat pada provider yang ada."""
    git_client = github.git_client if github is not None else None

    def do_upload(op: DraftOp) -> None:
        jenis = payload_kind(op.payload) if op.src_path else "file"
        if op.src_path == "":
            # isi berkas langsung dari memori (simpan editor) -> rcat via stdin
            gdrive.upload_bytes(op.dst_path, op.payload if op.payload is not None else b"")
        else:
            gdrive.upload_from(op.src_path, op.dst_path, is_dir=jenis == "dir")
        # §11.2.m: berkas staging dihapus tepat setelah upload sukses
        if op.src_provider == "staging" and staging is not None:
            staging.discard(op.src_path)

    def do_download(op: DraftOp) -> None:
        dst = Path(op.dst_path)
        if op.src_provider == "github":
            if staging is None or not staging.contains(dst):
                raise RaamError(
                    "Unduhan GitHub hanya untuk staging",
                    "download dari GitHub dirancang untuk berkas staging copy lintas provider",
                    "gunakan menu GitHub -> Clone Repo untuk menaruh repo di lokal.",
                )
            if github is None:
                raise RaamError(
                    "GitHub tidak tersedia",
                    "provider GitHub belum terdaftar",
                    "periksa menu GitHub -> Kelola Token, lalu coba lagi.",
                )
            data = github.read(op.src_path)
            assert staging is not None
            staging.ensure()
            fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        gdrive.download_to(op.src_path, str(dst), is_dir=payload_kind(op.payload) == "dir")

    def do_delete(op: DraftOp) -> None:
        gdrive.delete_remote(op.dst_path, is_dir=_payload_info(op).get("kind") == "dir")

    def do_rename(op: DraftOp) -> None:
        gdrive.rename_remote(op.src_path, op.dst_path)

    def do_mkdir(op: DraftOp) -> None:
        gdrive.mkdir_remote(op.dst_path)

    def do_commit(op: DraftOp) -> None:
        info = _payload_info(op)
        clone_text = str(info.get("clone", ""))
        if not clone_text or git_client is None:
            raise RaamError(
                "Commit GitHub tidak bisa dijalankan",
                "info clone tidak lengkap atau provider GitHub tidak tersedia",
                "clone repo dulu lewat menu GitHub -> Clone Repo, lalu ulangi salinannya.",
            )
        clone = Path(clone_text)
        sumber = Path(op.src_path)
        tujuan = clone / str(op.dst_path)
        tujuan.parent.mkdir(parents=True, exist_ok=True)
        if bool(info.get("is_dir", False)):
            shutil.copytree(sumber, tujuan, dirs_exist_ok=True)
        else:
            shutil.copyfile(sumber, tujuan)
        git_client().add(clone, [str(op.dst_path)])
        git_client().commit(clone, str(info.get("message") or f"RAAM: tambah {tujuan.name}"))
        git_client().push(clone)
        if staging is not None:
            staging.discard(op.src_path)

    return {
        "upload": do_upload,
        "download": do_download,
        "delete": do_delete,
        "rename": do_rename,
        "mkdir": do_mkdir,
        "commit": do_commit,
    }
