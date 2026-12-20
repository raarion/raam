"""Dialog Kelola Token GitHub (RAAM.md §11.2, gate Fase 2a).

Token hanya disimpan di keyring via CredentialManager. Dialog tidak pernah
menampilkan token: hanya status tersamar (4 karakter terakhir). Kolom token
memakai mode sandi dan dikosongkan setelah disimpan.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from raam.core.credentials import GITHUB_ACCOUNT, CredentialManager
from raam.core.errors import RaamError


class ManageTokenDialog(Gtk.Dialog):
    """Simpan/hapus token GitHub di keyring sistem."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        credentials: CredentialManager,
        on_status=None,
    ) -> None:
        super().__init__(title="Kelola Token GitHub", transient_for=parent, modal=True)
        self.add_buttons("Batal", Gtk.ResponseType.CANCEL, "Tutup", Gtk.ResponseType.OK)
        self._credentials = credentials
        self._on_status = on_status
        self.set_default_size(500, -1)

        box = self.get_content_area()
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.set_spacing(10)

        self._status = Gtk.Label(label="", xalign=0.0)
        self._status.set_line_wrap(True)
        box.add(self._status)

        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        label = Gtk.Label(label="Token baru", xalign=0.0)
        grid.attach(label, 0, 0, 1, 1)

        self._entry = Gtk.Entry()
        self._entry.set_placeholder_text("ghp_… (tempel token akses personal)")
        self._entry.set_visibility(False)  # mode sandi: token tak terlihat di layar
        self._entry.set_hexpand(True)
        grid.attach(self._entry, 1, 0, 1, 1)

        self._toggle = Gtk.CheckButton(label="Tampilkan sesaat (di layar pribadi)")
        self._toggle.connect("toggled", self._on_toggle)
        grid.attach(self._toggle, 1, 1, 1, 1)
        box.add(grid)

        tombol_baris = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_simpan = Gtk.Button(label="Simpan ke Keyring")
        btn_simpan.get_style_context().add_class("suggested-action")
        btn_simpan.connect("clicked", self._on_save)
        btn_hapus = Gtk.Button(label="Hapus Token")
        btn_hapus.connect("clicked", self._on_forget)
        tombol_baris.pack_start(btn_simpan, False, False, 0)
        tombol_baris.pack_end(btn_hapus, False, False, 0)
        box.add(tombol_baris)

        hint = Gtk.Label(xalign=0.0)
        hint.set_line_wrap(True)
        hint.get_style_context().add_class("raam-card-sub")
        hint.set_text(
            "Token tersimpan di keyring sistem — tidak pernah di file config, log, "
            "atau ditampilkan penuh (gate Fase 2a). Buat token di "
            "github.com/settings/tokens (scope: repo). Autentikasi git sekali saja: "
            "`gh auth login` lalu `gh auth setup-git` di terminal."
        )
        box.add(hint)

        self._refresh_status()
        self.show_all()

    # -- handler ---------------------------------------------------------------
    def _refresh_status(self) -> None:
        try:
            self._status.set_text(f"Status: {self._credentials.status_line(GITHUB_ACCOUNT)}")
        except RaamError as exc:
            self._status.set_text(f"Status: {exc.message()}")

    def _on_toggle(self, _btn: Gtk.CheckButton) -> None:
        self._entry.set_visibility(self._toggle.get_active())

    def _on_save(self, _btn: Gtk.Button) -> None:
        token = self._entry.get_text()
        if not token.strip():
            self._status.set_text("Kolom token masih kosong.")
            return
        try:
            tersamar = self._credentials.store_token(GITHUB_ACCOUNT, token)
            self._status.set_text(f"Token tersimpan di keyring ({tersamar}).")
        except RaamError as exc:
            self._status.set_text(exc.message())
        finally:
            self._entry.set_text("")  # bersihkan dari memori widget (gate 2a)
        if self._on_status is not None:
            self._on_status()

    def _on_forget(self, _btn: Gtk.Button) -> None:
        try:
            if self._credentials.forget_token(GITHUB_ACCOUNT):
                self._status.set_text("Token dihapus dari keyring.")
            else:
                self._status.set_text("Tidak ada token tersimpan.")
        except RaamError as exc:
            self._status.set_text(exc.message())
        if self._on_status is not None:
            self._on_status()
