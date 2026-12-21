"""Dashboard kartu penyimpanan (RAAM.md §7.1, KONTRAK-DESAIN §6).

Anti-monotoni: kartu Local dominan (span penuh baris pertama); kartu GitHub
dan Google Drive aktif (Fase 2-3) — kartu "+ Tambah penyimpanan" hanya ghost
dengan state jujur (v1.1+: Dropbox/OneDrive, §5.3), tanpa angka rekayasa (§8).
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk

from raam.context import AppContext
from raam.resources.icons import icon_pixbuf
from raam.ui.chips import make_chip


class Dashboard(Gtk.ScrolledWindow):
    """Halaman dashboard: chip ringkas + kartu penyimpanan."""

    def __init__(self, ctx: AppContext, on_open_storage) -> None:  # type: ignore[no-untyped-def]
        super().__init__()
        self._ctx = ctx
        self._on_open_storage = on_open_storage
        self._file_counts: dict[str, Gtk.Label] = {}

        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.get_style_context().add_class("raam-root")

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        outer.set_margin_top(24)
        outer.set_margin_bottom(32)
        outer.set_margin_start(32)
        outer.set_margin_end(32)

        self._chips_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        outer.pack_start(self._chips_box, False, False, 0)

        grid = Gtk.Grid(row_spacing=18, column_spacing=18, halign=Gtk.Align.FILL)
        outer.pack_start(grid, True, True, 0)
        self._grid = grid

        row = 0
        col = 0
        for provider in ctx.storage_providers():
            card = self._build_card(provider)
            span = 3 if provider.id == "local" else 1
            grid.attach(card, col, row, span, 1)
            col += span
            if col >= 3:
                col = 0
                row += 1
        ghost = self._build_ghost_card()
        grid.attach(ghost, col, row, max(1, 3 - col), 1)

        self.add(outer)
        self._build_chips()

    # -- chip ------------------------------------------------------------------
    def _build_chips(self) -> None:
        n_storage = len(self._ctx.storage_providers())
        self._chip_pen = make_chip(f"{n_storage} penyimpanan", "Penyimpanan terhubung")
        self._chip_staged = make_chip(
            "0 sinkron tertunda", "Antrean draft — tekan Sinkron di menu Drive"
        )
        self._chips_box.pack_start(self._chip_pen, False, False, 0)
        self._chips_box.pack_start(self._chip_staged, False, False, 0)
        self._chips_box.show_all()

    # -- kartu -------------------------------------------------------------------
    def _build_card(self, provider) -> Gtk.EventBox:  # type: ignore[no-untyped-def]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.FILL)
        box.get_style_context().add_class("raam-card")
        if provider.id == "local":
            box.get_style_context().add_class("raam-card-primer")

        icon = Gtk.Image()
        pixbuf = icon_pixbuf(provider.icon_name, 32) or icon_pixbuf("folder", 32)
        if pixbuf is not None:
            icon.set_from_pixbuf(pixbuf)
        icon.set_halign(Gtk.Align.START)
        box.pack_start(icon, False, False, 0)

        title = Gtk.Label(label=provider.label, xalign=0.0)
        title.get_style_context().add_class("raam-card-title")
        box.pack_start(title, False, False, 0)

        if provider.id == "local":
            sub_text = "~/"
        elif provider.id == "github":
            sub_text = "gh + git"
        elif provider.id == "gdrive":
            sub_text = "rclone"
        else:
            sub_text = provider.label
        sub = Gtk.Label(label=sub_text, xalign=0.0)
        sub.get_style_context().add_class("raam-card-sub")
        box.pack_start(sub, False, False, 0)

        if provider.id == "local":
            count_label = Gtk.Label(label="≈ menghitung berkas… (perkiraan)", xalign=0.0)
        elif provider.id == "gdrive":
            count_label = Gtk.Label(label="jumlah berkas via rclone (cache 24 jam)", xalign=0.0)
        else:
            count_label = Gtk.Label(label="repo dari akun gh aktif", xalign=0.0)
        count_label.get_style_context().add_class("raam-card-sub")
        box.pack_start(count_label, False, False, 0)
        self._file_counts[provider.id] = count_label

        badge = Gtk.Label(label="● siap", xalign=0.0)
        badge.get_style_context().add_class("raam-badge")
        badge.set_halign(Gtk.Align.START)
        box.pack_start(badge, False, False, 0)

        ev = Gtk.EventBox()
        ev.add(box)
        ev.set_can_focus(True)
        ev.connect("button-press-event", self._on_card_click, provider.id)
        ev.connect("key-press-event", self._on_card_key, provider.id)
        return ev

    def _build_ghost_card(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("raam-card")
        title = Gtk.Label(label="+ Tambah penyimpanan", xalign=0.0)
        title.get_style_context().add_class("raam-card-title")
        sub = Gtk.Label(label="Dropbox/OneDrive menyusul di v1.1+", xalign=0.0)
        sub.get_style_context().add_class("raam-card-sub")
        box.pack_start(title, False, False, 0)
        box.pack_start(sub, False, False, 0)
        box.set_sensitive(True)
        box.set_tooltip_text("Rencana v1.1+ (RENCANA §6): Dropbox, OneDrive, WebDAV")
        return box

    # -- interaksi ------------------------------------------------------------
    def _on_card_click(self, _ev: Gtk.EventBox, event: Gdk.EventButton, pid: str) -> bool:
        if event.button == Gdk.BUTTON_PRIMARY:
            self._on_open_storage(pid)
            return True
        return False

    def _on_card_key(self, _ev: Gtk.EventBox, event: Gdk.EventKey, pid: str) -> bool:
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_space, Gdk.KEY_KP_Enter):
            self._on_open_storage(pid)
            return True
        return False

    # -- pembaruan angka (§6.7: cache + "≈ perkiraan") ---------------------------
    def set_file_count(self, provider_id: str, count: int, truncated: bool) -> None:
        """Tampilkan angka dari cache dengan kata 'perkiraan'."""
        label = self._file_counts.get(provider_id)
        if label is None:
            return
        if truncated:
            text = f"≥ {count:,} berkas (perkiraan)"
        else:
            text = f"≈ {count:,} berkas (perkiraan)"
        label.set_text(text)

    def set_provider_note(self, provider_id: str, note: str) -> None:
        """Catatan jujur pada kartu (mis. Drive belum siap) — tanpa angka rekayasa."""
        label = self._file_counts.get(provider_id)
        if label is not None:
            label.set_text(note)

    def set_staged_count(self, pending: int, failed: int = 0) -> None:
        """Perbarui chip antrean draft (badge staged §9.3, teks jujur §8)."""
        if pending == 0 and failed == 0:
            self._chip_staged.set_text("0 sinkron tertunda")
        elif failed:
            self._chip_staged.set_text(f"{pending} tertunda · {failed} gagal")
        else:
            self._chip_staged.set_text(f"{pending} sinkron tertunda")
