"""Plugin pratinjau gambar (kontrak PreviewProvider, §6.3)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gtk

from raam.core.errors import RaamError
from raam.core.plugin import PreviewProvider

MAX_DIMENSION = 1600


class PreviewImage(PreviewProvider):
    """Pratinjau PNG/JPG/SVG/GIF/WebP via GdkPixbuf."""

    kind = "image"
    label_ui = "Pratinjau gambar"

    _MIMES = ("image/png", "image/jpeg", "image/gif", "image/svg+xml", "image/webp")

    def can_handle(self, path: str, mime: str) -> bool:
        return mime in self._MIMES

    def render(self, path: str) -> Gtk.Widget:
        """Gtk.Image berisi pixbuf yang diskalakan aman (maks 1600px)."""
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(path, MAX_DIMENSION, MAX_DIMENSION)
        except Exception as exc:
            raise RaamError(
                f"Gambar '{path}' tidak bisa dipratinjau",
                f"format tidak didukung atau berkas rusak ({exc})",
                "pilih gambar lain, atau buka dengan aplikasi gambar.",
            ) from exc
        image = Gtk.Image()
        image.set_from_pixbuf(pixbuf)
        return image
