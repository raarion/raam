"""Kumpulan dialog GitHub (§14 Fase 2): Buat Repo, Clone, Commit & Push,
Branch, Pull Request.

Semua dialog GTK 3; operasi panjang dijalankan lewat AppContext.runner
(thread latar, callback kembali ke main loop). Pesan error mengikuti pola
tiga komponen §11.4.f melalui callback on_error milik MainWindow.
"""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from raam.context import AppContext
from raam.core.errors import RaamError
from raam.core.git_client import GitClient
from raam.core.validators import validate_repo_name
from raam.providers.github import GithubProvider


def _margins(box: Gtk.Box) -> None:
    """Margin standar konten dialog (padat 12px, KONTRAK-DESAIN §6)."""
    box.set_margin_top(12)
    box.set_margin_bottom(12)
    box.set_margin_start(12)
    box.set_margin_end(12)
    box.set_spacing(10)


def _status_label() -> Gtk.Label:
    label = Gtk.Label(label="", xalign=0.0)
    label.set_line_wrap(True)
    return label


def _folder_picker() -> tuple[Gtk.Box, Gtk.FileChooserButton]:
    baris = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    chooser = Gtk.FileChooserButton(
        title="Pilih folder", action=Gtk.FileChooserAction.SELECT_FOLDER
    )
    chooser.set_hexpand(True)
    baris.pack_start(Gtk.Label(label="Folder", xalign=0.0), False, False, 0)
    baris.pack_start(chooser, True, True, 0)
    return baris, chooser


class CreateRepoDialog(Gtk.Dialog):
    """Buat repo baru di akun GitHub aktif (`gh repo create`)."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        ctx: AppContext,
        provider: GithubProvider,
        on_error,
    ) -> None:
        super().__init__(title="Buat Repo GitHub", transient_for=parent, modal=True)
        self.add_buttons("Batal", Gtk.ResponseType.CANCEL)
        self._ctx = ctx
        self._provider = provider
        self._on_error = on_error

        box = self.get_content_area()
        _margins(box)
        self._nama = Gtk.Entry()
        self._nama.set_placeholder_text("nama-repo-baru")
        self._nama.set_activates_default(True)
        self._deskripsi = Gtk.Entry()
        self._deskripsi.set_placeholder_text("deskripsi singkat (opsional)")
        self._privat = Gtk.RadioButton(label="Privat")
        self._publik = Gtk.RadioButton(group=self._privat, label="Publik")
        self._privat.set_active(True)

        baris_visi = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        baris_visi.pack_start(self._privat, False, False, 0)
        baris_visi.pack_start(self._publik, False, False, 0)

        box.add(Gtk.Label(label="Nama repo", xalign=0.0))
        box.add(self._nama)
        box.add(Gtk.Label(label="Deskripsi", xalign=0.0))
        box.add(self._deskripsi)
        box.add(Gtk.Label(label="Visibilitas", xalign=0.0))
        box.add(baris_visi)
        self._status = _status_label()
        box.add(self._status)

        self.add_button("Buat Repo", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()

    def _on_response(self, _dialog: Gtk.Dialog, response: int) -> None:
        if response != Gtk.ResponseType.OK:
            self.destroy()
            return
        try:
            nama = validate_repo_name(self._nama.get_text().strip())
        except ValueError as exc:
            self._status.set_text(str(exc))
            return
        self._status.set_text("Membuat repo…")
        deskripsi = self._deskripsi.get_text().strip()
        privat = self._privat.get_active()

        def kerja() -> str:
            return self._provider.create_repo(nama, deskripsi, privat)

        def sukses(url: str) -> None:
            self._status.set_text(f"Repo dibuat: {url}")

        def gagal(exc: Exception) -> None:
            self._status.set_text("Gagal membuat repo — lihat dialog error.")
            self._on_error(exc)

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)


class CloneDialog(Gtk.Dialog):
    """Clone repo akun aktif ke folder pilihan user (`gh repo clone`)."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        ctx: AppContext,
        provider: GithubProvider,
        on_error,
    ) -> None:
        super().__init__(title="Clone Repo GitHub", transient_for=parent, modal=True)
        self.add_buttons("Batal", Gtk.ResponseType.CANCEL)
        self._ctx = ctx
        self._provider = provider
        self._on_error = on_error

        box = self.get_content_area()
        _margins(box)
        self._combo = Gtk.ComboBoxText()
        self._combo.set_hexpand(True)
        self._combo.append("", "memuat daftar repo…")
        self._combo.set_active(0)
        box.add(Gtk.Label(label="Repo (akun gh aktif)", xalign=0.0))
        box.add(self._combo)

        baris, self._chooser = _folder_picker()
        box.add(baris)
        self._status = _status_label()
        box.add(self._status)

        self.add_button("Clone", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()
        self._muat_repo()

    def _muat_repo(self) -> None:
        def kerja() -> list[str]:
            return [str(r.get("name", "")) for r in self._provider.list_repos()]

        def sukses(nama_repo: list[str]) -> None:
            for child in self._combo.get_children():
                self._combo.remove(child)
            if not nama_repo:
                self._combo.append("", "Belum ada repo — hubungkan GitHub")
                self._combo.set_active(0)
                return
            for nama in nama_repo:
                self._combo.append(nama, nama)
            self._combo.set_active(0)

        def gagal(exc: Exception) -> None:
            self._on_error(exc)
            self._status.set_text("Daftar repo gagal dimuat — lihat dialog error.")

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)

    def _on_response(self, _dialog: Gtk.Dialog, response: int) -> None:
        if response != Gtk.ResponseType.OK:
            self.destroy()
            return
        nama = self._combo.get_active_id() or ""
        if not nama or " " in nama:
            self._status.set_text("Pilih repo dari daftar terlebih dahulu.")
            return
        folder = self._chooser.get_filename()
        if not folder:
            self._status.set_text("Pilih folder tujuan clone.")
            return
        self._status.set_text(f"Cloning {nama}…")

        def kerja() -> Path:
            return self._provider.clone(nama, Path(folder))

        def sukses(tujuan: Path) -> None:
            self._status.set_text(f"Tersimpan di {tujuan}")

        def gagal(exc: Exception) -> None:
            self._status.set_text("Clone gagal — lihat dialog error.")
            self._on_error(exc)

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)


