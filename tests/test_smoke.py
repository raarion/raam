"""Fase 0 smoke test: paket ``raam`` dapat diimpor dan versinya konsisten."""

import importlib.metadata

import raam


def test_paket_dapat_diimpor() -> None:
    """Impor ``raam`` tidak boleh butuh dependensi GUI (PyGObject) di Fase 0."""
    assert raam.__all__ == ["__version__"]


def test_versi_konsisten_dengan_metadata() -> None:
    """Versi di ``raam/__init__.py`` harus sama dengan metadata pyproject.toml."""
    assert raam.__version__ == importlib.metadata.version("raam")
