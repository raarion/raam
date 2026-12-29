"""Google Drive di panel utama (hanya baca). Ditumpuk di atas OnlineMixin."""
from ..i18n import tr
from pathlib import Path

from gi.repository import GLib, Gtk

from . import actionbar
from ..core.drive import OnlineDrive
from ..core.online import DRIVE_ROOT, is_drive
from .online import OnlineMixin


class DriveMixin:
    def _setup_online(self):
        super()._setup_online()
        api = self.plugins.providers.get("gdrive")
        self.drive = OnlineDrive(api, self.online.cache)
        self.storage.drive = self.drive
        self._quota = None

    def _mount(self, path):
        return self.drive if is_drive(path) else super()._mount(path)

    def _build_onlinebar(self):
        super()._build_onlinebar()
        self.drivebar, self.drive_label, self.drive_buttons = actionbar.build(
            "drive",
            [(tr('Kirim draft'), self.drive_send), (tr('Tinjau draft'), self.drive_review),
             (tr('Unggah'), [("File…", self.choose_upload), ("Folder…", self.choose_folder_upload)])],
            [(tr('Unduh'), self.download_selected), (tr('Segarkan'), self.reload_online),
             ("Dashboard", lambda: self.show_view("dashboard"))])
        root = self.get_child()
        root.pack_start(self.drivebar, False, False, 0)
        root.reorder_child(self.drivebar, 1)

    def update_onlinebar(self):
        if not hasattr(self, "drivebar"):
            return super().update_onlinebar()
        shown = self.in_local() and is_drive(self.current_path)
        self.drivebar.set_visible(shown)
        if shown:
            self.onlinebar.set_visible(False)
            count = len(self.drive.pending)
            for name in (tr('Kirim draft'), tr('Tinjau draft')):
                self.drive_buttons[name].set_sensitive(bool(count))
            self.drive_label.set_text("Google Drive  •  " + (tr('{} draft belum dikirim').format(count) if count else tr('tanpa draft')))
        else:
            super().update_onlinebar()

    def open_drive(self):
        api = self.plugins.providers.get("gdrive")
        if not api or not api.remote():
            return self._error(tr('Google Drive belum siap. Aktifkan plugin dan jalankan: rclone config'))
        self.show_view("local")
        self.navigate(Path(DRIVE_ROOT))

    def navigate(self, target):
        if not is_drive(target):
            self._wanted = None  # batalkan pemuatan Drive yang masih berjalan
            return super().navigate(target)
        if self.drive.loaded(target):  # lewati logika khusus repo di OnlineMixin
            return super(OnlineMixin, self).navigate(target)
        self._wanted = str(target)
        self.status_label.set_text(tr('Memuat dari Google Drive…'))

        def done(_):
            if self._wanted == str(target):
                self.navigate(target)

        self.background(lambda: self.drive.load_list(target), done, self.refresh)

    def go_up(self):
        if is_drive(self.current_path) and str(self.current_path) == DRIVE_ROOT:
            return self.show_view("dashboard")
        super().go_up()

    def reload_online(self):
        if not is_drive(self.current_path):
            return super().reload_online()
        path = str(self.current_path)

        def job():
            self.drive.load_list(path)

        self.background(job, lambda _r: self.refresh())

    def drive_quota(self):
        """(terpakai, total) dalam byte; diambil sekali di latar. total None jika belum diketahui."""
        api = self.plugins.providers.get("gdrive")
        if self._quota is None:
            self._quota = (0, None)

            def done(info):
                self._quota = (info.get("used", 0), info.get("total"))
                self._dashboard_changed()

            def job():
                try:
                    return api.about()
                except (OSError, ValueError):
                    return {}

            self.background(job, done)
        return self._quota

    def refresh_quota(self):
        self._quota = None
        self._dashboard_changed()

    def _on_file_button_press(self, view, event):
        if event.button != 3 or not is_drive(self.current_path):
            return super()._on_file_button_press(view, event)
        hit = view.get_path_at_pos(int(event.x), int(event.y))
        if hit and not view.get_selection().path_is_selected(hit[0]):
            view.get_selection().unselect_all()
            view.get_selection().select_path(hit[0])
        menu = Gtk.Menu()
        for text, cb in ((tr('Salin'), lambda: self.set_clipboard(self.get_selected_paths(), "copy")),
                         (tr('Potong'), lambda: self.set_clipboard(self.get_selected_paths(), "cut")),
                         (tr('Tempel'), self.paste_clipboard), (tr('Kirim ke…'), self.send_to),
                         (tr('Unduh'), self.download_selected), (tr('Ganti nama…'), self.rename_selected),
                         (tr('Hapus'), lambda: self.delete_permanently(self.get_selected_paths())),
                         (tr('Folder baru…'), self.new_folder), (tr('File baru…'), self.new_file),
                         (tr('Segarkan'), self.reload_online)):
            item = Gtk.MenuItem(label=text)
            item.connect("activate", lambda _i, c=cb: c())
            menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    # ---- menulis ke draft lalu kirim ----

    def drive_review(self):
        if not self.drive.pending:
            return self._error(tr('Tidak ada draft Drive.'))
        dialog = Gtk.Dialog(title=tr('Draft Google Drive'), transient_for=self, modal=True)
        dialog.set_default_size(560, 360)
        dialog.add_button(tr('Buang yang dipilih'), 1)
        dialog.add_button(tr('Kirim semua'), 2)
        dialog.add_button(tr('Tutup'), Gtk.ResponseType.CLOSE)
        store = Gtk.ListStore(str, str, str)
        for ident in self.drive.pending:
            store.append([*self.drive.describe(ident), ident])
        view = Gtk.TreeView(model=store)
        view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        for index, title in enumerate((tr('Aksi'), tr('Nama'))):
            view.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=index))
        scroll = Gtk.ScrolledWindow()
        scroll.add(view)
        dialog.get_content_area().pack_start(scroll, True, True, 0)
        dialog.show_all()
        answer = dialog.run()
        model, rows = view.get_selection().get_selected_rows()
        chosen = [model[r][2] for r in rows]
        dialog.destroy()
        if answer == 1 and chosen and (self._busy or self._task or self._transfer):
            self._error(tr('Tunggu proses yang sedang berjalan sebelum membuang draft.'))
        elif answer == 1 and chosen and self._resolve_unsaved():
            self._reset_editor()
            self.drive.discard(chosen)
            if not self.drive.loaded(self.current_path):
                self.navigate(Path(DRIVE_ROOT))
            self.refresh()
        elif answer == 2:
            self.drive_send()

    def drive_send(self):
        if not self.drive.pending:
            return self._error(tr('Tidak ada draft Drive.'))
        if not self._resolve_unsaved():
            return
        lines = [": ".join(self.drive.describe(i)) for i in self.drive.pending]
        listing = "\n".join(lines[:12]) + ("\n…" if len(lines) > 12 else "")
        if self._confirm(tr('Kirim ke Google Drive'), listing):
            self._drive_push(None)

    def _drive_push(self, only, force=()):
        if self._busy or self._task or self._transfer or self.drive.sending:
            return self._error(tr('Tunggu proses yang sedang berjalan.'))
        self.drive.sending = True
        self.drive_label.set_text(tr('Mengirim ke Google Drive…'))
        editing = self.editor_file if self.editor_file and is_drive(self.editor_file) else None

        def reload():
            self.drive.sending = False
            self._reset_editor()
            path = str(self.current_path)
            if not is_drive(path):
                return

            def shown(_):
                self.refresh()
                if editing and editing.parent == self.current_path:
                    try:
                        self.drive.stat(str(editing))
                    except OSError:
                        return
                    self.update_preview(editing)

            def job():
                try:
                    self.drive.load_list(path)
                except FileNotFoundError:
                    self.drive.load_list(DRIVE_ROOT)

            def show_or_root(_):
                if not self.drive.loaded(path):
                    return self.navigate(Path(DRIVE_ROOT))
                shown(_)

            self.background(job, show_or_root)

        def done(clashes):
            reload()
            if not clashes:
                return self.status_label.set_text(tr('Terkirim ke Google Drive.'))
            text = "\n".join(f"{self.drive.describe(i)[1]}: {why}" for i, why in list(clashes.items())[:8]
                             if i in self.drive.pending)
            forcible = [i for i, why in clashes.items() if why.startswith((tr("berubah di Drive sejak kamu edit"), tr("nama sudah ada di Drive")))]
            if forcible and self._confirm(tr('Bentrok di Drive'), tr('{}\n\nTimpa versi di Drive?').format(text)):
                GLib.idle_add(lambda: self._drive_push(forcible, tuple(forcible)) or False)
            else:
                self._error(tr('Belum terkirim (draft tetap ada):\n{}').format(text))

        self.run_transfer(tr('Mengirim ke Drive'), lambda: self.drive.send(only, force), done, reload)

    def _push_file(self, path):
        if not is_drive(path):
            return super()._push_file(path)
        try:
            item = self.drive._resolve(str(path))["id"]
        except OSError as exc:
            return self._error(str(exc))
        if item not in self.drive.pending:
            return self._error(tr('File ini sama dengan yang di Drive; tidak ada yang dikirim.'))
        self._drive_push([item])
