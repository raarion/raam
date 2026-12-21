"""Kontrak plugin RAAM (RAAM.md §6.3).

Tiga kelompok plugin: storage provider, preview provider, action provider.
Inti aplikasi hanya mengatur daftar berkas, navigasi tab, antrean tugas,
dan kontrak antarmuka di modul ini.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from raam.models.file_entry import FileEntry

if TYPE_CHECKING:  # pragma: no cover - hanya untuk anotasi tipe
    from gi.repository import Gtk  # noqa: F401


class StorageProvider(ABC):
    """Satu sumber penyimpanan (lokal, GitHub, Drive, dst.)."""

    id: str = ""
    label: str = ""
    icon_name: str = ""

    @abstractmethod
    def list(self, path: str, show_hidden: bool = False) -> list[FileEntry]:
        """Daftar entri pada path. Implementasi boleh menambah kwargs."""

    @abstractmethod
    def read(self, path: str) -> bytes:
        """Baca isi berkas sebagai bytes."""

    @abstractmethod
    def write(self, path: str, data: bytes) -> None:
        """Tulis berkas. Provider remote wajib via draft queue (§6.5)."""

    @abstractmethod
    def stat(self, path: str) -> FileEntry:
        """Metadata satu entri."""

    @abstractmethod
    def delete(self, path: str, is_dir: bool = False) -> None:
        """Hapus (trash bila didukung). Provider remote: via draft queue (§6.5).

        is_dir membantu provider remote memilih cara hapus (berkas vs folder
        rekursif) tanpa stat() ulang (Fase 3)."""

    @abstractmethod
    def rename(self, src: str, dst: str) -> None:
        """Ganti nama/mindah entri di dalam provider."""

    @abstractmethod
    def mkdir(self, path: str) -> None:
        """Buat folder baru."""

    def capabilities(self) -> set[str]:
        """Himpunan kemampuan, mis. {'read','write','delete','rename','mkdir'}."""
        return {"read"}


class PreviewProvider(ABC):
    """Pratinjau untuk tipe berkas tertentu."""

    @abstractmethod
    def can_handle(self, path: str, mime: str) -> bool:
        """True bila plugin ini mampu mempratinjau mime/path tersebut."""

    @abstractmethod
    def render(self, path: str) -> Gtk.Widget:
        """Bangun widget pratinjau (dipanggil di main thread GTK)."""


class ActionProvider(ABC):
    """Aksi konteks tambahan (mis. ekstrak arsip, tambahkan ke .gitignore)."""

    @abstractmethod
    def can_handle(self, paths: list[str], provider: StorageProvider) -> bool:
        """True bila aksi relevan untuk himpunan path + provider aktif."""

    @abstractmethod
    def label(self) -> str:
        """Label menu konteks."""

    @abstractmethod
    def run(self, paths: list[str], provider: StorageProvider) -> None:
        """Jalankan aksi."""
