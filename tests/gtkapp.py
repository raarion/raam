"""Satu Gtk.Application untuk tes. Mendaftar dua kali dalam satu proses gagal jika ada D-Bus."""
from functools import lru_cache


@lru_cache(maxsize=None)
def app():
    from raam.app import Gtk
    application = Gtk.Application(application_id="org.raarion.raam.uji")
    application.register()
    return application
