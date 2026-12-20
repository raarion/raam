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
