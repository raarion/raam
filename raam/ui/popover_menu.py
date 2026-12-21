"""Context menu klik kanan: Gtk.PopoverMenu dari Gio.Menu (§7.3, KONTRAK §7)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, Gtk


class ContextMenuController:
    """Pasang handler klik kanan pada widget dan tampilkan PopoverMenu."""

    def __init__(self, owner_window: Gtk.Window, widget: Gtk.Widget, on_action) -> None:
        self._window = owner_window
        self._widget = widget
        self._on_action = on_action
        widget.connect("button-press-event", self._on_button_press)

    def _menu_model(self) -> Gio.Menu:
        menu = Gio.Menu()
        section_open = Gio.Menu()
        section_open.append("Buka", "win.open-selected")
        section_open.append("Pratinjau", "win.preview-selected")
        section_open.append("Edit", "win.edit-selected")
        menu.append_section(None, section_open)

        section_ops = Gio.Menu()
        section_ops.append("Ganti Nama", "win.rename")
        section_ops.append("Salin ke…", "win.copy-to")
        section_ops.append("Pindah ke Trash", "win.trash-selected")
        section_ops.append("Hapus Permanen", "win.delete-selected")
        menu.append_section(None, section_ops)

        section_nav = Gio.Menu()
        section_nav.append("Folder Baru", "win.new-folder")
        section_nav.append("Refresh", "win.refresh")
        menu.append_section(None, section_nav)
        return menu

    def _on_button_press(self, _widget: Gtk.Widget, event: Gdk.EventButton) -> bool:
        if event.button != Gdk.BUTTON_SECONDARY:
            return False
        self.popup_at(event.x, event.y)
        return True

    def popup_at(self, x: float, y: float) -> None:
        """Tampilkan menu pada koordinat widget (event.x/event.y)."""
        popover = Gtk.PopoverMenu.new_from_model(self._menu_model())
        popover.set_transitions_enabled(False)  # hindari Gtk-CRITICAL gtk_render_frame_gap
        popover.set_relative_to(self._widget)
        rect = Gdk.Rectangle()
        rect.x = int(x)
        rect.y = int(y)
        rect.width = 1
        rect.height = 1
        popover.set_pointing_to(rect)
        popover.set_position(Gtk.PositionType.BOTTOM)
        popover.popup()
