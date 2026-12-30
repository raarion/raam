"""Panel bawah dari plugin. Widget dibuat saat dibuka dan dimusnahkan saat ditutup.

Kontrak widget (semua opsional): follow(path), busy() -> bool, close(), focus_panel() -> True.
"""
from gi.repository import Gtk

from ..i18n import tr


class PanelMixin:
    def _build_panels(self):
        self.panel_widget = self.panel_info = None
        root = self.views.get_parent()
        position = root.get_children().index(self.views)
        root.remove(self.views)
        self.panel_paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        self.panel_paned.pack1(self.views, True, False)
        root.pack_start(self.panel_paned, True, True, 0)
        root.reorder_child(self.panel_paned, position)
        self.panel_paned.show()
        self.path_entry.connect("changed", lambda *_: self._panel_call("follow", self.current_path))
        self.connect("destroy", lambda *_: self._panel_call("close"))

    def _panel_call(self, name, *args):
        method = getattr(self.panel_widget, name, None)
        return method(*args) if method else None

    def _on_panel_key(self, _window, event):
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        for panel in self.plugins.panels:
            key, mask = Gtk.accelerator_parse(panel.accel)
            if event.keyval == key and mods == mask:
                self.toggle_panel(panel)
                return True
        focus = self.get_focus()
        if focus and self.panel_widget and focus.is_ancestor(self.panel_widget):
            self.propagate_key_event(event)  # pintasan jendela tidak boleh merebut tombol panel
            return True
        return False

    def confirm_panel_close(self):
        if not self._panel_call("busy"):
            return True
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.OK_CANCEL,
                                   text=tr('Masih ada perintah berjalan di panel. Hentikan?'))
        answer = dialog.run()
        dialog.destroy()
        return answer == Gtk.ResponseType.OK

    def close_panel(self):
        if self.panel_widget:
            self._panel_call("close")
            self.panel_widget.destroy()
            self.panel_widget = self.panel_info = None

    def toggle_panel(self, panel):
        if self.panel_info is panel:
            if self.confirm_panel_close():
                self.close_panel()
            return
        if not self.confirm_panel_close():
            return
        self.close_panel()
        try:
            widget = panel.factory(self)
        except Exception as exc:  # plugin rusak tidak boleh menjatuhkan aplikasi
            self._error(f"{panel.title}: {exc}")
            return
        self.panel_widget, self.panel_info = widget, panel
        self.panel_paned.pack2(widget, False, False)
        widget.show_all()
        height = self.panel_paned.get_allocated_height()
        self.panel_paned.set_position(max(height - 260, 160))
        self._panel_call("follow", self.current_path)
        if not self._panel_call("focus_panel"):
            widget.child_focus(Gtk.DirectionType.TAB_FORWARD)
