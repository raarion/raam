"""IconView + ListView dengan lazy loading (RAAM.md §14, §11.4.e).

Folder besar (10.000+ file) tetap responsif: entri dimuat per chunk ke model
melalui GLib.idle_add, ikon pixbuf di-cache, dan view di-filter via wrapper.
"""

from __future__ import annotations

from datetime import datetime

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Gtk

from raam.models.file_entry import FileEntry
from raam.resources.icons import icon_pixbuf

CHUNK_SIZE = 200


def _kind_icon(entry: FileEntry, size: int):  # type: ignore[no-untyped-def]
    """Pixbuf ikon entri; cache di icon_pixbuf (key nama+ukuran)."""
    if entry.is_dir:
        return icon_pixbuf("folder", size)
    return icon_pixbuf("text-x-generic", size)


def _format_size(entry: FileEntry) -> str:
    if entry.is_dir:
        return "-"
    size = float(entry.size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return "-"


def _format_time(ts: float) -> str:
    """Epoch -> waktu lokal 'YYYY-MM-DD HH:MM' untuk kolom 'Diubah'."""
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


class FileView(Gtk.Box):
    """Wadah dua mode tampilan: ikon (IconView) dan daftar (TreeView)."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._entries: list[FileEntry] = []
        self._pending: list[FileEntry] = []
        self._loading_source = 0
        self._open_handler = None

        self._list_model = Gtk.ListStore(object, str, str, str, str, str, str, GdkPixbuf.Pixbuf)
        # kolom: 0=FileEntry, 1=nama, 2=path, 3=markup, 4=size, 5=modified,
        #        6=nama, 7=pixbuf (tipe wajib GDK_TYPE_PIXBUF agar
        #        set_pixbuf_column valid -> Gtk-CRITICAL tidak muncul)

        # -- IconView (mode ikon) ------------------------------------------
        self.icon_view = Gtk.IconView(model=self._list_model)
        self.icon_view.set_markup_column(3)
        self.icon_view.set_pixbuf_column(7)
        self.icon_view.set_item_padding(6)
        self.icon_view.set_activate_on_single_click(False)
        self.icon_view.get_style_context().add_class("raam-fileview")

        # -- TreeView (mode daftar) ----------------------------------------
        self.tree_view = Gtk.TreeView(model=self._list_model, headers_visible=True)
        self.tree_view.get_style_context().add_class("raam-fileview")
        renderer_text = Gtk.CellRendererText()
        col_name = Gtk.TreeViewColumn("Nama", renderer_text, text=1)
        col_name.set_expand(True)
        col_size = Gtk.TreeViewColumn("Ukuran", renderer_text, text=4)
        col_mod = Gtk.TreeViewColumn("Diubah", renderer_text, text=5)
        self.tree_view.append_column(col_name)
        self.tree_view.append_column(col_size)
        self.tree_view.append_column(col_mod)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.add(self.tree_view)
        self._scrolled = scrolled

        self.pack_start(scrolled, True, True, 0)
        self.set_view_mode("icon")
        self.icon_view.connect("item-activated", self._on_item_activated)
        self.tree_view.connect("row-activated", self._on_row_activated)

    # -- mode tampilan ---------------------------------------------------------
    def set_view_mode(self, mode: str) -> None:
        """Ganti icon <-> list tanpa membangun ulang model."""
        if mode == self._current_mode():
            return
        child = self._scrolled.get_child()
        if child is not None:
            self._scrolled.remove(child)
        widget = self.icon_view if mode == "icon" else self.tree_view
        self._scrolled.add(widget)
        widget.show_all()

    def _current_mode(self) -> str:
        child = self._scrolled.get_child()
        return "icon" if child is self.icon_view else "list"

    # -- muat data (lazy) ------------------------------------------------------
    def set_entries(self, entries: list[FileEntry]) -> None:
        """Ganti isi; muat chunk pertama langsung, sisanya via idle."""
        self._loading_source += 1  # batalkan chunk lama
        self._entries = entries
        self._list_model.clear()
        self._pending = list(entries)
        if self._pending:
            self._load_next_chunk(self._loading_source)

    def _load_next_chunk(self, source: int) -> None:
        """Appen CHUNK_SIZE entri per tick agar UI tetap hidup."""
        if source != self._loading_source:
            return
        chunk = self._pending[:CHUNK_SIZE]
        self._pending = self._pending[CHUNK_SIZE:]
        for entry in chunk:
            self._append_row(entry)
        if self._pending:
            GLib.idle_add(self._load_next_chunk, source)

    def _append_row(self, entry: FileEntry) -> None:
        name = GLib.markup_escape_text(entry.name)
        markup = f"<b>{name}/</b>" if entry.is_dir else name
        modified = "" if entry.modified is None else _format_time(entry.modified)
        pixbuf = _kind_icon(entry, 32)
        self._list_model.append(
            [
                entry,
                entry.name,
                entry.path,
                markup,
                _format_size(entry),
                modified,
                entry.name,
                pixbuf,
            ]
        )

    # -- sinyal ---------------------------------------------------------------
    def _on_item_activated(self, _view: Gtk.IconView, path: Gtk.TreePath) -> None:
        self._emit_open(path)

    def _on_row_activated(self, _view: Gtk.TreeView, treepath: Gtk.TreePath, _col) -> None:
        self._emit_open(treepath)

    def _emit_open(self, treepath: Gtk.TreePath) -> None:
        entry = self._list_model[treepath][0]
        if self._open_handler is not None:
            self._open_handler(entry)

    def connect_open(self, handler) -> None:  # type: ignore[no-untyped-def]
        """Pemanggil dipasang MainWindow: buka folder/berkas."""
        self._open_handler = handler

    def selected_entries(self) -> list[FileEntry]:
        """Entri terpilih pada mode aktif (untuk context menu)."""
        hasil: list[FileEntry] = []
        if self._current_mode() == "icon":
            for model_path in self.icon_view.get_selected_items():
                hasil.append(self._list_model[model_path][0])
        else:
            sel = self.tree_view.get_selection()
            _model, paths = sel.get_selected_rows()
            for model_path in paths:
                hasil.append(self._list_model[model_path][0])
        return hasil

    def entries(self) -> list[FileEntry]:
        """Semua entri yang sudah dimuat (untuk smoke/test)."""
        return list(self._entries)

    def unselect_all(self) -> None:
        """Bersihkan seleksi."""
        self.icon_view.unselect_all()
        self.tree_view.get_selection().unselect_all()
