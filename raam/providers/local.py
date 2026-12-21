"""LocalProvider: integrasi filesystem lokal (RAAM.md §10, §14 Fase 1).

Operasi langsung (tanpa draft queue). Delete -> trash via `gio trash`
(shell=False, kontrak §11). Symlink tidak diikuti saat operasi rekursif.
"""

from __future__ import annotations

import mimetypes
import os
import shutil
import subprocess
from pathlib import Path

from raam.core.errors import RaamError
from raam.core.plugin import StorageProvider
from raam.core.validators import validate_entry_name
from raam.models.file_entry import EntryKind, FileEntry

TRASH_COMMAND = "gio"
MAX_COUNT_ENTRIES = 200_000


class LocalProvider(StorageProvider):
    """Provider filesystem lokal berbasis pathlib/os."""

    id = "local"
    label = "Local Filesystem"
    icon_name = "folder"

    def capabilities(self) -> set[str]:
        return {"read", "write", "delete", "rename", "mkdir", "trash"}

    # -- baca ---------------------------------------------------------------
    def list(self, path: str, show_hidden: bool = False) -> list[FileEntry]:
        """Daftar entri folder; folder dulu, lalu nama (case-insensitive)."""
        root = Path(path)
        try:
            with os.scandir(root) as it:
                raw = list(it)
        except FileNotFoundError as exc:
            raise RaamError(
                f"Folder '{path}' tidak bisa dibuka",
                "folder tidak ada atau sudah dihapus",
                "pilih folder lain atau tekan Refresh untuk memperbarui.",
            ) from exc
        except PermissionError as exc:
            raise RaamError(
                f"Folder '{path}' tidak bisa dibuka",
                "izin akses ditolak oleh sistem",
                "cek hak akses folder, atau buka folder lain.",
            ) from exc
        entries: list[FileEntry] = []
        for entry in raw:
            name = entry.name
            hidden = name.startswith(".")
            if hidden and not show_hidden:
                continue
            entries.append(self._build_entry(entry.path, name, hidden))
        entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
        return entries

    def _build_entry(self, full_path: str, name: str, hidden: bool) -> FileEntry:
        try:
            st = os.stat(full_path, follow_symlinks=False)
        except OSError:
            return FileEntry(name=name, path=full_path, hidden=hidden)
        if os.path.islink(full_path):
            kind = EntryKind.SYMLINK
            target = os.readlink(full_path)
        elif os.path.isdir(full_path):
            kind = EntryKind.DIRECTORY
            target = None
        else:
            kind = EntryKind.FILE
            target = None
        mime = mimetypes.guess_type(full_path)[0] if kind == EntryKind.FILE else None
        return FileEntry(
            name=name,
            path=full_path,
            kind=kind,
            size=0 if kind != EntryKind.FILE else st.st_size,
            mime=mime,
            modified=st.st_mtime,
            hidden=hidden,
            target=target,
        )

    def stat(self, path: str) -> FileEntry:
        """Metadata satu entri."""
        p = Path(path)
        if not p.exists() and not p.is_symlink():
            raise RaamError(
                f"'{path}' tidak ditemukan",
                "entri tidak ada atau sudah dihapus",
                "tekan Refresh atau pilih entri lain.",
            )
        return self._build_entry(str(p), p.name, p.name.startswith("."))

    def read(self, path: str) -> bytes:
        """Baca isi berkas."""
        try:
            return Path(path).read_bytes()
        except IsADirectoryError as exc:
            raise RaamError(
                f"'{path}' tidak bisa dibaca",
                "itu adalah folder, bukan berkas",
                "pilih berkas, atau buka folder untuk melihat isinya.",
            ) from exc
        except PermissionError as exc:
            raise RaamError(
                f"Berkas '{path}' tidak bisa dibaca",
                "izin akses ditolak",
                "cek hak akses berkas atau buka sebagai folder lain.",
            ) from exc
        except FileNotFoundError as exc:
            raise RaamError(
                f"Berkas '{path}' tidak ada",
                "berkas sudah dihapus atau dipindah",
                "tekan Refresh lalu pilih berkas lain.",
            ) from exc

    # -- tulis ----------------------------------------------------------------
    def write(self, path: str, data: bytes) -> None:
        """Tulis berkas secara atomik (tmp + os.replace)."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.raam-tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, target)
        except PermissionError as exc:
            tmp.unlink(missing_ok=True)
            raise RaamError(
                f"Berkas '{path}' tidak bisa ditulis",
                "izin akses ditolak atau folder hanya-baca",
                "cek hak akses folder tujuan, atau simpan ke lokasi lain.",
            ) from exc
        finally:
            tmp.unlink(missing_ok=True)

    def mkdir(self, path: str) -> None:
        """Buat folder (termasuk induknya); tolak bila sudah ada."""
        name = Path(path).name
        validate_entry_name(name)
        if Path(path).exists():
            raise RaamError(
                f"Folder '{path}' sudah ada",
                "tidak bisa membuat folder dengan nama yang sama",
                "pilih nama lain atau buka folder yang sudah ada.",
            )
        Path(path).mkdir(parents=True)

    def rename(self, src: str, dst: str) -> None:
        """Ganti nama; nama tujuan divalidasi, tabrakan ditolak."""
        validate_entry_name(Path(dst).name)
        if Path(dst).exists() and os.path.realpath(src) != os.path.realpath(dst):
            raise RaamError(
                f"Tidak bisa mengganti nama ke '{dst}'",
                "sudah ada entri dengan nama itu di folder yang sama",
                "pilih nama lain, atau hapus entri lama terlebih dahulu.",
            )
        try:
            os.rename(src, dst)
        except OSError as exc:
            raise RaamError(
                f"Gagal mengganti nama '{src}'",
                f"sistem menolak ({exc.strerror or 'kesalahan OS'})",
                "pastikan berkas tidak sedang dipakai aplikasi lain.",
            ) from exc

    # -- hapus ------------------------------------------------------------------
    def delete(self, path: str, is_dir: bool = False) -> None:  # noqa: ARG002
        """Pindahkan ke trash via `gio trash` (shell=False, kontrak §11).

        is_dir tidak dipakai: gio trash menangani berkas maupun folder."""
        try:
            proc = subprocess.run(  # noqa: S603 - argumen tetap, shell=False
                [TRASH_COMMAND, "trash", str(path)],
                capture_output=True,
                shell=False,
                timeout=30,
                check=False,
            )
        except FileNotFoundError as exc:
            raise RaamError(
                f"'{path}' tidak bisa dipindah ke trash",
                "perintah `gio` tidak ditemukan di sistem",
                "pasang paket glib (gio) atau hapus permanen lewat Shift+Delete.",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise RaamError(
                f"'{path}' tidak selesai dipindah ke trash",
                "perintah gio tidak merespons dalam 30 detik",
                "coba lagi, atau gunakan hapus permanen bila yakin.",
            ) from exc
        if proc.returncode != 0:
            detail = proc.stderr.decode(errors="replace").strip()
            raise RaamError(
                f"'{path}' gagal dipindah ke trash",
                detail or "gio menolak operasi",
                "cek izin folder, atau hapus permanen bila yakin.",
            )

    def delete_permanent(self, path: str) -> None:
        """Hapus permanen (Shift+Delete; konfirmasi ada di UI).

        Symlink hanya dihapus tautannya, bukan targetnya (§10).
        """
        p = Path(path)
        try:
            if p.is_symlink() or p.is_file():
                p.unlink()
            elif p.is_dir():
                shutil.rmtree(p, ignore_errors=False)
        except OSError as exc:
            raise RaamError(
                f"Gagal menghapus permanen '{path}'",
                f"sistem menolak ({exc.strerror or 'kesalahan OS'})",
                "cek izin akses, atau tutup aplikasi yang memakai berkas itu.",
            ) from exc

    # -- util -----------------------------------------------------------------
    def count_files(self, path: str, max_entries: int = MAX_COUNT_ENTRIES) -> tuple[int, bool]:
        """Hitung berkas rekursif untuk kartu dashboard (§6.7).

        Symlink folder tidak diikuti. Mengembalikan (jumlah, truncated).
        """
        count = 0
        truncated = False
        for _root, _dirs, files in os.walk(path, followlinks=False):
            count += len(files)
            if count >= max_entries:
                truncated = True
                break
        return count, truncated
