"""Kontrak yang harus dipenuhi setiap penyedia penyimpanan."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


class Conflict(Exception):
    """Isi di penyimpanan sudah berubah sejak terakhir dibaca."""


@dataclass(frozen=True)
class Entry:
    name: str
    path: str
    is_dir: bool
    size: int
    mtime: float
    mode: int = 0  # st_mode; 0 jika penyedia tidak punya izin file
    revision: str = ""  # penanda versi isi (GitHub: sha)


class StorageProvider(ABC):
    id: str
    name: str
    capabilities: frozenset = frozenset()  # "local", "write", "delete", "trash", "create_repo"

    @abstractmethod
    def list(self, path: str) -> list:
        """Kembalikan daftar Entry di dalam folder."""

    @abstractmethod
    def read(self, path: str) -> tuple:
        """Kembalikan (data, revision)."""

    def stat(self, path: str) -> Entry:
        """Info satu item. FileNotFoundError jika tidak ada."""
        raise NotImplementedError

    def is_dir(self, path: str) -> bool:
        try:
            return self.stat(path).is_dir
        except OSError:
            return False

    def normalize(self, path: str) -> str:
        """Bentuk baku sebuah path, misalnya dari kotak alamat."""
        return path

    def fetch(self, path: str) -> str:
        """Kembalikan file di disk berisi data path (untuk pratinjau dan aplikasi lain)."""
        raise NotImplementedError

    def mkdir(self, path: str):
        raise NotImplementedError

    def create(self, path: str):
        """Buat file kosong; gagal jika sudah ada."""
        raise NotImplementedError

    def rename(self, path: str, new_name: str) -> str:
        """Ganti nama tanpa menimpa, kembalikan path baru."""
        raise NotImplementedError

    def write(self, path: str, data: bytes, revision=None):
        """Tulis data, kembalikan revision baru. revision=None berarti timpa paksa."""
        raise NotImplementedError

    def delete(self, path: str):
        raise NotImplementedError

    def trash(self, path: str):
        raise NotImplementedError
