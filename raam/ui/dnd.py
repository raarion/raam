import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from gi.repository import Gdk, Gtk

ACTIONS = Gdk.DragAction.COPY | Gdk.DragAction.MOVE


def drop_mode(items, folder, ctrl, shift):
    """Ctrl = salin, Shift = pindah; tanpa tombol: pindah jika satu perangkat."""
    if ctrl:
        return "copy"
    if shift:
        return "cut"
    try:
        dev = os.stat(folder).st_dev
        return "cut" if all(os.lstat(p).st_dev == dev for p in items) else "copy"
    except OSError:
        return "copy"


class DndMixin:
    def _setup_dnd(self):
        uri = [Gtk.TargetEntry.new("text/uri-list", 0, 0)]
        view = self.file_view
        view.enable_model_drag_source(Gdk.ModifierType.BUTTON1_MASK, uri, ACTIONS)
        view.connect("drag-data-get", self._on_drag_get)
        view.connect("button-press-event", self._hold_selection)
        view.connect("button-release-event", self._release_selection)
        view.connect("drag-begin", lambda *_: setattr(self, "_held", None))
        view.connect("drag-end", lambda *_: view.get_selection().set_select_function(lambda *a: True))
        for widget in (view, self.bookmark_view):
            widget.drag_dest_set(0, uri, ACTIONS)
            widget.connect("drag-motion", self._on_drag_motion)
            widget.connect("drag-drop", self._on_drag_drop)
            widget.connect("drag-data-received", self._on_drag_received)
        self._held = None

    # Tanpa ini, menarik beberapa file sekaligus hanya membawa satu
    def _hold_selection(self, view, event):
        hit = view.get_path_at_pos(int(event.x), int(event.y))
        mods = event.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK)
        sel = view.get_selection()
        if event.button == 1 and hit and not mods and sel.path_is_selected(hit[0]):
            self._held = hit[0]
            sel.set_select_function(lambda *a: False)
        return False

    def _release_selection(self, view, _event):
        sel = view.get_selection()
        sel.set_select_function(lambda *a: True)
        if self._held is not None:  # klik biasa, bukan tarik
            sel.unselect_all()
            sel.select_path(self._held)
            self._held = None
        return False

    def _on_drag_get(self, view, _ctx, data, _info, _time):
        data.set_uris([p.as_uri() for p in self.get_selected_paths()])
        view.stop_emission_by_name("drag-data-get")

    def _drop_folder(self, widget, x, y):
        """(folder tujuan, baris yang disorot)"""
        hit = widget.get_dest_row_at_pos(x, y)
        if widget is self.bookmark_view:
            if not hit:
                return None, None
            return Path(self.bookmarks[hit[0].get_indices()[0]]), hit[0]
        if hit and self.file_store[hit[0]][1]:
            return Path(self.file_store[hit[0]][8]), hit[0]
        return self.current_path, None

    def _on_drag_motion(self, widget, ctx, x, y, time):
        folder, row = self._drop_folder(widget, x, y)
        widget.set_drag_dest_row(row, Gtk.TreeViewDropPosition.INTO_OR_BEFORE)
        Gdk.drag_status(ctx, ctx.get_suggested_action() if folder else 0, time)
        return True

    def _on_drag_drop(self, widget, ctx, _x, _y, time):
        widget.drag_get_data(ctx, Gdk.Atom.intern("text/uri-list", False), time)
        widget.stop_emission_by_name("drag-drop")
        return True

    def _on_drag_received(self, widget, ctx, x, y, data, _info, time):
        widget.stop_emission_by_name("drag-data-received")
        folder, _row = self._drop_folder(widget, x, y)
        items = [Path(unquote(u.path)) for u in map(urlparse, data.get_uris()) if u.scheme == "file"]
        widget.set_drag_dest_row(None, Gtk.TreeViewDropPosition.BEFORE)
        ok = bool(folder and folder.is_dir() and items and folder not in items)
        if ok:
            _w, _x, _y, mods = self.get_window().get_device_position(ctx.get_device())
            mode = drop_mode(items, folder, mods & Gdk.ModifierType.CONTROL_MASK,
                             mods & Gdk.ModifierType.SHIFT_MASK)
            if not ctx.get_actions() & Gdk.DragAction.MOVE:
                mode = "copy"
            self.transfer(items, folder, mode)
        # delete=False: pemindahan dilakukan RAAM sendiri, sumber tidak boleh menghapus
        Gtk.drag_finish(ctx, ok, False, time)
