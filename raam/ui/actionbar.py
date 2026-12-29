"""Bilah konteks ringkas: aksi utama terlihat, sisanya di "Lainnya"."""
from ..i18n import tr
from gi.repository import Gtk

from . import brand


def _menu(entries):
    menu = Gtk.Menu()
    for text, callback in entries:
        item = Gtk.MenuItem(label=text)
        item.connect("activate", lambda _i, c=callback: c())
        menu.append(item)
    menu.show_all()
    return menu


def _menu_button(text, entries):
    button = Gtk.MenuButton()
    content = Gtk.Box(spacing=6)
    content.add(Gtk.Label(label=text))
    content.add(brand.image("down", 10))
    button.add(content)
    button.get_style_context().add_class("chip")
    button.set_popup(_menu(entries))
    return button


def build(icon, actions, more):
    """actions: (teks, callback | [(teks, callback)...]); yang pertama jadi tombol utama.
    Kembalikan (bar, label, {teks: tombol})."""
    bar = Gtk.Box(spacing=8, no_show_all=True)
    bar.get_style_context().add_class("actionbar")
    tile = Gtk.Box(valign=Gtk.Align.CENTER)
    tile.get_style_context().add_class("tile")
    mark = brand.image(icon, 16)
    for side in ("top", "bottom", "start", "end"):
        getattr(mark, f"set_margin_{side}")(7)
    tile.add(mark)
    label = Gtk.Label(xalign=0, ellipsize=3)
    label.get_style_context().add_class("row-title")
    bar.pack_start(tile, False, False, 0)
    bar.pack_start(label, True, True, 4)
    buttons = {}
    for number, (text, target) in enumerate(actions):
        if isinstance(target, list):
            button = _menu_button(text, target)
        else:
            button = Gtk.Button(label=text)
            button.get_style_context().add_class("primary" if number == 0 else "chip")
            button.connect("clicked", lambda _b, c=target: c())
        button.set_valign(Gtk.Align.CENTER)
        buttons[text] = button
        bar.pack_start(button, False, False, 0)
    extra = _menu_button(tr('Lainnya'), more)
    extra.set_valign(Gtk.Align.CENTER)
    bar.pack_start(extra, False, False, 0)
    for child in bar.get_children():
        child.show_all()
    return bar, label, buttons
