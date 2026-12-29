from ..i18n import tr
from pathlib import Path

from gi.repository import Gtk

from ..core.plugins import read_info


class PluginDialogMixin:
    def show_plugin_manager(self):
        d = Gtk.Dialog(title=tr('Kelola plugin'), transient_for=self, modal=True)
        d.set_default_size(520, 380)
        d.add_button(tr('Pasang dari file…'), 1)
        d.add_button(tr('Tutup'), Gtk.ResponseType.CLOSE)
        box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        scroll = Gtk.ScrolledWindow()
        scroll.add(box)
        d.get_content_area().pack_start(scroll, True, True, 0)
        d.get_content_area().pack_start(
            Gtk.Label(label=tr('Perubahan berlaku setelah RAAM dibuka ulang.')), False, False, 6)

        def fill():
            for child in box.get_children():
                child.destroy()
            for info in self.plugins.discover():
                row = Gtk.Box(spacing=10, margin=8)
                text = Gtk.Label(xalign=0, wrap=True)
                kind = "bawaan" if info.builtin else tr('pihak ketiga')
                text.set_text(f"{info.name} ({kind})\n{info.description}")
                row.pack_start(text, True, True, 0)
                if not info.builtin:
                    btn = Gtk.Button(label=tr('Hapus'), valign=Gtk.Align.CENTER)
                    btn.get_style_context().add_class("destructive-action")
                    btn.connect("clicked", lambda _b, i=info: remove(i))
                    row.pack_start(btn, False, False, 0)
                sw = Gtk.Switch(active=self.plugins.is_enabled(info), sensitive=not info.required,
                                valign=Gtk.Align.CENTER)
                sw.connect("notify::active", lambda s, _p, i=info: self.plugins.set_enabled(i, s.get_active()))
                row.pack_start(sw, False, False, 0)
                box.add(row)
            box.show_all()

        def remove(info):
            if self._confirm(tr('Hapus plugin'), tr("Hapus '{}'?").format(info.name)):
                self.plugins.remove(info)
                fill()

        fill()
        d.show_all()
        while d.run() == 1:
            self._install_plugin()
            fill()
        d.destroy()

    def _install_plugin(self):
        chooser = Gtk.FileChooserNative(title=tr('Pilih file plugin (.py)'), transient_for=self)
        only_py = Gtk.FileFilter()
        only_py.add_pattern("*.py")
        chooser.add_filter(only_py)
        path = chooser.get_filename() if chooser.run() == Gtk.ResponseType.ACCEPT else None
        chooser.destroy()
        if not path:
            return
        try:
            info = read_info(Path(path))
            if self._confirm(tr('Pasang plugin'), tr("'{}' akan bisa membaca, mengubah, dan menghapus file dengan hak akunmu. Pasang hanya jika kamu percaya sumbernya.").format(info.name)):
                self.plugins.install(path)
        except Exception as exc:
            self._error(tr('Gagal memasang plugin: {}').format(exc))
