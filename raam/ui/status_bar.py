"""Status bar: path aktif, jumlah item, info provider (RAAM.md §7.2)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk


class StatusBar(Gtk.Box):
    """Satu baris teks status; semua info berupa teks (bukan warna saja, §9.8)."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.get_style_context().add_class("raam-statusbar")
        self._label = Gtk.Label(label="", xalign=0.0)
        self._label.set_ellipsize(3)  # Pango.EllipsizeMode.END
        self.pack_start(self._label, True, True, 0)

    def set_info(self, path: str, count: int, extra: str = "") -> None:
        """Tulis "path · N item · extra"."""
        text = f"{path}  ·  {count} item"
        if extra:
            text += f"  ·  {extra}"
        self._label.set_text(text)
