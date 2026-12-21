"""Antrean draft/staged untuk penyimpanan cloud (RAAM.md §6.5, §9.3, §14 Fase 3).

Inti arsitektur RAAM: perubahan pada penyimpanan remote (GitHub, Google Drive)
TIDAK langsung ditembakkan ke server. Aksi user dicatat sebagai entri
`pending` di sqlite; eksekusi berurutan hanya terjadi saat user menekan
**Sinkron** (SyncDialog -> execute_queue di sync_exec).

Skema tabel `draft_ops` mengikuti §6.5 persis. Transaksi per item:
`mark(running)` -> eksekusi -> `mark(done)` / `mark(failed, error)`. Bila
aplikasi mati mid-sync, entri tertinggal berstatus `running` dipulihkan ke
`pending` oleh `recover_running()` saat aplikasi start (resume after crash,
gate Fase 3a).

Thread-safe: satu koneksi sqlite + lock, WAL mode (pola MetadataCache).
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

OP_UPLOAD = "upload"
OP_DOWNLOAD = "download"
OP_DELETE = "delete"
OP_RENAME = "rename"
OP_MKDIR = "mkdir"
OP_COMMIT = "commit"

STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_FAILED = "failed"

# Penanda jenis entri pada payload (delete/upload/download folder vs berkas).
KIND_DIR = b'{"kind":"dir"}'
KIND_FILE = b'{"kind":"file"}'

STATUS_AKTIF = (STATUS_PENDING, STATUS_RUNNING, STATUS_FAILED)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS draft_ops (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id  TEXT NOT NULL,
    op_type      TEXT NOT NULL,
    src_path     TEXT,
    src_provider TEXT,
    dst_path     TEXT,
    payload      BLOB,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status       TEXT DEFAULT 'pending',
    error        TEXT
)
"""


def payload_kind(payload: bytes | None) -> str:
    """Baca penanda jenis entri dari payload draft ('dir'/'file'; default 'file')."""
    if payload and payload.strip() == KIND_DIR:
        return "dir"
    return "file"


def default_drafts_path() -> Path:
    """Lokasi antrean: $XDG_CONFIG_HOME/raam/drafts.sqlite (selamat dari cache cleaner)."""
    import os

    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "raam" / "drafts.sqlite"


@dataclass(frozen=True)
class DraftOp:
    """Satu operasi tertunda pada provider target (baris tabel draft_ops)."""

    id: int
    provider_id: str
    op_type: str
    src_path: str = ""
    src_provider: str = ""
    dst_path: str = ""
    payload: bytes | None = None
    created_at: str = ""
    status: str = STATUS_PENDING
    error: str | None = None

    def label(self) -> str:
        """Ringkasan satu baris untuk dialog Sinkron (manusiawi, §11.4.f)."""
        nama = {
            OP_UPLOAD: "Unggah",
            OP_DOWNLOAD: "Unduh",
            OP_DELETE: "Hapus",
            OP_RENAME: "Ganti nama",
            OP_MKDIR: "Buat folder",
            OP_COMMIT: "Commit & Push",
        }.get(self.op_type, self.op_type)
        sumber = self.src_path or "(memori)"
        return f"{nama}: {sumber} -> {self.dst_path}"


