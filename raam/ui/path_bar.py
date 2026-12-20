"""Breadcrumb path bar: klik segmen untuk navigasi langsung (§7.3)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk


class PathBar(Gtk.Box):
    """Baris tombol path; tombol "…" menyempitkan ujung kiri bila panjang."""

    def __init__(self, on_navigate) -> None:  # type: ignore[no-untyped-def]
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.get_style_context().add_class("raam-pathbar")
        self._on_navigate = on_navigate
        self._current: str = ""

    def set_path(self, path: str) -> None:
        """Bangun ulang tombol dari path aktif; tombol "…" untuk path panjang."""
        if path == self._current:
            return
        self._current = path
        for child in self.get_children():
            self.remove(child)

        is_abs = path.startswith("/")
        segments = [s for s in path.split("/") if s]
        buttons: list[tuple[str, str]] = []
        acc = "/" if is_abs else ""
        for seg in segments:
            acc = (acc.rstrip("/") + "/" + seg) if acc else seg
            buttons.append((seg, acc))
        if is_abs:
            buttons.insert(0, ("/", "/"))

        shown = buttons
        if len(buttons) > 5:
            self._add_button("…", "")
            shown = buttons[-4:]
        for label, target in shown:
            self._add_button(label, target)
        self.show_all()

    def _add_button(self, label: str, target: str) -> None:
        btn = Gtk.Button(label=label)
        btn.set_relief(Gtk.ReliefStyle.NONE)
        if target:
            btn.connect("clicked", self._on_click, target)
        self.pack_start(btn, False, False, 0)

    def _on_click(self, _btn: Gtk.Button, target: str) -> None:
        if target:
            self._on_navigate(target)
