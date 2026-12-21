"""Dialog Google Drive (§14 Fase 3): Setup Remote rclone + Sinkron (SyncDialog)
+ Salin ke… (CopyToDialog).

SetupRemoteDialog — panduan setup remote (RAAM hanya mengonsumsi remote yang
SUDAH dikonfigurasi user via `rclone config`, §9.1); mendeteksi rclone,
menampilkan daftar remote, menyimpan pilihan ke settings.gdrive_remote, dan
menampilkan peringatan mode rclone.conf bila gagal diperbaiki (§11.2.c).

SyncDialog — preview antrean draft (§6.5 alur 5): daftar operasi pending/failed,
catatan staging cache §11.2.m, tombol Sinkron (eksekusi berurutan di thread
latar via execute_queue), Batalkan Terpilih, Ulangi Gagal.

CopyToDialog — salin entri ke penyimpanan lain lewat plan_copy (§6.6): 4 arah
kontrak Fase 3; catatan staging muncul kontekstual untuk arah remote<->remote.

Semua dialog GTK 3; operasi panjang lewat AppContext.runner; error tiga
komponen §11.4.f via callback on_error milik MainWindow.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from raam.context import AppContext
from raam.core.cross_copy import plan_copy
from raam.core.draft_queue import STATUS_FAILED
from raam.core.errors import RaamError
from raam.core.staging import default_staging_dir
from raam.core.sync_exec import build_executors, execute_queue
from raam.core.toolcheck import check_rclone
from raam.core.validators import validate_remote_name
from raam.models.file_entry import FileEntry
from raam.providers.gdrive import GDriveProvider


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


class SetupRemoteDialog(Gtk.Dialog):
    """Deteksi rclone + panduan `rclone config` + pilih remote aktif (§9.1)."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        ctx: AppContext,
        provider: GDriveProvider,
        on_error,
        on_saved=None,
    ) -> None:
        super().__init__(title="Setup Remote Google Drive", transient_for=parent, modal=True)
        self._ctx = ctx
        self._provider = provider
        self._on_error = on_error
        self._on_saved = on_saved

        box = self.get_content_area()
        _margins(box)

        catatan = Gtk.Label(xalign=0.0)
        catatan.set_line_wrap(True)
        catatan.set_text(
            "RAAM memakai remote rclone yang sudah Anda buat — RAAM tidak pernah "
            "membuat remote sendiri (§9.1). Di terminal:\n"
            "  1. `sudo apt install rclone` (bila belum ada)\n"
            "  2. `rclone config` -> n (remote baru) -> nama bebas, tipe `drive`\n"
            "  3. ikuti langkah OAuth di browser\n"
            "Setelah itu tulis nama remote di bawah lalu Simpan."
        )
        box.add(catatan)

        self._status = _status_label()
        box.add(self._status)

        box.add(Gtk.Label(label="Nama remote aktif", xalign=0.0))
        self._nama = Gtk.Entry()
        self._nama.set_text(ctx.settings.gdrive_remote)
        self._nama.set_activates_default(True)
        box.add(self._nama)

        self.add_button("Periksa Ulang", Gtk.ResponseType.APPLY)
        self.add_button("Simpan", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()
        self._periksa()

    def _periksa(self) -> None:
        """Deteksi rclone + daftar remote di thread latar (rclone bisa lambat)."""

        def kerja() -> str:
            info = check_rclone()
            remotes = self._provider.listremotes()
            daftar = ", ".join(remotes) if remotes else "belum ada"
            return f"rclone {info.version_text.split()[-1]} terdeteksi — remote terdaftar: {daftar}"

        def sukses(teks: str) -> None:
            tambahan = self._ctx.rclone_conf_warning
            self._status.set_text(teks + (f" — {tambahan}" if tambahan else ""))

        def gagal(exc: Exception) -> None:
            if isinstance(exc, RaamError):
                self._status.set_text(f"{exc.what} — {exc.action}")
            else:
                self._status.set_text(f"rclone belum siap: {exc}")

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)

    def _on_response(self, _dialog: Gtk.Dialog, response: int) -> None:
        if response == Gtk.ResponseType.APPLY:
            self._periksa()
            return
        if response != Gtk.ResponseType.OK:
            self.destroy()
            return
        nama = self._nama.get_text().strip()
        try:
            validate_remote_name(nama)
        except ValueError as exc:
            self._status.set_text(str(exc))
            return
        self._provider.set_remote(nama)
        self._ctx.settings.gdrive_remote = nama
        self._ctx.save_settings()
        if self._on_saved is not None:
            self._on_saved(nama)
        self.destroy()


