"""Tipe kesalahan RAAM dengan pesan manusiawi tiga komponen (kontrak §11.4.f).

Setiap pesan error wajib memuat: (1) apa yang salah, (2) mengapa,
(3) apa yang harus dilakukan user.
"""

from __future__ import annotations


class RaamError(Exception):
    """Kesalahan yang pantas ditampilkan ke user.

    Args:
        what: apa yang salah.
        why: mengapa hal itu terjadi.
        action: langkah yang disarankan untuk user.
    """

    def __init__(self, what: str, why: str, action: str) -> None:
        self.what = what
        self.why = why
        self.action = action
        super().__init__(f"{what} {why} {action}")

    def message(self) -> str:
        """Susun pesan tiga komponen siap tampilkan di dialog."""
        return f"{self.what.rstrip('.')} — {self.why.rstrip('.')} {self.action}"