class DraftQueue:
    """Antrean operasi draft berbasis sqlite; aman dipakai dari thread AsyncRunner."""

    def __init__(self, db_path: Path) -> None:
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        with self._lock, self._conn:
            self._conn.executescript(_SCHEMA)

    # -- tulis --------------------------------------------------------------------
    def enqueue(
        self,
        provider_id: str,
        op_type: str,
        src_path: str = "",
        src_provider: str = "",
        dst_path: str = "",
        payload: bytes | None = None,
    ) -> int:
        """Catat operasi baru berstatus 'pending'; kembalikan id-nya (§6.5 alur 2)."""
        with self._lock, self._conn:
            kursor = self._conn.execute(
                "INSERT INTO draft_ops (provider_id, op_type, src_path, src_provider, "
                "dst_path, payload) VALUES (?, ?, ?, ?, ?, ?)",
                (provider_id, op_type, src_path, src_provider, dst_path, payload),
            )
        return int(kursor.lastrowid or 0)

    def cancel(self, op_id: int) -> bool:
        """Batalkan satu entri (hapus baris, §6.5 alur 3); False bila tak ada."""
        with self._lock, self._conn:
            kursor = self._conn.execute("DELETE FROM draft_ops WHERE id=?", (op_id,))
        return kursor.rowcount > 0

    def cancel_all(self, provider_id: str, statuses: tuple[str, ...] = STATUS_AKTIF) -> int:
        """Batalkan semua entri satu provider (default: pending/running/failed)."""
        placeholder = ",".join("?" for _ in statuses)
        with self._lock, self._conn:
            kursor = self._conn.execute(
                f"DELETE FROM draft_ops WHERE provider_id=? AND status IN ({placeholder})",
                (provider_id, *statuses),
            )
        return kursor.rowcount

    def mark(self, op_id: int, status: str, error: str | None = None) -> None:
        """Ubah status satu entri (transaksi tunggal per item, §16 risiko Fase 3)."""
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE draft_ops SET status=?, error=? WHERE id=?",
                (status, error, op_id),
            )

    def retry(self, op_id: int) -> bool:
        """Kembalikan entri gagal ke 'pending' (§6.5 alur 6); False bila bukan gagal."""
        with self._lock, self._conn:
            kursor = self._conn.execute(
                "UPDATE draft_ops SET status='pending', error=NULL "
                "WHERE id=? AND status='failed'",
                (op_id,),
            )
        return kursor.rowcount > 0

    def retry_failed(self, provider_id: str) -> int:
        """Ulangi semua entri gagal satu provider; kembalikan jumlahnya."""
        with self._lock, self._conn:
            kursor = self._conn.execute(
                "UPDATE draft_ops SET status='pending', error=NULL "
                "WHERE provider_id=? AND status='failed'",
                (provider_id,),
            )
        return kursor.rowcount

    def recover_running(self) -> int:
        """Pulihkan entri 'running' tertinggal crash -> 'pending' (gate 3a: resume)."""
        with self._lock, self._conn:
            kursor = self._conn.execute(
                "UPDATE draft_ops SET status='pending' WHERE status='running'"
            )
        return kursor.rowcount

    def purge_done(self, provider_id: str | None = None) -> int:
        """Hapus riwayat entri 'done' agar tabel tetap ramping."""
        if provider_id is None:
            with self._lock, self._conn:
                kursor = self._conn.execute("DELETE FROM draft_ops WHERE status='done'")
        else:
            with self._lock, self._conn:
                kursor = self._conn.execute(
                    "DELETE FROM draft_ops WHERE status='done' AND provider_id=?",
                    (provider_id,),
                )
        return kursor.rowcount

    # -- baca ----------------------------------------------------------------------
    def get(self, op_id: int) -> DraftOp | None:
        """Ambil satu entri berdasarkan id; None bila tak ada."""
        with self._lock:
            row = self._conn.execute(
                "SELECT id, provider_id, op_type, src_path, src_provider, dst_path, "
                "payload, created_at, status, error FROM draft_ops WHERE id=?",
                (op_id,),
            ).fetchone()
        return self._row_to_op(row)

    def list_ops(
        self,
        provider_id: str | None = None,
        statuses: tuple[str, ...] | None = None,
    ) -> list[DraftOp]:
        """Daftar entri (urut id); filter provider dan/atau status opsional."""
        query = (
            "SELECT id, provider_id, op_type, src_path, src_provider, dst_path, "
            "payload, created_at, status, error FROM draft_ops"
        )
        kondisi: list[str] = []
        params: list[object] = []
        if provider_id is not None:
            kondisi.append("provider_id=?")
            params.append(provider_id)
        if statuses is not None:
            placeholder = ",".join("?" for _ in statuses)
            kondisi.append(f"status IN ({placeholder})")
            params.extend(statuses)
        if kondisi:
            query += " WHERE " + " AND ".join(kondisi)
        query += " ORDER BY id"
        with self._lock:
            rows = self._conn.execute(query, tuple(params)).fetchall()
        return [op for op in map(self._row_to_op, rows) if op is not None]

    def pending(self, provider_id: str | None = None) -> list[DraftOp]:
        """Entri berstatus 'pending' (urut id) — bahan eksekusi berurutan."""
        return self.list_ops(provider_id, statuses=(STATUS_PENDING,))

    def count_pending(self, provider_id: str | None = None) -> int:
        """Jumlah entri pending (badge 'staged' UI, §9.3)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM draft_ops WHERE status=? "
                + ("AND provider_id=?" if provider_id is not None else ""),
                ((STATUS_PENDING, provider_id) if provider_id is not None else (STATUS_PENDING,)),
            ).fetchone()
        return int(row[0]) if row else 0

    def count_failed(self, provider_id: str | None = None) -> int:
        """Jumlah entri gagal (ditampilkan di dialog Sinkron)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM draft_ops WHERE status=? "
                + ("AND provider_id=?" if provider_id is not None else ""),
                ((STATUS_FAILED, provider_id) if provider_id is not None else (STATUS_FAILED,)),
            ).fetchone()
        return int(row[0]) if row else 0

    # -- helper ---------------------------------------------------------------------
    @staticmethod
    def _row_to_op(row: tuple | None) -> DraftOp | None:
        if row is None:
            return None
        return DraftOp(
            id=int(row[0]),
            provider_id=str(row[1]),
            op_type=str(row[2]),
            src_path=str(row[3] or ""),
            src_provider=str(row[4] or ""),
            dst_path=str(row[5] or ""),
            payload=row[6] if isinstance(row[6], bytes) else None,
            created_at=str(row[7] or ""),
            status=str(row[8] or STATUS_PENDING),
            error=row[9],
        )

    def close(self) -> None:
        """Tutup koneksi sqlite."""
        with self._lock:
            self._conn.close()
