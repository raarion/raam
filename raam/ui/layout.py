from ..i18n import tr
import threading
from pathlib import Path

from . import brand
from gi.repository import Gtk, Pango

from ..core.config import HOME
from .theme import PALETTES


class LayoutMixin:
    def _build_ui(self):
        # HeaderBar
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title("MiniFM")
        header.set_custom_title(Gtk.Box())
        header.get_style_context().add_class("minifm-header")
        self.set_titlebar(header)

        nav_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.btn_back = Gtk.Button.new_from_icon_name("raam-back-symbolic", Gtk.IconSize.BUTTON)
        self.btn_fwd = Gtk.Button.new_from_icon_name("raam-forward-symbolic", Gtk.IconSize.BUTTON)
        self.btn_up = Gtk.Button.new_from_icon_name("raam-up-symbolic", Gtk.IconSize.BUTTON)
        self.btn_home = Gtk.Button.new_from_icon_name("raam-home-symbolic", Gtk.IconSize.BUTTON)
        for b in (self.btn_back, self.btn_fwd, self.btn_up, self.btn_home):
            nav_box.add(b)
        header.pack_start(nav_box)

        self.btn_back.set_tooltip_text(tr('Mundur (Alt+Kiri)'))
        self.btn_fwd.set_tooltip_text(tr('Maju (Alt+Kanan)'))
        self.btn_up.set_tooltip_text(tr('Naik satu folder'))
        self.btn_home.set_tooltip_text("Home")
        self.path_entry = Gtk.Entry()
        self.path_entry.set_width_chars(12)
        self.path_entry.get_style_context().add_class("path-entry")
        self.path_entry.set_hexpand(True)
        header.pack_start(self.path_entry)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(tr('Filter nama...'))
        self.search_entry.set_width_chars(14)
        self.search_entry.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, "raam-search-symbolic")
        header.pack_end(self.search_entry)

        self.btn_hidden = Gtk.ToggleButton()
        self.btn_hidden.set_image(
            Gtk.Image.new_from_icon_name("raam-hidden-symbolic", Gtk.IconSize.BUTTON)
        )
        self.btn_hidden.set_tooltip_text(tr('Tampilkan file tersembunyi (Ctrl+H)'))
        header.pack_end(self.btn_hidden)

        self.btn_inspector = Gtk.ToggleButton()
        self.btn_inspector.set_image(Gtk.Image.new_from_icon_name("raam-panel-symbolic", Gtk.IconSize.BUTTON))
        self.btn_inspector.set_tooltip_text(tr('Tampilkan panel pratinjau'))
        self.btn_inspector.set_active(True)
        header.pack_end(self.btn_inspector)

        self.btn_refresh = Gtk.Button.new_from_icon_name("raam-refresh-symbolic", Gtk.IconSize.BUTTON)
        header.pack_end(self.btn_refresh)

        btn_theme = Gtk.Button.new_from_icon_name("raam-theme-symbolic", Gtk.IconSize.BUTTON)
        btn_theme.set_tooltip_text(tr('Ganti tema terang/gelap'))
        btn_theme.connect("clicked", self._toggle_theme)
        header.pack_end(btn_theme)

        # Root vertical box
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(root)

        # Main Paned: Sidebar | (File List | Inspector)
        self.outer_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        root.pack_start(self.outer_paned, True, True, 0)

        # Sidebar
        side_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        side_box.set_size_request(195, -1)
        side_box.get_style_context().add_class("sidebar-pane")

        places = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=8)
        for icon, text, action in (("home", "Dashboard", lambda: self.show_view("dashboard")),
                                   ("disk", tr('File sistem'), lambda: self.navigate(HOME)),
                                   ("github", "GitHub", lambda: self.show_repos()),
                                   ("drive", "Google Drive", lambda: self.open_drive())):
            button = Gtk.Button()
            button.get_style_context().add_class("nav")
            row = Gtk.Box(spacing=10)
            row.add(brand.image(icon, 16))
            row.add(Gtk.Label(label=text, xalign=0))
            button.add(row)
            button.connect("clicked", lambda _b, a=action: a())
            places.add(button)
        side_box.pack_start(places, False, False, 0)

        lbl_bm = Gtk.Label(label=tr('Tempat'), xalign=0)
        lbl_bm.get_style_context().add_class("section-label")
        lbl_bm.set_margin_top(10)
        lbl_bm.set_margin_start(12)
        side_box.pack_start(lbl_bm, False, False, 0)

        self.bookmark_store = Gtk.ListStore(str, str)  # label, path
        self.bookmark_view = Gtk.TreeView(model=self.bookmark_store)
        self.bookmark_view.set_headers_visible(False)
        r_icon = Gtk.CellRendererPixbuf()
        r_text = Gtk.CellRendererText()
        r_text.set_property("ellipsize", Pango.EllipsizeMode.END)
        col_bm = Gtk.TreeViewColumn("Bookmark")
        col_bm.pack_start(r_icon, False)
        col_bm.pack_start(r_text, True)
        col_bm.set_cell_data_func(r_icon, self._paint_icon)
        col_bm.add_attribute(r_text, "text", 1)
        self.bookmark_view.append_column(col_bm)

        bm_scroll = Gtk.ScrolledWindow()
        bm_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        bm_scroll.add(self.bookmark_view)
        side_box.pack_start(bm_scroll, True, True, 0)

        bm_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bm_btns.set_margin_start(10)
        bm_btns.set_margin_end(10)
        bm_btns.set_margin_bottom(10)
        self.btn_add_bm = Gtk.Button(label=tr('Sematkan'))
        self.btn_del_bm = Gtk.Button(label=tr('Hapus'))
        for button in (self.btn_add_bm, self.btn_del_bm):
            button.get_style_context().add_class("chip")
        bm_btns.pack_start(self.btn_add_bm, True, True, 0)
        bm_btns.pack_start(self.btn_del_bm, True, True, 0)
        side_box.pack_start(bm_btns, False, False, 0)

        self.outer_paned.pack1(side_box, False, False)

        # Inner Paned: File list | Inspector
        self.inner_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.outer_paned.pack2(self.inner_paned, True, False)

        # File store: icon_name, is_dir, name, size_str, size_raw, date_str, date_raw, type_str, path_str
        self.file_store = Gtk.ListStore(str, bool, str, str, float, str, float, str, str)
        self.file_view = Gtk.TreeView(model=self.file_store)
        self.file_view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)

        self._add_file_columns()

        file_scroll = Gtk.ScrolledWindow()
        file_scroll.add(self.file_view)
        overlay = Gtk.Overlay()
        overlay.add(file_scroll)
        self.empty_label = Gtk.Label()
        self.empty_label.get_style_context().add_class("empty-state")
        self.empty_label.set_no_show_all(True)
        overlay.add_overlay(self.empty_label)
        overlay.set_overlay_pass_through(self.empty_label, True)
        self.inner_paned.pack1(overlay, True, False)

        # Inspector (Preview + Editor)
        self.inspector_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.inspector_box.set_size_request(300, -1)
        self.inspector_box.get_style_context().add_class("inspector-pane")

        insp_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        insp_top.set_margin_top(8)
        insp_top.set_margin_start(10)
        insp_top.set_margin_end(10)
        insp_top.set_margin_bottom(6)
        self.insp_title = Gtk.Label(label=tr('Tidak ada file dipilih'), xalign=0)
        self.insp_title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.insp_title.set_attributes(self._bold_attrs())
        insp_top.pack_start(self.insp_title, True, True, 0)

        self.btn_save_edit = Gtk.Button(label=tr('Simpan'))
        self.btn_save_edit.get_style_context().add_class("primary")
        self.btn_save_edit.set_sensitive(False)
        insp_top.pack_end(self.btn_save_edit, False, False, 0)
        self.inspector_box.pack_start(insp_top, False, False, 0)

        self.insp_notebook = Gtk.Notebook()
        self.inspector_box.pack_start(self.insp_notebook, True, True, 0)

        # Tab 1: Preview
        preview_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        preview_container.set_margin_start(8)
        preview_container.set_margin_end(8)
        preview_container.set_margin_top(8)
        preview_container.set_margin_bottom(8)

        self.preview_meta = Gtk.Label(label="", xalign=0)
        self.preview_meta.set_line_wrap(True)
        self.preview_meta.get_style_context().add_class("meta-caption")
        preview_container.pack_start(self.preview_meta, False, False, 0)

        self.preview_stack = Gtk.Stack()
        self.preview_stack.set_transition_type(Gtk.StackTransitionType.NONE)

        # Image preview
        self.preview_image = Gtk.Image()
        img_scroll = Gtk.ScrolledWindow()
        img_scroll.add(self.preview_image)
        self.preview_stack.add_named(img_scroll, "image")
        self.preview_text_margin = 10

        # Text/archive/hex preview
        self.preview_buf = Gtk.TextBuffer()
        self.preview_text = Gtk.TextView(buffer=self.preview_buf)
        self.preview_text.set_editable(False)
        self.preview_text.set_left_margin(10)
        self.preview_text.set_top_margin(10)
        self.preview_text.set_cursor_visible(False)
        self.preview_text.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.preview_text.get_style_context().add_class("mono-view")
        txt_scroll = Gtk.ScrolledWindow()
        txt_scroll.add(self.preview_text)
        self.preview_stack.add_named(txt_scroll, "text")

        # Fallback info
        self.preview_fallback = Gtk.Label(label=tr('Pilih file untuk melihat pratinjau.'), xalign=0.5)
        self.preview_fallback.set_line_wrap(True)
        self.preview_stack.add_named(self.preview_fallback, "info")

        preview_container.pack_start(self.preview_stack, True, True, 0)
        self.insp_notebook.append_page(preview_container, Gtk.Label(label="Preview"))

        # Tab 2: Lightweight Text Editor
        editor_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        editor_container.set_margin_start(8)
        editor_container.set_margin_end(8)
        editor_container.set_margin_top(8)
        editor_container.set_margin_bottom(8)

        self.editor_buf = Gtk.TextBuffer()
        self.editor_view = Gtk.TextView(buffer=self.editor_buf)
        self.editor_view.set_monospace(True)
        self.editor_view.set_wrap_mode(Gtk.WrapMode.NONE)
        self.editor_view.get_style_context().add_class("mono-view")
        ed_scroll = Gtk.ScrolledWindow()
        ed_scroll.add(self.editor_view)
        editor_container.pack_start(ed_scroll, True, True, 0)

        self.editor_status = Gtk.Label(label=tr('Buka file teks untuk mengedit.'), xalign=0)
        self.editor_status.get_style_context().add_class("meta-caption")
        editor_container.pack_start(self.editor_status, False, False, 0)

        self.insp_notebook.append_page(editor_container, Gtk.Label(label="Editor"))

        self.inner_paned.pack2(self.inspector_box, False, False)
        self.inner_paned.set_position(620)

        # Status bar
        self.status_label = Gtk.Label(label="", xalign=0)
        status_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        status_bar.get_style_context().add_class("statusbar-bar")
        self.status_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.spinner = Gtk.Spinner()
        self.spinner.set_size_request(18, 18)
        self.spinner.set_margin_end(8)
        self.btn_cancel = Gtk.Button(label=tr('Batal'))
        for w in (self.spinner, self.btn_cancel):
            w.set_no_show_all(True)
        self._cancel, self._task = threading.Event(), None
        self.btn_cancel.connect("clicked", lambda *_: self._cancel.set())
        status_bar.pack_start(self.spinner, False, False, 0)
        status_bar.pack_start(self.status_label, True, True, 0)
        status_bar.pack_end(self.btn_cancel, False, False, 0)
        root.pack_start(status_bar, False, False, 0)

        # Signals
        self.btn_back.connect("clicked", lambda *_: self.go_back())
        self.btn_fwd.connect("clicked", lambda *_: self.go_forward())
        self.btn_up.connect("clicked", lambda *_: self.go_up())
        self.btn_home.connect("clicked", lambda *_: self.navigate(HOME))
        self.btn_refresh.connect("clicked", lambda *_: self.refresh())
        self.btn_hidden.connect("toggled", self._on_toggle_hidden)
        self.btn_inspector.connect("toggled", self._on_toggle_inspector)
        self.path_entry.connect("activate", lambda e: self.navigate(Path(e.get_text()).expanduser()))
        self.search_entry.connect("search-changed", lambda *_: self.refresh())

        self.btn_add_bm.connect("clicked", lambda *_: self.add_bookmark())
        self.btn_del_bm.connect("clicked", lambda *_: self.remove_bookmark())
        self.bookmark_view.connect("row-activated", self._on_bookmark_activated)

        self.file_view.connect("key-press-event", self._on_file_key)
        self.connect("delete-event", self._on_delete_window)
        self.file_view.connect("row-activated", self._on_row_activated)
        self.file_view.connect("button-press-event", self._on_file_button_press)
        self.file_view.get_selection().connect("changed", self._on_selection_changed)

        self.editor_buf.connect("changed", self._on_editor_changed)
        self.btn_save_edit.connect("clicked", lambda *_: self.save_choice())

        self.refresh_bookmarks()

    @staticmethod
    def _bold_attrs():
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
        return attrs

    def _paint_icon(self, _column, cell, model, it, _data=None):
        name = model[it][0]
        colors = PALETTES[self.dark].split()
        color = colors[6] if "folder" in name or "home" in name else colors[3]  # aksen atau redup
        cell.set_property("pixbuf", brand.tinted(name, color, 20))

    def _add_file_columns(self):
        # Name
        col_name = Gtk.TreeViewColumn(tr('Nama'))
        col_name.set_expand(True)
        col_name.set_resizable(True)
        r_icon = Gtk.CellRendererPixbuf(stock_size=Gtk.IconSize.LARGE_TOOLBAR, xpad=6)
        r_name = Gtk.CellRendererText()
        r_name.set_property("ellipsize", Pango.EllipsizeMode.END)
        col_name.pack_start(r_icon, False)
        col_name.pack_start(r_name, True)
        col_name.set_cell_data_func(r_icon, self._paint_icon)
        col_name.add_attribute(r_name, "text", 2)
        col_name.set_sort_column_id(2)
        self.file_view.append_column(col_name)

        # Size
        col_size = Gtk.TreeViewColumn(tr('Ukuran'), Gtk.CellRendererText(xalign=1.0), text=3)
        col_size.set_fixed_width(92)
        col_size.set_sort_column_id(4)
        self.file_view.append_column(col_size)

        # Modified
        col_date = Gtk.TreeViewColumn(tr('Diubah'), Gtk.CellRendererText(), text=5)
        col_date.set_fixed_width(142)
        col_date.set_sort_column_id(6)
        self.file_view.append_column(col_date)

        # Type
        col_type = Gtk.TreeViewColumn(tr('Jenis'), Gtk.CellRendererText(), text=7)
        col_type.set_fixed_width(96)
        col_type.set_sort_column_id(7)
        self.file_view.append_column(col_type)

        for col in (2, 4, 6, 7):
            self.file_store.set_sort_func(col, self._compare_rows, col)
        self.file_store.set_sort_column_id(self.sort_col, self.sort_order)
        self.file_store.connect("sort-column-changed", self._on_sort_changed)

    def _compare_rows(self, model, a, b, col):
        if model[a][1] != model[b][1]:
            first = -1 if model[a][1] else 1
            order = model.get_sort_column_id()[1]
            return -first if order == Gtk.SortType.DESCENDING else first
        x, y = model[a][col], model[b][col]
        if isinstance(x, str):
            x, y = x.casefold(), y.casefold()
        return (x > y) - (x < y)
