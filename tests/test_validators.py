"""Test validators (nama entri, path relatif, nama repo)."""

from __future__ import annotations

import pytest

from raam.core.validators import (
    validate_entry_name,
    validate_relative_path,
    validate_repo_name,
)


@pytest.mark.parametrize("nama", ["README.md", "catatan_2026", "skrip-v2.sh", "folder"])
def test_nama_sah(nama: str) -> None:
    assert validate_entry_name(nama) == nama


@pytest.mark.parametrize("nama", ["", "   ", ".", "..", "a/b", "a\\b", "x\x00y"])
def test_nama_tidak_sah(nama: str) -> None:
    with pytest.raises(ValueError):
        validate_entry_name(nama)


def test_path_relatif_sah() -> None:
    assert validate_relative_path("src/main.py") == "src/main.py"
    assert validate_relative_path("./docs/./a.md") == "docs/a.md"
    assert validate_relative_path("docs\\windows\\gaya.md") == "docs/windows/gaya.md"


@pytest.mark.parametrize(
    "path", ["", "  ", "../escape", "a/../../b", "a/../b", "/abs/justru/ditolak", "C:\\x"]
)
def test_path_relatif_ditolak(path: str) -> None:
    with pytest.raises(ValueError):
        validate_relative_path(path)


@pytest.mark.parametrize("nama", ["raam-app", "RAAM_2026", "a.b.c"])
def test_repo_sah(nama: str) -> None:
    assert validate_repo_name(nama) == nama


@pytest.mark.parametrize("nama", ["", "repo baru", "a/b", "x" * 101])
def test_repo_tidak_sah(nama: str) -> None:
    with pytest.raises(ValueError):
        validate_repo_name(nama)


# -- Fase 3: nama remote rclone + path rclone (gate 3c, §11.2.d) ----------------
@pytest.mark.parametrize("nama", ["gdrive", "drive-pribadi", "Drive_2.work"])
def test_remote_name_sah(nama: str) -> None:
    from raam.core.validators import validate_remote_name

    assert validate_remote_name(nama) == nama


@pytest.mark.parametrize("nama", ["", "gd:rive", "a/b", "..", ".", "x\x00y", "remote ganda"])
def test_remote_name_tidak_sah(nama: str) -> None:
    from raam.core.validators import validate_remote_name

    with pytest.raises(ValueError):
        validate_remote_name(nama)


def test_rclone_path_akar_dan_normal() -> None:
    from raam.core.validators import validate_rclone_path

    assert validate_rclone_path("gdrive", "") == "gdrive:"
    assert validate_rclone_path("gdrive", "docs/laporan.pdf") == "gdrive:docs/laporan.pdf"
    assert validate_rclone_path("gdrive", "./a//b") == "gdrive:a/b"
    assert validate_rclone_path("gdrive", "gdrive:docs/x") == "gdrive:docs/x"  # awalan diisi ulang


@pytest.mark.parametrize(
    "path", ["../../etc/passwd", "docs/../../etc/passwd", "../..", "/abs/ditolak", "C:\\x"]
)
def test_rclone_path_ditolak_traversal(path: str) -> None:
    from raam.core.validators import validate_rclone_path

    with pytest.raises(ValueError):
        validate_rclone_path("gdrive", path)


def test_rclone_path_ditolak_karakter_kontrol() -> None:
    from raam.core.validators import validate_rclone_path

    with pytest.raises(ValueError):
        validate_rclone_path("gdrive", "a\x01b")
    with pytest.raises(ValueError):
        validate_rclone_path("gdrive", "a\x7fb")


def test_rclone_path_remote_tidak_sah_ditolak() -> None:
    from raam.core.validators import validate_rclone_path

    with pytest.raises(ValueError):
        validate_rclone_path("gd:rive", "docs")
