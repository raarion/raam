"""Model entri berkas yang dibagikan lintas provider dan UI."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class EntryKind(str, Enum):
    """Jenis entri yang dilaporkan provider."""

    FILE = "file"
    DIRECTORY = "directory"
    SYMLINK = "symlink"


@dataclass(frozen=True)
class FileEntry:
    """Satu entri pada sumber penyimpanan (berkas, folder, atau symlink).

    Path disimpan sebagai string agar aman dipakai lintas provider
    (lokal memakai path sistem, GitHub/Drive memakai path relatif repo/remote).
    """

    name: str
    path: str
    kind: EntryKind = EntryKind.FILE
    size: int = 0
    mime: str | None = None
    modified: float | None = None
    hidden: bool = False
    target: str | None = None

    @property
    def is_dir(self) -> bool:
        """True bila entri adalah direktori."""
        return self.kind == EntryKind.DIRECTORY

    @property
    def is_symlink(self) -> bool:
        """True bila entri adalah symlink (ikon dibedakan, kontrak §10)."""
        return self.kind == EntryKind.SYMLINK

    def display_size(self) -> str:
        """Ukuran manusiawi untuk daftar berkas; direktori tampilkan '-'."""
        if self.kind != EntryKind.FILE:
            return "-"
        size = float(self.size)
        unit = "B"
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024 or unit == "TB":
                break
            size /= 1024
        if unit == "B":
            return f"{int(size)} B"
        return f"{size:.1f} {unit}"
