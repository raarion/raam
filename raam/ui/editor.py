"""Editor teks sederhana: tab, indentasi 4 spasi, simpan (RAAM.md §7.3).

Editor berupa halaman Gtk.Stack: tanpa terminal, tanpa extension (kontrak).
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk

from raam.core.errors import RaamError


class EditorPage(Gtk.Box):
    """Satu halaman editor untuk satu berkas teks."""

    def __init__(self, on_saved, on_close) -> None:  # type: ignore[no-untyped-def]
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._on_saved = on_saved
        self._on_close = on_close
        self.path: str = ""
        self._provider = None

        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        toolbar.set_margin_start(8)
        toolbar.set_margin_top(6)
        self.title_label = Gtk.Label(label="Editor", xalign=0.0)
        self.title_label.get_style_context().add_class("raam-card-title")
        toolbar.pack_start(self.title_label, True, True, 0)
        self.btn_save = Gtk.Button(label="Simpan")
        self.btn_save.get_style_context().add_class("raam-btn-primer")
        self.btn_save.set_sensitive(False)
        self.btn_save.connect("clicked", lambda _b: self.save())
        toolbar.pack_start(self.btn_save, False, False, 0)
        btn_close = Gtk.Button(label="Tutup")
        btn_close.connect("clicked", lambda _b: self._on_close())
        toolbar.pack_start(btn_close, False, False, 0)

        self.pack_start(toolbar, False, False, 0)

        self.buffer = Gtk.TextBuffer()
        self.buffer.connect("modified-changed", self._on_modified)
        view = Gtk.TextView(buffer=self.buffer)
        view.get_style_context().add_class("raam-editor")
        view.set_monospace(True)
        view.set_wrap_mode(Gtk.WrapMode.WORD)
        view.connect("key-press-event", self._on_key)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_margin_start(8)
        scrolled.set_margin_end(8)
        scrolled.set_margin_bottom(8)
        scrolled.set_max_content_width(72 * 9)  # ±72 karakter (§6)
        scrolled.add(view)
        self.pack_start(scrolled, True, True, 0)

    def open(self, provider, path: str, text: str) -> None:  # type: ignore[no-untyped-def]
        """Muat isi berkas; buffer dimulai bersih."""
        self._provider = provider
        self.path = path
        self.buffer.set_text(text)
        self.buffer.set_modified(False)
        self.title_label.set_text(path.rsplit("/", 1)[-1] or path)
        self.btn_save.set_sensitive(False)

    def is_modified(self) -> bool:
        """True bila ada perubahan belum disimpan."""
        return self.buffer.get_modified()

    def save(self) -> None:
        """Simpan via provider; error 3 komponen dikirim ke on_saved."""
        if self._provider is None or not self.path:
            return
        start, end = self.buffer.get_bounds()
        data = self.buffer.get_text(start, end, True).encode("utf-8")
        try:
            self._provider.write(self.path, data)
            self.buffer.set_modified(False)
            self.btn_save.set_sensitive(False)
            self._on_saved(self.path, None)
        except RaamError as exc:
            self._on_saved(self.path, exc)

    def _on_modified(self, _buf: Gtk.TextBuffer) -> None:
        self.btn_save.set_sensitive(self.buffer.get_modified())

    def _on_key(self, _view: Gtk.TextView, event: Gdk.EventKey) -> bool:
        """Tab -> 4 spasi (kontrak §7.3)."""
        if event.keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            self.buffer.insert_at_cursor("    ")
            return True
        return False
