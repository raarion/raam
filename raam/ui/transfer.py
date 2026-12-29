"""Jendela progres untuk semua aksi panjang.

Jendela melayang di tengah, muncul jika proses lebih dari 0,6 detik; bisa disembunyikan menjadi
bilah bawah. Aksi apa pun cukup memanggil activity_start(state) dan activity_end(state)."""
from ..i18n import tr
import time

from gi.repository import GLib, Gtk

from ..core import progress

SHOW_AFTER = 0.6


class ProgressWindow(Gtk.Window):
    def __init__(self, parent, on_hide, on_cancel):
        super().__init__(transient_for=parent, resizable=False, destroy_with_parent=True,
                         window_position=Gtk.WindowPosition.CENTER_ON_PARENT, border_width=20)
        self.set_default_size(420, -1)
        self.get_style_context().add_class("raam-float")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.name = Gtk.Label(xalign=0.5)
        self.percent = Gtk.Label(xalign=0.5)
        self.detail = Gtk.Label(xalign=0.5, ellipsize=2, max_width_chars=48, width_chars=48)
        self.bar = Gtk.ProgressBar()
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        hide = Gtk.Button(label=tr('Sembunyikan'))
        hide.connect("clicked", lambda *_: on_hide())
        self.cancel = Gtk.Button(label=tr('Batal'))
        self.cancel.connect("clicked", lambda *_: on_cancel())
        buttons.add(hide)
        buttons.add(self.cancel)
        for widget in (self.name, self.percent, self.detail, self.bar, buttons):
            box.add(widget)
        self.add(box)
        box.show_all()
        self.connect("delete-event", lambda *_: on_hide() or True)

    def update(self, state, cancellable):
        stopping = state.cancel.is_set()
        self.set_title(state.label)
        self.name.set_text(state.label)
        self.detail.set_text(tr('Membatalkan…') if stopping else state.detail)
        self.cancel.set_visible(cancellable)
        self.cancel.set_sensitive(not stopping)
        if state.fraction is None:  # lamanya tidak diketahui
            self.percent.set_markup("<span size='xx-large'>…</span>")
            self.bar.pulse()
        else:
            self.percent.set_markup(f"<span size='xx-large' weight='bold'>{int(state.fraction * 100)}%</span>")
            self.bar.set_fraction(state.fraction)


class TransferMixin:
    def _build_transferbar(self):
        self._transfer = self._activity = None
        self._progress_hidden = False
        self.progress_window = ProgressWindow(self, self.hide_progress, self.cancel_transfer)
        self.transferbar = Gtk.Box(spacing=8, margin=8, no_show_all=True)
        self.transfer_progress = Gtk.ProgressBar(show_text=True, ellipsize=3, valign=Gtk.Align.CENTER)
        detail = Gtk.Button(label=tr('Tampilkan'))
        detail.connect("clicked", lambda *_: self.show_progress())
        self.transfer_cancel = Gtk.Button(label=tr('Batal'))
        self.transfer_cancel.connect("clicked", lambda *_: self.cancel_transfer())
        self.transferbar.pack_start(self.transfer_progress, True, True, 0)
        self.transferbar.pack_start(detail, False, False, 0)
        self.transferbar.pack_start(self.transfer_cancel, False, False, 0)
        for widget in (self.transfer_progress, detail, self.transfer_cancel):
            widget.show()
        self.get_child().pack_end(self.transferbar, False, False, 0)

    def hide_progress(self):
        self._progress_hidden = True
        self.progress_window.hide()

    def show_progress(self):
        self._progress_hidden = False
        if self._activity:
            self.progress_window.update(*self._activity)
            self.progress_window.present()

    def cancel_transfer(self):
        if self._activity and self._activity[1]:
            self._activity[0].cancel.set()

    def activity_start(self, state, cancellable=True):
        self._activity, self._progress_hidden = (state, cancellable), False
        began = time.monotonic()

        def tick():
            if not self._activity or self._activity[0] is not state:
                return False
            percent = "" if state.fraction is None else f"  {int(state.fraction * 100)}%"
            self.transfer_progress.set_text(f"{state.label}{percent}  {state.detail}")
            if state.fraction is None:
                self.transfer_progress.pulse()
            else:
                self.transfer_progress.set_fraction(state.fraction)
            self.progress_window.update(state, cancellable)
            if not self._progress_hidden and time.monotonic() - began >= SHOW_AFTER:
                self.progress_window.show()
            return True

        self.transfer_cancel.set_visible(cancellable)
        self.transferbar.show()
        tick()
        GLib.timeout_add(200, tick)

    def activity_end(self, state):
        if self._activity and self._activity[0] is state:
            self._activity = None
            self.progress_window.hide()
            self.transferbar.hide()

    def run_transfer(self, label, job, done, fail=None, cancellable=True):
        """Seperti background(), dengan jendela progres. Satu per satu."""
        if self._transfer or self._task:
            self._error(tr('Tunggu proses yang sedang berjalan, atau tekan Batal.'))
            return False
        state = self._transfer = progress.Progress(label)

        def work():
            with progress.bind(state):
                return job()

        def end():
            self._transfer = None
            self.activity_end(state)

        def ok(result):
            end()
            done(result)

        def bad():
            end()
            if fail:
                fail()

        self.activity_start(state, cancellable)
        self.background(work, ok, bad)
        return True
