"""Sidebar bookmark + quick access (RAAM.md §7.2)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from raam.context import AppContext


class Sidebar(Gtk.Box):
    """Kolom kiri: BOOKMARKS (XDG umum) + QUICK ACCESS (preferensi user)."""

    def __init__(self, ctx: AppContext, on_navigate) -> None:  # type: ignore[no-untyped-def]
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.get_style_context().add_class("raam-sidebar")
        self._on_navigate = on_navigate

        self._label_book = self._section("BOOKMARKS")
        self._book_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._label_quick = self._section("QUICK ACCESS")
        self._quick_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)

        self.pack_start(self._label_book, False, False, 0)
        self.pack_start(self._book_box, False, False, 0)
        self.pack_start(self._label_quick, False, False, 8)
        self.pack_start(self._quick_box, False, False, 0)
        self.populate(ctx)

    def populate(self, ctx: AppContext) -> None:
        """Bangun ulang dari settings.bookmarks (quick) + default (bookmark)."""
        for child in self._book_box.get_children():
            self._book_box.remove(child)
        for child in self._quick_box.get_children():
            self._quick_box.remove(child)

        for path in default_bookmarks():
            self._add_item(self._book_box, path)
        for path in ctx.settings.bookmarks:
            self._add_item(self._quick_box, path)
        self.show_all()

    @staticmethod
    def _section(text: str) -> Gtk.Label:
        label = Gtk.Label(label=text, xalign=0.0)
        label.get_style_context().add_class("raam-card-sub")
        return label

    def _add_item(self, box: Gtk.Box, path: str) -> None:
        btn = Gtk.Button(label=path.rsplit("/", 1)[-1] or path)
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_halign(Gtk.Align.FILL)
        btn.set_tooltip_text(path)
        btn.connect("clicked", self._on_click, path)
        box.pack_start(btn, False, False, 0)

    def _on_click(self, _btn: Gtk.Button, path: str) -> None:
        self._on_navigate(path)


def default_bookmarks() -> list[str]:
    """Bookmark XDG umum yang ada di sistem (honest empty: skip yang absen)."""
    from pathlib import Path

    home = Path.home()
    kandidat = [home, home / "Documents", home / "Downloads", home / "Pictures"]
    return [str(p) for p in kandidat if p.exists()]