class SyncDialog(Gtk.Dialog):
    """Preview antrean draft + eksekusi berurutan (§6.5 alur 5-6, §9.3)."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        ctx: AppContext,
        provider: GDriveProvider,
        on_error,
        on_done=None,
    ) -> None:
        super().__init__(title="Sinkron Google Drive", transient_for=parent, modal=True)
        if provider.queue is None:
            raise RaamError(
                "Antrean draft belum siap",
                "GDriveProvider belum terhubung ke DraftQueue",
                "jalankan ulang RAAM; bila berulang, laporkan sebagai bug.",
            )
        self._ctx = ctx
        self._provider = provider
        self._queue = provider.queue
        self._on_error = on_error
        self._on_done = on_done
        self._sedang_jalan = False

        box = self.get_content_area()
        _margins(box)

        catatan = Gtk.Label(xalign=0.0)
        catatan.set_line_wrap(True)
        staging = str(default_staging_dir())
        catatan.set_text(
            "Operasi dijalankan berurutan satu per satu (§6.5). Untuk salinan lintas "
            f"penyimpanan, berkas sementara disimpan di {staging} (mode 0700, "
            "berkas 0600) dan dihapus tepat setelah terpakai (§11.2.m)."
        )
        catatan.get_style_context().add_class("raam-card-sub")
        box.add(catatan)

        # daftar antrean: id, jenis, sumber, tujuan, status
        self._store = Gtk.ListStore(int, str, str, str, str)
        self._view = Gtk.TreeView(model=self._store)
        self._view.get_selection().set_mode(Gtk.SelectionMode.SINGLE)
        for judul, idx in (("#", 0), ("Operasi", 1), ("Sumber", 2), ("Tujuan", 3), ("Status", 4)):
            sel = Gtk.CellRendererText()
            sel.set_property("ellipsize", 3)  # Pango.EllipsizeMode.END
            kolom = Gtk.TreeViewColumn(judul, sel, text=idx)
            kolom.set_resizable(True)
            self._view.append_column(kolom)
        scroll = Gtk.ScrolledWindow()
        scroll.set_size_request(560, 220)
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self._view)
        box.add(scroll)

        self._progress = _status_label()
        box.add(self._progress)

        baris_aksi = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._btn_batalkan = Gtk.Button(label="Batalkan Terpilih")
        self._btn_batalkan.connect("clicked", self._on_batalkan)
        self._btn_ulangi = Gtk.Button(label="Ulangi Gagal")
        self._btn_ulangi.connect("clicked", self._on_ulangi)
        baris_aksi.pack_start(self._btn_batalkan, False, False, 0)
        baris_aksi.pack_start(self._btn_ulangi, False, False, 0)
        box.add(baris_aksi)

        self._btn_sinkron = Gtk.Button(label="Sinkron Sekarang")
        self._btn_sinkron.get_style_context().add_class("suggested-action")
        self._btn_sinkron.connect("clicked", self._on_sinkron)
        box.add(self._btn_sinkron)

        self._isi_antrean()
        self.connect("response", self._on_response)
        self.show_all()

    # -- isi daftar ---------------------------------------------------------------
    def _isi_antrean(self) -> None:
        self._store.clear()
        pending = self._queue.pending(self._provider.id)
        gagal = self._queue.list_ops(self._provider.id, status=STATUS_FAILED)
        for op in pending:
            self._store.append(
                [op.id, op.op_type, op.src_path or "(memori)", op.dst_path, op.status]
            )
        for op in gagal:
            self._store.append(
                [op.id, op.op_type, op.src_path or "(memori)", op.dst_path, op.status]
            )
        jumlah = len(pending)
        gagal_n = len(gagal)
        if jumlah == 0 and gagal_n == 0:
            self._progress.set_text("Antrean kosong — tidak ada yang perlu disinkronkan.")
            self._btn_sinkron.set_sensitive(False)
            self._btn_batalkan.set_sensitive(False)
            self._btn_ulangi.set_sensitive(False)
        else:
            teks = f"{jumlah} operasi tertunda"
            if gagal_n:
                teks += f" · {gagal_n} gagal"
            self._progress.set_text(teks)

    # -- aksi daftar -----------------------------------------------------------------
    def _on_batalkan(self, _btn: Gtk.Button) -> None:
        model, iterasi = self._view.get_selection().get_selected()
        if iterasi is None:
            return
        op_id = int(model[iterasi][0])
        self._queue.cancel(op_id)
        self._isi_antrean()

    def _on_ulangi(self, _btn: Gtk.Button) -> None:
        n = self._queue.retry_failed(self._provider.id)
        if n == 0:
            self._progress.set_text("Tidak ada entri gagal untuk diulangi.")
        self._isi_antrean()

    # -- eksekusi berurutan (§6.5 alur 5) ---------------------------------------------
    def _on_sinkron(self, _btn: Gtk.Button) -> None:
        if self._sedang_jalan:
            return
        self._sedang_jalan = True
        self._btn_sinkron.set_sensitive(False)
        self._btn_batalkan.set_sensitive(False)
        self._btn_ulangi.set_sensitive(False)
        eksekutor = build_executors(self._ctx.gdrive, self._ctx.github, self._ctx.staging)

        def kerja() -> tuple[int, int]:
            return execute_queue(self._queue, self._provider.id, eksekutor)

        def sukses(hasil: tuple[int, int]) -> None:
            sukses_n, gagal_n = hasil
            self._sedang_jalan = False
            self._btn_sinkron.set_sensitive(True)
            teks = f"Selesai: {sukses_n} sukses, {gagal_n} gagal."
            if gagal_n:
                teks += " Lihat detail di daftar."
            self._progress.set_text(teks)
            self._btn_ulangi.set_sensitive(gagal_n > 0)
            self._btn_batalkan.set_sensitive(True)
            self._isi_antrean()
            if self._on_done is not None:
                self._on_done(sukses_n, gagal_n)

        def gagal(exc: Exception) -> None:
            self._sedang_jalan = False
            self._btn_sinkron.set_sensitive(True)
            self._btn_batalkan.set_sensitive(True)
            self._btn_ulangi.set_sensitive(True)
            self._on_error(exc)

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)

    def _on_response(self, _dialog: Gtk.Dialog, response: int) -> None:
        # eksekusi jalan di thread latar (AsyncRunner); menutup dialog aman kapan pun
        self.destroy()


class CopyToDialog(Gtk.Dialog):
    """Salin entri ke penyimpanan lain lewat antrean draft (4 arah §6.6)."""

    def __init__(  # type: ignore[no-untyped-def]
        self,
        parent,
        ctx: AppContext,
        src_provider_id: str,
        entry: FileEntry,
        on_error,
        on_staged=None,
    ) -> None:
        super().__init__(title=f"Salin '{entry.name}' ke…", transient_for=parent, modal=True)
        self._ctx = ctx
        self._src_provider_id = src_provider_id
        self._entry = entry
        self._on_error = on_error
        self._on_staged = on_staged

        box = self.get_content_area()
        _margins(box)

        box.add(Gtk.Label(label="Penyimpanan tujuan", xalign=0.0))
        self._rb_lokal = Gtk.RadioButton(label="Lokal")
        self._rb_github = Gtk.RadioButton(
            group=self._rb_lokal, label="GitHub (owner/repo@branch/folder)"
        )
        self._rb_drive = Gtk.RadioButton(
            group=self._rb_lokal, label="Google Drive (folder di remote)"
        )
        if src_provider_id == "local":
            self._rb_drive.set_active(True)
        else:
            self._rb_lokal.set_active(True)
        for radio in (self._rb_lokal, self._rb_github, self._rb_drive):
            radio.connect("toggled", self._on_target_changed)
            box.add(radio)

        box.add(Gtk.Label(label="Folder tujuan", xalign=0.0))
        self._dst = Gtk.Entry()
        self._dst.set_activates_default(True)
        box.add(self._dst)

        self._catatan = Gtk.Label(xalign=0.0)
        self._catatan.set_line_wrap(True)
        self._catatan.get_style_context().add_class("raam-card-sub")
        box.add(self._catatan)

        self._status = Gtk.Label(label="", xalign=0.0)
        self._status.set_line_wrap(True)
        box.add(self._status)

        self.add_button("Batal", Gtk.ResponseType.CANCEL)
        self.add_button("Tambahkan ke Antrean", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()
        self._on_target_changed()

    # -- catatan kontekstual (§11.2.m: staging disebut sebelum eksekusi) --------------
    def _target(self) -> str:
        if self._rb_lokal.get_active():
            return "local"
        if self._rb_github.get_active():
            return "github"
        return "gdrive"

    def _on_target_changed(self, _radio: Gtk.RadioButton | None = None) -> None:
        src = self._src_provider_id
        dst = self._target()
        if dst == "local":
            self._dst.set_placeholder_text("mis. /home/user/Dokumen (folder lokal)")
        elif dst == "github":
            self._dst.set_placeholder_text("mis. raarion/raam@main/docs")
        else:
            self._dst.set_placeholder_text("mis. docs atau Arsip-2026 (kosong = akar remote)")
        lintas_remote = {src, dst} >= {"github", "gdrive"} and src != dst
        if lintas_remote:
            self._catatan.set_text(
                "Salinan lintas penyimpanan remote melewati cache sementara "
                f"{default_staging_dir()} (mode 0700) — berkas dihapus tepat "
                "setelah terpakai (§11.2.m). Eksekusi terjadi saat Sinkron."
            )
        elif dst == "github":
            self._catatan.set_text(
                "Salinan ke GitHub dieksekusi lewat folder clone lokal: berkas "
                "disalin, di-commit, lalu di-push saat Sinkron. Clone repo dulu "
                "(menu GitHub -> Clone Repo)."
            )
        elif dst == "local":
            self._catatan.set_text("Berkas diunduh ke folder lokal pilihan Anda saat Sinkron.")
        else:
            self._catatan.set_text(
                "Berkas diunggah ke Google Drive saat Sinkron (draft ditambahkan "
                "ke antrean, belum dikirim sekarang — §9.3)."
            )

    # -- aksi --------------------------------------------------------------------------
    def _on_response(self, _dialog: Gtk.Dialog, response: int) -> None:
        if response != Gtk.ResponseType.OK:
            self.destroy()
            return
        dst = self._target()
        try:
            folder = self._dst.get_text().strip()
            if dst == "local" and not folder:
                raise ValueError("Folder tujuan kosong — isi folder lokal tujuan.")
            ops = plan_copy(
                self._ctx.queue,
                self._ctx.staging,
                self._src_provider_id,
                self._entry.path,
                self._entry.is_dir,
                dst,
                folder,
                github=self._ctx.github,
            )
        except ValueError as exc:
            self._status.set_text(str(exc))
            return
        except RaamError as exc:
            self._status.set_text("")
            self._on_error(exc)
            return
        if self._on_staged is not None:
            self._on_staged(len(ops))
        self.destroy()
