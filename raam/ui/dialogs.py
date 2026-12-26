
from gi.repository import Gtk



class DialogsMixin:
    def _ask(self, title: str, prompt: str, initial: str = "", secret: bool = False):
        dlg = Gtk.Dialog(title=title, transient_for=self, flags=0)
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OK, Gtk.ResponseType.OK)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(10)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.add(Gtk.Label(label=prompt, xalign=0))
        entry = Gtk.Entry(text=initial)
        entry.set_activates_default(True)
        entry.set_visibility(not secret)
        box.add(entry)
        dlg.set_default_response(Gtk.ResponseType.OK)
        dlg.show_all()
        resp = dlg.run()
        val = entry.get_text().strip() if resp == Gtk.ResponseType.OK else ""
        dlg.destroy()
        return val or None

    def _confirm(self, title: str, message: str) -> bool:
        dlg = Gtk.MessageDialog(transient_for=self, flags=0, message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.YES_NO, text=title)
        dlg.format_secondary_text(message)
        resp = dlg.run()
        dlg.destroy()
        return resp == Gtk.ResponseType.YES

    def _error(self, message: str):
        dlg = Gtk.MessageDialog(transient_for=self, flags=0, message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.OK, text="Error")
        dlg.format_secondary_text(message)
        dlg.run()
        dlg.destroy()