class CommitDialog(Gtk.Dialog):
    """Commit & Push perubahan di folder clone (`git add/commit/push`)."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        ctx: AppContext,
        git: GitClient,
        on_error,
    ) -> None:
        super().__init__(title="Commit & Push", transient_for=parent, modal=True)
        self.add_buttons("Batal", Gtk.ResponseType.CANCEL)
        self._ctx = ctx
        self._git = git
        self._on_error = on_error

        box = self.get_content_area()
        _margins(box)
        baris, self._chooser = _folder_picker()
        box.add(baris)

        btn_status = Gtk.Button(label="Muat Status")
        btn_status.connect("clicked", self._on_muat_status)
        box.add(btn_status)

        self._view = Gtk.TextView()
        self._view.set_editable(False)
        self._view.set_cursor_visible(False)
        self._view.set_monospace(True)
        self._view.set_left_margin(8)
        self._view.set_right_margin(8)
        gulir = Gtk.ScrolledWindow()
        gulir.set_size_request(-1, 140)
        gulir.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        gulir.add(self._view)
        box.add(gulir)

        box.add(Gtk.Label(label="Pesan commit", xalign=0.0))
        self._pesan = Gtk.Entry()
        self._pesan.set_placeholder_text("mis. perbaiki tautan README")
        box.add(self._pesan)
        self._status = _status_label()
        box.add(self._status)

        self.add_button("Commit & Push", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()

    def _folder(self) -> str:
        return self._chooser.get_filename() or ""

    def _set_view_text(self, teks: str) -> None:
        self._view.get_buffer().set_text(teks)

    def _on_muat_status(self, _btn: Gtk.Button) -> None:
        folder = self._folder()
        if not folder:
            self._status.set_text("Pilih folder clone dulu.")
            return

        def kerja():
            return self._git.status(folder)

        def sukses(status) -> None:  # type: ignore[no-untyped-def]
            teks = status.summary() or "(bukan repo git)"
            berkas = sorted(set(status.changed) | set(status.staged))
            if berkas:
                teks += "\n" + "\n".join(f"• {b}" for b in berkas[:50])
            else:
                teks += "\n(tree bersih)"
            self._set_view_text(teks)
            self._status.set_text("Status dimuat.")

        def gagal(exc: Exception) -> None:
            self._on_error(exc)

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)

    def _on_response(self, _dialog: Gtk.Dialog, response: int) -> None:
        if response != Gtk.ResponseType.OK:
            self.destroy()
            return
        folder = self._folder()
        pesan = self._pesan.get_text().strip()
        if not folder:
            self._status.set_text("Pilih folder clone dulu.")
            return
        if not pesan:
            self._status.set_text("Pesan commit wajib diisi.")
            return
        self._status.set_text("Menyimpan & mendorong…")

        def kerja():
            status = self._git.status(folder)
            if status.dirty == 0:
                raise RaamError(
                    "Tidak ada perubahan untuk di-commit",
                    "working tree bersih — tidak ada berkas berubah maupun staged",
                    "ubah berkas dulu di editor, tekan Muat Status, lalu Commit & Push.",
                )
            self._git.add(folder, sorted(set(status.changed) | set(status.staged)))
            self._git.commit(folder, pesan)
            self._git.push(folder)
            return self._git.status(folder)

        def sukses(status) -> None:  # type: ignore[no-untyped-def]
            self._status.set_text(f"Terdorong ke origin · {status.summary()}")

        def gagal(exc: Exception) -> None:
            self._status.set_text("Commit & Push gagal — lihat dialog error.")
            self._on_error(exc)

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)


class BranchDialog(Gtk.Dialog):
    """Lihat branch, buat branch baru, atau pindah branch di folder clone."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        ctx: AppContext,
        git: GitClient,
        on_error,
    ) -> None:
        super().__init__(title="Branch", transient_for=parent, modal=True)
        self.add_buttons("Batal", Gtk.ResponseType.CANCEL)
        self._ctx = ctx
        self._git = git
        self._on_error = on_error

        box = self.get_content_area()
        _margins(box)
        baris, self._chooser = _folder_picker()
        box.add(baris)

        btn_status = Gtk.Button(label="Muat Branch")
        btn_status.connect("clicked", self._on_muat)
        box.add(btn_status)

        self._daftar = Gtk.TextView()
        self._daftar.set_editable(False)
        self._daftar.set_cursor_visible(False)
        self._daftar.set_monospace(True)
        gulir = Gtk.ScrolledWindow()
        gulir.set_size_request(-1, 120)
        gulir.add(self._daftar)
        box.add(gulir)

        baris_baru = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._nama_baru = Gtk.Entry()
        self._nama_baru.set_placeholder_text("nama branch baru")
        self._nama_baru.set_hexpand(True)
        btn_buat = Gtk.Button(label="Buat & Pindah")
        btn_buat.connect("clicked", self._on_buat)
        baris_baru.pack_start(self._nama_baru, True, True, 0)
        baris_baru.pack_start(btn_buat, False, False, 0)
        box.add(baris_baru)

        self._status = _status_label()
        box.add(self._status)
        self.show_all()

    def _set_daftar(self, teks: str) -> None:
        self._daftar.get_buffer().set_text(teks)

    def _folder(self) -> str:
        return self._chooser.get_filename() or ""

    def _on_muat(self, _btn: Gtk.Button) -> None:
        folder = self._folder()
        if not folder:
            self._status.set_text("Pilih folder clone dulu.")
            return

        def kerja():
            return self._git.branches(folder)

        def sukses(nama_branch: list[str]) -> None:
            self._set_daftar("\n".join(nama_branch) or "(tidak ada branch)")

        def gagal(exc: Exception) -> None:
            self._on_error(exc)

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)

    def _on_buat(self, _btn: Gtk.Button) -> None:
        folder = self._folder()
        nama = self._nama_baru.get_text().strip()
        if not folder:
            self._status.set_text("Pilih folder clone dulu.")
            return
        if not nama:
            self._status.set_text("Isi nama branch baru.")
            return
        self._status.set_text(f"Membuat branch {nama}…")

        def kerja():
            self._git.create_branch(folder, nama)
            return self._git.branches(folder)

        def sukses(nama_branch: list[str]) -> None:
            self._set_daftar("\n".join(nama_branch))
            self._status.set_text(f"Berada di branch {nama}.")

        def gagal(exc: Exception) -> None:
            self._status.set_text("Gagal membuat branch — lihat dialog error.")
            self._on_error(exc)

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)


