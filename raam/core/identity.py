"""Nama pengguna dari akun sesi login (yang tampil di menu panel)."""
from gi.repository import GLib


def display_name():
    name = (GLib.get_real_name() or "").strip()
    if not name or name == "Unknown":  # akun tanpa nama lengkap
        name = GLib.get_user_name()
    return name
