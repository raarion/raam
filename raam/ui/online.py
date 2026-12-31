"""GitHub online di panel utama. Semua aksi yang mengubah file diblokir di sini."""
from ..i18n import tr
import shutil
from pathlib import Path

from gi.repository import Gdk, Gio, Gtk

from . import actionbar
from ..core import progress
from ..core.cache import Cache
from ..core.usage import load_cache_mb
from ..core.config import HOME
from ..core.files import human_size, unique_path
from ..core.online import ROOT, OnlineGitHub, Router, describe, is_drive, is_online, with_branch

AUTO_PREVIEW_BYTES = 5 * 1024 * 1024


class OnlineMixin:
    def _setup_online(self):
        api = self.plugins.providers.get("github")
        self.online = OnlineGitHub(api, Cache(limit=load_cache_mb() * 1024 * 1024))
        self.storage = Router(self.storage, self.online)
        self._wanted = None

    def _mount(self, path):
        return self.online

    def _build_onlinebar(self):
        self.onlinebar, self.online_label, self.online_buttons = actionbar.build(
            "github",
            [(tr('Kirim draft'), self.send_drafts), (tr('Tinjau draft'), self.review_drafts),
             (tr('Unggah'), [("File…", self.choose_upload), ("Folder…", self.choose_folder_upload)])],
            [(tr('Unduh'), self.download_selected), (tr('Simpan offline'), self.save_offline),
             (tr('Segarkan'), self.reload_online), ("Branch…", self.choose_branch),
             (tr('Daftar repo'), self.show_repos)])
        root = self.get_child()
        root.pack_start(self.onlinebar, False, False, 0)
        root.reorder_child(self.onlinebar, 1)

    def _online_repo(self, path=None):
        return "/".join(self.online.rel(path or self.current_path).split("/")[:2])

    def update_onlinebar(self):
        if hasattr(self, "onlinebar"):
            shown = self.in_local() and is_online(self.current_path)
            self.onlinebar.set_visible(shown)
            if shown:
                count = len(self.online.drafts.pending(self._online_repo()))
                state = tr('{} draft belum dikirim').format(count) if count else tr('tanpa draft')
                for name in (tr('Kirim draft'), tr('Tinjau draft')):
                    self.online_buttons[name].set_sensitive(bool(count))
                self.online_label.set_text(f"{describe(self._online_repo())}  •  online  •  {state}")

    def refresh(self, *args):
        path = str(self.current_path)
        if is_online(path) and not is_drive(path) and path != ROOT and not self.online.loaded(path):
            self.update_onlinebar()
            return self.reload_online()  # daftar dibuang setelah kirim: muat dulu
        super().refresh(*args)
        self.update_onlinebar()

    def browse_online(self, full, then=None):
        if not self._github():
            return

        def open_it():
            self.show_view("local")
            self.navigate(Path(f"{ROOT}/{full}"))
            if then:
                then()

        missing = []

        def load():
            try:
                self.online.load_list(f"{ROOT}/{full}")
            except OSError as exc:
                if getattr(exc, "status", None) == 404:
                    missing.append(True)
                raise

        def failed():
            self.repo_status.set_text(tr('Gagal membuka.'))
            count = len(self.online.drafts.pending(full))
            if missing and count and not (self._task or self._transfer) and self._confirm(
                    tr('Buang'), tr('{} tidak ditemukan di GitHub. Buang {} draft untuknya? Tidak bisa dikembalikan.').format(describe(full), count)):
                self.online.drafts.discard(full)
                self.refresh()

        self.online.forget(f"{ROOT}/{full}")
        self.repo_status.set_text(tr('Membuka {}…').format(describe(full)))
        self.background(load, lambda _r: open_it(), failed)

    def navigate(self, target):
        if not is_online(target) or self.online.loaded(target):
            return super().navigate(target)
        if len(self.online.rel(target).split("/")) < 2:
            return self.show_repos()
        self._wanted = str(target)
        self.status_label.set_text(tr('Memuat dari GitHub…'))

        def done(_):
            if self._wanted == str(target):  # pengguna belum pindah ke tempat lain
                super(OnlineMixin, self).navigate(target)

        self.background(lambda: self.online.load_list(str(target)), done, self.refresh)

    def go_up(self):
        if is_online(self.current_path) and self.current_path == Path(f"{ROOT}/{self._online_repo()}"):
            return self.show_repos()
        super().go_up()

    def reload_online(self):
        path = str(self.current_path)
        if self.online.sending:
            return

        def done(_):
            self.refresh()

        self.online.forget(path)
        self.background(lambda: self.online.load_list(path), done)

    def update_preview(self, path):
        self._wanted = str(path)
        if not is_online(path):
            return super().update_preview(path)
        try:
            entry = self._mount(path).stat(str(path))
            ready = entry.is_dir or self._mount(path).cached(str(path))
        except OSError as exc:
            return self.preview_meta.set_text(str(exc))
        if entry.is_dir:
            return self._preview_note(entry.name, tr('Folder online'))
        if ready:
            return super().update_preview(path)
        if entry.size > AUTO_PREVIEW_BYTES:
            return self._preview_note(entry.name, tr('{}. Klik dua kali untuk mengunduh.').format(human_size(entry.size)))
        self._preview_note(entry.name, tr('Mengunduh pratinjau…'))
        self._load_then(path, lambda: super(OnlineMixin, self).update_preview(path))

    def _preview_note(self, title, text):
        self.insp_title.set_text(title)
        self.preview_meta.set_text("")
        self.preview_fallback.set_text(text)
        self.preview_stack.set_visible_child_name("info")

    def _load_then(self, path, then):
        def done(_):
            if self._wanted == str(path):
                then()

        if self._mount(path).stat(str(path)).size > AUTO_PREVIEW_BYTES:
            return self.run_transfer(tr('Mengunduh {}').format(path.name), lambda: self._mount(path).load_file(str(path)), done)
        self.background(lambda: self._mount(path).load_file(str(path)), done)

    def _on_row_activated(self, view, row, column):
        path = Path(self.file_store[row][8])
        if not is_online(path) or self.storage.is_dir(str(path)):
            return super()._on_row_activated(view, row, column)
        self._wanted = str(path)
        self._load_then(path, lambda: super(OnlineMixin, self).update_preview(path))

    def download_selected(self):
        paths = [p for p in self.get_selected_paths() if not self.storage.is_dir(str(p))]
        if not paths:
            return self._error(tr('Pilih file (folder belum bisa diunduh; pakai Simpan offline).'))
        folder = HOME / "Downloads" if (HOME / "Downloads").is_dir() else HOME

        def job():
            for p in paths:
                progress.step(p.name)
                self._mount(p).load_file(str(p))
                shutil.copyfile(self._mount(p).fetch(str(p)), unique_path(folder / p.name))

        self.run_transfer(tr('Mengunduh'), job, lambda _r: self.status_label.set_text(tr('{} file tersimpan di {}').format(len(paths), folder)))

    def save_offline(self):
        key = self._online_repo()
        if "@" in key:  # salinan offline satu folder per repo: jangan ganti branch diam-diam
            self._error(tr('Salinan offline dibuka di branch yang sedang aktif. Ganti lewat menu Git.'))
        self.open_repo(key.partition("@")[0])

    def _on_file_button_press(self, view, event):
        if event.button != 3 or not is_online(self.current_path):
            return super()._on_file_button_press(view, event)
        hit = view.get_path_at_pos(int(event.x), int(event.y))
        if hit and not view.get_selection().path_is_selected(hit[0]):
            view.get_selection().unselect_all()
            view.get_selection().select_path(hit[0])
        menu = Gtk.Menu()
        for label, cb in ((tr('Salin'), lambda: self.set_clipboard(self.get_selected_paths(), "copy")),
                          (tr('Potong'), lambda: self.set_clipboard(self.get_selected_paths(), "cut")),
                         (tr('Tempel'), self.paste_clipboard), (tr('Kirim ke…'), self.send_to),
                          (tr('Unduh'), self.download_selected), (tr('Ganti nama…'), self.rename_selected),
                          (tr('Hapus'), lambda: self.delete_permanently(self.get_selected_paths())),
                          (tr('Folder baru…'), self.new_folder), (tr('File baru…'), self.new_file),
                          (tr('Segarkan'), self.reload_online)):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _i, c=cb: c())
            menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    # ---- menulis ke draft ----
    def _blocked(self, *paths):
        if any(is_online(p) for p in paths):
            self._error(tr('Aksi ini belum tersedia di tampilan online. Pakai Unduh atau Simpan offline.'))
            return True
        return False

    def delete_permanently(self, paths):
        if not any(is_online(p) for p in paths):
            return super().delete_permanently(paths)
        names = "\n".join(p.name for p in paths[:8])
        if not self._confirm(tr('Hapus (draft)'), tr('Tandai untuk dihapus?\n{}').format(names)):
            return
        for path in paths:
            try:
                self.storage.delete(str(path))
            except OSError as exc:
                self._error(str(exc))
        self.refresh()

    def move_to_trash(self, paths):
        if any(is_online(p) for p in paths):
            return self.delete_permanently(paths)
        super().move_to_trash(paths)


    def choose_folder_upload(self):
        chooser = Gtk.FileChooserNative(title=tr('Unggah folder'), transient_for=self,
                                        action=Gtk.FileChooserAction.SELECT_FOLDER)
        chooser.set_select_multiple(True)
        folders = chooser.get_filenames() if chooser.run() == Gtk.ResponseType.ACCEPT else []
        chooser.destroy()
        if folders:
            self.upload([Path(f) for f in folders])

    def choose_upload(self):
        chooser = Gtk.FileChooserNative(title=tr('Unggah file'), transient_for=self)
        chooser.set_select_multiple(True)
        files = chooser.get_filenames() if chooser.run() == Gtk.ResponseType.ACCEPT else []
        chooser.destroy()
        if files:
            self.upload([Path(f) for f in files])

    def transfer(self, items, folder, mode, after=None):
        if is_online(folder) and folder == self.current_path and mode == "copy":
            return self.upload(items)
        if not self._blocked(folder, *items):
            super().transfer(items, folder, mode, after)

    def _on_drag_received(self, widget, ctx, x, y, data, info, time):
        if widget is self.file_view and is_online(self.current_path):
            widget.stop_emission_by_name("drag-data-received")
            files = [Gio.File.new_for_uri(u).get_path() for u in data.get_uris()]
            Gtk.drag_finish(ctx, True, False, time)
            return self.upload([Path(f) for f in files if f])
        super()._on_drag_received(widget, ctx, x, y, data, info, time)

    def _on_drag_motion(self, widget, ctx, x, y, time):
        if widget is self.file_view and is_online(self.current_path):
            Gdk.drag_status(ctx, Gdk.DragAction.COPY, time)
            return True
        return super()._on_drag_motion(widget, ctx, x, y, time)

    def review_drafts(self):
        repo = self._online_repo()
        pending = self.online.drafts.pending(repo)
        if not pending:
            return self._error(tr('Tidak ada draft di repo ini.'))
        dialog = Gtk.Dialog(title=f"Draft {describe(repo)}", transient_for=self, modal=True)
        dialog.set_default_size(520, 360)
        dialog.add_button(tr('Buang yang dipilih'), 1)
        dialog.add_button(tr('Kirim…'), 2)
        dialog.add_button(tr('Tutup'), Gtk.ResponseType.CLOSE)
        store = Gtk.ListStore(str, str)
        for path, item in sorted(pending.items()):
            kind = tr('Hapus') if item["sha"] is None else tr('Baru') if item["base"] is None else tr('Ubah')
            store.append([kind, path])
        view = Gtk.TreeView(model=store)
        view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        for index, title in enumerate((tr('Aksi'), "File")):
            view.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=index))
        scroll = Gtk.ScrolledWindow()
        scroll.add(view)
        dialog.get_content_area().pack_start(scroll, True, True, 0)
        dialog.show_all()
        answer = dialog.run()
        model, rows = view.get_selection().get_selected_rows()
        chosen = [model[r][1] for r in rows]
        dialog.destroy()
        if answer == 1 and chosen and (self._busy or self._task or self._transfer):
            self._error(tr('Tunggu proses yang sedang berjalan sebelum membuang draft.'))
        elif answer == 1 and chosen and self._resolve_unsaved():
            self.online.drafts.discard(repo, chosen)
            self._reset_editor()
            if not self.storage.is_dir(str(self.current_path)):
                self.navigate(Path(f"{ROOT}/{repo}"))
            self.refresh()
        elif answer == 2:
            self.send_drafts()

    def choose_branch(self):
        key = self._online_repo()
        if not self._github() or self._busy or self._task or self._transfer or not self._resolve_unsaved():
            return
        found = []
        self.background(lambda: found.append(self.online.api.branches(key)),
                        lambda _r: self._branch_dialog(key, *found[0]))

    def _branch_dialog(self, key, default, names):
        if self._online_repo() != key:  # pengguna sudah pindah
            return
        dialog = Gtk.Dialog(title=f"Branch {key.partition('@')[0]}", transient_for=self, modal=True)
        for label, code in ((tr('Batal'), Gtk.ResponseType.CANCEL), (tr('Branch baru'), 1), (tr('Buka'), 2)):
            dialog.add_button(label, code)
        combo = Gtk.ComboBoxText(margin=18)
        for name in names:
            combo.append(name, f"{name}  ★" if name == default else name)
        combo.set_active_id(self.online.api.branch_of(key) or default)
        dialog.get_content_area().add(combo)
        dialog.show_all()
        answer = dialog.run()
        chosen = combo.get_active_id()
        dialog.destroy()
        if answer == 2 and chosen:
            self._reset_editor()
            self.browse_online(with_branch(key, None if chosen == default else chosen))
        elif answer == 1:
            name = (self._ask(tr('Branch baru'), tr('Nama branch:'), "") or "").strip()
            if not name:
                return

            def done(_):
                self._reset_editor()
                self.browse_online(with_branch(key, name))

            self.background(lambda: self.online.api.create_branch(key, name), done)

    def _reset_editor(self):
        if self.editor_file and is_online(self.editor_file):
            self.editor_file, self.editor_dirty = None, False
            self.editor_buf.set_text("")
            self.editor_view.set_editable(False)
            self.btn_save_edit.set_sensitive(False)

    def send_drafts(self):
        repo = self._online_repo()
        if not self._github() or self._busy or self._task or not self._resolve_unsaved():
            return
        count = len(self.online.drafts.pending(repo))
        if not count:
            return self._error(tr('Tidak ada draft di repo ini.'))
        message = self._ask(tr('Kirim draft'), tr('{} perubahan ke {}.\nPesan commit:').format(count, describe(repo)), tr('Perbarui lewat RAAM'))
        if not message:
            return
        self.online.sending = True
        self.online_label.set_text(tr('Mengirim…'))

        def finish():
            self.online.sending = False
            self.update_onlinebar()

        def done(_):
            finish()
            self._reset_editor()
            self.browse_online(repo)

        self.run_transfer(tr('Mengirim ke GitHub'), lambda: self.online.send(repo, message), done, finish,
                          cancellable=False)

    def save_editor_file(self):
        super().save_editor_file()
        self.update_onlinebar()

    # ---- yang belum didukung online ----
    def paste_clipboard(self):
        if is_online(self.current_path):
            if self.clipboard and self.clipboard_mode == "copy":
                return self.upload(list(self.clipboard))
            return self._error(tr('Ke GitHub hanya bisa menyalin, bukan memindahkan.'))
        super().paste_clipboard()

    def set_clipboard(self, paths, mode):
        if not self._blocked(*paths):
            super().set_clipboard(paths, mode)

    def add_bookmark(self):
        if not self._blocked(self.current_path):
            super().add_bookmark()

    def run_plugin_action(self, label, callback, paths):
        if not self._blocked(self.current_path, *paths):
            super().run_plugin_action(label, callback, paths)

    def _on_drag_get(self, view, ctx, data, info, time):
        if is_online(self.current_path):
            return view.stop_emission_by_name("drag-data-get")
        super()._on_drag_get(view, ctx, data, info, time)

    # ---- dialog simpan untuk file online ----
    def _is_repo_file(self, path):
        return bool(path) and is_online(path)

    def _load_into_editor(self, path, size_bytes):
        super()._load_into_editor(path, size_bytes)
        remote = self._is_repo_file(path) and self.editor_file == path
        self.btn_save_edit.set_label(tr('Simpan ke…') if remote else tr('Simpan'))
        if remote:
            self.btn_save_edit.set_sensitive(True)

    def save_choice(self):
        path = self.editor_file
        if not self._is_repo_file(path):
            return self.save_editor_file()
        dialog = Gtk.Dialog(title=tr('Simpan {}').format(path.name), transient_for=self, modal=True)
        for label, code in ((tr('Batal'), Gtk.ResponseType.CANCEL), (tr('Unduh ke perangkat'), 1),
                            (tr('Perbarui Drive') if is_drive(path) else tr('Perbarui GitHub'), 2), (tr('Keduanya'), 3)):
            dialog.add_button(label, code)
        dialog.get_content_area().add(Gtk.Label(label=tr('Simpan ke mana?'), margin=18))
        dialog.show_all()
        answer = dialog.run()
        dialog.destroy()
        if answer in (1, 2, 3):
            self.apply_save(answer)

    def apply_save(self, answer):
        """1 = perangkat, 2 = GitHub, 3 = keduanya. Draft selalu disimpan lebih dulu."""
        path = self.editor_file
        if self.editor_dirty:
            self.save_editor_file()
            if self.editor_dirty:
                return
        if answer in (1, 3):
            folder = HOME / "Downloads" if (HOME / "Downloads").is_dir() else HOME
            try:
                target = unique_path(folder / path.name)
                with open(target, "xb") as fh:
                    fh.write(self.storage.read(str(path))[0])
            except OSError as exc:
                return self._error(str(exc))
            self.status_label.set_text(tr('Salinan tersimpan di {}').format(target))
        if answer in (2, 3):
            self._push_file(path)

    def _push_file(self, path):
        repo, sub = self.online.split(str(path))
        pending = self.online.drafts.pending(repo)
        if sub not in pending:
            return self._error(tr('File ini sama dengan yang di GitHub; tidak ada yang dikirim.'))
        if not self._github() or self._busy or self._task:
            return
        renamed = pending[sub]["base"] is None and any(i["sha"] is None for i in pending.values())
        if renamed and not self._confirm(tr('Hanya file ini'), tr('Ada draft hapus yang belum dikirim. Jika file ini hasil ganti nama, pakai Kirim draft. Tetap kirim file ini saja?')):
            return
        message = self._ask(tr('Perbarui GitHub'), tr('Pesan commit:'), tr('Perbarui {}').format(path.name))
        if not message:
            return
        self.online.sending = True

        def job():
            self.online.send(repo, message, [sub])
            self.online.load_list(f"{ROOT}/{repo}")

        def finish(*_):
            self.online.sending = False
            self.refresh()

        self.run_transfer(tr('Memperbarui GitHub'), job, finish, finish, cancellable=False)
