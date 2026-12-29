"""Aturan "pindah": sumber hanya boleh dihapus jika tujuan terbukti lengkap."""
from ..i18n import tr
import os

from .online import is_online


def snapshot(job):
    """Sidik sumber lokal saat direncanakan."""
    out = {}
    for item in job.items:
        if not is_online(item.source):
            st = os.lstat(item.source)
            out[item.source] = None if item.is_dir else (st.st_size, st.st_mtime_ns)
    return out


def sources_unchanged(sources, seen):
    """False jika ada file yang berubah, hilang, atau baru muncul sejak disalin."""
    now = set()
    for source in map(str, sources):
        if is_online(source):
            continue
        now.add(source)
        for root, dirs, files in os.walk(source):
            now.update(os.path.join(root, n) for n in dirs + files)
    if now != set(seen):
        return False
    for path, mark in seen.items():
        if mark:
            st = os.lstat(path)
            if (st.st_size, st.st_mtime_ns) != mark:
                return False
    return True


def verify_local(job):
    for item in job.files:
        if os.path.getsize(item.target) != os.path.getsize(item.staged):
            raise OSError(tr('Hasil salinan tidak utuh: {}. Sumber tidak dihapus.').format(item.rel[-1]))
