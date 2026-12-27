"""GitHub online di panel utama. Semua aksi yang mengubah file diblokir di sini."""
import shutil
from pathlib import Path

from gi.repository import Gdk, Gio, Gtk

from ..core import progress
from ..core.cache import Cache
from ..core.usage import load_cache_mb
from ..core.config import HOME
from ..core.files import human_size, unique_path
from ..core.online import ROOT, OnlineGitHub, Router, is_drive, is_online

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
        self.onlinebar = Gtk.Box(spacing=8, margin=8, no_show_all=True)
        self.online_label = Gtk.Label(xalign=0, ellipsize=3)
        self.online_label.show()
        self.onlinebar.pack_start(self.online_label, True, True, 4)
        for label, cb in (("Kirim draft", self.send_drafts), ("Tinjau draft", self.review_drafts),
                          ("Unggah", self.choose_upload), ("Unggah folder", self.choose_folder_upload),
                          ("Unduh", self.download_selected),
                          ("Simpan offline", self.save_offline), ("Segarkan", self.reload_online),
                          ("Daftar repo", self.show_repos)):
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _b, c=cb: c())
            button.show()
            self.onlinebar.pack_start(button, False, False, 0)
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
                state = f"{count} draft belum dikirim" if count else "tanpa draft"
                self.online_label.set_text(f"{self._online_repo()}  •  online  •  {state}")

    def refresh(self, *args):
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

        self.online.forget(f"{ROOT}/{full}")
        self.repo_status.set_text(f"Membuka {full}…")
        self.background(lambda: self.online.load_list(f"{ROOT}/{full}"), lambda _r: open_it(),
                        lambda: self.repo_status.set_text("Gagal membuka."))

    def navigate(self, target):
        if not is_online(target) or self.online.loaded(target):
            return super().navigate(target)
        if len(self.online.rel(target).split("/")) < 2:
            return self.show_repos()
        self._wanted = str(target)
        self.status_label.set_text("Memuat dari GitHub…")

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
            return self._preview_note(entry.name, "Folder online")
        if ready:
            return super().update_preview(path)
        if entry.size > AUTO_PREVIEW_BYTES:
            return self._preview_note(entry.name, f"{human_size(entry.size)}. Klik dua kali untuk mengunduh.")
        self._preview_note(entry.name, "Mengunduh pratinjau…")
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
            return self.run_transfer(f"Mengunduh {path.name}", lambda: self._mount(path).load_file(str(path)), done)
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
            return self._error("Pilih file (folder belum bisa diunduh; pakai Simpan offline).")
        folder = HOME / "Downloads" if (HOME / "Downloads").is_dir() else HOME

        def job():
            for p in paths:
                progress.step(p.name)
                self._mount(p).load_file(str(p))
                shutil.copyfile(self._mount(p).fetch(str(p)), unique_path(folder / p.name))

        self.run_transfer("Mengunduh", job, lambda _r: self.status_label.set_text(f"{len(paths)} file tersimpan di {folder}"))

    def save_offline(self):
        self.open_repo(self._online_repo())

    def _on_file_button_press(self, view, event):
        if event.button != 3 or not is_online(self.current_path):
            return super()._on_file_button_press(view, event)
        hit = view.get_path_at_pos(int(event.x), int(event.y))
        if hit and not view.get_selection().path_is_selected(hit[0]):
            view.get_selection().unselect_all()
            view.get_selection().select_path(hit[0])
        menu = Gtk.Menu()
        for label, cb in (("Salin", lambda: self.set_clipboard(self.get_selected_paths(), "copy")),
                          ("Potong", lambda: self.set_clipboard(self.get_selected_paths(), "cut")),
                         ("Tempel", self.paste_clipboard), ("Kirim ke…", self.send_to),
                          ("Unduh", self.download_selected), ("Ganti nama…", self.rename_selected),
                          ("Hapus", lambda: self.delete_permanently(self.get_selected_paths())),
                          ("Folder baru…", self.new_folder), ("File baru…", self.new_file),
                          ("Segarkan", self.reload_online)):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda _i, c=cb: c())
            menu.append(item)
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    # ---- menulis ke draft ----
    def _blocked(self, *paths):
        if any(is_online(p) for p in paths):
            self._error("Aksi ini belum tersedia di tampilan online. Pakai Unduh atau Simpan offline.")
            return True
        return False

    def delete_permanently(self, paths):
        if not any(is_online(p) for p in paths):
            return super().delete_permanently(paths)
        names = "\n".join(p.name for p in paths[:8])
        if not self._confirm("Hapus (draft)", f"Tandai untuk dihapus?\n{names}"):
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
        chooser = Gtk.FileChooserNative(title="Unggah folder", transient_for=self,
                                        action=Gtk.FileChooserAction.SELECT_FOLDER)
        chooser.set_select_multiple(True)
        folders = chooser.get_filenames() if chooser.run() == Gtk.ResponseType.ACCEPT else []
        chooser.destroy()
        if folders:
            self.upload([Path(f) for f in folders])

    def choose_upload(self):
        chooser = Gtk.FileChooserNative(title="Unggah file", transient_for=self)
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
            return self._error("Tidak ada draft di repo ini.")
        dialog = Gtk.Dialog(title=f"Draft {repo}", transient_for=self, modal=True)
        dialog.set_default_size(520, 360)
        dialog.add_button("Buang yang dipilih", 1)
        dialog.add_button("Kirim…", 2)
        dialog.add_button("Tutup", Gtk.ResponseType.CLOSE)
        store = Gtk.ListStore(str, str)
        for path, item in sorted(pending.items()):
            kind = "Hapus" if item["sha"] is None else "Baru" if item["base"] is None else "Ubah"
            store.append([kind, path])
        view = Gtk.TreeView(model=store)
        view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        for index, title in enumerate(("Aksi", "File")):
            view.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=index))
        scroll = Gtk.ScrolledWindow()
        scroll.add(view)
        dialog.get_content_area().pack_start(scroll, True, True, 0)
        dialog.show_all()
        answer = dialog.run()
        model, rows = view.get_selection().get_selected_rows()
        chosen = [model[r][1] for r in rows]
        dialog.destroy()
        if answer == 1 and chosen and self._resolve_unsaved():
            self.online.drafts.discard(repo, chosen)
            self._reset_editor()
            if not self.storage.is_dir(str(self.current_path)):
                self.navigate(Path(f"{ROOT}/{repo}"))
            self.refresh()
        elif answer == 2:
            self.send_drafts()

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
            return self._error("Tidak ada draft di repo ini.")
        message = self._ask("Kirim draft", f"{count} perubahan ke {repo}.\nPesan commit:", "Perbarui lewat RAAM")
        if not message:
            return
        self.online.sending = True
        self.online_label.set_text("Mengirim…")

        def finish():
            self.online.sending = False
            self.update_onlinebar()

        def done(_):
            finish()
            self._reset_editor()
            self.browse_online(repo)

        self.run_transfer("Mengirim ke GitHub", lambda: self.online.send(repo, message), done, finish,
                          cancellable=False)

    def save_editor_file(self):
        super().save_editor_file()
        self.update_onlinebar()

    # ---- yang belum didukung online ----
    def paste_clipboard(self):
        if is_online(self.current_path):
            if self.clipboard and self.clipboard_mode == "copy":
                return self.upload(list(self.clipboard))
            return self._error("Ke GitHub hanya bisa menyalin, bukan memindahkan.")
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
        self.btn_save_edit.set_label("Simpan ke…" if remote else "Simpan")
        if remote:
            self.btn_save_edit.set_sensitive(True)

    def save_choice(self):
        path = self.editor_file
        if not self._is_repo_file(path):
            return self.save_editor_file()
        dialog = Gtk.Dialog(title=f"Simpan {path.name}", transient_for=self, modal=True)
        for label, code in (("Batal", Gtk.ResponseType.CANCEL), ("Unduh ke perangkat", 1),
                            ("Perbarui Drive" if is_drive(path) else "Perbarui GitHub", 2), ("Keduanya", 3)):
            dialog.add_button(label, code)
        dialog.get_content_area().add(Gtk.Label(label="Simpan ke mana?", margin=18))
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
            self.status_label.set_text(f"Salinan tersimpan di {target}")
        if answer in (2, 3):
            self._push_file(path)

    def _push_file(self, path):
        repo, sub = self.online.split(str(path))
        pending = self.online.drafts.pending(repo)
        if sub not in pending:
            return self._error("File ini sama dengan yang di GitHub; tidak ada yang dikirim.")
        if not self._github() or self._busy or self._task:
            return
        renamed = pending[sub]["base"] is None and any(i["sha"] is None for i in pending.values())
        if renamed and not self._confirm("Hanya file ini", "Ada draft hapus yang belum dikirim. Jika file ini "
                                         "hasil ganti nama, pakai Kirim draft. Tetap kirim file ini saja?"):
            return
        message = self._ask("Perbarui GitHub", "Pesan commit:", f"Perbarui {path.name}")
        if not message:
            return
        self.online.sending = True

        def job():
            self.online.send(repo, message, [sub])
            self.online.load_list(f"{ROOT}/{repo}")

        def finish(*_):
            self.online.sending = False
            self.refresh()

        self.run_transfer("Memperbarui GitHub", job, finish, finish, cancellable=False)
