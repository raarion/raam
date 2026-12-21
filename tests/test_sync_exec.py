"""Test execute_queue + build_executors: eksekusi antrean Sinkron (§6.5 alur 5-6).

Semua subprocess (rclone, gh, git) di-mock penuh.
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any

import pytest

from raam.core.draft_queue import DraftOp, DraftQueue
from raam.core.errors import RaamError
from raam.core.git_client import GitClient
from raam.core.staging import StagingCache
from raam.core.sync_exec import build_executors, execute_queue
from raam.providers.gdrive import GDriveProvider
from raam.providers.github import GithubProvider


class FakeRclone:
    """Runner rclone palsu yang merekam argv."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, argv: list[str], **kwargs: Any):  # noqa: ANN401
        self.calls.append({"argv": argv, **kwargs})
        return type("Proc", (), {"returncode": 0, "stdout": b"", "stderr": b""})()


class FakeGh:
    """Runner gh palsu: `gh api -H ...` mengembalikan isi raw."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **kwargs: Any):  # noqa: ANN401
        self.calls.append(argv)
        gabungan = " ".join(argv)
        if gabungan.startswith("gh api -H"):
            proc = type("Proc", (), {"returncode": 0, "stdout": b"isi dari github", "stderr": b""})
            return proc()
        raise AssertionError(f"argv tak terduga: {argv}")


class FakeGitRunner:
    """Runner git palsu untuk GitClient (add/commit/push)."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **kwargs: Any):  # noqa: ANN401
        self.calls.append(argv)
        return type("Proc", (), {"returncode": 0, "stdout": b"", "stderr": b""})()


@pytest.fixture()
def queue(tmp_path: Path) -> DraftQueue:
    return DraftQueue(tmp_path / "drafts.sqlite")


@pytest.fixture()
def staging(tmp_path: Path) -> StagingCache:
    cache = StagingCache(tmp_path / "staging")
    cache.ensure()
    return cache


@pytest.fixture()
def rclone() -> FakeRclone:
    return FakeRclone()


# -- execute_queue: loop status ------------------------------------------------------
def test_execute_tandai_done_dan_failed(queue: DraftQueue) -> None:
    queue.enqueue("gdrive", "mkdir", dst_path="a")
    queue.enqueue("gdrive", "mkdir", dst_path="b")

    def gagal_selalu(op: DraftOp) -> None:
        raise RuntimeError("jaringan putus")

    sukses, gagal = execute_queue(queue, "gdrive", {"mkdir": lambda op: None})
    assert (sukses, gagal) == (2, 0)
    assert queue.count_pending("gdrive") == 0

    queue.enqueue("gdrive", "mkdir", dst_path="c")
    sukses2, gagal2 = execute_queue(queue, "gdrive", {"mkdir": gagal_selalu})
    assert (sukses2, gagal2) == (0, 1)
    assert queue.pending("gdrive") == []  # failed bukan pending
    ops = queue.list_ops("gdrive", status="failed")
    assert ops[0].error == "jaringan putus"  # pesan error tersimpan


def test_execute_progress_dipanggil_per_item(queue: DraftQueue) -> None:
    queue.enqueue("gdrive", "mkdir", dst_path="a")
    queue.enqueue("gdrive", "mkdir", dst_path="b")
    tahap: list[tuple[int, int, str | None]] = []

    def catat(posisi: int, total: int, op: DraftOp, error: str | None) -> None:
        tahap.append((posisi, total, error))

    execute_queue(queue, "gdrive", {"mkdir": lambda op: None}, on_progress=catat)
    assert tahap == [(1, 2, None), (2, 2, None)]


def test_execute_op_type_tak_dikenal(queue: DraftQueue) -> None:
    queue.enqueue("gdrive", "operasi-luar-angkasa", dst_path="a")
    sukses, gagal = execute_queue(queue, "gdrive", {})
    assert (sukses, gagal) == (0, 1)
    op = queue.list_ops("gdrive", status="failed")[0]
    assert "tidak dikenal" in (op.error or "")


