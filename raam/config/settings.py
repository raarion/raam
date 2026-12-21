"""Preferensi aplikasi RAAM (JSON, mode 0600 — RAAM.md §6.4).

DILARANG menyimpan kredensial di sini (kontrak §11.2.a) — token hanya
di keyring (Fase 2). File konfigurasi hanya menyimpan preferensi UI.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

CONFIG_DIRNAME = "raam"
CONFIG_FILENAME = "config.json"


@dataclass
class Settings:
    """Preferensi yang bertahan antar sesi."""

    show_hidden: bool = False
    view_mode: str = "icon"  # "icon" | "list"
    window_width: int = 960
    window_height: int = 640
    bookmarks: list[str] = field(default_factory=list)
    gdrive_remote: str = "gdrive"  # nama remote rclone (Fase 3, dialog Setup)


def default_config_path() -> Path:
    """Path konfigurasi: $XDG_CONFIG_HOME/raam/config.json (default ~/.config)."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / CONFIG_DIRNAME / CONFIG_FILENAME


def load(path: Path | None = None) -> Settings:
    """Muat preferensi; file hilang/rusak -> nilai default (jujur, tanpa crash)."""
    path = path or default_config_path()
    if not path.is_file():
        return Settings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        known = asdict(Settings())
        filtered = {k: v for k, v in raw.items() if k in known}
        return Settings(**filtered)
    except (ValueError, TypeError, OSError):
        return Settings()


def save(settings: Settings, path: Path | None = None) -> Path:
    """Simpan preferensi secara atomik dengan mode 0600 (kontrak §6.4)."""
    path = path or default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".config-", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(asdict(settings), fh, indent=2)
            fh.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        os.chmod(path, 0o600)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise
    return path
