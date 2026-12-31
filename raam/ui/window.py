
from ..i18n import tr
from gi.repository import Gdk, GLib, Gtk

from .brand import logo, register_icons
from ..core.config import HOME

from ..core.plugins import PluginManager
from .layout import LayoutMixin
from .appearance import AppearanceMixin
from .navigation import NavigationMixin
from .preview import PreviewMixin
from .editor import EditorMixin
from .actions import ActionsMixin
from .dialogs import DialogsMixin
from .menubar import MenubarMixin
from .plugin_dialog import PluginDialogMixin
from .dnd import DndMixin
from .dashboard import DashboardMixin
from .git import GitMixin
from .online import OnlineMixin
from .brandbar import BrandbarMixin
from .manage import ManageMixin
from .drive import DriveMixin
from .copy import CopyMixin
from .transfer import TransferMixin
from .panels import PanelMixin
from ..core.paths import leftovers


class RaamWindow(BrandbarMixin, DashboardMixin, TransferMixin, CopyMixin, ManageMixin, DriveMixin, OnlineMixin, GitMixin, LayoutMixin, AppearanceMixin, NavigationMixin, PreviewMixin, EditorMixin, ActionsMixin, DialogsMixin, MenubarMixin, PluginDialogMixin, DndMixin, PanelMixin, Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="RAAM")
        self.set_default_size(1240, 740)
        self.get_style_context().add_class("minifm-window")

        self.plugins = PluginManager()
        self.plugins.load()
        self.storage = self.plugins.providers["local"]
        self._setup_online()
        self.current_path = HOME
        self.history = [HOME]
        self.hist_idx = 0
        self.show_hidden = False
        self.clipboard = None
        self.clipboard_mode = None  # "copy" | "cut"
        self.sort_col = 2  # 2 = name
        self.sort_order = Gtk.SortType.ASCENDING
        self.bookmarks = self.load_bookmarks()
        self.editor_file = None
        self.editor_dirty = False
        self.connect("destroy", self._stop_watching)

        self.connect("key-press-event", self._on_panel_key)  # harus paling awal
        self._apply_css()
        register_icons()
        self.set_icon(logo(128))
        self._build_ui()
        self._build_menubar()
        self._build_brandbar()
        self._setup_dnd()
        self._setup_views()
        self._build_gitbar()
        self._build_onlinebar()
        self._build_transferbar()
        self._build_panels()
        # Widget GTK3 tersembunyi secara default; present() saja tidak menampilkannya
        for button in self.get_titlebar().get_children():
            self._icon_fallback(button)
        self.get_titlebar().show_all()
        self.get_child().show_all()
        self.preview_stack.set_visible_child_name("info")
        self.views.show_all()
        self._bind_shortcuts()
        self.navigate(HOME)
        self.show_view("dashboard")
        self.restore_github()
        if old := leftovers():
            listing = "\n".join(map(str, old))
            GLib.idle_add(lambda: self._error(tr('Ada draft versi lama yang belum digabung:\n{}').format(listing)) or False)
        if damaged := self.damaged_drafts():
            listing = "\n".join(map(str, damaged))
            GLib.idle_add(lambda: self._error(tr('Daftar draft rusak. Isinya diamankan, tidak dihapus, di:\n{}').format(listing)) or False)
        if self.plugins.errors:
            GLib.idle_add(lambda: self._error("\n".join(self.plugins.errors)) or False)

    def damaged_drafts(self):
        return [d.damaged for d in (self.online.drafts, self.drive.drafts) if d.damaged]

    def _on_delete_window(self, *_):
        if self._busy:
            self._error(tr('Proses masih berjalan. Tunggu selesai atau tekan Batal.'))
            return True
        if self._task:
            self._error(tr('Proses masih berjalan. Tekan Batal atau tunggu selesai.'))
            return True
        if not self.confirm_panel_close():
            return True
        return not self._resolve_unsaved()  # True = batal menutup

    def _bind_shortcuts(self):
        accel = Gtk.AccelGroup()
        self.add_accel_group(accel)

        def bind(key, mask, cb):
            accel.connect(key, mask, Gtk.AccelFlags.VISIBLE, lambda *_: (self.in_local() or cb == self.close) and cb() or True)

        bind(Gdk.KEY_h, Gdk.ModifierType.CONTROL_MASK, self.toggle_hidden)
        bind(Gdk.KEY_s, Gdk.ModifierType.CONTROL_MASK, self.save_editor_file)
        bind(Gdk.KEY_l, Gdk.ModifierType.CONTROL_MASK, lambda: self.path_entry.grab_focus())
        bind(Gdk.KEY_f, Gdk.ModifierType.CONTROL_MASK, lambda: self.search_entry.grab_focus())
        accel.connect(Gdk.KEY_d, Gdk.ModifierType.CONTROL_MASK, Gtk.AccelFlags.VISIBLE,
                      lambda *_: self.show_view("dashboard") or True)
        accel.connect(Gdk.KEY_k, Gdk.ModifierType.CONTROL_MASK, Gtk.AccelFlags.VISIBLE,
                      lambda *_: self.focus_search() or True)
        bind(Gdk.KEY_q, Gdk.ModifierType.CONTROL_MASK, self.close)
        bind(Gdk.KEY_F5, 0, self.refresh)
        bind(Gdk.KEY_F2, 0, self.rename_selected)
