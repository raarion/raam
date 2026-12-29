"""Bahasa antarmuka. Teks sumber berbahasa Indonesia; Inggris ada di locale_en.py."""
import json
import os
from pathlib import Path

from gi.repository import GLib

from .locale_en import EN

LANGUAGES = {"id": "Bahasa Indonesia", "en": "English"}
_FILE = Path.home() / ".config" / "raam" / "language.json"


def _detect():
    chosen = os.environ.get("RAAM_LANG")
    if chosen not in LANGUAGES:
        try:
            chosen = json.loads(_FILE.read_text())
        except (OSError, ValueError):
            chosen = None
    if chosen not in LANGUAGES:
        chosen = "id" if GLib.get_language_names()[0].startswith("id") else "en"
    return chosen


lang = _detect()


def tr(text):
    return EN.get(text, text) if lang == "en" else text


def save(code):
    _FILE.parent.mkdir(parents=True, exist_ok=True)
    _FILE.write_text(json.dumps(code))
