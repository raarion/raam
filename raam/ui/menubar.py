from gi.repository import Gdk, Gtk

from .. import __version__

from .brand import logo

CTRL, SHIFT, ALT = Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK, Gdk.ModifierType.MOD1_MASK


class MenubarMixin:
    def _build_menubar(self):
        bar = Gtk.MenuBar()

        def menu(title):
            top, sub = Gtk.MenuItem(label=title), Gtk.Menu()
            sub.checks = []
            sub.connect("show", lambda m: [fn() for fn in m.checks])
            top.set_submenu(sub)
            bar.append(top)
            return sub

        def item(m, label, cb, key=None, mods=0, when=None, anywhere=False):
            it = Gtk.MenuItem(label=label)
            if key:  # hanya label; pintasan aslinya ada di _bind_shortcuts / _on_file_key
                it.get_child().set_accel(key, Gdk.ModifierType(mods))
            it.connect("activate", lambda *_: cb())
            if not anywhere:  # aksi file lokal mati di dashboard dan tampilan cloud
                m.checks.append(lambda: it.set_sensitive(self.in_local() and (not when or bool(when()))))
            m.append(it)

        def check(m, label, button):
            it = Gtk.CheckMenuItem(label=label)
            m.checks.append(lambda: (it.set_active(button.get_active()), it.set_sensitive(self.in_local())))
            it.connect("toggled", lambda i: button.set_active(i.get_active()))
            m.append(it)

        def sep(m):
            m.append(Gtk.SeparatorMenuItem())

        selected = self.get_selected_paths
        one = lambda: len(selected()) == 1

        m = menu("Berkas")
        item(m, "Folder baru…", self.new_folder, Gdk.KEY_n, CTRL | SHIFT)
        item(m, "File baru…", self.new_file, Gdk.KEY_n, CTRL)
        item(m, "Buka", lambda: self.open_default(selected()[0]), when=lambda: one() and not selected()[0].is_dir())
        item(m, "Simpan", self.save_editor_file, Gdk.KEY_s, CTRL, when=lambda: self.editor_dirty)
        item(m, "Properti", lambda: self.show_properties(selected()[0]), when=one)
        sep(m)
        item(m, "Keluar", self.close, Gdk.KEY_q, CTRL, anywhere=True)

        m = menu("Sunting")
        item(m, "Potong", lambda: self._edit("cut"), Gdk.KEY_x, CTRL)
        item(m, "Salin", lambda: self._edit("copy"), Gdk.KEY_c, CTRL)
        item(m, "Tempel", lambda: self._edit("paste"), Gdk.KEY_v, CTRL)
        item(m, "Kirim ke…", self.send_to, when=selected)
        item(m, "Pilih semua", lambda: self._edit("all"))
        item(m, "Salin path", lambda: self.copy_path(selected()[0]), when=one)
        item(m, "Ganti nama…", self.rename_selected, Gdk.KEY_F2, when=one)
        sep(m)
        item(m, "Pindahkan ke Trash", lambda: self.move_to_trash(selected()), Gdk.KEY_Delete, when=selected)
        item(m, "Hapus permanen…", lambda: self.delete_permanently(selected()), Gdk.KEY_Delete, SHIFT, when=selected)

        m = menu("Tampilan")
        check(m, "File tersembunyi", self.btn_hidden)
        check(m, "Panel pratinjau", self.btn_inspector)
        item(m, "Ganti tema terang/gelap", self._toggle_theme, anywhere=True)
        item(m, "Segarkan", self.refresh, Gdk.KEY_F5)

        m = menu("Pergi")
        item(m, "Dashboard", lambda: self.show_view("dashboard"), Gdk.KEY_d, CTRL, anywhere=True)
        item(m, "File sistem", lambda: self.show_view("local"), anywhere=True)
        item(m, "Google Drive", self.open_drive, anywhere=True)
        item(m, "Repo GitHub baru…", self.new_repo, anywhere=True)
        item(m, "Mundur", self.go_back, Gdk.KEY_Left, ALT)
        item(m, "Maju", self.go_forward, Gdk.KEY_Right, ALT)
        item(m, "Naik", self.go_up, Gdk.KEY_Up, ALT)
        item(m, "Home", self.btn_home.clicked)

        m = menu("Bookmark")
        item(m, "Sematkan folder ini", self.add_bookmark)
        item(m, "Hapus yang dipilih", self.remove_bookmark)

        m = menu("Git")
        for label, callback in self.git_actions():
            item(m, label, callback, anywhere=label == "Daftar repo",
                 when=None if label == "Daftar repo" else self.current_repo)

        m = menu("Alat")
        for label, callback, available in self.plugins.actions:
            item(m, label, lambda c=callback, l=label: self.run_plugin_action(l, c, selected()),
                 when=lambda a=available: a(selected()))
        sep(m)
        item(m, "Kelola penyimpanan…", self.show_storage, anywhere=True)
        item(m, "Kelola plugin…", self.show_plugin_manager, anywhere=True)

        m = menu("Bantuan")
        item(m, "Tentang RAAM", self._about, anywhere=True)

        self.get_child().pack_start(bar, False, False, 0)
        self.get_child().reorder_child(bar, 0)

    def _edit(self, what):
        """Menu Sunting mengikuti fokus: teks di editor/entry, atau file di daftar."""
        w = self.get_focus()
        if isinstance(w, (Gtk.Entry, Gtk.TextView)):
            if what != "all":
                w.emit(f"{what}-clipboard")
            elif isinstance(w, Gtk.Entry):
                w.select_region(0, -1)
            else:
                w.emit("select-all", True)
        elif what == "paste":
            self.paste_clipboard()
        elif what == "all":
            self.file_view.get_selection().select_all()
        elif self.get_selected_paths():
            self.set_clipboard(self.get_selected_paths(), what)

    def run_plugin_action(self, label, callback, paths):
        try:
            callback(self, paths)
        except Exception as exc:
            self._error(f"Plugin '{label}' gagal: {exc}")

    def _about(self):
        d = Gtk.AboutDialog(transient_for=self, modal=True, program_name="RAAM", logo=logo(96), version=__version__,
                            comments="File manager dan hub penyimpanan berbasis plugin.")
        d.run()
        d.destroy()
