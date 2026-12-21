"""Test DraftQueue (gate Fase 3a: enqueue/execute/retry/cancel/resume setelah crash).

Semua db di tmp_path; eksekusi memakai executor palsu (tanpa subprocess).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from raam.core.draft_queue import (
    KIND_DIR,
    KIND_FILE,
    OP_UPLOAD,
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_RUNNING,
    DraftOp,
    DraftQueue,
    payload_kind,
)


@pytest.fixture()
def queue(tmp_path: Path) -> DraftQueue:
    return DraftQueue(tmp_path / "drafts.sqlite")


# -- enqueue & baca --------------------------------------------------------------
def test_enqueue_dan_get_roundtrip(queue: DraftQueue) -> None:
    op_id = queue.enqueue(
        "gdrive",
        OP_UPLOAD,
        src_path="/home/user/laporan.pdf",
        src_provider="local",
        dst_path="docs/laporan.pdf",
        payload=b"isi",
    )
    op = queue.get(op_id)
    assert op is not None
    assert op.provider_id == "gdrive"
    assert op.op_type == OP_UPLOAD
    assert op.src_path == "/home/user/laporan.pdf"
    assert op.src_provider == "local"
    assert op.dst_path == "docs/laporan.pdf"
    assert op.payload == b"isi"
    assert op.status == STATUS_PENDING
    assert op.created_at != ""


def test_enqueue_tanpa_payload(queue: DraftQueue) -> None:
    op = queue.get(queue.enqueue("gdrive", "mkdir", dst_path="baru"))
    assert op is not None
    assert op.payload is None


def test_list_ops_urut_id_dan_filter(queue: DraftQueue) -> None:
    queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    queue.enqueue("github", "commit", dst_path="b")
    queue.enqueue("gdrive", "mkdir", dst_path="c")
    semua = queue.list_ops("gdrive")
    assert [op.dst_path for op in semua] == ["a", "c"]
    assert len(queue.list_ops()) == 3


def test_pending_hanya_status_pending(queue: DraftQueue) -> None:
    id1 = queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    id2 = queue.enqueue("gdrive", OP_UPLOAD, dst_path="b")
    queue.mark(id2, STATUS_DONE)
    assert [op.id for op in queue.pending("gdrive")] == [id1]


def test_count_pending_per_provider(queue: DraftQueue) -> None:
    queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    queue.enqueue("gdrive", OP_UPLOAD, dst_path="b")
    queue.enqueue("github", "commit", dst_path="c")
    assert queue.count_pending("gdrive") == 2
    assert queue.count_pending("github") == 1
    assert queue.count_pending() == 3


def test_label_op_manusiawi(queue: DraftQueue) -> None:
    op = queue.get(queue.enqueue("gdrive", OP_UPLOAD, src_path="/tmp/a.txt", dst_path="docs/a.txt"))
    assert op is not None
    assert op.label() == "Unggah: /tmp/a.txt -> docs/a.txt"
    kosong = queue.get(queue.enqueue("gdrive", OP_UPLOAD, dst_path="x"))
    assert kosong is not None
    assert "(memori)" in kosong.label()


# -- cancel / retry / mark ---------------------------------------------------------
def test_cancel_menghapus_baris(queue: DraftQueue) -> None:
    op_id = queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    assert queue.cancel(op_id) is True
    assert queue.get(op_id) is None
    assert queue.cancel(op_id) is False


def test_cancel_all_hanya_pending(queue: DraftQueue) -> None:
    id_pending = queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    id_selesai = queue.enqueue("gdrive", OP_UPLOAD, dst_path="b")
    queue.mark(id_selesai, STATUS_DONE)
    assert queue.cancel_all("gdrive") == 1
    assert queue.get(id_pending) is None
    assert queue.get(id_selesai) is not None  # riwayat done tidak ikut terhapus


def test_retry_hanya_entri_gagal(queue: DraftQueue) -> None:
    op_id = queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    assert queue.retry(op_id) is False  # masih pending, bukan gagal
    queue.mark(op_id, STATUS_FAILED, error="jaringan putus")
    op = queue.get(op_id)
    assert op is not None and op.status == STATUS_FAILED and op.error == "jaringan putus"
    assert queue.retry(op_id) is True
    op = queue.get(op_id)
    assert op is not None and op.status == STATUS_PENDING and op.error is None


def test_retry_failed_satuan(queue: DraftQueue) -> None:
    id1 = queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    id2 = queue.enqueue("gdrive", OP_UPLOAD, dst_path="b")
    id3 = queue.enqueue("gdrive", OP_UPLOAD, dst_path="c")
    for op_id in (id1, id2):
        queue.mark(op_id, STATUS_FAILED, error="x")
    queue.mark(id3, STATUS_DONE)
    assert queue.retry_failed("gdrive") == 2
    assert queue.count_pending("gdrive") == 2


def test_purge_done(queue: DraftQueue) -> None:
    id1 = queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    id2 = queue.enqueue("gdrive", OP_UPLOAD, dst_path="b")
    queue.mark(id1, STATUS_DONE)
    queue.mark(id2, STATUS_FAILED, error="e")
    assert queue.purge_done("gdrive") == 1
    assert queue.get(id1) is None
    assert queue.get(id2) is not None


# -- resume setelah crash (gate 3a) -----------------------------------------------
def test_resume_setelah_crash(tmp_path: Path) -> None:
    db = tmp_path / "drafts.sqlite"
    q1 = DraftQueue(db)
    id1 = q1.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    id2 = q1.enqueue("gdrive", OP_UPLOAD, dst_path="b")
    q1.mark(id1, STATUS_RUNNING)  # aplikasi mati di tengah eksekusi op 1
    q1.close()

    q2 = DraftQueue(db)  # restart
    assert q2.recover_running() == 1
    sisa = q2.pending("gdrive")
    assert [op.id for op in sisa] == [id1, id2]  # op 1 kembali di depan, urutan utuh


def test_recover_tanpa_running(queue: DraftQueue) -> None:
    queue.enqueue("gdrive", OP_UPLOAD, dst_path="a")
    assert queue.recover_running() == 0


# -- payload kind -------------------------------------------------------------------
def test_payload_kind_dir_dan_file() -> None:
    assert payload_kind(KIND_DIR) == "dir"
    assert payload_kind(KIND_FILE) == "file"
    assert payload_kind(None) == "file"
    assert payload_kind(b"isi editor") == "file"  # payload isi berkas, bukan JSON


# -- DraftOp dataclass --------------------------------------------------------------
def test_draftop_default_status() -> None:
    op = DraftOp(id=1, provider_id="gdrive", op_type=OP_UPLOAD)
    assert op.status == STATUS_PENDING
    assert op.error is None
