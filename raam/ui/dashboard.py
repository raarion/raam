from ..i18n import tr
import shutil
import threading
from datetime import datetime
from pathlib import Path

from gi.repository import Gio, GLib, Gtk

from . import brand

from .. import __version__
from ..core import secrets
from ..core.config import HOME
from ..core.files import human_size, valid_name
from ..core.online import describe, is_drive, is_online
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
        self._four_width = 0  # lebar minimum untuk 4 kartu sejajar
        self._repo_asked = False
        self.cards = Gtk.Grid(column_spacing=16, row_spacing=16, column_homogeneous=True,
                              valign=Gtk.Align.START, margin=28, margin_start=40, margin_end=40)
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
        self.status_label.get_parent().set_visible(name != "dashboard")
        if name == "dashboard":
            self.refresh_dashboard()
            self.set_focus(None)
            GLib.idle_add(lambda: (not self.in_local() and self.set_focus(None)) and False)  # setelah jendela tampil
        elif name == "local":
            self.file_view.grab_focus()  # bukan kotak cari, supaya pintasan bekerja pada file
        self.update_gitbar()
        self.update_onlinebar()

    def in_local(self):
        return self.views.get_visible_child_name() == "local"

    def _reflow(self, _widget, allocation):
        # 4 kolom hanya jika kartu terlebar muat empat kali; tergantung bahasa dan isi
        columns = 4 if allocation.width >= max(1100, self._four_width) else 2
        if columns != self._columns:
            self._columns = columns
            GLib.idle_add(lambda: self._dashboard_changed() or False)

    def _measure(self, cards):
        for card in cards:
            card.show_all()
        widest = max(card.get_preferred_width()[0] for card in cards)
        self._four_width = 4 * widest + 3 * 16 + 2 * 40
        width = self.cards.get_allocated_width()
        if width > 1:
            scroll = self.views.get_child_by_name("dashboard")
            width = scroll.get_allocated_width()
            self._columns = 4 if width >= max(1100, self._four_width) else 2

    # ---- potongan kecil ----
    @staticmethod
    def _label(text, style=None, **props):
        label = Gtk.Label(label=text, xalign=0, **props)
        if style:
            label.get_style_context().add_class(style)
        return label

    @staticmethod
    def _button(text, callback, style=None, icon=None):
        button = Gtk.Button()
        content = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        content.add(Gtk.Label(label=text))
        if icon:
            content.add(brand.image(icon, 14))
        button.add(content)
        if style:
            button.get_style_context().add_class(style)
        button.connect("clicked", lambda _b: callback())
        return button

    @staticmethod
    def _tile(icon, size=22, tone=None):
        box = Gtk.Box(valign=Gtk.Align.CENTER, halign=Gtk.Align.START)
        box.get_style_context().add_class("tile")
        if tone:
            box.get_style_context().add_class(f"tone-{tone}")
        image = brand.image(icon, size)
        image.set_margin_top(9)
        image.set_margin_bottom(9)
        image.set_margin_start(9)
        image.set_margin_end(9)
        box.add(image)
        return box

    def _overflow(self, actions):
        button = Gtk.MenuButton(tooltip_text=tr('Lainnya'), relief=Gtk.ReliefStyle.NONE)
        button.add(brand.image("dots", 16))
        menu = Gtk.Menu()
        for text, callback in actions:
            item = Gtk.MenuItem(label=text)
            item.connect("activate", lambda _i, c=callback: c())
            menu.append(item)
        menu.show_all()
        button.set_popup(menu)
        return button

    def _panel(self):
        card = Gtk.Box()
        card.get_style_context().add_class("card")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=18)
        card.pack_start(inner, True, True, 0)
        return card, inner

    def _storage_card(self, title, icon, big, unit, fraction, note, buttons, badge=None, menu=None):
        card, inner = self._panel()
        head = Gtk.Box(spacing=12)
        head.add(self._tile(icon))
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        names.add(self._label(title, "card-title"))
        if badge:
            names.add(self._label(badge, "badge-ok", halign=Gtk.Align.START))
        head.add(names)
        if menu:
            head.pack_end(self._overflow(menu), False, False, 0)
        inner.add(head)
        value = Gtk.Box(spacing=8)
        value.add(self._label(big, "card-big", ellipsize=3, max_width_chars=14))
        value.add(self._label(unit, "meta-caption", valign=Gtk.Align.END, ellipsize=3))
        inner.add(value)
        if fraction is not None:
            inner.add(Gtk.ProgressBar(fraction=fraction))
        inner.add(self._label(note, "meta-caption", wrap=True, max_width_chars=30))
        row = Gtk.Box(spacing=8, homogeneous=True)
        for text, callback, style, button_icon in buttons:
            row.pack_start(self._button(text, callback, style, button_icon), True, True, 0)
        inner.pack_end(row, False, False, 0)
        return card

    def _repo_count(self, github):
        if not self._repos and not self._repo_asked:
            self._repo_asked = True

            def done(entries):
                self._repos = [e.name for e in entries]
                self._sizes = {e.name: e.size for e in entries}
                self._dashboard_changed()

            self.background(lambda: github.list(""), done)
        return tr('{} repo').format(len(self._repos)) if self._repos else tr('Terhubung')

    def _storage_cards(self):
        use = shutil.disk_usage(HOME)
        yield self._storage_card(
            tr('File sistem'), "folder", human_size(use.free), tr('bebas dari {}').format(human_size(use.total)),
            use.used / use.total, tr('{} terpakai').format(human_size(use.used)),
            [(tr('Buka'), lambda: self.show_view("local"), "primary", "forward")])
        github = self.plugins.providers.get("github")
        if github and github.user:
            waiting = sum(map(len, self.online.drafts.changes.values()))
            yield self._storage_card(
                "GitHub", "github", f"@{github.user}", "", None,
                tr('{}, {} perubahan belum dikirim').format(self._repo_count(github), waiting),
                [(tr('Daftar repo'), self.show_repos, "chip", None), (tr('Repo baru'), self.new_repo, "primary", "plus")],
                badge=tr('Terhubung'), menu=[(tr('Putuskan'), self.disconnect_github)])
        elif github:
            yield self._storage_card("GitHub", "github", tr('Belum'), tr('terhubung'), None,
                                     tr('Sambungkan dengan personal access token.'),
                                     [(tr('Hubungkan'), self.connect_github, "primary", None)])
        drive = self.plugins.providers.get("gdrive")
        if drive and drive.remote():
            used, total = self.drive_quota()
            yield self._storage_card(
                "Google Drive", "drive", human_size(used) if total else "Drive",
                tr('dari {}').format(human_size(total)) if total else "", min(1.0, used / total) if total else None,
                tr('{}% dari kuota').format(used * 100 // total) if total else f"rclone: {drive.remote()}",
                [(tr('Buka Drive'), self.open_drive, "primary", "forward")], badge=tr('Terhubung'),
                menu=[(tr('Perbarui kuota'), self.refresh_quota)])
        elif drive:
            yield self._storage_card("Google Drive", "drive", tr('Belum'), tr('disetel'), None,
                                     tr('Jalankan rclone config di terminal.'), [])
        files, limit = self.online.cache.files(), self.online.cache.limit
        size = self.online.cache.size()
        yield self._storage_card(
            "Cache", "cache", human_size(size), tr('dari {}').format(human_size(limit)), min(1.0, size / limit),
            tr('{}% terpakai, {} file').format(size * 100 // limit, len(files)),
            [(tr('Kelola'), self.show_storage, "chip", None), (tr('Bersihkan'), self.clear_cache, "primary", None)])

    def _heading(self, inner, title, note):
        inner.add(self._label(title, "section-title"))
        inner.add(self._label(note, "meta-caption"))

    def _list_row(self, icon, title, note, callback, badge=None):
        button = Gtk.Button()
        button.get_style_context().add_class("row")
        line = Gtk.Box(spacing=12)
        line.add(self._tile(icon, 18))
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        texts.add(self._label(title, "row-title", ellipsize=3))
        texts.add(self._label(note, "meta-caption", ellipsize=3))
        line.pack_start(texts, True, True, 0)
        line.pack_end(brand.image("chevron", 14), False, False, 0)
        if badge:
            line.pack_end(self._label(badge, "badge", valign=Gtk.Align.CENTER), False, False, 0)
        button.add(line)
        button.connect("clicked", lambda _b: callback())
        return button

    def _draft_card(self):
        card, inner = self._panel()
        self._heading(inner, tr('Pusat draft'), tr('Perubahan yang belum dikirim. Tinjau dulu, baru kirim.'))
        for repo, items in sorted(self.online.drafts.changes.items()):
            names = ", ".join(path.rsplit("/", 1)[-1] for path in sorted(items))
            inner.add(self._list_row("github", describe(repo), tr('{} perubahan: {}').format(len(items), names),
                                     lambda r=repo: self.browse_online(r, self.review_drafts), "Draft"))
        if self.drive.pending:
            names = ", ".join(self.drive.describe(i)[1] for i in list(self.drive.pending))
            inner.add(self._list_row("drive", "Google Drive", tr('{} perubahan: {}').format(len(self.drive.pending), names),
                                     self.drive_review, "Draft"))
        if not self.online.drafts.changes and not self.drive.pending:
            inner.add(self._label(tr('Semua sudah terkirim.'), "row-title", margin_top=18))
            inner.add(self._label(tr('Edit file di GitHub atau Drive, dan perubahannya muncul di sini.'),
                                  "meta-caption", wrap=True))
        return card

    def _quick_card(self):
        card, inner = self._panel()
        self._heading(inner, tr('Aksi cepat'), tr('Jalan pintas'))
        active = sum(self.plugins.is_enabled(i) for i in self.plugins.discover())
        for icon, title, note, callback in (
                ("cache", tr('Kelola penyimpanan'), tr('Cache dan salinan offline'), self.show_storage),
                ("plugin", tr('Kelola plugin'), tr('{} plugin aktif').format(active), self.show_plugin_manager),
                ("theme", tr('Ganti tema'), tr('Saat ini: ') + (tr('gelap') if self.dark else tr('terang')),
                 self._switch_theme)):
            inner.add(self._list_row(icon, title, note, callback))
        return card

    def _switch_theme(self):
        self._toggle_theme()
        self.refresh_dashboard()

    def _recent_card(self):
        card, inner = self._panel()
        self._heading(inner, tr('Terakhir dibuka'), tr('File yang baru kamu buka atau simpan'))
        strip = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4,
                            min_children_per_line=2, column_spacing=10, row_spacing=10, homogeneous=True)
        for item in self.recent.items:
            path = Path(item["path"])
            where = "Drive" if is_drive(path) else "GitHub" if is_online(path) else tr('Lokal')
            kind = brand.icon_for_type(Gio.content_type_guess(path.name, None)[0])[5:-9]
            when = datetime.fromtimestamp(item.get("when", 0)).strftime("%d %b, %H:%M")
            strip.add(self._list_row(kind, path.name, f"{where}, {when}", lambda p=path: self.open_recent(p)))
        if self.recent.items:
            inner.add(strip)
        else:
            inner.add(self._label(tr('Belum ada. Klik dua kali sebuah file dan ia muncul di sini.'), "meta-caption"))
        return card

    def _hero(self):
        head = Gtk.Box(spacing=12)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        titles.add(self._label(tr('Selamat datang kembali, Boss {}').format(self.display_name()), "page-title", ellipsize=3))
        titles.add(self._label(tr('Semua penyimpananmu dalam satu tempat.'), "meta-caption"))
        head.pack_start(titles, True, True, 0)
        new = Gtk.MenuButton(valign=Gtk.Align.CENTER)
        new.get_style_context().add_class("primary")
        content = Gtk.Box(spacing=8)
        content.add(brand.image("plus", 14))
        content.add(Gtk.Label(label=tr('Draft baru')))
        new.add(content)
        menu = Gtk.Menu()
        for text, callback in ((tr('Di repo GitHub…'), self.show_repos), (tr('Di Google Drive…'), self.open_drive)):
            item = Gtk.MenuItem(label=text)
            item.connect("activate", lambda _i, c=callback: c())
            menu.append(item)
        menu.show_all()
        new.set_popup(menu)
        head.pack_end(new, False, False, 0)
        return head

    def refresh_dashboard(self):
        for child in self.cards.get_children():
            child.destroy()
        self.user_label.set_text(self.display_name())
        cards = list(self._storage_cards())
        self._measure(cards)
        columns = self._columns
        self.cards.attach(self._hero(), 0, 0, columns, 1)
        row = 1
        for number, card in enumerate(cards):
            self.cards.attach(card, number % columns, row + number // columns, 1, 1)
        row += number // columns + 1
        if columns == 4:
            self.cards.attach(self._draft_card(), 0, row, 3, 1)
            self.cards.attach(self._quick_card(), 3, row, 1, 1)
        else:
            self.cards.attach(self._draft_card(), 0, row, 2, 1)
            row += 1
            self.cards.attach(self._quick_card(), 0, row, 2, 1)
        self.cards.attach(self._recent_card(), 0, row + 1, columns, 1)
        waiting = len(self.drive.pending) + sum(map(len, self.online.drafts.changes.values()))
        foot = Gtk.Box()
        foot.add(self._label(f"RAAM {__version__}", "meta-caption"))
        foot.pack_end(self._label(tr('{} draft menunggu').format(waiting) if waiting else tr('Tidak ada draft tertunda'),
                                  "meta-caption"), False, False, 0)
        self.cards.attach(foot, 0, row + 2, columns, 1)
        self.cards.show_all()

    # ---- terakhir dibuka ----
    def open_recent(self, path):
        if is_online(path) and not is_drive(path) and not self._github():
            return
        if not is_online(path) and not path.exists():
            self.recent.forget(str(path))
            self.refresh_dashboard()
            return self._error(tr('File itu sudah tidak ada.'))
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
        token = self._ask(tr('Hubungkan GitHub'), tr('Tempel personal access token:'), secret=True)
        if not token:
            return
        github = self.plugins.providers["github"]

        def done(user):
            if not secrets.save("github", token.strip()):
                self._error(tr('Keyring tidak tersedia. Token hanya dipakai sampai RAAM ditutup.'))
            self._dashboard_changed()

        self.background(lambda: github.connect(token), done)

    def disconnect_github(self):
        if self._busy:
            return self._error(tr('Tunggu proses GitHub selesai.'))
        self.plugins.providers["github"].disconnect()
        secrets.clear("github")
        self.recent.forget("/@github")
        self._repos, self._repo_asked = [], False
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
            return self._error(tr('Hubungkan GitHub dulu lewat Dashboard.'))
        name = self._ask(tr('Repo baru'), tr('Nama repo:'))
        if not name:
            return
        if not valid_name(name):
            return self._error(tr('Nama repo tidak valid.'))
        private = self._confirm(tr('Visibilitas'), tr('Jadikan privat?\n(Pilih tidak untuk repo publik.)'))
        self.background(lambda: github.create_repo(name, private),
                        self.open_repo)
