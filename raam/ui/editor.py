from ..i18n import tr
from pathlib import Path

from gi.repository import Gtk

from ..core.config import MAX_EDITOR_BYTES
from ..core.storage import Conflict


class EditorMixin:
    def _resolve_unsaved(self) -> bool:
        if not (self.editor_file and self.editor_dirty):
            return True
        dlg = Gtk.MessageDialog(transient_for=self, message_type=Gtk.MessageType.WARNING,
                                text=tr('Simpan perubahan pada {}?').format(self.editor_file.name))
        dlg.add_buttons(tr('Buang'), 1, tr('Batal'), 2, tr('Simpan'), 3)
        resp = dlg.run()
        dlg.destroy()
        if resp == 3:
            self.save_editor_file()
            return not self.editor_dirty
        if resp == 1:
            self.editor_dirty = False
            return True
        return False

    def _load_into_editor(self, path: Path, size_bytes: int):
        if path == self.editor_file and self.editor_dirty:
            return
        if not self._resolve_unsaved():
            return
        self.editor_file = None
        self.editor_buf.set_text("")
        self.btn_save_edit.set_sensitive(False)
        self.editor_view.set_editable(False)
        if size_bytes > MAX_EDITOR_BYTES:
            self.editor_status.set_text(tr('File terlalu besar untuk editor bawaan.'))
            return
        try:
            data, revision = self.storage.read(str(path))
            if b"\0" in data:
                raise ValueError(tr('file biner'))
            text = data.decode("utf-8")  # strict: jangan merusak encoding lain
            self._crlf = b"\r\n" in data
            self._revision = revision
        except (OSError, ValueError) as exc:
            self.editor_status.set_text(tr('Tidak bisa diedit: {}').format(exc))
            return
        self.editor_buf.set_text(text.replace("\r\n", "\n"))
        self.editor_view.set_editable(True)
        self.editor_file, self.editor_dirty = path, False
        self._update_editor_status()

    def _on_editor_changed(self, _buf):
        if not self.editor_file:
            return
        self.editor_dirty = True
        self.btn_save_edit.set_sensitive(True)
        self._update_editor_status()

    def _update_editor_status(self):
        if not self.editor_file:
            return
        lines = self.editor_buf.get_line_count()
        chars = self.editor_buf.get_char_count()
        flag = tr(' • belum disimpan') if self.editor_dirty else tr(' • tersimpan')
        self.editor_status.set_text(tr('{}  |  {} baris, {} karakter{}').format(self.editor_file.name, lines, chars, flag))

    def save_editor_file(self):
        f = self.editor_file
        if not f or not self.editor_dirty:
            return
        text = self.editor_buf.get_text(*self.editor_buf.get_bounds(), True)
        if self._crlf:
            text = text.replace("\n", "\r\n")
        data = text.encode("utf-8")
        try:
            try:
                self._revision = self.storage.write(str(f), data, self._revision)
            except Conflict:
                if not self._confirm(tr('File berubah di disk'), tr('File diubah/dipindah program lain. Tetap tulis?')):
                    return
                self._revision = self.storage.write(str(f), data)
            self.editor_dirty = False
            self.btn_save_edit.set_sensitive(False)
            self._update_editor_status()
        except OSError as exc:
            self._error(tr('Gagal menyimpan: {}').format(exc))
