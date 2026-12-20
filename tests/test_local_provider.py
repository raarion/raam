"""Test LocalProvider: list/read/write/stat/mkdir/rename/delete/count.

Semua subprocess (gio trash) di-mock (kontrak: subprocess selalu mock di unit test).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from raam.core.errors import RaamError
from raam.models.file_entry import EntryKind
from raam.providers.local import LocalProvider


@pytest.fixture()
def provider() -> LocalProvider:
    return LocalProvider()


@pytest.fixture()
def tree(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("halo")
    (tmp_path / "README.md").write_text("readme")
    (tmp_path / ".rahasia").write_text("tersembunyi")
    os.symlink("README.md", tmp_path / "link-ke-readme")
    return tmp_path


def test_list_urut_folder_dulu(provider: LocalProvider, tree: Path) -> None:
    entries = provider.list(str(tree))
    names = [e.name for e in entries]
    assert "docs" == names[0]
    assert ".rahasia" not in names
    assert set(names) == {"docs", "README.md", "link-ke-readme"}


def test_list_show_hidden(provider: LocalProvider, tree: Path) -> None:
    entries = provider.list(str(tree), show_hidden=True)
    names = {e.name for e in entries}
    assert ".rahasia" in names


def test_list_symlink_dilaporkan(provider: LocalProvider, tree: Path) -> None:
    entries = {e.name: e for e in provider.list(str(tree))}
    link = entries["link-ke-readme"]
    assert link.kind == EntryKind.SYMLINK
    assert link.target == "README.md"
    assert link.is_symlink


def test_list_folder_hilang_pesan_manusiawi(provider: LocalProvider, tmp_path: Path) -> None:
    with pytest.raises(RaamError) as caught:
        provider.list(str(tmp_path / "tidak-ada"))
    assert "tidak bisa dibuka" in caught.value.what
    assert caught.value.action


def test_read_write_roundtrip(provider: LocalProvider, tmp_path: Path) -> None:
    target = tmp_path / "catatan.txt"
    provider.write(str(target), b"isi raam")
    assert target.read_bytes() == b"isi raam"
    assert provider.read(str(target)) == b"isi raam"
    assert not list(tmp_path.glob("*.raam-tmp"))


def test_write_subfolder_otomatis(provider: LocalProvider, tmp_path: Path) -> None:
    provider.write(str(tmp_path / "baru" / "x.txt"), b"v")
    assert (tmp_path / "baru" / "x.txt").exists()


def test_stat_jenis(provider: LocalProvider, tree: Path) -> None:
    assert provider.stat(str(tree / "docs")).kind == EntryKind.DIRECTORY
    readme = provider.stat(str(tree / "README.md"))
    assert readme.kind == EntryKind.FILE
    assert readme.mime == "text/markdown" or readme.mime == "text/x-markdown"
    assert provider.stat(str(tree / "link-ke-readme")).kind == EntryKind.SYMLINK


def test_stat_tidak_ada(provider: LocalProvider, tmp_path: Path) -> None:
    with pytest.raises(RaamError):
        provider.stat(str(tmp_path / "hilang"))


def test_mkdir(provider: LocalProvider, tmp_path: Path) -> None:
    provider.mkdir(str(tmp_path / "a" / "b"))
    assert (tmp_path / "a" / "b").is_dir()
    with pytest.raises(RaamError):
        provider.mkdir(str(tmp_path / "a"))


def test_mkdir_nama_tidak_sah(provider: LocalProvider, tmp_path: Path) -> None:
    # NUL pada nama ditolak sebelum menyentuh filesystem
    with pytest.raises(ValueError):
        provider.mkdir(str(tmp_path) + "/x\x00y")
    # basename '..' ditolak (guard traversal)
    with pytest.raises(ValueError):
        provider.mkdir(str(tmp_path / ".."))


def test_rename(provider: LocalProvider, tree: Path) -> None:
    provider.rename(str(tree / "README.md"), str(tree / "JUDUL.md"))
    assert (tree / "JUDUL.md").exists()
    assert not (tree / "README.md").exists()


def test_rename_tabrakan_ditolak(provider: LocalProvider, tree: Path) -> None:
    with pytest.raises(RaamError):
        provider.rename(str(tree / "README.md"), str(tree / "docs"))


def test_delete_gio_trash_mock(
    provider: LocalProvider, tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    panggilan: dict = {}

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        panggilan["argv"] = argv
        panggilan["kwargs"] = kwargs
        return type("Proc", (), {"returncode": 0, "stderr": b""})()

    monkeypatch.setattr("raam.providers.local.subprocess.run", fake_run)
    provider.delete(str(tree / "README.md"))
    assert panggilan["argv"] == ["gio", "trash", str(tree / "README.md")]
    assert panggilan["kwargs"]["shell"] is False


def test_delete_gio_gagal(
    provider: LocalProvider, tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        return type("Proc", (), {"returncode": 1, "stderr": b"dialog sabar"})()

    monkeypatch.setattr("raam.providers.local.subprocess.run", fake_run)
    with pytest.raises(RaamError) as caught:
        provider.delete(str(tree / "README.md"))
    assert "trash" in caught.value.what


def test_delete_gio_tidak_ada(
    provider: LocalProvider, tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        raise FileNotFoundError("gio")

    monkeypatch.setattr("raam.providers.local.subprocess.run", fake_run)
    with pytest.raises(RaamError) as caught:
        provider.delete(str(tree / "README.md"))
    assert "gio" in caught.value.why


def test_delete_permanent_file_dan_folder(provider: LocalProvider, tmp_path: Path) -> None:
    f = tmp_path / "f.txt"
    f.write_text("x")
    provider.delete_permanent(str(f))
    assert not f.exists()
    d = tmp_path / "d"
    d.mkdir()
    (d / "i.txt").write_text("i")
    provider.delete_permanent(str(d))
    assert not d.exists()


def test_delete_permanent_symlink_hanya_tautan(provider: LocalProvider, tree: Path) -> None:
    target = tree / "README.md"
    link = tree / "link-ke-readme"
    provider.delete_permanent(str(link))
    assert not link.exists()
    assert target.exists()


def test_count_files(provider: LocalProvider, tree: Path) -> None:
    # README.md + .rahasia + docs/a.md + symlink ke berkas (dihitung sebagai file)
    count, truncated = provider.count_files(str(tree))
    assert count == 4
    assert truncated is False


def test_count_files_cap(provider: LocalProvider, tree: Path) -> None:
    count, truncated = provider.count_files(str(tree), max_entries=1)
    assert truncated is True
    assert count >= 1


def test_pesan_error_tiga_komponen(provider: LocalProvider, tmp_path: Path) -> None:
    with pytest.raises(RaamError) as caught:
        provider.read(str(tmp_path / "hilang.txt"))
    err = caught.value
    assert err.what and err.why and err.action
    msg = err.message()
    assert "hilang.txt" in msg
