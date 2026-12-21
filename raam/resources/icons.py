"""Ikon SVG bawaan di resources/icons + fallback tema Adwaita.

Cache pixbuf per (nama, ukuran) sesuai kontrak performa §11.4.e.
"""

from __future__ import annotations

from pathlib import Path

_ICONS_DIR = Path(__file__).parent / "icons"
_pixbuf_cache: dict[tuple[str, int], object] = {}

ICON_MAP = {
    "local": "local.svg",
    "github": "raam-github.svg",
    "gdrive": "raam-gdrive.svg",
}


def icon_pixbuf(name: str, size: int):  # type: ignore[no-untyped-def]
    """Ambil pixbuf SVG bawaan; kalau gagal -> pixbuf ikon tema; None bila kosong."""
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, Gtk

    key = (name, size)
    cached = _pixbuf_cache.get(key)
    if cached is not None:
        return cached
    pixbuf = None
    filename = ICON_MAP.get(name)
    if filename:
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(str(_ICONS_DIR / filename), size, size)
        except Exception:
            pixbuf = None
    if pixbuf is None:
        try:
            pixbuf = Gtk.IconTheme.get_default().load_icon(name, size, 0)
        except Exception:
            pixbuf = None
    if pixbuf is not None:
        _pixbuf_cache[key] = pixbuf
    return pixbuf
