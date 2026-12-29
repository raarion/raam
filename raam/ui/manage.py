from ..i18n import tr
from gi.repository import Gtk

from ..core import usage
from ..core.config import HOME
from ..core.files import human_size


class ManageMixin:
    def show_storage(self):
        if self._busy or self._task:
            return self._error(tr('Tunggu proses yang sedang berjalan.'))

        def scan():
            return usage.workspaces(), self.online.cache.size(), usage.folder_size(self.online.drafts.root)

        self.background(scan, lambda result: self._storage_dialog(*result))

    def _storage_dialog(self, spaces, cache_size, draft_size):
        dialog = Gtk.Dialog(title=tr('Kelola penyimpanan'), transient_for=self, modal=True)
        dialog.set_default_size(680, 420)
        dialog.add_button(tr('Hapus salinan terpilih'), 1).get_style_context().add_class("destructive-action")
        dialog.add_button(tr('Bersihkan cache'), 2)
        dialog.add_button(tr('Tutup'), Gtk.ResponseType.CLOSE)
        box = dialog.get_content_area()
        box.set_spacing(8)

        def line(text):
            box.pack_start(Gtk.Label(label=text, xalign=0, wrap=True, margin_start=12), False, False, 0)

        line(tr('Cache online: {}  •  Draft belum dikirim: {}').format(human_size(cache_size), human_size(draft_size)))
        row = Gtk.Box(spacing=8, margin_start=12)
        spin = Gtk.SpinButton.new_with_range(50, 2000, 50)
        spin.set_value(self.online.cache.limit // (1024 * 1024))
        row.add(Gtk.Label(label=tr('Batas cache (MB)')))
        row.add(spin)
        box.pack_start(row, False, False, 0)
        line(tr('Salinan offline:'))
        store = Gtk.ListStore(str, str, str)
        for space in spaces:
            state = "; ".join(space.risks) or tr('aman dihapus')
            store.append([space.name, human_size(space.size), state])
        view = Gtk.TreeView(model=store)
        for index, title in enumerate(("Repo", tr('Ukuran'), tr('Yang akan hilang'))):
            view.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=index))
        scroll = Gtk.ScrolledWindow()
        scroll.add(view)
        box.pack_start(scroll, True, True, 0)
        dialog.show_all()
        answer = dialog.run()
        selected = view.get_selection().get_selected()[1]
        chosen = spaces[store.get_path(selected).get_indices()[0]] if selected else None
        limit = spin.get_value_as_int()
        dialog.destroy()

        if limit * 1024 * 1024 != self.online.cache.limit:
            usage.save_cache_mb(limit)
            self.online.cache.limit = limit * 1024 * 1024
            self.online.cache.prune()
        if answer == 1:
            if chosen:
                self._delete_workspace(chosen)
            self.show_storage()
        elif answer == 2:
            self.clear_cache()
            self.show_storage()

    def _delete_workspace(self, space):
        if space.risks:
            typed = self._ask(tr('Ada yang akan hilang permanen'),
                              tr('{}: {}.\nKetik nama repo untuk menghapus:').format(space.name, '; '.join(space.risks)))
            if typed != space.name:
                return
        elif not self._confirm(tr('Hapus salinan offline'),
                               tr('Hapus {} dari komputer ini? Di GitHub tidak berubah.').format(space.name)):
            return
        inside = lambda p: bool(p) and p.is_relative_to(space.path)
        if inside(self.editor_file):
            if not self._resolve_unsaved():
                return
            self.editor_file, self.editor_dirty = None, False
            self.editor_buf.set_text("")
            self.editor_view.set_editable(False)
        if inside(self.current_path):
            self.navigate(HOME)
        try:
            usage.remove_workspace(space.path)
        except OSError as exc:
            self._error(str(exc))