# -- executor: upload ------------------------------------------------------------------
def test_upload_dari_lokal_pakai_copyto(
    queue: DraftQueue, staging: StagingCache, rclone: FakeRclone, tmp_path: Path
) -> None:
    gdrive = GDriveProvider(runner=rclone, queue=queue)
    sumber = tmp_path / "a.txt"
    sumber.write_text("x")
    op_id = queue.enqueue(
        "gdrive", "upload", src_path=str(sumber), src_provider="local", dst_path="docs/a.txt"
    )
    op = queue.get(op_id)
    assert op is not None
    eksekutor = build_executors(gdrive, staging=staging)
    eksekutor["upload"](op)
    assert rclone.calls[0]["argv"] == ["rclone", "copyto", str(sumber), "gdrive:docs/a.txt"]


def test_upload_isi_memori_pakai_rcat(
    queue: DraftQueue, staging: StagingCache, rclone: FakeRclone
) -> None:
    gdrive = GDriveProvider(runner=rclone, queue=queue)
    op_id = queue.enqueue("gdrive", "upload", dst_path="editor.md", payload=b"isi editor")
    op = queue.get(op_id)
    assert op is not None
    eksekutor = build_executors(gdrive, staging=staging)
    eksekutor["upload"](op)
    panggilan = rclone.calls[0]
    assert panggilan["argv"] == ["rclone", "rcat", "gdrive:editor.md"]
    assert panggilan["input"] == b"isi editor"


def test_upload_dari_staging_dihapus_setelah_sukses(
    queue: DraftQueue, staging: StagingCache, rclone: FakeRclone
) -> None:
    gdrive = GDriveProvider(runner=rclone, queue=queue)
    berkas = staging.write_file(b"data")
    op_id = queue.enqueue(
        "gdrive", "upload", src_path=str(berkas), src_provider="staging", dst_path="a.bin"
    )
    op = queue.get(op_id)
    assert op is not None
    eksekutor = build_executors(gdrive, staging=staging)
    eksekutor["upload"](op)
    assert not berkas.exists()  # §11.2.m: cache dihapus tepat setelah upload sukses


# -- executor: download ------------------------------------------------------------------
def test_download_dari_drive_pakai_copyto(
    queue: DraftQueue, staging: StagingCache, rclone: FakeRclone, tmp_path: Path
) -> None:
    gdrive = GDriveProvider(runner=rclone, queue=queue)
    tujuan = str(tmp_path / "out.txt")
    op_id = queue.enqueue(
        "gdrive", "download", src_path="docs/a.txt", src_provider="gdrive", dst_path=tujuan
    )
    op = queue.get(op_id)
    assert op is not None
    eksekutor = build_executors(gdrive, staging=staging)
    eksekutor["download"](op)
    assert rclone.calls[0]["argv"] == ["rclone", "copyto", "gdrive:docs/a.txt", tujuan]


def test_download_dari_github_ke_staging_0600(
    queue: DraftQueue, staging: StagingCache, tmp_path: Path
) -> None:
    github = GithubProvider(gh_runner=FakeGh(), clone_root=tmp_path / "clones")
    gdrive = GDriveProvider(runner=FakeRclone(), queue=queue)
    staging_file = staging.new_path(suffix=".md")
    op_id = queue.enqueue(
        "github",
        "download",
        src_path="raarion/raam@main/README.md",
        src_provider="github",
        dst_path=str(staging_file),
    )
    op = queue.get(op_id)
    assert op is not None
    eksekutor = build_executors(gdrive, github=github, staging=staging)
    eksekutor["download"](op)
    assert staging_file.read_bytes() == b"isi dari github"
    assert stat.S_IMODE(os.stat(staging_file).st_mode) == 0o600  # §11.2.m


