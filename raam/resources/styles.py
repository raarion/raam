"""Pemuat CSS token kontrak desain (KONTRAK-DESAIN §1) dan helper ikon SVG."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from raam.resources.icons import icon_pixbuf  # noqa: F401  (re-export)

if TYPE_CHECKING:  # pragma: no cover
    from gi.repository import Gdk

_CSS_FILE = Path(__file__).parent / "ui" / "raam.css"
_applied = False


def apply_css() -> None:
    """Muat raam.css sekali untuk seluruh aplikasi."""
    global _applied
    if _applied:
        return
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk

    provider = Gtk.CssProvider()
    provider.load_from_path(str(_CSS_FILE))
    screen: Gdk.Screen | None = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
    _applied = True
