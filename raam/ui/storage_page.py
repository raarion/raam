"""Halaman per penyimpanan: sidebar + path bar + file view + preview + status (§7.2)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from raam.context import AppContext
from raam.core.plugin import StorageProvider
from raam.ui.editor import EditorPage
from raam.ui.file_view import FileView
from raam.ui.path_bar import PathBar
from raam.ui.preview import PreviewPanel
from raam.ui.sidebar import Sidebar
from raam.ui.status_bar import StatusBar


class StoragePage(Gtk.Box):
    """Satu halaman storage di Gtk.Stack; state per provider."""

    def __init__(
        self,
        ctx: AppContext,
        provider: StorageProvider,
        on_error,
        show_editor,
        hide_editor,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._ctx = ctx
        self.provider = provider
        self._on_error = on_error
        self._show_editor_cb = show_editor
        self._hide_editor_cb = hide_editor
        self.current_path: str = ""
        self.show_hidden: bool = ctx.settings.show_hidden

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)

        self.sidebar = Sidebar(ctx, self.navigate)
        self.sidebar.set_size_request(180, -1)
        body.pack_start(self.sidebar, False, False, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        right.set_margin_top(6)
        right.set_margin_start(6)
        right.set_margin_end(6)

        self.path_bar = PathBar(self.navigate)
        right.pack_start(self.path_bar, False, False, 0)

        center = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.file_view = FileView()
        center.pack_start(self.file_view, True, True, 0)

        self.preview = PreviewPanel(ctx, on_error)
        self.preview_revealer = self.preview.attach_revealer()
        self.preview_revealer.set_size_request(320, -1)
        center.pack_start(self.preview_revealer, False, False, 0)

        right.pack_start(center, True, True, 0)

        self.status_bar = StatusBar()
        right.pack_start(self.status_bar, False, False, 0)

        body.pack_start(right, True, True, 0)
        self.pack_start(body, True, True, 0)

        self.editor = EditorPage(self._on_editor_saved, self._close_editor)

        self.file_view.connect_open(self._on_open_entry)

    # -- navigasi --------------------------------------------------------------
    def navigate(self, path: str) -> None:
        """Masuk folder; muat entri + info git async, callback di main loop."""
        self.current_path = path
        runner = self._ctx.runner

        def work() -> tuple[list, str]:
            entries = self.provider.list(path, show_hidden=self.show_hidden)
            getter = getattr(self.provider, "status_extra", None)
            extra = ""
            if getter is not None:
                try:
                    extra = getter(path)
                except Exception:  # noqa: BLE001 - status tidak boleh gagalkan navigasi
                    extra = ""
            return entries, extra

        def sukses(hasil: tuple[list, str]) -> None:
            entries, extra = hasil
            self.file_view.set_entries(entries)
            self.path_bar.set_path(path)
            self.status_bar.set_info(path, len(entries), extra)

        def gagal(exc: Exception) -> None:
            self._on_error(exc)

        runner.submit(work, on_success=sukses, on_error=gagal)

    def refresh(self) -> None:
        """Muat ulang folder aktif."""
        if self.current_path:
            self.navigate(self.current_path)

    def toggle_hidden(self) -> bool:
        """Balik tampilan hidden; kembalikan state baru."""
        self.show_hidden = not self.show_hidden
        self._ctx.settings.show_hidden = self.show_hidden
        if self.current_path:
            self.refresh()
        return self.show_hidden

    # -- buka entri --------------------------------------------------------------
    def _on_open_entry(self, entry) -> None:  # type: ignore[no-untyped-def]
        if entry.is_dir:
            self.navigate(entry.path)
            return
        # berkas: buka editor teks bila didukung preview plugin teks
        provider = self._ctx.registry.preview_for(entry.path, entry.mime or "")
        if provider is not None and getattr(provider, "kind", "") == "text":
            self.open_editor(entry.path)

    def open_editor(self, path: str) -> None:
        """Baca berkas lalu tampilkan editor sebagai halaman stack (via callback)."""

        def sukses(data: bytes) -> None:
            self.editor.open(self.provider, path, data.decode("utf-8", errors="replace"))
            self._show_editor_cb(self.editor)

        def gagal(exc: Exception) -> None:
            self._on_error(exc)

        self._ctx.runner.submit(lambda: self.provider.read(path), on_success=sukses, on_error=gagal)

    def _on_editor_saved(self, path: str, exc) -> None:  # type: ignore[no-untyped-def]
        if exc is not None:
            self._on_error(exc)
        else:
            self.refresh()

    def _close_editor(self) -> None:
        self._hide_editor_cb()

    def update_status(self, count: int, extra: str = "") -> None:
        """Perbarui status bar tanpa muat ulang."""
        self.status_bar.set_info(self.current_path, count, extra)
