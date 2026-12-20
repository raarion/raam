"""Cache metadata sqlite untuk kartu dashboard (RAAM.md §6.7, §14 Fase 1).

KV generik per provider + pembantu khusus jumlah berkas ("≈ N berkas
(perkiraan)"). Thread-safe: satu koneksi dengan lock, WAL mode.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cache_kv (
    provider_id TEXT NOT NULL,
    key         TEXT NOT NULL,
    value       TEXT,
    updated_at  REAL NOT NULL,
    PRIMARY KEY (provider_id, key)
)
"""


class MetadataCache:
    """Cache KV berbasis sqlite; aman dipakai dari thread AsyncRunner."""

    def __init__(self, db_path: Path) -> None:
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        with self._lock, self._conn:
            self._conn.executescript(_SCHEMA)

    def get(self, provider_id: str, key: str) -> str | None:
        """Ambil nilai cache; None bila tidak ada."""
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM cache_kv WHERE provider_id=? AND key=?",
                (provider_id, key),
            ).fetchone()
        return row[0] if row else None

    def set(self, provider_id: str, key: str, value: str) -> None:
        """Simpan nilai (upsert) beserta waktu tulis."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO cache_kv (provider_id, key, value, updated_at) "
                "VALUES (?, ?, ?, ?) ON CONFLICT (provider_id, key) "
                "DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (provider_id, key, value, time.time()),
            )

    def get_with_age(self, provider_id: str, key: str) -> tuple[str, float] | None:
        """Ambil (nilai, umur_detik) atau None."""
        with self._lock:
            row = self._conn.execute(
                "SELECT value, updated_at FROM cache_kv WHERE provider_id=? AND key=?",
                (provider_id, key),
            ).fetchone()
        if not row:
            return None
        return row[0], max(0.0, time.time() - row[1])

    def set_file_count(self, provider_id: str, root: str, count: int, truncated: bool) -> None:
        """Simpan jumlah berkas (dipakai kartu dashboard, §6.7)."""
        self.set(provider_id, f"file_count:{root}", json.dumps([count, truncated]))

    def get_file_count(self, provider_id: str, root: str) -> tuple[int, bool] | None:
        """Ambil (jumlah, truncated) atau None bila tidak ada."""
        raw = self.get(provider_id, f"file_count:{root}")
        if raw is None:
            return None
        try:
            count, truncated = json.loads(raw)
        except (ValueError, TypeError):
            return None
        return int(count), bool(truncated)

    def close(self) -> None:
        """Tutup koneksi sqlite."""
        with self._lock:
            self._conn.close()
