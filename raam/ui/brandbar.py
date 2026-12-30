"""Baris merek: logo, menu, pencarian cepat (Ctrl+K), bantuan, dan identitas."""
from ..i18n import tr
from pathlib import Path

from gi.repository import Gtk

from ..core import identity
from ..core.online import describe, DRIVE_ROOT, is_drive, is_online
from . import brand


class BrandbarMixin:
    def _build_brandbar(self):
        root = self.get_child()
        menubar = root.get_children()[0]
        root.remove(menubar)
        bar = Gtk.Box(spacing=14)
        bar.get_style_context().add_class("brandbar")
        inner = Gtk.Box(spacing=14, margin=8, margin_start=16, margin_end=16)
        home = Gtk.Button(tooltip_text="Dashboard (Ctrl+D)", relief=Gtk.ReliefStyle.NONE, can_focus=False)
        mark = Gtk.Box(spacing=8)
        mark.add(Gtk.Image.new_from_pixbuf(brand.logo(34)))
        name = Gtk.Label(label="RAAM")
        name.get_style_context().add_class("wordmark")
        mark.add(name)
        home.add(mark)
        home.connect("clicked", lambda *_: self.show_view("dashboard"))
        inner.pack_start(home, False, False, 0)
        menubar.set_valign(Gtk.Align.CENTER)
        inner.pack_start(menubar, False, False, 0)

        self.user_label = Gtk.Label(label=self.display_name(), ellipsize=3, max_width_chars=18)
        self.user_label.get_style_context().add_class("userchip")
        self.user_label.set_valign(Gtk.Align.CENTER)
        inner.pack_end(self.user_label, False, False, 0)
        helper = Gtk.Button(tooltip_text=tr('Tentang RAAM'), valign=Gtk.Align.CENTER)
        helper.add(brand.image("help", 18))
        helper.connect("clicked", lambda *_: self._about())
        inner.pack_end(helper, False, False, 0)

        self.finder = Gtk.SearchEntry(placeholder_text=tr('Cari…  Ctrl+K'), width_chars=14, max_width_chars=34,
                                      tooltip_text=tr('Cari di file terakhir, bookmark, draft, dan repo'),
                                      valign=Gtk.Align.CENTER)
        self.finder.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, "raam-search-symbolic")
        self.finder.connect("search-changed", lambda *_: self._search())
        self.finder.connect("activate", lambda *_: self._open_first())
        inner.set_center_widget(self.finder)
        bar.pack_start(inner, True, True, 0)
        root.pack_start(bar, False, False, 0)
        root.reorder_child(bar, 0)

        self.results = Gtk.Popover(relative_to=self.finder, modal=False, position=Gtk.PositionType.BOTTOM)
        self.results_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=6, spacing=2)
        self.results.add(self.results_box)
        self.finder.connect("stop-search", lambda *_: self.results.popdown())
        self._hits = []

    def display_name(self):
        return identity.display_name()

    def focus_search(self):
        self.finder.grab_focus()

    def _search_index(self):
        """(teks, aksi). Hanya hal yang sudah diketahui RAAM, tanpa memindai disk atau jaringan."""
        for item in self.recent.items:
            path = Path(item["path"])
            where = "Drive" if is_drive(path) else "GitHub" if is_online(path) else tr('Lokal')
            yield f"{path.name}  ({where})", lambda p=path: self.open_recent(p)
        for folder in self.bookmarks:
            yield tr('{}  (bookmark)').format(folder), lambda p=Path(folder): (self.show_view("local"), self.navigate(p))
        for repo, items in self.online.drafts.changes.items():
            for name in items:
                yield f"{name}  (draft {describe(repo)})", lambda r=repo: self.browse_online(r, self.review_drafts)
        for ident in list(self.drive.pending):
            yield tr('{}  (draft Drive)').format(self.drive.describe(ident)[1]), self.drive_review
        for repo in self._repos:
            yield f"{repo}  (repo)", lambda r=repo: self.browse_online(r)
        yield f"Google Drive  ({DRIVE_ROOT[2:]})", self.open_drive

    def _search(self):
        for child in self.results_box.get_children():
            child.destroy()
        query = self.finder.get_text().strip().lower()
        self._hits = [h for h in self._search_index() if query in h[0].lower()][:8] if query else []
        if not query:
            return self.results.popdown()
        for text, action in self._hits:
            button = Gtk.ModelButton(text=text)
            button.connect("clicked", lambda _b, a=action: self._open_hit(a))
            self.results_box.add(button)
        if not self._hits:
            self.results_box.add(Gtk.Label(label=tr('Tidak ada yang cocok.'), margin=8))
        self.results_box.show_all()
        self.results.popup()

    def _open_hit(self, action):
        self.results.popdown()
        self.finder.set_text("")
        action()

    def _open_first(self):
        if self._hits:
            self._open_hit(self._hits[0][1])
