"""Plugin pratinjau berkas teks (kontrak PreviewProvider, §6.3)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from raam.core.errors import RaamError
from raam.core.plugin import PreviewProvider

MAX_PREVIEW_BYTES = 512_000


class PreviewText(PreviewProvider):
    """Pratinjau teks polos; mime text/* dan extensi teks umum."""

    kind = "text"
    label_ui = "Pratinjau teks"

    _TEXT_EXTS = {
        ".txt",
        ".md",
        ".py",
        ".sh",
        ".json",
        ".toml",
        ".yaml",
        ".yml",
        ".ini",
        ".cfg",
        ".csv",
        ".tsv",
        ".log",
        ".css",
        ".js",
        ".ts",
    }

    def can_handle(self, path: str, mime: str) -> bool:
        if mime.startswith("text/"):
            return True
        lower = path.lower()
        return any(lower.endswith(ext) for ext in self._TEXT_EXTS)

    def render(self, path: str) -> Gtk.Widget:
        """Widget Gtk.TextView berisi isi berkas (dipanggil di main thread)."""
        try:
            with open(path, "rb") as fh:
                data = fh.read(MAX_PREVIEW_BYTES)
        except OSError as exc:
            raise RaamError(
                f"Berkas '{path}' tidak bisa dipratinjau",
                f"sistem menolak membaca ({exc.strerror or 'kesalahan OS'})",
                "coba buka dengan editor, atau pilih berkas lain.",
            ) from exc
        view = Gtk.TextView()
        view.set_editable(False)
        view.set_monospace(True)
        if len(data) >= MAX_PREVIEW_BYTES:
            data += b"\n... (pratinjau dipotong pada 512 KB)"
        view.get_buffer().set_text(data.decode("utf-8", errors="replace"))
        return view
