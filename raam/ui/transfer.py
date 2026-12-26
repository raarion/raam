"""Bilah transfer: apa yang sedang berjalan, persentasenya, dan tombol Batal."""
from gi.repository import GLib, Gtk

from ..core import progress


class TransferMixin:
    def _build_transferbar(self):
        self._transfer = None
        self.transferbar = Gtk.Box(spacing=8, margin=8, no_show_all=True)
        self.transfer_progress = Gtk.ProgressBar(show_text=True, ellipsize=3, valign=Gtk.Align.CENTER)
        cancel = Gtk.Button(label="Batal")
        cancel.connect("clicked", lambda *_: self.cancel_transfer())
        self.transferbar.pack_start(self.transfer_progress, True, True, 0)
        self.transferbar.pack_start(cancel, False, False, 0)
        self.transfer_progress.show()
        cancel.show()
        self.get_child().pack_end(self.transferbar, False, False, 0)

    def cancel_transfer(self):
        if self._transfer:
            self._transfer.cancel.set()

    def run_transfer(self, label, job, done, fail=None):
        """Seperti background(), tetapi dengan progres dan bisa dibatalkan. Satu per satu."""
        if self._transfer:
            self._error("Tunggu transfer yang sedang berjalan, atau tekan Batal.")
            return False
        state = self._transfer = progress.Progress(label)

        def tick():
            if self._transfer is not state:
                return False
            text = "Membatalkan…" if state.cancel.is_set() else f"{state.label}  {state.detail}"
            self.transfer_progress.set_text(text)
            if state.fraction is None:
                self.transfer_progress.pulse()
            else:
                self.transfer_progress.set_fraction(state.fraction)
            return True

        def work():
            with progress.bind(state):
                return job()

        def end():
            self._transfer = None
            self.transferbar.hide()

        def ok(result):
            end()
            done(result)

        def bad():
            end()
            if fail:
                fail()

        self.transferbar.show()
        tick()
        GLib.timeout_add(300, tick)
        self.background(work, ok, bad)
        return True
