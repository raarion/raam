"""Status bar: path aktif, jumlah item, info git (RAAM.md §7.2, §14 Fase 2).

Semua info berupa teks + panah ↑/↓ — status tidak pernah ditandai warna
saja (§9.8). Info git diisi halaman GitHub: branch, ahead/behind, jumlah
perubahan.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk


class StatusBar(Gtk.Box):
    """Satu baris teks status: "path · N item · extra · info-git"."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.get_style_context().add_class("raam-statusbar")
        self._label = Gtk.Label(label="", xalign=0.0)
        self._label.set_ellipsize(3)  # Pango.EllipsizeMode.END
        self.pack_start(self._label, True, True, 0)
        self._path = ""
        self._count = 0
        self._extra = ""
        self._git = ""
        self._render()

    def set_info(self, path: str, count: int, extra: str = "") -> None:
        """Simpan info dasar (path, jumlah, catatan provider) lalu render."""
        self._path = path
        self._count = count
        self._extra = extra
        self._render()

    def set_git_info(self, branch: str, ahead: int, behind: int, dirty: int) -> None:
        """Info git lengkap (§14 Fase 2): branch + ↑a ↓b + jumlah perubahan."""
        self.set_git_text(f"branch {branch} · ↑{ahead} ↓{behind} · {dirty} perubahan")

    def set_git_text(self, teks: str) -> None:
        """Isi info git dari RepoStatus.summary() atau kosongkan dengan ''."""
        self._git = teks
        self._render()

    def clear_git_info(self) -> None:
        """Hapus info git (halaman non-GitHub)."""
        self._git = ""
        self._render()

    def _render(self) -> None:
        teks = f"{self._path}  ·  {self._count} item" if self._path else ""
        if self._extra:
            teks += f"  ·  {self._extra}"
        if self._git:
            teks += f"  ·  {self._git}"
        self._label.set_text(teks)
