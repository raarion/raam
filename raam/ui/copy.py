"""Salin antar penyimpanan (lokal, GitHub, Drive). Ditumpuk paling atas."""
import tempfile
from pathlib import Path

from gi.repository import Gtk

from ..core import copytree
from ..core.config import HOME
from ..core.files import human_size
from ..core.online import DRIVE_ROOT, ROOT, is_drive, is_online


class CopyMixin:
    def set_clipboard(self, paths, mode):
        if not any(is_online(p) for p in paths):
            return super().set_clipboard(paths, mode)
        if mode != "copy":
            return self._error("Antar penyimpanan hanya bisa menyalin, belum memindahkan.")
        self.clipboard, self.clipboard_mode = list(paths), "copy"
        self.status_label.set_text(f"{len(paths)} item disalin ke clipboard")

    def paste_clipboard(self):
        items = self.clipboard or []
        if not (is_online(self.current_path) or any(is_online(p) for p in items)):
            return super().paste_clipboard()
        if self.clipboard_mode != "copy":
            return self._error("Antar penyimpanan hanya bisa menyalin. Pakai Salin, bukan Potong.")
        self.cross_copy(items, self.current_path)

    def transfer(self, items, folder, mode, after=None):
        if not (is_online(folder) or any(is_online(p) for p in items)):
            return super().transfer(items, folder, mode, after)
        if mode != "copy":
            return self._error("Antar penyimpanan hanya bisa menyalin, bukan memindahkan.")
        self.cross_copy(items, folder)

    def upload(self, files):
        self.cross_copy(files, self.current_path)

    def cross_copy(self, sources, dest):
        sources = [Path(s) for s in sources]
        if not sources:
            return
        if self._busy or self._task or self.online.sending or self.drive.sending:
            return self._error("Tunggu proses yang sedang berjalan.")
        if any(is_online(p) and not is_drive(p) for p in [*sources, dest]) and not self._github():
            return
        if str(dest) == ROOT:
            return self._error("Pilih repo tujuan dulu.")
        cache = self.online.cache.root.parent
        cache.mkdir(parents=True, exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=cache, prefix="salin-")
        self.status_label.set_text("Menghitung yang akan disalin…")

        def stop(*_):
            folder.cleanup()
            self.refresh()

        def prepare():
            if is_online(dest):
                self._mount(dest).load_list(str(dest))
            return copytree.plan(self.storage, self._mount, sources, dest)

        def planned(job):
            where = self._describe_place(dest)
            text = f"{len(job.files)} file ({human_size(job.total)}) ke {where}"
            names = [s.name for s in sources]
            text += "\n\n" + "\n".join(names[:8]) + ("\n…" if len(names) > 8 else "")
            if job.skipped:
                text += "\n\nDilewati: " + ", ".join(job.skipped[:6])
            if not job.items:
                stop()
                return self._error("Tidak ada yang bisa disalin.")
            if not self._confirm("Salin", text):
                return stop()
            self.status_label.set_text("Menyalin…")
            self.background(lambda: copytree.stage(job, self._mount, folder.name),
                            lambda _r: staged(job), stop)

        def staged(job):
            if not is_online(dest):
                return self.background(lambda: copytree.write_local(job, dest),
                                       lambda _r: finished(job, []), stop)
            errors = copytree.write_online(job, self._mount(dest), dest, is_drive(dest))
            finished(job, errors)

        def finished(job, errors):
            stop()
            done = len(job.files) - len(errors)
            note = "  •  masuk draft, belum dikirim" if is_online(dest) else ""
            self.status_label.set_text(f"{max(done, 0)} file disalin{note}")
            if errors:
                self._error("Sebagian gagal:\n" + "\n".join(errors[:8]))

        self.background(prepare, planned, stop)

    def _describe_place(self, path):
        text = str(path)
        if is_drive(path):
            return "Google Drive" + text[len(DRIVE_ROOT):]
        return "GitHub " + text[len(ROOT) + 1:] if is_online(path) else text

    def send_to(self):
        sources = self.get_selected_paths()
        if not sources:
            return self._error("Pilih file atau folder dulu.")
        dialog = Gtk.Dialog(title="Kirim salinan ke…", transient_for=self, modal=True)
        dialog.add_button("Batal", Gtk.ResponseType.CANCEL)
        dialog.add_button("Lanjut", Gtk.ResponseType.OK)
        kind, entry = Gtk.ComboBoxText(), Gtk.Entry(width_chars=44)
        for ident, label in (("local", "Komputer"), ("github", "GitHub"), ("drive", "Google Drive")):
            kind.append(ident, label)
        hints = {"local": ("Folder tujuan", str(HOME)), "github": ("pemilik/repo/folder", ""),
                 "drive": ("Folder di My Drive (kosong = akar)", "")}

        def changed(combo):
            placeholder, text = hints[combo.get_active_id()]
            entry.set_placeholder_text(placeholder)
            entry.set_text(text)

        kind.connect("changed", changed)
        kind.set_active_id("local")
        box = dialog.get_content_area()
        box.set_spacing(8)
        box.set_border_width(12)
        box.add(kind)
        box.add(entry)
        dialog.show_all()
        answer, where, value = dialog.run(), kind.get_active_id(), entry.get_text().strip()
        dialog.destroy()
        if answer != Gtk.ResponseType.OK:
            return
        if where == "local":
            target = Path(value).expanduser()
            if not value or not target.is_absolute() or not target.is_dir():
                return self._error("Folder tujuan tidak ditemukan.")
        else:
            value = value.strip("/")
            if ".." in value.split("/") or (where == "github" and len(value.split("/")) < 2):
                return self._error("Tulis tujuan sebagai pemilik/repo atau pemilik/repo/folder.")
            base = ROOT if where == "github" else DRIVE_ROOT
            target = Path(f"{base}/{value}" if value else base)
        self.cross_copy(sources, target)
