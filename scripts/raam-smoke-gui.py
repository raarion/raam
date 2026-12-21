#!/usr/bin/env python3
"""Smoke test GUI RAAM di bawah xvfb (gate Fase 1b: window, navigasi, toggle hidden).

Jalankan di mesin dengan PyGObject + GTK 3:

    xvfb-run -a python scripts/raam-smoke-gui.py

Lingkungan terisolasi: config dan cache memakai direktori temporer, jadi
preferensi asli ~/.config/raam dan cache ~/.cache/raam tidak tersentuh.
"""

from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

PASS: list[str] = []
FAIL: list[str] = []


def check(nama: str, kondisi: bool, detail: str = "") -> None:
    if kondisi:
        PASS.append(nama)
        print(f"PASS  {nama}")
    else:
        FAIL.append(nama)
        print(f"FAIL  {nama}  {detail}")


def main() -> int:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    tmp = Path(tempfile.mkdtemp(prefix="raam-smoke-"))
    os.environ["XDG_CONFIG_HOME"] = str(tmp / "config")
    os.environ["XDG_CACHE_HOME"] = str(tmp / "cache")

    from raam import __version__
    from raam.context import build_context
    from raam.window import MainWindow

    gtk_vers = f"GTK {Gtk.get_major_version()}.{Gtk.get_minor_version()}"
    print(f"RAAM smoke GUI v{__version__} — {gtk_vers}")

    ctx = build_context(
        config_path=tmp / "config" / "raam" / "config.json",
        cache_path=tmp / "cache" / "raam" / "metadata.sqlite",
    )
    win = MainWindow(ctx)
    win.show_all()
    _drain_events()

    # 1) window muncul + dashboard tampil
    check("window terlihat", win.get_visible())
    check("dashboard tampil", win.visible_page() == "dashboard")

    # 2) navigasi ke storage lokal
    win.open_storage("local")
    _drain_events()
    page = win.storage_page("local")
    check("halaman local dibuka", win.visible_page() == "storage:local")
    check("path awal terisi", page is not None and page.current_path != "")

    # 3) folder uji + toggle hidden files
    folder = tmp / "data"
    folder.mkdir(exist_ok=True)
    (folder / "terlihat.txt").write_text("a")
    (folder / ".tersembunyi.txt").write_text("b")
    page.navigate(str(folder))
    _drain_events()
    nama_tanpa_hidden = {e.name for e in page.file_view.entries()}
    check(
        "hidden disembunyikan",
        ".tersembunyi.txt" not in nama_tanpa_hidden,
        str(nama_tanpa_hidden),
    )

    page.toggle_hidden()
    _drain_events()
    nama_dengan_hidden = {e.name for e in page.file_view.entries()}
    check("hidden tampil setelah toggle", ".tersembunyi.txt" in nama_dengan_hidden)
    check("toggle menyentuh settings", ctx.settings.show_hidden is True)

    # 4) kembali ke dashboard + cache count
    win.show_dashboard()
    _drain_events()
    check("kembali dashboard", win.visible_page() == "dashboard")

    # 5) Fase 2: provider github terdaftar + menu GitHub ada
    # (halaman github TIDAK dibuka di smoke agar tidak memanggil `gh` nyata)
    check("provider github terdaftar", ctx.registry.storage_by_id("github") is not None)
    check("menu GitHub ada", win.github_menu.get_visible())

    # 6) Fase 3: provider Drive + menu Drive + aksi antrean (rclone TIDAK dipanggil;
    # halaman drive TIDAK dibuka agar tidak memanggil `rclone` nyata)
    check("provider gdrive terdaftar", ctx.registry.storage_by_id("gdrive") is not None)
    check("menu Drive ada", win.drive_menu.get_visible())
    check("aksi drive-setup ada", win.lookup_action("drive-setup") is not None)
    check("aksi drive-sync ada", win.lookup_action("drive-sync") is not None)
    check("aksi copy-to ada", win.lookup_action("copy-to") is not None)
    check("staging direktori disiapkan", ctx.staging.base.is_dir())
    check("draft db disiapkan", ctx.queue.count_pending() == 0)

    # draft masuk antrean memicu badge staged (tanpa menyentuh rclone)
    ctx.queue.enqueue("gdrive", "mkdir", dst_path="uji-smoke")
    win._refresh_staged()
    _drain_events()
    check("chip staged bertambah", ctx.queue.count_pending() == 1)
    ctx.queue.cancel_all("gdrive")
    win._refresh_staged()

    ctx.runner.shutdown(wait=True)
    win.destroy()
    print()
    if FAIL:
        print(f"SMOKE GAGAL: {len(FAIL)} cek merah")
        return 1
    print(f"SMOKE LOLOS: {len(PASS)} cek hijau")
    return 0


def _drain_events() -> None:
    """Pompa event loop GTK sampai idle (tanpa Gtk.main())."""
    from gi.repository import GLib

    deadline = GLib.get_monotonic_time() + 2_000_000  # maks 2 detik
    while GLib.get_main_context().pending():
        GLib.get_main_context().iteration(False)
        if GLib.get_monotonic_time() > deadline:
            break


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        print("SMOKE GAGAL: exception di atas")
        sys.exit(1)
