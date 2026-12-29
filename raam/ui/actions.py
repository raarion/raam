from ..i18n import tr
import mimetypes
import os
import shutil
import stat
import subprocess
import tarfile
import threading
import zipfile
from datetime import datetime
from pathlib import Path

from gi.repository import Gdk, GLib, Gtk

from ..core import progress
from ..core.files import human_size, is_archive, unique_path, valid_name, Cancelled, copy_stream, is_text_file, get_desktop_apps


class ActionsMixin:
    def _on_file_key(self, _view, ev):
        # Hanya aktif saat daftar file fokus, jadi tidak mengganggu editor/entry
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        shift = ev.state & Gdk.ModifierType.SHIFT_MASK
        alt = ev.state & Gdk.ModifierType.MOD1_MASK
        key = Gdk.keyval_to_lower(ev.keyval)
        sel = self.get_selected_paths()
        if ctrl and shift and key == Gdk.KEY_n: self.new_folder()
        elif ctrl and key == Gdk.KEY_n: self.new_file()
        elif ctrl and key in (Gdk.KEY_c, Gdk.KEY_x) and sel:
            self.set_clipboard(sel, "copy" if key == Gdk.KEY_c else "cut")
        elif ctrl and key == Gdk.KEY_v: self.paste_clipboard()
        elif key == Gdk.KEY_Delete and sel:
            self.delete_permanently(sel) if shift else self.move_to_trash(sel)
        elif alt and key == Gdk.KEY_Left: self.go_back()
        elif alt and key == Gdk.KEY_Right: self.go_forward()
        elif key == Gdk.KEY_BackSpace or (alt and key == Gdk.KEY_Up): self.go_up()
        else: return False
        return True

    def delete_permanently(self, paths):
        names = "\n".join(p.name for p in paths[:8])
        if not self._confirm(tr('Hapus permanen?'), tr('{} item tidak bisa dikembalikan:\n{}').format(len(paths), names)):
            return
        def job(cancel):
            errors = []
            for p in paths:
                if cancel.is_set():
                    break
                try:
                    self.storage.delete(str(p))
                except OSError as exc:
                    errors.append(str(exc))
            return errors

        self._run_task(tr('Menghapus'), job)

    def _run_task(self, label, job, done=None):
        """job(cancel) berjalan di thread; dilarang menyentuh GTK di dalamnya."""
        if self._task or self._transfer:
            return self._error(tr('Tunggu proses yang sedang berjalan, atau tekan Batal.'))
        self._cancel.clear()
        self._task = label
        self.status_label.set_text(f"{label}…")
        self.spinner.show()
        self.spinner.start()
        state = progress.Progress(label)
        state.cancel = self._cancel
        self.activity_start(state)

        def finish(errors):
            self.activity_end(state)
            self._task = None
            self.spinner.stop()
            self.spinner.hide()
            if done:
                done()
            self.refresh()
            if errors:
                self._error("\n".join(errors[:10]))
            elif self._cancel.is_set():
                self.status_label.set_text(tr('{}: dibatalkan').format(label))

        def work():
            errors = []
            try:
                with progress.bind(state):
                    errors = job(self._cancel) or []
            except Cancelled:
                pass
            except Exception as exc:
                errors = [str(exc)]
            GLib.idle_add(lambda: finish(errors) or False)

        threading.Thread(target=work, daemon=True).start()

    def _on_row_activated(self, view, path, col):
        p = Path(self.file_store[path][8])
        if self.storage.is_dir(str(p)):
            self.navigate(p)
        elif is_text_file(Path(self.storage.fetch(str(p)))):
            self.update_preview(p)
            self.insp_notebook.set_current_page(1)
        else:
            self.open_default(p)

    def open_default(self, p: Path):
        try:
            subprocess.Popen(["xdg-open", self.storage.fetch(str(p))])
        except Exception as exc:
            self._error(str(exc))

    def open_with_app(self, p: Path, desktop_file: str):
        app_id = desktop_file[:-8]
        r = subprocess.run(["gtk-launch", app_id, str(p)], capture_output=True)
        if r.returncode != 0:
            self.open_default(p)



    def _on_file_button_press(self, view, event):
        if event.button != 3:
            return False
        info = view.get_path_at_pos(int(event.x), int(event.y))
        if info:
            path = info[0]
            sel = view.get_selection()
            if not sel.path_is_selected(path):
                sel.unselect_all()
                sel.select_path(path)
            targets = self.get_selected_paths()
            target = targets[0]
            is_empty = False
        else:
            targets = [self.current_path]
            target = self.current_path
            is_empty = True

        menu = Gtk.Menu()

        def add_item(label, cb, sensitive=True):
            item = Gtk.MenuItem(label=label)
            item.set_sensitive(sensitive)
            item.connect("activate", lambda *_: cb())
            menu.append(item)

        if not is_empty:
            if not self.storage.is_dir(str(target)):
                add_item(tr('Buka'), lambda: self.open_default(target))
                if is_text_file(Path(self.storage.fetch(str(target)))):
                    add_item(tr('Edit di Inspector'), lambda: (self.update_preview(target), self.insp_notebook.set_current_page(1)))
                sub_menu = Gtk.Menu()
                for fname, label in get_desktop_apps()[:35]:
                    sub_item = Gtk.MenuItem(label=label)
                    sub_item.connect("activate", lambda _i, f=fname: self.open_with_app(target, f))
                    sub_menu.append(sub_item)
                open_with = Gtk.MenuItem(label=tr('Buka dengan…'))
                open_with.set_submenu(sub_menu)
                menu.append(open_with)
                if is_archive(target):
                    add_item(tr('Ekstrak di sini'), lambda: self.extract_archive(target))
                menu.append(Gtk.SeparatorMenuItem())

            add_item(tr('Salin'), lambda: self.set_clipboard(targets, "copy"))
            add_item(tr('Potong'), lambda: self.set_clipboard(targets, "cut"))
            add_item(tr('Kirim ke…'), self.send_to)
            add_item(tr('Salin path'), lambda: self.copy_path(target))
            add_item(tr('Ganti nama (F2)'), self.rename_selected, sensitive=len(targets) == 1)
            add_item(tr('Pindahkan ke Trash'), lambda: self.move_to_trash(targets))
            add_item(tr('Kompres ke .zip'), lambda: self.compress_zip(targets))
            add_item(tr('Properti'), lambda: self.show_properties(target))
            menu.append(Gtk.SeparatorMenuItem())

        add_item(tr('Tempel'), self.paste_clipboard, sensitive=bool(self.clipboard))
        add_item(tr('Folder baru'), self.new_folder)
        add_item(tr('File baru'), self.new_file)
        menu.append(Gtk.SeparatorMenuItem())
        chosen = [] if is_empty else targets
        for label, callback, available in self.plugins.actions:
            add_item(label, lambda c=callback, l=label: self.run_plugin_action(l, c, chosen),
                     sensitive=available(chosen))
        add_item(tr('Segarkan'), self.refresh)

        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    def set_clipboard(self, paths, mode):
        self.clipboard = paths
        self.clipboard_mode = mode
        self.refresh()

    def copy_path(self, p: Path):
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(str(p), -1)
        self.status_label.set_text(tr('Path disalin: {}').format(p))

    def paste_clipboard(self):
        if not self.clipboard or self._task:
            return
        items = list(self.clipboard)
        self.transfer(items, self.current_path, self.clipboard_mode,
                      lambda left: self._after_paste(items, left))

    def _after_paste(self, items, left):
        if self.clipboard_mode == "cut" and self.clipboard == items:
            self.clipboard = left or None

    def transfer(self, items, folder, mode, after=None):
        """Salin ("copy") atau pindah ("cut") tanpa pernah menimpa."""
        left = list(items)

        def job(cancel):
            def copy_file(src, dst):
                if not stat.S_ISREG(os.stat(src).st_mode):
                    raise OSError(tr('file khusus dilewati: {}').format(src))
                with open(src, "rb") as fin, open(dst, "xb") as fout:
                    copy_stream(fin, fout, cancel)
                shutil.copystat(src, dst)
                return dst

            errors = []
            for src in items:
                if cancel.is_set():
                    break
                dst = None
                try:
                    is_dir = src.is_dir() and not src.is_symlink()
                    if is_dir and folder.resolve().is_relative_to(src.resolve()):
                        raise OSError(tr('tidak bisa ditempel ke dalam dirinya sendiri'))
                    if mode == "cut" and src.parent == folder:
                        left.remove(src)
                        continue
                    dst = unique_path(folder / src.name)
                    if mode == "cut":
                        shutil.move(str(src), str(dst), copy_function=copy_file)
                    elif src.is_symlink():
                        os.symlink(os.readlink(src), dst)
                    elif is_dir:
                        shutil.copytree(src, dst, symlinks=True, copy_function=copy_file)
                    else:
                        copy_file(src, dst)
                    left.remove(src)
                except Cancelled:  # hanya muncul saat menyalin, sumber masih utuh
                    if dst and dst.is_dir():
                        shutil.rmtree(dst, ignore_errors=True)
                    elif dst:
                        dst.unlink(missing_ok=True)
                    break
                except (OSError, shutil.Error) as exc:
                    errors.append(f"{src.name}: {exc}")
            return errors

        def done():
            if after:
                after(left)

        self._run_task(tr('Memindahkan') if mode == "cut" else tr('Menyalin'), job, done)

    def new_folder(self):
        name = self._ask(tr('Folder baru'), tr('Nama:'))
        if not name:
            return
        if not valid_name(name):
            return self._error(tr('Nama tidak valid.'))
        target = self.current_path / name
        try:
            self.storage.mkdir(str(target))
        except OSError as exc:
            return self._error(str(exc))
        self.refresh()

    def new_file(self):
        name = self._ask(tr('File baru'), tr('Nama:'))
        if not name:
            return
        if not valid_name(name):
            return self._error(tr('Nama tidak valid.'))
        target = self.current_path / name
        try:
            self.storage.create(str(target))
        except OSError as exc:
            return self._error(str(exc))
        self.refresh()
        self.update_preview(target)
        self.insp_notebook.set_current_page(1)

    def rename_selected(self):
        sel = self.get_selected_paths()
        if len(sel) != 1:
            return
        p = sel[0]
        new_name = self._ask(tr('Ganti nama'), tr('Nama baru:'), p.name)
        if new_name and new_name != p.name:
            try:
                if not valid_name(new_name):
                    raise OSError(tr('Nama tidak valid.'))
                self.storage.rename(str(p), new_name)
                self.refresh()
            except Exception as exc:
                self._error(str(exc))

    def move_to_trash(self, paths):
        if "trash" not in self.storage.capabilities:
            return self.delete_permanently(paths)
        if not self._confirm(tr('Pindahkan ke Trash'), tr('Pindahkan {} item ke Trash?').format(len(paths))):
            return
        for p in paths:
            try:
                self.storage.trash(str(p))  # bisa di-restore
            except OSError as exc:
                self._error(f"{p.name}: {exc}")
        self.refresh()

    def extract_archive(self, p: Path):
        if self._task or self._transfer:
            return
        dest = unique_path(p.parent / (p.name.split(".")[0] or "hasil"))

        def job(cancel):
            def check():
                if cancel.is_set():
                    raise Cancelled

            dest.mkdir()
            try:
                name = p.name.lower()
                if name.endswith(".zip"):
                    with zipfile.ZipFile(p) as zf:
                        for member in zf.infolist():
                            check()
                            zf.extract(member, dest)
                elif name.endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")):
                    if not hasattr(tarfile, "data_filter"):
                        raise RuntimeError(tr('Perbarui Python agar ekstraksi tar aman.'))
                    with tarfile.open(p) as tf:
                        for member in tf:
                            check()
                            tf.extract(member, dest, filter="data")
                else:
                    if shutil.which("7z"):
                        cmd = ["7z", "x", str(p), f"-o{dest}", "-y"]
                    elif shutil.which("unar"):
                        cmd = ["unar", "-o", str(dest), str(p)]
                    else:
                        raise RuntimeError(tr('Install p7zip-full atau unar.'))
                    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    while proc.poll() is None:
                        if cancel.wait(0.2):
                            proc.terminate()
                            proc.wait()
                            raise Cancelled
                    if proc.returncode:
                        raise RuntimeError(tr('Gagal ekstrak (arsip rusak atau berkata sandi).'))
            except BaseException:
                shutil.rmtree(dest, ignore_errors=True)
                raise

        self._run_task(tr('Mengekstrak'), job)

    def compress_zip(self, paths):
        if not paths or self._task:
            return
        name = self._ask(tr('Kompres ke .zip'), tr('Nama arsip (tanpa .zip):'), paths[0].stem)
        if not name:
            return
        if not valid_name(name):
            return self._error(tr('Nama tidak valid.'))
        base = self.current_path
        out = unique_path(base / f"{name}.zip")

        def job(cancel):
            try:
                with zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as zf:
                    for p in paths:
                        tree = [p]
                        if p.is_dir():
                            for root, dirs, files in os.walk(p):
                                tree += [Path(root) / n for n in dirs + files]
                        for f in tree:
                            if cancel.is_set():
                                raise Cancelled
                            if not (f.is_file() or f.is_dir()):
                                continue
                            info = zipfile.ZipInfo.from_file(f, f.relative_to(base), strict_timestamps=False)
                            if f.is_dir():
                                zf.writestr(info, b"")
                                continue
                            info.compress_type = zipfile.ZIP_DEFLATED
                            with open(f, "rb") as fin, zf.open(info, "w", force_zip64=True) as fout:
                                copy_stream(fin, fout, cancel)
            except BaseException:
                out.unlink(missing_ok=True)
                raise

        self._run_task(tr('Mengompres'), job)

    def show_properties(self, p: Path):
        try:
            st = self.storage.stat(str(p))
        except OSError as exc:
            return self._error(str(exc))
        mime, _ = mimetypes.guess_type(str(p))
        size_str = "Folder" if st.is_dir else human_size(st.size)
        msg = (
            tr('Nama: {}\nPath: {}\nTipe: {}\nUkuran: {}\nDiubah: {}\nIzin: {}').format(p.name, p, mime or ('Folder' if st.is_dir else 'File'), size_str, datetime.fromtimestamp(st.mtime), oct(st.mode)[-3:] if st.mode else '-')
        )
        dlg = Gtk.MessageDialog(transient_for=self, flags=0, message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK, text=tr('Properti'))
        dlg.format_secondary_text(msg)
        dlg.run()
        dlg.destroy()
