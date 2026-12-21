"""Test Settings: default, roundtrip, mode 0600, file rusak."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from raam.config.settings import Settings, load, save


def test_default() -> None:
    s = Settings()
    assert s.show_hidden is False
    assert s.view_mode == "icon"
    assert s.bookmarks == []


def test_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "raam" / "config.json"
    s = Settings(show_hidden=True, view_mode="list", window_width=1200, bookmarks=["/home"])
    save(s, path)
    s2 = load(path)
    assert s2 == s


def test_mode_0600(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    save(Settings(), path)
    mode = stat.S_IMODE(os.stat(path).st_mode)
    assert mode == 0o600


def test_file_hilang_default(tmp_path: Path) -> None:
    assert load(tmp_path / "tidak-ada.json") == Settings()


def test_file_rusak_default(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{bukan json", encoding="utf-8")
    assert load(path) == Settings()


def test_kunci_asing_diabaikan(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"show_hidden": True, "token": "rahasia"}), encoding="utf-8")
    s = load(path)
    assert s.show_hidden is True
    assert not hasattr(s, "token")


def test_gdrive_remote_default_dan_roundtrip(tmp_path: Path) -> None:
    """Fase 3: nama remote rclone tersimpan di preferensi (bukan kredensial)."""
    path = tmp_path / "raam" / "config.json"
    assert Settings().gdrive_remote == "gdrive"
    save(Settings(gdrive_remote="drive-pribadi"), path)
    assert load(path).gdrive_remote == "drive-pribadi"
