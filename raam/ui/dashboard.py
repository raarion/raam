import shutil
import threading

from gi.repository import GLib, Gtk

from ..core import secrets
from ..core.config import HOME
from ..core.files import human_size, valid_name
from ..core.online import is_online


class DashboardMixin:
    def _setup_views(self):
        """Bungkus tampilan lokal dalam Gtk.Stack bersama dashboard dan penjelajah cloud."""
        root = self.get_child()
        root.remove(self.outer_paned)
        self.views = Gtk.Stack()
        self.cards = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3,
                                 column_spacing=16, row_spacing=16, valign=Gtk.Align.START,
                                 homogeneous=True, margin=28)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.cards)
        self.views.add_named(scroll, "dashboard")
        self.views.add_named(self.outer_paned, "local")
        self.views.add_named(self._build_repos(), "repos")
        root.pack_start(self.views, True, True, 0)
        root.reorder_child(self.views, 1)

    def show_view(self, name):
        self.views.set_visible_child_name(name)
        for child in self.get_titlebar().get_children():
            child.set_sensitive(name == "local")
        if name == "dashboard":
            self.refresh_dashboard()
        self.update_gitbar()
        self.update_onlinebar()

    def in_local(self):
        return self.views.get_visible_child_name() == "local"

    def _card(self, title, subtitle, fraction, buttons):
        frame = Gtk.Frame()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=18)
        name = Gtk.Label(xalign=0)
        name.set_markup(f"<span size='x-large' weight='bold'>{GLib.markup_escape_text(title)}</span>")
        box.add(name)
        box.add(Gtk.Label(label=subtitle, xalign=0, wrap=True))
        if fraction is not None:
            box.add(Gtk.ProgressBar(fraction=fraction))
        row = Gtk.Box(spacing=8)
        for label, callback in buttons:
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _b, c=callback: c())
            row.add(button)
        box.add(row)
        frame.add(box)
        return frame

    def refresh_dashboard(self):
        for child in self.cards.get_children():
            child.destroy()
        use = shutil.disk_usage(HOME)
        self.cards.add(self._card("File sistem", f"{human_size(use.used)} dari {human_size(use.total)} terpakai",
                                  use.used / use.total, [("Buka", lambda: self.show_view("local"))]))
        github = self.plugins.providers.get("github")
        if github:
            if github.user:
                buttons = [("Daftar repo", self.show_repos), ("Repo baru", self.new_repo),
                           ("Penyimpanan", self.show_storage), ("Putuskan", self.disconnect_github)]
                self.cards.add(self._card("GitHub", f"Terhubung sebagai {github.user}  •  cache {human_size(self.online.cache.size())}"
                                          f"  •  {sum(map(len, self.online.drafts.changes.values()))} draft", None, buttons))
            else:
                self.cards.add(self._card("GitHub", "Belum terhubung", None, [("Hubungkan", self.connect_github)]))
        drive = self.plugins.providers.get("gdrive")
        if drive:
            if drive.remote():
                text, fraction = self.drive_quota()
                self.cards.add(self._card("Google Drive", (text or f"Tersambung lewat rclone ({drive.remote()})") + f"  •  {len(self.drive.pending)} draft",
                                          fraction, [("Buka", self.open_drive)]))
            else:
                self.cards.add(self._card("Google Drive", "Belum disetel. Jalankan: rclone config", None, []))
        self.cards.show_all()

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
