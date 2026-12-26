import gi

for _n, _v in (("Gtk", "3.0"), ("Gdk", "3.0"), ("GdkPixbuf", "2.0"), ("Gio", "2.0"), ("Pango", "1.0")):
    gi.require_version(_n, _v)

from gi.repository import Gtk  # noqa: E402

from .ui.window import RaamWindow  # noqa: E402


class RaamApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.raarion.raam")

    def do_activate(self):
        win = self.props.active_window or RaamWindow(self)
        win.present()