class PRDialog(Gtk.Dialog):
    """Buat Pull Request dari folder clone (`gh pr create`)."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        ctx: AppContext,
        provider: GithubProvider,
        on_error,
    ) -> None:
        super().__init__(title="Pull Request", transient_for=parent, modal=True)
        self.add_buttons("Batal", Gtk.ResponseType.CANCEL)
        self._ctx = ctx
        self._provider = provider
        self._on_error = on_error

        box = self.get_content_area()
        _margins(box)
        baris, self._chooser = _folder_picker()
        box.add(baris)

        box.add(Gtk.Label(label="Judul", xalign=0.0))
        self._judul = Gtk.Entry()
        self._judul.set_placeholder_text("mis. tambah modul laporan")
        box.add(self._judul)

        box.add(Gtk.Label(label="Deskripsi", xalign=0.0))
        self._isi = Gtk.TextView()
        self._isi.get_buffer().set_text("")
        gulir = Gtk.ScrolledWindow()
        gulir.set_size_request(-1, 100)
        gulir.add(self._isi)
        box.add(gulir)

        baris_base = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        label_base = Gtk.Label(label="Base (kosong = default)", xalign=0.0)
        baris_base.pack_start(label_base, False, False, 0)
        self._base = Gtk.Entry()
        self._base.set_placeholder_text("main")
        baris_base.pack_start(self._base, True, True, 0)
        box.add(baris_base)

        self._status = _status_label()
        box.add(self._status)

        self.add_button("Buat PR", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()

    def _on_response(self, _dialog: Gtk.Dialog, response: int) -> None:
        if response != Gtk.ResponseType.OK:
            self.destroy()
            return
        folder = self._chooser.get_filename()
        judul = self._judul.get_text().strip()
        if not folder:
            self._status.set_text("Pilih folder clone dulu.")
            return
        if not judul:
            self._status.set_text("Judul PR wajib diisi.")
            return
        buffer = self._isi.get_buffer()
        isi = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
        base = self._base.get_text().strip()
        self._status.set_text("Membuat PR…")

        def kerja() -> str:
            return self._provider.create_pull_request(folder, judul, isi, base=base)

        def sukses(url: str) -> None:
            self._status.set_text(f"PR dibuat: {url}")

        def gagal(exc: Exception) -> None:
            self._status.set_text("Gagal membuat PR — lihat dialog error.")
            self._on_error(exc)

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)
