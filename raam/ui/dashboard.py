import shutil
import threading
from pathlib import Path

from gi.repository import GLib, Gtk

from ..core import secrets
from ..core.config import HOME
from ..core.files import human_size, valid_name
from ..core.online import is_drive, is_online
from ..core.recent import Recent


class DashboardMixin:
    def _setup_views(self):
        """Bungkus tampilan lokal dalam Gtk.Stack bersama dashboard dan penjelajah cloud."""
        root = self.get_child()
        root.remove(self.outer_paned)
        self.views = Gtk.Stack()
        self.recent = Recent()
        self._reveal = None
        self._columns = 4
        self.cards = Gtk.Grid(column_spacing=16, row_spacing=16, column_homogeneous=True,
                              valign=Gtk.Align.START, margin=28)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.cards)
        scroll.connect("size-allocate", self._reflow)
        self.views.add_named(scroll, "dashboard")
        self.views.add_named(self.outer_paned, "local")
        self.views.add_named(self._build_repos(), "repos")
        root.pack_start(self.views, True, True, 0)
        root.reorder_child(self.views, 1)

    def show_view(self, name):
        self.views.set_visible_child_name(name)
        for child in self.get_titlebar().get_children():
            child.set_visible(name == "local")
        if name == "dashboard":
            self.refresh_dashboard()
        self.update_gitbar()
        self.update_onlinebar()

    def in_local(self):
        return self.views.get_visible_child_name() == "local"

    def _reflow(self, _widget, allocation):
        columns = 4 if allocation.width >= 1000 else 2
        if columns != self._columns:
            self._columns = columns
            GLib.idle_add(lambda: self._dashboard_changed() or False)

    @staticmethod
    def _label(text, style=None, **props):
        label = Gtk.Label(label=text, xalign=0, **props)
        if style:
            label.get_style_context().add_class(style)
        return label

    @staticmethod
    def _button(text, callback, style=None):
        button = Gtk.Button(label=text)
        if style:
            button.get_style_context().add_class(style)
        button.connect("clicked", lambda _b: callback())
        return button

    def _card(self, title, icon, badge=None, body=(), buttons=()):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.get_style_context().add_class("card")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=16)
        head = Gtk.Box(spacing=8)
        head.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR))
        head.add(self._label(title, "card-title", ellipsize=3))
        if badge:
            mark = self._label(badge, "badge")
            mark.set_valign(Gtk.Align.CENTER)
            head.pack_end(mark, False, False, 0)
        inner.add(head)
        for widget in body:
            inner.add(widget)
        if buttons:
            row = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3,
                              column_spacing=4, row_spacing=4)
            for number, (text, callback) in enumerate(buttons):
                row.add(self._button(text, callback, "primary" if number == 0 else "chip"))
            inner.pack_end(row, False, False, 0)
        card.pack_start(inner, True, True, 0)
        return card

    def _text(self, text):
        return self._label(text, "meta-caption", wrap=True, max_width_chars=26)

    def _storage_cards(self):
        use = shutil.disk_usage(HOME)
        yield self._card("File sistem", "drive-harddisk-symbolic", body=[
            self._label(human_size(use.free), "card-big"), self._text(f"bebas dari {human_size(use.total)}"),
            Gtk.ProgressBar(fraction=use.used / use.total)], buttons=[("Buka", lambda: self.show_view("local"))])
        github = self.plugins.providers.get("github")
        if github and github.user:
            yield self._card("GitHub", "network-server-symbolic", "Terhubung", [self._text(f"@{github.user}")],
                             [("Daftar repo", self.show_repos), ("Repo baru", self.new_repo),
                              ("Putuskan", self.disconnect_github)])
        elif github:
            yield self._card("GitHub", "network-server-symbolic", body=[self._text("Belum terhubung")],
                             buttons=[("Hubungkan", self.connect_github)])
        drive = self.plugins.providers.get("gdrive")
        if drive and drive.remote():
            text, fraction = self.drive_quota()
            body = [self._text(text or f"rclone: {drive.remote()}")]
            if fraction is not None:
                body.append(Gtk.ProgressBar(fraction=fraction))
            yield self._card("Google Drive", "folder-remote-symbolic", "Terhubung", body,
                             [("Buka Drive", self.open_drive)])
        elif drive:
            yield self._card("Google Drive", "folder-remote-symbolic",
                             body=[self._text("Belum disetel. Jalankan: rclone config")])
        size, limit = self.online.cache.size(), self.online.cache.limit
        yield self._card("Cache", "folder-download-symbolic", body=[
            self._label(human_size(size), "card-big"), self._text(f"dari batas {human_size(limit)}"),
            Gtk.ProgressBar(fraction=min(1.0, size / limit))],
            buttons=[("Kelola", self.show_storage), ("Bersihkan", self.clear_cache)])

    def _draft_card(self):
        body, total = [], 0

        def section(title, rows, callback):
            line = Gtk.Box(spacing=8)
            line.add(self._label(title, "card-title", ellipsize=3))
            line.pack_end(self._button("Tinjau & kirim", callback, "primary"), False, False, 0)
            body.append(line)
            for kind, name in rows[:4]:
                row = Gtk.Box(spacing=10)
                row.add(self._label(kind, "badge"))
                row.add(self._label(name, ellipsize=2, max_width_chars=48))
                body.append(row)
            if len(rows) > 4:
                body.append(self._text(f"…dan {len(rows) - 4} lagi"))

        for repo, items in sorted(self.online.drafts.changes.items()):
            rows = [("Hapus" if i["sha"] is None else "Baru" if i["base"] is None else "Ubah", path)
                    for path, i in sorted(items.items())]
            total += len(rows)
            section(repo, rows, lambda r=repo: self.browse_online(r, self.review_drafts))
        if self.drive.pending:
            rows = [self.drive.describe(ident) for ident in self.drive.pending]
            total += len(rows)
            section("Google Drive", rows, self.drive_review)
        if not body:
            body = [self._text("Semua sudah terkirim. Perubahan online yang belum dikirim muncul di sini.")]
        return self._card("Pusat draft", "document-send-symbolic", str(total) if total else None, body)

    def _recent_card(self):
        strip = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4,
                            column_spacing=8, row_spacing=8, homogeneous=True)
        for item in self.recent.items:
            path = Path(item["path"])
            where = "Drive" if is_drive(path) else "GitHub" if is_online(path) else "Lokal"
            strip.add(self._button(f"{path.name[:28]}  ·  {where}", lambda p=path: self.open_recent(p), "chip"))
        body = [strip] if self.recent.items else [self._text("Belum ada. File yang kamu buka muncul di sini.")]
        return self._card("Terakhir dibuka", "document-open-recent-symbolic", body=body)

    def refresh_dashboard(self):
        for child in self.cards.get_children():
            child.destroy()
        columns = self._columns
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        head.add(self._label("RAAM", "page-title"))
        head.add(self._label("One room. Every storage.", "meta-caption"))
        self.cards.attach(head, 0, 0, columns, 1)
        row = 1
        for number, card in enumerate(self._storage_cards()):
            self.cards.attach(card, number % columns, row + number // columns, 1, 1)
        row += (number // columns) + 1
        tools = self._card("Aksi cepat", "applications-utilities-symbolic", body=[
            self._button(text, callback, "chip") for text, callback in (
                ("Kelola penyimpanan", self.show_storage), ("Kelola plugin", self.show_plugin_manager),
                ("Ganti tema", self._toggle_theme))])
        if columns == 4:
            self.cards.attach(self._draft_card(), 0, row, 3, 1)
            self.cards.attach(tools, 3, row, 1, 1)
        else:
            self.cards.attach(self._draft_card(), 0, row, 2, 1)
            row += 1
            self.cards.attach(tools, 0, row, 2, 1)
        self.cards.attach(self._recent_card(), 0, row + 1, columns, 1)
        self.cards.show_all()

    # ---- terakhir dibuka ----
    def open_recent(self, path):
        if is_online(path) and not is_drive(path) and not self._github():
            return
        if not is_online(path) and not path.exists():
            self.recent.forget(str(path))
            self.refresh_dashboard()
            return self._error("File itu sudah tidak ada.")
        self.show_view("local")
        self._reveal = path
        if self.current_path == path.parent:
            self.refresh()
        else:
            self.navigate(path.parent)

    def refresh(self, *args):
        super().refresh(*args)
        if self._reveal and self.current_path == self._reveal.parent:
            for row in self.file_store:
                if row[8] == str(self._reveal):
                    self._reveal = None
                    self.file_view.get_selection().unselect_all()
                    self.file_view.get_selection().select_path(row.path)
                    self.file_view.scroll_to_cell(row.path)
                    break

    def _on_row_activated(self, view, row, column):
        path = Path(self.file_store[row][8])
        if not self.storage.is_dir(str(path)):
            self.recent.add(path)
        super()._on_row_activated(view, row, column)

    def save_editor_file(self):
        dirty, path = self.editor_dirty, self.editor_file
        super().save_editor_file()
        if dirty and path and not self.editor_dirty:
            self.recent.add(path)

    def background(self, job, done, fail=None):
        """job() di thread lain; done(hasil) kembali di thread GTK."""
        self._busy += 1

        def finish(result, error):
            self._busy -= 1
            if error is None:
                done(result)
            else:
                if fail:
                    fail()
                self._error(str(error))

        def work():
            try:
                result, error = job(), None
            except Exception as exc:
                result, error = None, exc
            GLib.idle_add(lambda: finish(result, error) or False)

        threading.Thread(target=work, daemon=True).start()

    def restore_github(self):
        github = self.plugins.providers.get("github")
        token = secrets.load("github") if github else None
        if token:
            self.background(lambda: github.connect(token), lambda _u: self._dashboard_changed())

    def _dashboard_changed(self):
        if self.views.get_visible_child_name() == "dashboard":
            self.refresh_dashboard()

    def connect_github(self):
        token = self._ask("Hubungkan GitHub", "Tempel personal access token:", secret=True)
        if not token:
            return
        github = self.plugins.providers["github"]

        def done(user):
            if not secrets.save("github", token.strip()):
                self._error("Keyring tidak tersedia. Token hanya dipakai sampai RAAM ditutup.")
            self._dashboard_changed()

        self.background(lambda: github.connect(token), done)

    def disconnect_github(self):
        if self._busy:
            return self._error("Tunggu proses GitHub selesai.")
        self.plugins.providers["github"].disconnect()
        secrets.clear("github")
        self.recent.forget("/@github")
        self.clear_cache()
        if is_online(self.current_path):
            self.navigate(HOME)
        self.refresh_dashboard()

    def clear_cache(self):
        self.online.cache.clear()
        self.online.forget()
        self.drive.forget()
        if is_online(self.current_path):
            self.navigate(HOME)
        self._dashboard_changed()

    def new_repo(self):
        github = self.plugins.providers.get("github")
        if not github or not github.user:
            return self._error("Hubungkan GitHub dulu lewat Dashboard.")
        name = self._ask("Repo baru", "Nama repo:")
        if not name:
            return
        if not valid_name(name):
            return self._error("Nama repo tidak valid.")
        private = self._confirm("Visibilitas", "Jadikan privat?\n(Pilih tidak untuk repo publik.)")
        self.background(lambda: github.create_repo(name, private),
                        self.open_repo)
