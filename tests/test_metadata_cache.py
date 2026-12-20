"""Test MetadataCache (sqlite, thread-safe)."""

from __future__ import annotations

import threading
from pathlib import Path

from raam.core.metadata_cache import MetadataCache


def test_roundtrip(tmp_path: Path) -> None:
    cache = MetadataCache(tmp_path / "cache.sqlite")
    assert cache.get("local", "kunci") is None
    cache.set("local", "kunci", "nilai")
    assert cache.get("local", "kunci") == "nilai"
    cache.set("local", "kunci", "baru")
    assert cache.get("local", "kunci") == "baru"
    cache.close()


def test_isolasi_provider(tmp_path: Path) -> None:
    cache = MetadataCache(tmp_path / "c.sqlite")
    cache.set("local", "a", "1")
    cache.set("github", "a", "2")
    assert cache.get("local", "a") == "1"
    assert cache.get("github", "a") == "2"
    cache.close()


def test_get_with_age(tmp_path: Path) -> None:
    cache = MetadataCache(tmp_path / "c.sqlite")
    cache.set("local", "k", "v")
    nilai, umur = cache.get_with_age("local", "k") or (None, None)
    assert nilai == "v"
    assert umur is not None and umur < 5.0
    assert cache.get_with_age("local", "tak-ada") is None
    cache.close()


def test_file_count_roundtrip(tmp_path: Path) -> None:
    cache = MetadataCache(tmp_path / "c.sqlite")
    assert cache.get_file_count("local", "/home") is None
    cache.set_file_count("local", "/home", 1204, False)
    assert cache.get_file_count("local", "/home") == (1204, False)
    cache.set_file_count("local", "/home", 9, True)
    assert cache.get_file_count("local", "/home") == (9, True)
    cache.close()


def test_persisten_antar_instansi(tmp_path: Path) -> None:
    db = tmp_path / "c.sqlite"
    c1 = MetadataCache(db)
    c1.set("local", "k", "lama")
    c1.close()
    c2 = MetadataCache(db)
    assert c2.get("local", "k") == "lama"
    c2.close()


def test_thread_safety_smoke(tmp_path: Path) -> None:
    cache = MetadataCache(tmp_path / "c.sqlite")

    def tulis(i: int) -> None:
        for j in range(20):
            cache.set("local", f"k{i}-{j}", str(j))

    threads = [threading.Thread(target=tulis, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert cache.get("local", "k3-19") == "19"
    cache.close()
