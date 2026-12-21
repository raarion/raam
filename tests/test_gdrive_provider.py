"""Test GDriveProvider: browse via rclone (lsjson/cat), tulis via draft queue
(§9.3), path rclone anti '..' (gate 3c), deteksi rclone hilang, size cache 24 jam.

Runner rclone di-mock penuh (subprocess selalu mock di unit test).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from raam.core.draft_queue import OP_UPLOAD, STATUS_PENDING, DraftQueue
from raam.core.errors import RaamError
from raam.core.metadata_cache import MetadataCache
from raam.providers.gdrive import GDriveProvider, payload_kind

LSJSON_ROOT = json.dumps(
    [
        {"Name": "docs", "Path": "docs", "Size": 0, "IsDir": True, "MimeType": "inode/directory"},
        {
            "Name": "laporan.pdf",
            "Path": "laporan.pdf",
            "Size": 2048,
            "IsDir": False,
            "MimeType": "application/pdf",
        },
        {"Name": ".env", "Path": ".env", "Size": 10, "IsDir": False, "MimeType": "text/plain"},
    ]
)

LSJSON_DOCS = json.dumps(
    [
        {
            "Name": "a.md",
            "Path": "docs/a.md",
            "Size": 5,
            "IsDir": False,
            "MimeType": "text/markdown",
        }
    ]
)

SIZE_JSON = json.dumps({"count": 42, "bytes": 123456})


class FakeRunner:
    """Runner rclone palsu: petakan pola argv -> jawaban, rekam panggilan."""

    def __init__(self, fail_missing: bool = False, fail_code: int | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self._missing = fail_missing
        self._fail_code = fail_code

    def __call__(self, argv: list[str], **kwargs: Any):  # noqa: ANN401
        self.calls.append({"argv": argv, **kwargs})
        if self._missing:
            raise FileNotFoundError("rclone")
        gabungan = " ".join(argv)
        if "lsjson gdrive:docs" in gabungan:
            out = LSJSON_DOCS.encode()
        elif "lsjson gdrive:" in gabungan:
            out = LSJSON_ROOT.encode()
        elif gabungan.startswith("rclone cat"):
            out = b"isi berkas drive"
        elif gabungan.startswith("rclone size"):
            out = SIZE_JSON.encode()
        elif gabungan.startswith("rclone listremotes"):
            out = b"gdrive:\ndropbox:\n"
        else:  # copyto/copy/deletefile/purge/moveto/mkdir/rcat
            out = b""
        if self._fail_code is not None:
            stderr = b'{"error": "boom", "access_token": "ya29.rahasia123"}'
            proc = type(
                "Proc", (), {"returncode": self._fail_code, "stdout": b"", "stderr": stderr}
            )
            return proc()
        return type("Proc", (), {"returncode": 0, "stdout": out, "stderr": b""})()


@pytest.fixture()
def queue(tmp_path: Path) -> DraftQueue:
    return DraftQueue(tmp_path / "drafts.sqlite")


@pytest.fixture()
def provider(queue: DraftQueue) -> GDriveProvider:
    return GDriveProvider(runner=FakeRunner(), queue=queue, remote="gdrive")


# -- konfigurasi remote -----------------------------------------------------------
def test_remote_default_dan_set_remote(provider: GDriveProvider) -> None:
    assert provider.remote == "gdrive"
    provider.set_remote("drive-pribadi")
    assert provider.remote == "drive-pribadi"


def test_set_remote_tidak_sah(provider: GDriveProvider) -> None:
    with pytest.raises(ValueError):
        provider.set_remote("gd:rive")


def test_capabilities_draft(provider: GDriveProvider) -> None:
    assert "draft" in provider.capabilities()
    for op in ("write", "delete", "rename", "mkdir"):
        assert op in provider.capabilities()


# -- baca langsung ----------------------------------------------------------------
def test_list_akar(provider: GDriveProvider) -> None:
    entries = provider.list("")
    nama = [e.name for e in entries]
    assert nama == ["docs", "laporan.pdf"]  # hidden disembunyikan, folder dulu
    assert entries[0].is_dir and not entries[1].is_dir


def test_list_hidden_tampil(provider: GDriveProvider) -> None:
    entries = provider.list("", show_hidden=True)
    assert ".env" in [e.name for e in entries]
    tersembunyi = next(e for e in entries if e.name == ".env")
    assert tersembunyi.hidden is True


def test_list_path_child(provider: GDriveProvider) -> None:
    entries = provider.list("docs")
    assert entries[0].path == "docs/a.md"


def test_read_bytes(provider: GDriveProvider) -> None:
    assert provider.read("docs/a.md") == b"isi berkas drive"


def test_read_akar_ditolak(provider: GDriveProvider) -> None:
    with pytest.raises(RaamError):
        provider.read("")


def test_stat_via_induk(provider: GDriveProvider) -> None:
    entry = provider.stat("laporan.pdf")
    assert entry.name == "laporan.pdf"
    assert entry.size == 2048
    assert entry.is_dir is False


def test_stat_tidak_ditemukan(provider: GDriveProvider) -> None:
    with pytest.raises(RaamError):
        provider.stat("tidak-ada.txt")


# -- tulis SELALU lewat draft (§9.3) ----------------------------------------------
def test_write_mengantre_bukan_rclone(provider: GDriveProvider, queue: DraftQueue) -> None:
    runner = provider._runner
    assert isinstance(runner, FakeRunner)
    provider.write("catatan.md", b"isi editor")
    assert runner.calls == []  # tidak ada rclone yang dijalankan!
    ops = queue.pending("gdrive")
    assert len(ops) == 1
    op = ops[0]
    assert op.op_type == OP_UPLOAD and op.status == STATUS_PENDING
    assert op.dst_path == "catatan.md"
    assert op.payload == b"isi editor"


def test_delete_mengantre_dengan_kind(provider: GDriveProvider, queue: DraftQueue) -> None:
    provider.delete("docs", is_dir=True)
    provider.delete("a.txt")
    ops = queue.pending("gdrive")
    assert [payload_kind(op.payload) for op in ops] == ["dir", "file"]


def test_rename_dan_mkdir_mengantre(provider: GDriveProvider, queue: DraftQueue) -> None:
    provider.rename("lama.txt", "baru.txt")
    provider.mkdir("folder-baru")
    ops = queue.pending("gdrive")
    assert [(op.op_type, op.src_path, op.dst_path) for op in ops] == [
        ("rename", "lama.txt", "baru.txt"),
        ("mkdir", "", "folder-baru"),
    ]


def test_tulis_path_traversal_ditolak_sebelum_antre(
    provider: GDriveProvider, queue: DraftQueue
) -> None:
    """Gate 3c: path seperti 'gdrive:../../etc/passwd' wajib ditolak (§11.2.d)."""
    with pytest.raises(ValueError):
        provider.write("../../etc/passwd", b"x")
    with pytest.raises(ValueError):
        provider.delete("docs/../../etc")
    with pytest.raises(ValueError):
        provider.mkdir("../atas")
    with pytest.raises(ValueError):
        provider.rename("a", "../../b")
    assert queue.count_pending("gdrive") == 0  # tidak ada yang lolos ke antrean
    runner = provider._runner
    assert isinstance(runner, FakeRunner)
    assert runner.calls == []  # rclone tidak pernah dipanggil dengan path jahat


# -- eksekusi langsung (dipakai executor Sinkron) -----------------------------------
def test_upload_download_delete_rename_mkdir_argv(provider: GDriveProvider) -> None:
    runner = provider._runner
    assert isinstance(runner, FakeRunner)
    provider.upload_bytes("editor.md", b"data")
    provider.upload_from("/tmp/a.txt", "docs/a.txt")
    provider.upload_from("/tmp/folder", "docs/folder", is_dir=True)
    provider.download_to("docs/a.txt", "/tmp/out.txt")
    provider.download_to("docs", "/tmp/docs", is_dir=True)
    provider.delete_remote("a.txt")
    provider.delete_remote("docs", is_dir=True)
    provider.rename_remote("lama", "baru")
    provider.mkdir_remote("baru")
    perintah = [c for c in runner.calls if c["argv"][0] == "rclone"]
    nama = [c["argv"][1] for c in perintah]
    assert nama == [
        "rcat",
        "copyto",
        "copy",
        "copyto",
        "copy",
        "deletefile",
        "purge",
        "moveto",
        "mkdir",
    ]


def test_rcat_mengirim_input(provider: GDriveProvider) -> None:
    runner = provider._runner
    assert isinstance(runner, FakeRunner)
    provider.upload_bytes("a.md", b"hello")
    assert runner.calls[0].get("input") == b"hello"


# -- kegagalan -----------------------------------------------------------------------
def test_rclone_tidak_terpasang_pesan_tiga_komponen(queue: DraftQueue) -> None:
    provider = GDriveProvider(runner=FakeRunner(fail_missing=True), queue=queue)
    with pytest.raises(RaamError) as exc:
        provider.list("")
    assert "rclone" in exc.value.what
    assert "apt install rclone" in exc.value.action


def test_rclone_gagal_output_disanitasi(queue: DraftQueue) -> None:
    """§11.2.c: access_token pada error rclone disanitasi sebelum masuk pesan."""
    provider = GDriveProvider(runner=FakeRunner(fail_code=3), queue=queue)
    with pytest.raises(RaamError) as exc:
        provider.list("")
    assert "ya29" not in exc.value.why


def test_timeout_konfigurabel(queue: DraftQueue) -> None:
    provider = GDriveProvider(runner=FakeRunner(), queue=queue, remote="gdrive")
    provider._run_rclone(["lsjson", "gdrive:", "--max-depth", "1"], timeout=7)
    runner = provider._runner
    assert isinstance(runner, FakeRunner)
    assert runner.calls[0]["timeout"] == 7


# -- remote & size --------------------------------------------------------------------
def test_listremotes_dan_remote_configured(provider: GDriveProvider) -> None:
    assert provider.listremotes() == ["gdrive", "dropbox"]
    assert provider.remote_configured() is True
    provider.set_remote("onedrive")
    assert provider.remote_configured() is False


def test_size_info(provider: GDriveProvider) -> None:
    assert provider.size_info() == {"count": 42, "bytes": 123456}


def test_file_count_cached_24_jam(provider: GDriveProvider, tmp_path: Path) -> None:
    cache = MetadataCache(tmp_path / "metadata.sqlite")
    runner = provider._runner
    assert isinstance(runner, FakeRunner)

    jml1, _ = provider.file_count_cached(cache)
    assert jml1 == 42
    panggilan_pertama = len(runner.calls)

    jml2, _ = provider.file_count_cached(cache)  # fresh -> dari cache
    assert jml2 == 42
    assert len(runner.calls) == panggilan_pertama  # rclone tidak dipanggil lagi

    jml3, _ = provider.file_count_cached(cache, ttl_hours=0)  # expired -> panggil ulang
    assert jml3 == 42
    assert len(runner.calls) > panggilan_pertama


# -- status bar ----------------------------------------------------------------------
def test_status_extra_kosong_saat_bersih(provider: GDriveProvider) -> None:
    assert provider.status_extra("") == ""


def test_status_extra_menampilkan_draft_dan_gagal(provider: GDriveProvider) -> None:
    provider.write("a.md", b"x")
    provider.write("b.md", b"y")
    op = provider.queue.pending("gdrive")[0]
    provider.queue.mark(op.id, "failed", error="putus")
    teks = provider.status_extra("")
    assert "1 draft tertunda" in teks
    assert "1 gagal" in teks
    assert "Sinkron" in teks