def test_download_dari_github_di_luar_staging_ditolak(
    queue: DraftQueue, staging: StagingCache, tmp_path: Path
) -> None:
    github = GithubProvider(gh_runner=FakeGh(), clone_root=tmp_path / "clones")
    gdrive = GDriveProvider(runner=FakeRclone(), queue=queue)
    op_id = queue.enqueue(
        "github",
        "download",
        src_path="raarion/raam@main/README.md",
        src_provider="github",
        dst_path=str(tmp_path / "biasa.txt"),
    )
    op = queue.get(op_id)
    assert op is not None
    eksekutor = build_executors(gdrive, github=github, staging=staging)
    with pytest.raises(RaamError):
        eksekutor["download"](op)


# -- executor: delete / rename / mkdir ----------------------------------------------------
def test_delete_file_dan_dir(queue: DraftQueue, staging: StagingCache, rclone: FakeRclone) -> None:
    gdrive = GDriveProvider(runner=rclone, queue=queue)
    id_file = queue.enqueue("gdrive", "delete", dst_path="a.txt", payload=b'{"kind":"file"}')
    id_dir = queue.enqueue("gdrive", "delete", dst_path="docs", payload=b'{"kind":"dir"}')
    eksekutor = build_executors(gdrive, staging=staging)
    op_file = queue.get(id_file)
    op_dir = queue.get(id_dir)
    assert op_file is not None and op_dir is not None
    eksekutor["delete"](op_file)
    eksekutor["delete"](op_dir)
    perintah = [c["argv"][1] for c in rclone.calls]
    assert perintah == ["deletefile", "purge"]
    assert rclone.calls[0]["argv"][2] == "gdrive:a.txt"
    assert rclone.calls[1]["argv"][2] == "gdrive:docs"


def test_rename_dan_mkdir(queue: DraftQueue, staging: StagingCache, rclone: FakeRclone) -> None:
    gdrive = GDriveProvider(runner=rclone, queue=queue)
    id_rename = queue.enqueue("gdrive", "rename", src_path="lama", dst_path="baru")
    id_mkdir = queue.enqueue("gdrive", "mkdir", dst_path="folder")
    eksekutor = build_executors(gdrive, staging=staging)
    op_rename = queue.get(id_rename)
    op_mkdir = queue.get(id_mkdir)
    assert op_rename is not None and op_mkdir is not None
    eksekutor["rename"](op_rename)
    eksekutor["mkdir"](op_mkdir)
    perintah = [c["argv"][1] for c in rclone.calls]
    assert perintah == ["moveto", "mkdir"]


# -- executor: commit (arah Drive -> GitHub) ------------------------------------------------
def test_commit_ke_clone(queue: DraftQueue, staging: StagingCache, tmp_path: Path) -> None:
    clone = tmp_path / "clones" / "raam"
    clone.mkdir(parents=True)
    git_runner = FakeGitRunner()
    github = GithubProvider(
        gh_runner=FakeGh(),
        git=GitClient(runner=git_runner),
        clone_root=tmp_path / "clones",
    )
    gdrive = GDriveProvider(runner=FakeRclone(), queue=queue)
    berkas = staging.write_file(b"konten", suffix=".md")
    payload = json.dumps(
        {"clone": str(clone), "message": "RAAM: salin catatan.md", "is_dir": False}
    ).encode()
    op_id = queue.enqueue(
        "github",
        "commit",
        src_path=str(berkas),
        src_provider="staging",
        dst_path="docs/catatan.md",
        payload=payload,
    )
    op = queue.get(op_id)
    assert op is not None
    eksekutor = build_executors(gdrive, github=github, staging=staging)
    eksekutor["commit"](op)

    target = clone / "docs" / "catatan.md"
    assert target.read_text() == "konten"  # berkas tersalin ke clone
    git_argv = [c[1] for c in git_runner.calls]
    assert git_argv == ["add", "commit", "push"]
    add_call = git_runner.calls[0]
    assert add_call[-1] == "docs/catatan.md"
    assert not berkas.exists()  # staging dibersihkan setelah commit sukses
