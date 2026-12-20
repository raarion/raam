"""Panel pratinjau text/image (RAAM.md §7.3; KONTRAK-DESAIN §4 motion)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from raam.core.errors import RaamError


class PreviewPanel(Gtk.Box):
    """Panel kanan via Gtk.Revealer: entrance/exit 200ms (tabel §4)."""

    def __init__(self, ctx, on_error) -> None:  # type: ignore[no-untyped-def]
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._ctx = ctx
        self._on_error = on_error

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.title = Gtk.Label(label="Pratinjau", xalign=0.0)
        self.title.get_style_context().add_class("raam-card-title")
        header.pack_start(self.title, True, True, 0)
        btn_close = Gtk.Button(label="Tutup")
        btn_close.set_tooltip_text("Tutup pratinjau")
        btn_close.connect("clicked", lambda _b: self.hide_preview())
        header.pack_start(btn_close, False, False, 0)
        self.pack_start(header, False, False, 0)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.set_transition_duration(200)  # peralihan tab ≤ 300ms

        self._scrolled_text = Gtk.ScrolledWindow()
        self._scrolled_text.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._text = Gtk.TextView()
        self._text.set_editable(False)
        self._text.set_cursor_visible(False)
        self._text.set_monospace(True)
        self._text.set_left_margin(8)
        self._text.set_right_margin(8)
        self._scrolled_text.add(self._text)

        self._image = Gtk.Image()
        self._empty = Gtk.Label(
            label="Pilih berkas untuk pratinjau\n(teks atau gambar)",
            justify=Gtk.Justification.CENTER,
        )

        self._stack.add_named(self._empty, "empty")
        self._stack.add_named(self._scrolled_text, "text")
        self._stack.add_named(self._image, "image")
        self.pack_start(self._stack, True, True, 0)
        self.get_style_context().add_class("raam-preview")

        self._revealer_host: Gtk.Revealer | None = None

    def attach_revealer(self) -> Gtk.Revealer:
        """Bungkus panel ke Revealer (dipanggil sekali oleh pemilik)."""
        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_LEFT)
        revealer.set_transition_duration(200)  # entrance/exit 150-250ms
        revealer.add(self)
        self._revealer_host = revealer
        return revealer

    def show_entry(self, path: str, mime: str | None) -> None:
        """Render pratinjau pakai plugin PreviewProvider dari registry."""
        provider = self._ctx.registry.preview_for(path, mime or "")
        if provider is None:
            self.title.set_text("Pratinjau tidak tersedia")
            self._stack.set_visible_child(self._empty)
            self._open_revealer(True)
            return
        self.title.set_text(path.rsplit("/", 1)[-1] or path)
        try:
            widget = provider.render(path)
        except RaamError as exc:
            self._on_error(exc)
            return
        # satu widget teks/gambar dipakai bergantian
        if isinstance(widget, Gtk.Image):
            self._image.clear()
            self._image.set_from_pixbuf(widget.get_pixbuf() if widget.get_pixbuf() else None)
            self._stack.set_visible_child(self._image)
        elif isinstance(widget, Gtk.TextView):
            src = widget.get_buffer()
            start, end = src.get_bounds()
            self._text.get_buffer().set_text(src.get_text(start, end, True))
            self._stack.set_visible_child(self._scrolled_text)
        else:
            self._stack.set_visible_child(self._empty)
        self._open_revealer(True)

    def hide_preview(self) -> None:
        """Tutup panel."""
        self._open_revealer(False)

    def _open_revealer(self, show: bool) -> None:
        if self._revealer_host is not None:
            self._revealer_host.set_reveal_child(show)
