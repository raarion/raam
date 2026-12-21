"""GDriveProvider: penyimpanan Google Drive via rclone (RAAM.md §9, §14 Fase 3).

Strategi §9.1: rclone menangani OAuth, refresh token, dan format operasi;
RAAM hanya mengonsumsi remote yang SUDAH dikonfigurasi user (mis. `gdrive:`)
— RAAM tidak pernah membuat remote sendiri.

Aturan kontrak:
- semua path rclone dibangun lewat `validate_rclone_path()` (anti '..', karakter
  kontrol — gate Fase 3c, §11.2.d);
- operasi tulis (write/delete/rename/mkdir) TIDAK memanggil rclone langsung —
  dicatat ke DraftQueue berstatus 'pending' (§6.5, §9.3) dan dieksekusi
  berurutan saat user menekan Sinkron (execute_queue di raam.core.sync_exec);
- output subprocess yang gagal disanitasi lewat redact_secrets (§11.2.c);
- `rclone size` untuk jumlah berkas kartu dashboard di-cache 24 jam (§6.7);
- operasi jaringan ber-timeout eksplisit 120 detik (§9.2).
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable

from raam.core.draft_queue import (
    KIND_DIR,
    KIND_FILE,
    OP_DELETE,
    OP_MKDIR,
    OP_RENAME,
    OP_UPLOAD,
    DraftQueue,
    payload_kind,
)
from raam.core.errors import RaamError
from raam.core.metadata_cache import MetadataCache
from raam.core.plugin import StorageProvider
from raam.core.security import redact_secrets, safe_env
from raam.core.validators import validate_rclone_path, validate_remote_name
from raam.models.file_entry import EntryKind, FileEntry

TIMEOUT_SECONDS = 120
FILE_COUNT_TTL_HOURS = 24.0  # §6.7: jumlah berkas Drive di-cache 24 jam

RcloneRunner = Callable[..., subprocess.CompletedProcess]

EntryList = list[FileEntry]  # alias: `list` tertutup oleh method list() di kelas
StrList = list[str]  # idem untuk listremotes()


class GDriveProvider(StorageProvider):
    """Provider Google Drive: baca langsung via rclone, tulis lewat draft queue."""

    id = "gdrive"
    label = "Google Drive"
    icon_name = "raam-gdrive"

    def __init__(
        self,
        runner: RcloneRunner = subprocess.run,
        queue: DraftQueue | None = None,
        remote: str = "gdrive",
    ) -> None:
        self._runner = runner
        self._queue = queue
        self._remote = validate_remote_name(remote)

    # -- konfigurasi remote ------------------------------------------------------
    @property
    def remote(self) -> str:
        """Nama remote rclone yang dipakai (mis. 'gdrive')."""
        return self._remote

    @property
    def queue(self) -> DraftQueue | None:
        """Antrean draft milik provider (dipakai dialog Sinkron/Salin ke)."""
        return self._queue

    def set_remote(self, name: str) -> str:
        """Ganti remote aktif (dialog Setup); nama divalidasi dulu."""
        self._remote = validate_remote_name(name)
        return self._remote

    def capabilities(self) -> set[str]:
        """Tulis tersedia, tetapi selalu lewat draft (kontrak §9.3)."""
        return {"read", "write", "delete", "rename", "mkdir", "draft"}

    # -- infrastruktur subprocess --------------------------------------------------
    def _run_rclone(
        self,
        argv: list[str],
        binary: bool = False,
        timeout: int = TIMEOUT_SECONDS,
        input_data: bytes | None = None,
    ) -> str | bytes:
        """Jalankan `rclone <argv>` (shell=False, timeout §9.2); gagal -> RaamError."""
        try:
            proc = self._runner(
                ["rclone", *argv],
                capture_output=True,
                shell=False,
                timeout=timeout,
                check=False,
                env=safe_env(),
                input=input_data,
            )
        except FileNotFoundError as exc:
            raise RaamError(
                "Perintah 'rclone' tidak ditemukan",
                "rclone belum terpasang di sistem",
                "pasang rclone (mis. `sudo apt install rclone`) lalu siapkan remote "
                "lewat menu Drive -> Setup Remote.",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise RaamError(
                "Perintah rclone tidak merespons",
                f"operasi tidak selesai dalam {timeout} detik",
                "periksa koneksi internet, lalu coba lagi; berkas besar bisa perlu waktu.",
            ) from exc
        if proc.returncode != 0:
            gabungan = (
                proc.stderr.decode("utf-8", errors="replace")
                + "\n"
                + proc.stdout.decode("utf-8", errors="replace")
            )
            detail = redact_secrets(gabungan.strip())
            raise RaamError(
                "Perintah rclone gagal",
                detail or f"rclone keluar dengan kode {proc.returncode}",
                "periksa remote (`rclone listremotes`) dan koneksi internet, lalu coba lagi.",
            )
        return proc.stdout if binary else proc.stdout.decode("utf-8", errors="replace")

    def _target(self, path: str) -> str:
        """Path rclone aman 'remote:path' — satu pintu validasi (gate 3c)."""
        return validate_rclone_path(self._remote, path)

    @staticmethod
    def _join(path: str, name: str) -> str:
        """Gabung path relatif drive + nama anak (tanpa slash ganda)."""
        return f"{path}/{name}" if path else name

    @staticmethod
    def _split(path: str) -> tuple[str, str]:
        """Pecah jadi (induk, nama); induk akar = ''. Path sudah ternormalisasi."""
        if "/" in path:
            induk, nama = path.rsplit("/", 1)
            return induk, nama
        return "", path

    # -- StorageProvider: baca langsung ----------------------------------------------
    def list(self, path: str, show_hidden: bool = False) -> EntryList:
        """Daftar isi folder drive (`rclone lsjson <remote>:<path> --max-depth 1`)."""
        target = self._target(path)
        out = self._run_rclone(["lsjson", target, "--max-depth", "1"])
        assert isinstance(out, str)
        data = json.loads(out) if out.strip() else []
        entries: list[FileEntry] = []
        for item in data:
            nama = str(item.get("Name", ""))
            if not nama or nama.startswith("."):
                if not show_hidden or not nama:
                    continue
            jenis = EntryKind.DIRECTORY if item.get("IsDir") else EntryKind.FILE
            entries.append(
                FileEntry(
                    name=nama,
                    path=self._join(path.strip("/"), nama),
                    kind=jenis,
                    size=int(item.get("Size") or 0),
                    mime=str(item.get("MimeType") or "") or None,
                    hidden=nama.startswith("."),
                )
            )
        entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
        return entries

    def read(self, path: str) -> bytes:
        """Baca isi berkas drive (`rclone cat`)."""
        if not path.strip():
            raise RaamError(
                f"'{self._remote}:' tidak bisa dibaca",
                "itu adalah akar remote, bukan berkas",
                "masuk folder lewat kartu Google Drive, lalu pilih berkasnya.",
            )
        target = self._target(path)
        out = self._run_rclone(["cat", target], binary=True)
        assert isinstance(out, bytes)
        return out

    def stat(self, path: str) -> FileEntry:
        """Metadata satu entri drive (lsjson folder induk + cari nama)."""
        if not path.strip():
            raise RaamError(
                f"'{self._remote}:' tidak punya metadata terpisah",
                "stat memerlukan path berkas/folder di dalam remote",
                "masuk folder dulu, lalu pilih entri tertentu.",
            )
        induk, nama = self._split(path.strip("/"))
        out = self._run_rclone(["lsjson", self._target(induk), "--max-depth", "1"])
        assert isinstance(out, str)
        for item in json.loads(out) if out.strip() else []:
            if str(item.get("Name", "")) == nama:
                jenis = EntryKind.DIRECTORY if item.get("IsDir") else EntryKind.FILE
                return FileEntry(
                    name=nama,
                    path=self._join(induk, nama),
                    kind=jenis,
                    size=int(item.get("Size") or 0),
                    mime=str(item.get("MimeType") or "") or None,
                    hidden=nama.startswith("."),
                )
        raise RaamError(
            f"'{path}' tidak ditemukan di Drive",
            f"entri tidak ada pada {self._remote}:{induk or ''}",
            "muat ulang halaman Drive, atau periksa ejaan path.",
        )

    # -- StorageProvider: tulis selalu lewat draft (§6.5, §9.3) ------------------------
    def _enqueue(
        self,
        op_type: str,
        src_path: str = "",
        src_provider: str = "",
        dst_path: str = "",
        payload: bytes | None = None,
    ) -> int:
        if self._queue is None:
            raise RaamError(
                "Antrean draft belum siap",
                "GDriveProvider belum terhubung ke DraftQueue",
                "jalankan ulang RAAM; bila berulang, laporkan sebagai bug.",
            )
        return self._queue.enqueue(
            self.id,
            op_type,
            src_path=src_path,
            src_provider=src_provider,
            dst_path=dst_path,
            payload=payload,
        )

    def write(self, path: str, data: bytes) -> None:
        """Antrekan unggah isi berkas (mis. simpan editor); payload = isi berkas."""
        self._target(path)  # validasi cepat sebelum masuk antrean
        self._enqueue(OP_UPLOAD, dst_path=path, payload=data)

    def delete(self, path: str, is_dir: bool = False) -> None:
        """Antrekan hapus berkas/folder drive (`deletefile`/`purge` saat eksekusi)."""
        self._target(path)
        payload = KIND_DIR if is_dir else KIND_FILE
        self._enqueue(OP_DELETE, dst_path=path, payload=payload)

    def rename(self, src: str, dst: str) -> None:
        """Antrekan ganti nama/mindah di dalam remote (`moveto` saat eksekusi)."""
        self._target(src)
        self._target(dst)
        self._enqueue(OP_RENAME, src_path=src, src_provider=self.id, dst_path=dst)

    def mkdir(self, path: str) -> None:
        """Antrekan buat folder (`rclone mkdir` saat eksekusi)."""
        self._target(path)
        self._enqueue(OP_MKDIR, dst_path=path)

    # -- operasi eksekusi antrean (dipakai sync_exec, BUKAN langsung dari UI) ----------
    def upload_bytes(self, path: str, data: bytes) -> None:
        """Unggah isi memori ke drive (`rclone rcat`, stdin)."""
        self._run_rclone(["rcat", self._target(path)], input_data=data)

    def upload_from(self, src_local: str, path: str, is_dir: bool = False) -> None:
        """Unggah berkas/folder lokal ke drive (`copyto`/`copy`)."""
        perintah = "copy" if is_dir else "copyto"
        self._run_rclone([perintah, str(src_local), self._target(path)])

    def download_to(self, path: str, dst_local: str, is_dir: bool = False) -> None:
        """Unduh berkas/folder drive ke lokal (`copyto`/`copy`)."""
        perintah = "copy" if is_dir else "copyto"
        self._run_rclone([perintah, self._target(path), str(dst_local)])

    def delete_remote(self, path: str, is_dir: bool = False) -> None:
        """Hapus langsung saat eksekusi antrean (`deletefile`/`purge`)."""
        perintah = "purge" if is_dir else "deletefile"
        self._run_rclone([perintah, self._target(path)])

    def rename_remote(self, src: str, dst: str) -> None:
        """Ganti nama langsung saat eksekusi antrean (`moveto`)."""
        self._run_rclone(["moveto", self._target(src), self._target(dst)])

    def mkdir_remote(self, path: str) -> None:
        """Buat folder langsung saat eksekusi antrean (`mkdir`)."""
        self._run_rclone(["mkdir", self._target(path)])

    # -- info remote -------------------------------------------------------------------
    def listremotes(self) -> StrList:
        """Daftar remote terkonfigurasi (`rclone listremotes`, tanpa ':')."""
        out = self._run_rclone(["listremotes"], timeout=10)
        assert isinstance(out, str)
        return [line.strip().rstrip(":") for line in out.splitlines() if line.strip()]

    def remote_configured(self) -> bool:
        """True bila remote aktif ada di `rclone listremotes` (§9.1)."""
        return self._remote in self.listremotes()

    def size_info(self, path: str = "") -> dict[str, int]:
        """`rclone size --json`: {'count': N, 'bytes': M} untuk kartu dashboard."""
        out = self._run_rclone(["size", self._target(path), "--json"])
        assert isinstance(out, str)
        data = json.loads(out) if out.strip() else {}
        return {"count": int(data.get("count", 0) or 0), "bytes": int(data.get("bytes", 0) or 0)}

    def file_count_cached(
        self, cache: MetadataCache, ttl_hours: float = FILE_COUNT_TTL_HOURS
    ) -> tuple[int, bool]:
        """Jumlah berkas drive dengan cache 24 jam (§6.7); (jumlah, truncated)."""
        kunci = f"file_count:{self._remote}:"
        cached = cache.get_with_age("gdrive", kunci)
        if cached is not None and cached[1] < ttl_hours * 3600:
            try:
                count, truncated = json.loads(cached[0])
                return int(count), bool(truncated)
            except (ValueError, TypeError):
                pass
        jumlah = self.size_info()["count"]
        cache.set_file_count("gdrive", f"{self._remote}:", jumlah, False)
        return jumlah, False

    def is_dir(self, path: str) -> bool:
        """True bila path menunjuk folder (untuk delete via UI)."""
        return self.stat(path).is_dir

    # -- integrasi status bar & antrean -------------------------------------------------
    def status_extra(self, path: str = "") -> str:
        """Teks antrean untuk status bar (§9.3: badge staged berupa teks jujur)."""
        pending = self._queue.count_pending(self.id) if self._queue else 0
        failed = self._queue.count_failed(self.id) if self._queue else 0
        if pending == 0 and failed == 0:
            return ""
        bagian: list[str] = []
        if pending:
            bagian.append(f"{pending} draft tertunda")
        if failed:
            bagian.append(f"{failed} gagal")
        return " · ".join(bagian) + " — tekan Sinkron untuk eksekusi"


__all__ = ["GDriveProvider", "payload_kind"]
