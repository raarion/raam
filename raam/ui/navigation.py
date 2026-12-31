from ..i18n import tr
import os
from datetime import datetime
from pathlib import Path

from . import brand
from gi.repository import Gio, GLib, Gtk

from ..core.config import HOME, BOOKMARK_FILE
from ..core.online import is_online
from ..core.files import human_size


class NavigationMixin:
    def load_bookmarks(self):
        if BOOKMARK_FILE.exists():
            lines = [
                l.strip()
                for l in BOOKMARK_FILE.read_text(errors="ignore").splitlines()
                if l.strip() and os.path.exists(l.strip())
            ]
            if lines:
                return lines
        defaults = [
            HOME,
            HOME / "Dokumen",
            HOME / "Documents",
            HOME / "Unduhan",
            HOME / "Downloads",
            HOME / "Gambar",
            HOME / "Pictures",
            HOME / "Musik",
            HOME / "Video",
        ]
        seen = []
        for p in defaults:
            s = str(p)
            if p.exists() and s not in seen:
                seen.append(s)
        return seen or [str(HOME)]

    def save_bookmarks(self):
        BOOKMARK_FILE.write_text("\n".join(self.bookmarks) + "\n")

    def refresh_bookmarks(self):
        self.bookmark_store.clear()
        for b in self.bookmarks:
            p = Path(b)
            label = "Home" if p == HOME else (p.name or str(p))
            icons = {"Home": "raam-home", "Dokumen": "raam-folder", "Documents": "raam-text",
                     "Unduhan": "raam-folder", "Downloads": "raam-folder", "Gambar": "raam-image",
                     "Pictures": "raam-image", "Musik": "raam-audio", "Video": "raam-video"}
            self.bookmark_store.append([icons.get(label, "raam-folder") + "-symbolic", "  " + label])

    def _on_bookmark_activated(self, view, path, col):
        idx = path.get_indices()[0]
        if 0 <= idx < len(self.bookmarks):
            self.navigate(Path(self.bookmarks[idx]))

    def add_bookmark(self):
        p = str(self.current_path)
        if p not in self.bookmarks:
            self.bookmarks.append(p)
            self.save_bookmarks()
            self.refresh_bookmarks()

    def remove_bookmark(self):
        model, it = self.bookmark_view.get_selection().get_selected()
        if it:
            idx = model.get_path(it).get_indices()[0]
            del self.bookmarks[idx]
            self.save_bookmarks()
            self.refresh_bookmarks()

    def _watch_folder(self):
        if getattr(self, "_monitor", None):
            self._monitor.cancel()
            self._monitor = None
        if is_online(self.current_path) or "local" not in self.storage.capabilities:
            return  # penyedia jarak jauh disegarkan manual
        try:
            self._monitor = Gio.File.new_for_path(str(self.current_path)).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self._monitor.connect("changed", self._schedule_refresh)
        except GLib.Error:
            self._monitor = None

    def _stop_watching(self, *_):
        """Jendela ditutup: jangan sampai pewaktu menyentuh widget yang sudah hancur."""
        if getattr(self, "_pending", 0):
            GLib.source_remove(self._pending)
            self._pending = 0
        if getattr(self, "_monitor", None):
            self._monitor.cancel()
            self._monitor = None

    def _schedule_refresh(self, _monitor=None, file=None, other=None, _event=None):
        names = [f.get_basename() for f in (file, other) if f and f.get_path() != str(self.current_path)]
        if names and not self.show_hidden and all(n.startswith(".") for n in names):
            return  # file tersembunyi tidak ditampilkan, jadi tidak perlu disegarkan
        if not getattr(self, "_pending", 0):
            self._pending = GLib.timeout_add(1000, self._auto_refresh)

    def _auto_refresh(self):
        self._pending = 0
        if is_online(self.current_path):
            return False
        try:
            rows = self._rows()
        except OSError:
            self.refresh()
            return False
        self._update_rows(rows)
        return False

    def _update_rows(self, rows):
        """Ubah hanya baris yang berbeda, supaya posisi gulir dan pilihan tidak hilang."""
        old = {r[8]: r.iter for r in self.file_store}
        selected, changed = set(map(str, self.get_selected_paths())), set()
        for row in rows:
            it = old.pop(row[8], None)
            if it is None:
                self.file_store.append(list(row))
            elif list(self.file_store[it]) != list(row):
                self.file_store[it] = list(row)
                changed.add(row[8])
        for it in old.values():
            self.file_store.remove(it)
        self._show_count(len(rows))
        self.update_gitbar()
        if changed & selected and not self.editor_dirty:
            self._on_selection_changed(self.file_view.get_selection())  # muat ulang pratinjau

    def _on_toggle_hidden(self, btn):
        self.show_hidden = btn.get_active()
        self.refresh()

    def toggle_hidden(self):
        self.btn_hidden.set_active(not self.btn_hidden.get_active())

    def _on_toggle_inspector(self, btn):
        self.inspector_box.set_visible(btn.get_active())

    def _on_sort_changed(self, store):
        col, order = store.get_sort_column_id()
        if col is not None:
            self.sort_col = col
            self.sort_order = order

    def navigate(self, target: Path):
        try:
            resolved = Path(self.storage.normalize(str(target)))
            if not self.storage.is_dir(str(resolved)):
                self._error(tr('Bukan folder: {}').format(resolved))
                return
            self.current_path = resolved
            self.path_entry.set_text(str(resolved))
            if self.history[self.hist_idx] != resolved:
                self.history = self.history[: self.hist_idx + 1] + [resolved]
                self.hist_idx = len(self.history) - 1
            self._update_nav_buttons()
            self.refresh()
        except Exception as exc:
            self._error(str(exc))

    def _update_nav_buttons(self):
        self.btn_back.set_sensitive(self.hist_idx > 0)
        self.btn_fwd.set_sensitive(self.hist_idx < len(self.history) - 1)
        self.btn_up.set_sensitive(self.current_path.parent != self.current_path)

    def go_back(self):
        if self.hist_idx > 0:
            self.hist_idx -= 1
            self.current_path = self.history[self.hist_idx]
            self.path_entry.set_text(str(self.current_path))
            self._update_nav_buttons()
            self.refresh()

    def go_forward(self):
        if self.hist_idx < len(self.history) - 1:
            self.hist_idx += 1
            self.current_path = self.history[self.hist_idx]
            self.path_entry.set_text(str(self.current_path))
            self._update_nav_buttons()
            self.refresh()

    def go_up(self):
        if self.current_path.parent != self.current_path:
            self.navigate(self.current_path.parent)

    def _rows(self):
        entries = self.storage.list(str(self.current_path))
        query = self.search_entry.get_text().strip().lower()
        rows = []
        for entry in entries:
            name = entry.name
            if not self.show_hidden and name.startswith("."):
                continue
            if query and query not in name.lower():
                continue
            is_dir = entry.is_dir
            icon = self._icon_for(Path(entry.path), is_dir)
            size_raw = -1.0 if is_dir else float(entry.size)
            size_str = "Folder" if is_dir else human_size(entry.size) if entry.size >= 0 else "-"
            date_str = datetime.fromtimestamp(entry.mtime).strftime("%Y-%m-%d %H:%M") if entry.mtime else "-"
            type_str = "Folder" if is_dir else (Path(name).suffix.lstrip(".").upper() or "File")
            rows.append((icon, is_dir, name, size_str, size_raw, date_str, float(entry.mtime), type_str, entry.path))
        return rows

    def refresh(self):
        keep = set(self.get_selected_paths())
        self._watch_folder()
        self.file_store.set_sort_column_id(-2, Gtk.SortType.ASCENDING)
        self.file_store.clear()

        try:
            rows = self._rows()
        except PermissionError:
            self.status_label.set_text(tr('Akses ditolak: {}').format(self.current_path))
            return

        # Folders first, then sort column
        rev = self.sort_order == Gtk.SortType.DESCENDING
        def key_fn(r):
            dir_rank = 0 if r[1] else 1
            if self.sort_col == 4:
                val = r[4]
            elif self.sort_col == 6:
                val = r[6]
            elif self.sort_col == 7:
                val = r[7].lower()
            else:
                val = r[2].lower()
            return (dir_rank, val)

        rows.sort(key=key_fn, reverse=rev)
        for r in rows:
            self.file_store.append(list(r))

        self.file_store.set_sort_column_id(self.sort_col, self.sort_order)
        for row in self.file_store:
            if Path(row[8]) in keep:
                self.file_view.get_selection().select_iter(row.iter)
        self._show_count(len(rows))

    def _show_count(self, count):
        query = self.search_entry.get_text().strip()
        self.empty_label.set_text(tr('Tidak ada yang cocok dengan filter') if query else tr('Folder ini masih kosong'))
        self.empty_label.set_visible(not count)
        clip_txt = f" | Clip: {self.clipboard_mode} ({len(self.clipboard)})" if self.clipboard else ""
        if not self._task:
            self.status_label.set_text(
                tr('{} item  •  {}  •  Hidden: {}{}').format(count, self.current_path, 'ON' if self.show_hidden else 'OFF', clip_txt)
            )

    @staticmethod
    def _icon_for(path: Path, is_dir: bool) -> str:
        if is_dir:
            return "raam-folder-symbolic"
        content_type, _ = Gio.content_type_guess(str(path), None)
        return brand.icon_for_type(content_type)

    def get_selected_paths(self):
        model, paths = self.file_view.get_selection().get_selected_rows()
        return [Path(model[p][8]) for p in paths]

    def _on_selection_changed(self, selection):
        selected = self.get_selected_paths()
        if not selected:
            self.insp_title.set_text(self.current_path.name or "/")
            self.preview_meta.set_text(f"Folder  •  {self.current_path}")
            self.preview_stack.set_visible_child_name("info")
            self.preview_fallback.set_text(tr('Pilih file untuk melihat pratinjau atau mengedit teks.'))
            return
        self.update_preview(selected[0])
