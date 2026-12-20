"""Chip pill outline untuk ringkasan dashboard (KONTRAK-DESAIN §3, §7)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk


def make_chip(label: str, tooltip: str = "") -> Gtk.Label:
    """Label bergaya chip pill outline; klik mengikuti pakai EventBox di UI."""
    chip = Gtk.Label(label=label)
    chip.get_style_context().add_class("raam-chip")
    chip.set_xalign(0.0)
    if tooltip:
        chip.set_tooltip_text(tooltip)
    return chip
