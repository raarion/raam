"""Salin antar penyimpanan (lokal, GitHub, Drive). Ditumpuk paling atas."""
from ..i18n import tr
import tempfile
from pathlib import Path

from gi.repository import Gtk

from ..core import copytree, drivemove, progress
from ..core.move import snapshot, sources_unchanged, verify_local
from ..core.direct import send_direct
from ..core.config import HOME
from ..core.files import human_size
from ..core.online import DRIVE_ROOT, ROOT, is_drive, is_online


DIRECT_HINT_BYTES = 50 * 1024 * 1024


class CopyMixin:
    def set_clipboard(self, paths, mode):
        if not any(is_online(p) for p in paths):
            return super().set_clipboard(paths, mode)
        self.clipboard, self.clipboard_mode = list(paths), mode
        verb = tr('disalin') if mode == "copy" else tr('dipotong')
        self.status_label.set_text(tr('{} item {} ke clipboard').format(len(paths), verb))

    def paste_clipboard(self):
        items = self.clipboard or []
        if not (is_online(self.current_path) or any(is_online(p) for p in items)):
            return super().paste_clipboard()
        self.cross_copy(items, self.current_path, move=self.clipboard_mode == "cut")

    def transfer(self, items, folder, mode, after=None):
        if not (is_online(folder) or any(is_online(p) for p in items)):
            return super().transfer(items, folder, mode, after)
        self.cross_copy(items, folder, move=mode == "cut")

    def upload(self, files):
        self.cross_copy(files, self.current_path)

    def _move_inside(self, sources, dest):
        """Pindah di dalam penyimpanan online yang sama. True jika sudah ditangani."""
        if is_drive(dest) and all(is_drive(s) for s in sources):
            names = "\n".join(s.name for s in sources[:8])
            if not self._confirm(tr('Pindahkan di Drive (langsung diterapkan)'),
                                 f"{names}\n{tr('ke ')}{self._describe_place(dest)}"):
                return True

            def done(_=None):
                self.clipboard = None
                self.drive.forget()
                path = str(self.current_path)
                if is_drive(path):
                    self.background(lambda: self.drive.load_list(path), lambda _r: self.refresh(),
                                    lambda: self.navigate(Path(DRIVE_ROOT)))

            self.run_transfer(tr('Memindahkan'), lambda: drivemove.move(self.drive, sources, str(dest)),
                              done, done, cancellable=False)
            return True
        repo = lambda p: self.online.split(str(p))[0]
        if all(is_online(p) and not is_drive(p) for p in [*sources, dest]) and \
                all(repo(s) == repo(dest) for s in sources):
            def done(_):
                self.clipboard = None
                self.refresh()
                self.status_label.set_text(tr('Dipindahkan (draft, belum dikirim)'))

            def job():
                self.online.load_list(str(dest))
                for source in sources:
                    self.online.move(str(source), str(dest))

            self.run_transfer(tr('Memindahkan'), job, done, cancellable=False)
            return True
        return False

    def _move_refusal(self, job, sources):
        if job.skipped:
            return tr('Ada item yang dilewati, jadi sumber tidak boleh dihapus. Pakai Salin.')
        if any(i.size < 0 for i in job.files):
            return tr('Google Docs tidak bisa dipindahkan (formatnya akan berubah). Pakai Salin.')
        for s in map(str, sources):
            if is_drive(s) and self.drive.pending:
                return tr('Kirim atau buang draft Drive dulu.')
            if is_online(s) and not is_drive(s) and self.online.drafts.pending(self.online.split(s)[0]):
                return tr('Kirim atau buang draft repo sumber dulu.')
        return None

    def cross_copy(self, sources, dest, move=False):
        sources = [Path(s) for s in sources]
        if not sources:
            return
        if self._busy or self._task or self._transfer or self.online.sending or self.drive.sending:
            return self._error(tr('Tunggu proses yang sedang berjalan.'))
        if any(is_online(p) and not is_drive(p) for p in [*sources, dest]) and not self._github():
            return
        if str(dest) == ROOT:
            return self._error(tr('Pilih repo tujuan dulu.'))
        if move and all(s.parent == dest for s in sources):
            return
        if move and self._move_inside(sources, dest):
            return
        if move and not self._resolve_unsaved():
            return
        cache = self.online.cache.root.parent
        cache.mkdir(parents=True, exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=cache, prefix="salin-")
        self.status_label.set_text(tr('Menghitung yang akan disalin…'))

        sent_direct, seen = [], {}

        def stop(*_):
            folder.cleanup()
            if not sent_direct:
                return self.refresh()
            # Drive sudah berubah (juga jika dibatalkan di tengah): muat ulang daftarnya
            self.drive.forget()
            if is_drive(self.current_path):
                path = str(self.current_path)
                self.background(lambda: self.drive.load_list(path), lambda _r: self.refresh())
            else:
                self.refresh()

        def prepare():
            if is_online(dest):
                self._mount(dest).load_list(str(dest))
            return copytree.plan(self.storage, self._mount, sources, dest)

        def planned(job):
            where = self._describe_place(dest)
            text = tr('{} file ({}) ke {}').format(len(job.files), human_size(job.total), where)
            names = [s.name for s in sources]
            text += "\n\n" + "\n".join(names[:8]) + ("\n…" if len(names) > 8 else "")
            if job.skipped:
                text += "\n\n" + tr('Dilewati: ') + ", ".join(job.skipped[:6])
            if not job.items:
                stop()
                return self._error(tr('Tidak ada yang bisa disalin.'))
            if move:
                why = self._move_refusal(job, sources)
                if why:
                    stop()
                    return self._error(why)
                after = {True: tr('Sumber lokal masuk Trash.'), False: ""}[any(not is_online(s) for s in sources)]
                if is_online(dest):
                    after += tr(' Tujuan online langsung dikirim, bukan draft.')
                if not self._confirm(tr('Pindahkan'), tr('{}\n\nSumber dihapus setelah tujuan terbukti utuh. {}').format(text, after)):
                    return stop()
                job.draft, direct = not is_drive(dest), is_drive(dest)
                if is_drive(dest) and self.drive._resolve(str(dest))["id"].startswith("new-"):
                    stop()
                    return self._error(tr('Kirim dulu folder tujuan yang masih draft.'))
            else:
                direct = self._ask_copy(text, job, dest)
                if direct is None:
                    return stop()
            self.run_transfer(tr('Menyalin'), lambda: fetch(job, direct),
                              lambda sent: finished(job, []) if direct else staged(job), stop)

        def fetch(job, direct):
            # ruang yang dibutuhkan: unduhan dari online, ditambah salinan di tujuan
            online_size = sum(max(i.size, 0) for i in job.files if is_online(i.source))
            if online_size:
                copytree.check_space(folder.name, online_size)
            if not is_online(dest):
                copytree.check_space(dest, job.total)
            elif not direct:
                copytree.check_space(folder.name, job.total + online_size)
            if move:
                seen.update(snapshot(job))
            copytree.stage(job, self._mount, folder.name)
            if direct:
                parent = self.drive._resolve(str(dest))["id"]
                sent_direct.append(True)
                return send_direct(job, self.drive.api, parent)

        def staged(job):
            def write():
                if is_online(dest):
                    return copytree.write_online(job, self._mount(dest), dest, is_drive(dest))
                copytree.write_local(job, dest)
                if move:
                    verify_local(job)
                return []

            # draft online ditulis di thread latar; tombol kirim terkunci selama transfer
            self.run_transfer(tr('Menulis'), write, lambda errors: finished(job, errors), stop)

        def finished(job, errors):
            if move and not errors:
                return finish_move(job)
            stop()
            done = len(job.files) - len(errors)
            note = tr('  •  masuk draft, belum dikirim') if is_online(dest) and job.draft else ""
            self.status_label.set_text(tr('{} file disalin{}').format(max(done, 0), note))
            if errors:
                self._error(tr('Sebagian gagal:\n') + "\n".join(errors[:8]))

        def finish_move(job):
            def job_():
                if is_online(dest) and not is_drive(dest):
                    repo = self.online.split(str(dest))[0]
                    created = [self.online.split(i.target)[1] for i in job.files]
                    self.online.send(repo, tr('Pindahkan lewat RAAM'), created)
                    try:
                        self.online.load_list(str(dest))  # kiriman membuang daftar repo
                    except OSError:
                        pass  # sudah terkirim; refresh akan mencoba memuat lagi
                if not sources_unchanged(sources, seen):
                    raise OSError(tr('Sumber berubah saat dipindahkan. Salinan sudah ada, sumber dibiarkan.'))
                for number, source in enumerate(sources):
                    progress.step(tr('Membersihkan sumber: {}').format(source.name), number / len(sources))
                    self._remove_source(source)

            def done(_):
                stop()
                self.clipboard = None
                online = any(is_online(s) and not is_drive(s) for s in sources)
                note = tr('; hapus di GitHub masuk draft, tekan Kirim draft') if online else ""
                self.status_label.set_text(tr('{} file dipindahkan{}').format(len(job.files), note))

            self.run_transfer(tr('Menyelesaikan pemindahan'), job_, done, stop, cancellable=False)

        self.run_transfer(tr('Menghitung'), prepare, planned, stop)

    def _remove_source(self, source):
        """Thread latar. Lokal: Trash. Drive: Sampah. GitHub: draft hapus."""
        path = str(source)
        if not is_online(path):
            return self.storage.trash(path)
        if not is_drive(path):
            return self.online.delete(path)
        self.drive.load_list(path.rsplit("/", 1)[0])
        ident = self.drive._resolve(path)["id"]
        self.drive.delete(path)
        clashes = self.drive.send([ident])
        if clashes:
            self.drive.discard([ident])
            raise OSError(tr('{}: salinan sudah ada, sumber tidak dihapus ({}).').format(source.name, clashes[ident]))

    def _ask_copy(self, text, job, dest):
        """None = batal, True = kirim langsung ke Drive, False = biasa (draft untuk online)."""
        job.draft = True
        big = is_drive(dest) and job.total > DIRECT_HINT_BYTES
        if big and not self.drive._resolve(str(dest))["id"].startswith("new-"):
            dialog = Gtk.Dialog(title=tr('Salin ke Google Drive'), transient_for=self, modal=True)
            for label, code in ((tr('Batal'), 0), (tr('Masuk draft'), 1), (tr('Kirim langsung'), 2)):
                dialog.add_button(label, code)
            note = text + tr('\n\nKirim langsung tidak membuat salinan draft di disk.')
            dialog.get_content_area().add(Gtk.Label(label=note, margin=18))
            dialog.show_all()
            answer = dialog.run()
            dialog.destroy()
            job.draft = answer != 2
            return None if answer not in (1, 2) else answer == 2
        return False if self._confirm(tr('Salin'), text) else None

    def _describe_place(self, path):
        text = str(path)
        if is_drive(path):
            return "Google Drive" + text[len(DRIVE_ROOT):]
        return "GitHub " + text[len(ROOT) + 1:] if is_online(path) else text

    def send_to(self):
        sources = self.get_selected_paths()
        if not sources:
            return self._error(tr('Pilih file atau folder dulu.'))
        dialog = Gtk.Dialog(title=tr('Kirim salinan ke…'), transient_for=self, modal=True)
        dialog.add_button(tr('Batal'), Gtk.ResponseType.CANCEL)
        dialog.add_button(tr('Lanjut'), Gtk.ResponseType.OK)
        kind, entry = Gtk.ComboBoxText(), Gtk.Entry(width_chars=44)
        for ident, label in (("local", tr('Komputer')), ("github", "GitHub"), ("drive", "Google Drive")):
            kind.append(ident, label)
        hints = {"local": (tr('Folder tujuan'), str(HOME)), "github": ("pemilik/repo/folder", ""),
                 "drive": (tr('Folder di My Drive (kosong = akar)'), "")}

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
        moving = Gtk.CheckButton(label=tr('Pindahkan (hapus sumber setelah terbukti utuh)'))
        box.add(moving)
        dialog.show_all()
        answer, where, value = dialog.run(), kind.get_active_id(), entry.get_text().strip()
        move = moving.get_active()
        dialog.destroy()
        if answer != Gtk.ResponseType.OK:
            return
        if where == "local":
            target = Path(value).expanduser()
            if not value or not target.is_absolute() or not target.is_dir():
                return self._error(tr('Folder tujuan tidak ditemukan.'))
        else:
            value = value.strip("/")
            if ".." in value.split("/") or (where == "github" and len(value.split("/")) < 2):
                return self._error(tr('Tulis tujuan sebagai pemilik/repo atau pemilik/repo/folder.'))
            base = ROOT if where == "github" else DRIVE_ROOT
            target = Path(f"{base}/{value}" if value else base)
        self.cross_copy(sources, target, move=move)
