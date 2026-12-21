"""Test StagingCache (gate Fase 3b: cache cleanup otomatis, §11.2.m) dan
ensure_rclone_conf_mode (§11.2.c).

Semua berkas cache diuji di tmp_path; tidak menyentuh ~/.cache asli.
"""

from __future__ import annotations

import os
import stat
import time
from pathlib import Path

from raam.core.staging import (
    DEFAULT_MAX_AGE_HOURS,
    StagingCache,
    ensure_rclone_conf_mode,
)


def _mode(path: Path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


# -- direktori & berkas ---------------------------------------------------------
def test_ensure_membuat_folder_0700(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    base = cache.ensure()
    assert base.is_dir()
    assert _mode(base) == 0o700


def test_write_file_0600_isi_pas(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    path = cache.write_file(b"isi-rahasia", suffix=".txt")
    assert path.read_bytes() == b"isi-rahasia"
    assert _mode(path) == 0o600
    assert cache.contains(path)


def test_save_to_di_dalam_staging_0600(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    tujuan = cache.base / "dari-download.txt"
    cache.save_to(tujuan, b"data")
    assert tujuan.read_bytes() == b"data"
    assert _mode(tujuan) == 0o600  # §11.2.m: berkas staging wajib 0600


def test_save_to_di_luar_staging_biasa(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    luar = tmp_path / "dokumen" / "out.txt"
    cache.save_to(luar, b"data")
    assert luar.read_bytes() == b"data"  # tanpa chmod 0600 (bukan staging)


def test_contains_path_di_luar_staging(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    luar = tmp_path / "lain" / "a.txt"
    luar.parent.mkdir(parents=True)
    luar.write_text("x")
    assert not cache.contains(luar)


def test_discard_menghapus_dan_toleran_tidak_ada(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    path = cache.write_file(b"x")
    cache.discard(path)
    assert not path.exists()
    cache.discard(path)  # tidak error


def test_new_path_unik(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    assert cache.new_path() != cache.new_path()


# -- auto-cleanup 24 jam (gate 3b) ----------------------------------------------
def test_cleanup_menghapus_lebih_tua_24_jam(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    lama = cache.write_file(b"lama")
    baru = cache.write_file(b"baru")
    masa = time.time() - (DEFAULT_MAX_AGE_HOURS + 1) * 3600
    os.utime(lama, (masa, masa))
    dihapus = cache.cleanup()
    assert dihapus == 1
    assert not lama.exists()
    assert baru.exists()


def test_cleanup_folder_tidak_ada(tmp_path: Path) -> None:
    assert StagingCache(tmp_path / "kosong").cleanup() == 0


def test_cleanup_custom_umur(tmp_path: Path) -> None:
    cache = StagingCache(tmp_path / "staging")
    berkas = cache.write_file(b"x")
    masa = time.time() - 2 * 3600
    os.utime(berkas, (masa, masa))
    assert cache.cleanup(max_age_hours=1) == 1
    assert cache.cleanup(max_age_hours=1) == 0  # idempoten


# -- rclone.conf mode 0600 (§11.2.c) ---------------------------------------------
def test_rclone_conf_diperbaiki_ke_0600(tmp_path: Path) -> None:
    conf = tmp_path / "rclone.conf"
    conf.write_text("[gdrive]\n")
    os.chmod(conf, 0o644)
    assert ensure_rclone_conf_mode(conf) is None
    assert _mode(conf) == 0o600


def test_rclone_conf_tidak_ada_aman(tmp_path: Path) -> None:
    assert ensure_rclone_conf_mode(tmp_path / "tidak-ada.conf") is None


def test_rclone_conf_sudah_0600_tanpa_perubahan(tmp_path: Path) -> None:
    conf = tmp_path / "rclone.conf"
    conf.write_text("[gdrive]\n")
    os.chmod(conf, 0o600)
    assert ensure_rclone_conf_mode(conf) is None
