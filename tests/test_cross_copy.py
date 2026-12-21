"""Test plan_copy: perencana copy/paste lintas-provider 4 arah (§6.6, §14 Fase 3).

Semua draft ditulis ke DraftQueue sqlite di tmp_path; staging di tmp_path.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from raam.core.cross_copy import plan_copy
from raam.core.draft_queue import DraftQueue
from raam.core.errors import RaamError
from raam.core.staging import StagingCache


@pytest.fixture()
def queue(tmp_path: Path) -> DraftQueue:
    return DraftQueue(tmp_path / "drafts.sqlite")


@pytest.fixture()
def staging(tmp_path: Path) -> StagingCache:
    cache = StagingCache(tmp_path / "staging")
    cache.ensure()
    return cache


# -- 1. Lokal -> Drive ------------------------------------------------------------
def test_lokal_ke_drive_satu_upload(queue: DraftQueue, staging: StagingCache) -> None:
    ops = plan_copy(queue, staging, "local", "/home/u/laporan.pdf", False, "gdrive", "docs")
    assert len(ops) == 1
    op = ops[0]
    assert (op.provider_id, op.op_type) == ("gdrive", "upload")
    assert op.src_path == "/home/u/laporan.pdf"
    assert op.src_provider == "local"
    assert op.dst_path == "docs/laporan.pdf"


def test_lokal_ke_drive_folder_payload_dir(queue: DraftQueue, staging: StagingCache) -> None:
    ops = plan_copy(queue, staging, "local", "/home/u/foto", True, "gdrive", "")
    assert ops[0].dst_path == "foto"
    assert ops[0].payload == b'{"kind":"dir"}'


# -- 2. Drive -> Lokal --------------------------------------------------------------
def test_drive_ke_lokal_satu_download(queue: DraftQueue, staging: StagingCache) -> None:
    ops = plan_copy(queue, staging, "gdrive", "docs/laporan.pdf", False, "local", "/home/u")
    assert len(ops) == 1
    op = ops[0]
    assert (op.provider_id, op.op_type) == ("gdrive", "download")
    assert op.dst_path == str(Path("/home/u") / "laporan.pdf")


# -- 3. Drive -> GitHub (2 draft: download staging + commit) --------------------------
def test_drive_ke_github_dua_op(queue: DraftQueue, staging: StagingCache, tmp_path: Path) -> None:
    clone = tmp_path / "clones" / "raam"
    clone.mkdir(parents=True)

    class FakeGithub:
        def clone_dir(self, path: str) -> Path:
            return clone

    ops = plan_copy(
        queue,
        staging,
        "gdrive",
        "docs/catatan.md",
        False,
        "github",
        "raarion/raam@main/docs",
        github=FakeGithub(),
    )
    assert len(ops) == 2
    unduh, commit = ops
    assert (unduh.provider_id, unduh.op_type) == ("gdrive", "download")
    assert staging.contains(Path(unduh.dst_path))  # tujuan unduhan = berkas staging
    assert Path(unduh.dst_path).suffix == ".md"  # ekstensi sumber dipertahankan
    assert (commit.provider_id, commit.op_type) == ("github", "commit")
    assert commit.src_path == unduh.dst_path  # commit memakai berkas staging tadi
    assert commit.dst_path == "docs/catatan.md"  # path relatif di dalam repo
    info = json.loads(commit.payload or b"{}")
    assert info["clone"] == str(clone)
    assert "catatan.md" in info["message"]


def test_drive_ke_github_tanpa_clone_gagal(queue: DraftQueue, staging: StagingCache) -> None:
    class FakeGithub:
        def clone_dir(self, path: str) -> Path:
            return Path("/tmp/tidak-ada-clone")

    with pytest.raises(RaamError) as exc:
        plan_copy(
            queue,
            staging,
            "gdrive",
            "a.md",
            False,
            "github",
            "raarion/raam@main",
            github=FakeGithub(),
        )
    assert "Clone" in exc.value.what


def test_drive_ke_github_folder_ditolak(queue: DraftQueue, staging: StagingCache) -> None:
    class FakeGithub:
        def clone_dir(self, path: str) -> Path:
            return Path("/tmp/clones/raam")

    with pytest.raises(RaamError):
        plan_copy(
            queue,
            staging,
            "gdrive",
            "docs",
            True,
            "github",
            "raarion/raam@main",
            github=FakeGithub(),
        )
    assert queue.count_pending("gdrive") == 0


# -- 4. GitHub -> Drive (2 draft: download raw + upload) ------------------------------
def test_github_ke_drive_dua_op(queue: DraftQueue, staging: StagingCache) -> None:
    ops = plan_copy(
        queue, staging, "github", "raarion/raam@main/README.md", False, "gdrive", "arsip"
    )
    assert len(ops) == 2
    unduh, unggah = ops
    assert (unduh.provider_id, unduh.op_type) == ("github", "download")
    assert staging.contains(Path(unduh.dst_path))
    assert (unggah.provider_id, unggah.op_type) == ("gdrive", "upload")
    assert unggah.src_path == unduh.dst_path
    assert unggah.dst_path == "arsip/README.md"


def test_github_ke_drive_sumber_akar_ditolak(queue: DraftQueue, staging: StagingCache) -> None:
    with pytest.raises(ValueError):
        plan_copy(queue, staging, "github", "raarion/raam", False, "gdrive", "")
    assert queue.count_pending("gdrive") == 0


# -- penolakan arah & input ------------------------------------------------------------
@pytest.mark.parametrize(
    "src,dst",
    [
        ("local", "local"),
        ("gdrive", "gdrive"),
        ("github", "github"),
        ("github", "local"),
        ("local", "github"),
    ],
)
def test_arah_tak_didukung_ditolak(
    queue: DraftQueue, staging: StagingCache, src: str, dst: str
) -> None:
    with pytest.raises(ValueError):
        plan_copy(queue, staging, src, "a.txt", False, dst, "docs")
    assert queue.count_pending() == 0


def test_path_traversal_tujuan_ditolak(queue: DraftQueue, staging: StagingCache) -> None:
    """Gate 3c berlaku juga di perencana copy."""
    with pytest.raises(ValueError):
        plan_copy(queue, staging, "local", "/tmp/a.txt", False, "gdrive", "../../etc")
    assert queue.count_pending("gdrive") == 0


def test_tujuan_drive_path_rclone(queue: DraftQueue, staging: StagingCache) -> None:
    ops = plan_copy(queue, staging, "local", "/tmp/a.md", False, "gdrive", "a//b")
    assert ops[0].dst_path == "a/b/a.md"  # ternormalisasi
