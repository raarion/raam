"""CredentialManager: token hanya di keyring sistem (RAAM.md §11.2, §14 Fase 2).

Kontrak (gate Fase 2a):
- token TIDAK pernah masuk file konfigurasi, log, atau UI — hanya keyring;
- backend keyring disuntikkan agar testable tanpa keyring nyata (unit test
  memakai MemoryBackend; produksi memakai KeyringBackend);
- `repr`/`str` kelas ini tidak pernah memuat token.
"""

from __future__ import annotations

from typing import Protocol

from raam.core.errors import RaamError
from raam.core.security import mask_token

SERVICE_NAME = "raam"
GITHUB_ACCOUNT = "github"


class CredentialBackend(Protocol):
    """Antarmuka minimal keyring (padanan API paket `keyring`)."""

    def get_password(self, service: str, username: str) -> str | None:
        """Ambil rahasia; None bila tidak ada."""
        ...

    def set_password(self, service: str, username: str, password: str) -> None:
        """Simpan/ubah rahasia."""
        ...

    def delete_password(self, service: str, username: str) -> None:
        """Hapus rahasia (diam bila memang tidak ada)."""
        ...


class MemoryBackend:
    """Backend dalam memori untuk unit test; tidak menulis ke disk."""

    def __init__(self) -> None:
        self._store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self._store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self._store[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self._store.pop((service, username), None)


class KeyringBackend:
    """Backend keyring nyata; modul `keyring` diimpor lazily (opsional)."""

    def __init__(self) -> None:
        try:
            import keyring  # noqa: PLC0415
        except ImportError as exc:
            raise RaamError(
                "Keyring tidak tersedia",
                "paket Python 'keyring' belum terpasang atau tidak punya backend",
                "pasang dengan `pip install keyring` atau paket distro "
                "python3-keyring, lalu jalankan RAAM lagi.",
            ) from exc
        self._kr = keyring

    def get_password(self, service: str, username: str) -> str | None:
        return self._kr.get_password(service, username)

    def set_password(self, service: str, username: str, password: str) -> None:
        self._kr.set_password(service, username, password)

    def delete_password(self, service: str, username: str) -> None:
        try:
            self._kr.delete_password(service, username)
        except Exception:  # noqa: BLE001 - entri memang belum ada
            pass


class CredentialManager:
    """Simpan/ambil/hapus token GitHub lewat keyring (bukan file config).

    Nilai kembalian publik selalu bentuk tersamar (`mask_token`); token penuh
    hanya keluar lewat `get_token()` untuk pemakaian internal (env GH_TOKEN).
    """

    def __init__(
        self,
        backend: CredentialBackend | None = None,
        service: str = SERVICE_NAME,
    ) -> None:
        self._service = service
        self._backend: CredentialBackend | None = backend  # None = keyring lazy

    def _resolve(self) -> CredentialBackend:
        if self._backend is None:
            self._backend = KeyringBackend()
        return self._backend

    # -- API ------------------------------------------------------------------
    def store_token(self, account: str, token: str) -> str:
        """Simpan token di keyring; kembalikan bentuk tersamar untuk UI/log.

        Raises:
            RaamError: token kosong atau keyring tidak siap.
        """
        token = token.strip()
        if not token:
            raise RaamError(
                "Token kosong",
                "tidak ada teks token yang bisa disimpan",
                "tempel token dari github.com/settings/tokens ke kolom token.",
            )
        self._resolve().set_password(self._service, account, token)
        return mask_token(token)

    def get_token(self, account: str) -> str | None:
        """Ambil token penuh — HANYA untuk pemakaian internal (env GH_TOKEN).

        Jangan pernah menampilkan, mencatat, atau menyimpan hasil ini di
        config/log/UI (gate Fase 2a).
        """
        return self._resolve().get_password(self._service, account)

    def has_token(self, account: str) -> bool:
        """True bila token tersimpan di keyring."""
        return self.get_token(account) is not None

    def forget_token(self, account: str) -> bool:
        """Hapus token; True bila memang ada sebelumnya."""
        ada = self.get_token(account) is not None
        self._resolve().delete_password(self._service, account)
        return ada

    def status_line(self, account: str) -> str:
        """Status tersamar aman untuk UI: 'tersimpan (***abcd)' atau 'belum ada'."""
        token = self.get_token(account)
        if token is None:
            return "belum ada token tersimpan"
        return f"tersimpan ({mask_token(token)})"

    def __repr__(self) -> str:
        state = "siap" if self._backend is not None else "lazy"
        return f"CredentialManager(service={self._service!r}, backend={state})"
