"""Aplikasi GTK RAAM (RAAM.md §14 Fase 1).

RaamApplication memuat CSS token, merakit AppContext, lalu menampilkan
MainWindow. Entry point: python -m raam.
"""

from __future__ import annotations

import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, Gtk  # noqa: E402

from raam import __version__  # noqa: E402
from raam.context import AppContext, build_context  # noqa: E402
from raam.resources.styles import apply_css  # noqa: E402
from raam.window import MainWindow  # noqa: E402

APP_ID = "io.github.raarion.RAAM"


class RaamApplication(Gtk.Application):
    """Gtk.Application RAAM dengan shortcut dasar §7.4."""

    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.ctx: AppContext | None = None
        self.window: MainWindow | None = None

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        self._install_accels()

    def do_activate(self) -> None:
        apply_css()
        self.ctx = build_context()
        self.window = MainWindow(self.ctx, application=self)
        self.window.set_default_size(
            self.ctx.settings.window_width, self.ctx.settings.window_height
        )
        self.add_window(self.window)
        self.window.show_all()
        self.window.refresh_dashboard_counts()
        self.window.check_tools_async()  # deteksi git/gh versi minimal (Fase 2)
        self.window.check_drive_async()  # deteksi rclone >= 1.60 (Fase 3)

    def _install_accels(self) -> None:
        accels: dict[str, list[str]] = {
            "win.toggle-hidden": ["<Primary>h"],
            "win.refresh": ["<Primary>r"],
            "win.view-icon": ["<Primary>1"],
            "win.view-list": ["<Primary>2"],
            "win.focus-location": ["<Primary>l"],
            "win.rename": ["F2"],
            "win.trash-selected": ["Delete"],
            "win.delete-selected": ["<Shift>Delete"],
            "win.new-folder": ["<Primary>n"],
            "win.save-editor": ["<Primary>s"],
            "win.close-tab": ["<Primary>w"],
        }
        for action, keys in accels.items():
            self.set_accels_for_action(action, keys)


def main() -> int:
    """Jalankan aplikasi; tanpa display -> pesan manusiawi, bukan traceback."""
    try:
        app = RaamApplication()
        return app.run(sys.argv)
    except Exception as exc:  # pragma: no cover - jalur tanpa GTK/display
        print(f"RAAM {__version__} gagal dijalankan: {exc}", file=sys.stderr)
        print(
            "Lingkungan GUI tidak tersedia. Jalankan di desktop GNOME/X11, "
            "atau uji via: xvfb-run python scripts/raam-smoke-gui.py",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
