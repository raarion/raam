"""Ikon dan logo milik RAAM, supaya tidak bergantung pada tema ikon sistem."""
from pathlib import Path

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

HERE = Path(__file__).resolve().parent
_KINDS = {
    "raam-image-symbolic": ("image/",),
    "raam-audio-symbolic": ("audio/",),
    "raam-video-symbolic": ("video/",),
    "raam-archive-symbolic": ("application/zip", "application/x-tar", "application/gzip",
                              "application/x-compressed-tar", "application/x-7z-compressed",
                              "application/x-xz", "application/vnd.rar"),
    "raam-code-symbolic": ("text/x-", "text/html", "text/css", "application/json", "application/javascript",
                           "application/x-shellscript", "application/x-yaml", "application/toml"),
    "raam-text-symbolic": ("text/", "application/pdf", "application/msword", "application/vnd."),
}


def register_icons():
    Gtk.IconTheme.get_default().append_search_path(str(HERE / "icons"))


def icon_for_type(content_type):
    for name, prefixes in _KINDS.items():
        if content_type and content_type.startswith(prefixes):
            return name
    return "raam-file-symbolic"


def image(name, size=16):
    widget = Gtk.Image.new_from_icon_name(f"raam-{name}-symbolic", Gtk.IconSize.BUTTON)
    widget.set_pixel_size(size)
    return widget


def logo(size):
    """Logo dari SVG; PNG sebagai cadangan jika pemuat SVG tidak ada."""
    for name in ("logo-raam.svg", "logo-raam.png"):
        try:
            return GdkPixbuf.Pixbuf.new_from_file_at_size(str(HERE / name), size, size)
        except GLib.Error:
            continue
    return None


_tinted = {}


def tinted(name, color, size=22):
    """Pixbuf ikon simbolik dalam warna tertentu (untuk daftar)."""
    key = (name, color, size)
    if key not in _tinted:
        info = Gtk.IconTheme.get_default().lookup_icon(name, size, Gtk.IconLookupFlags.FORCE_SIZE)
        rgba = Gdk.RGBA()
        rgba.parse(color)
        _tinted[key] = info.load_symbolic(rgba, None, None, None)[0] if info else None
    return _tinted[key]
