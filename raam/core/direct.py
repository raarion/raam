"""Kirim langsung ke Drive tanpa draft, supaya file besar tidak disalin dua kali."""
from ..i18n import tr
import os

from . import progress
from .copytree import free_name


def send_direct(job, api, parent_id):
    """Tidak pernah menimpa. Kembalikan jumlah file yang terkirim (thread latar)."""
    folders, listings, sent = {(): parent_id}, {}, 0
    for item in job.items:
        parent = folders[item.rel[:-1]]
        if parent not in listings:
            listings[parent] = {i["Name"] for i in api.list(parent)}
        name = free_name(item.rel[-1], lambda n: n in listings[parent])
        listings[parent].add(name)
        progress.step(f"{'/'.join(item.rel)}")
        if item.is_dir:
            api.mkdir(parent, name)
            made = [i for i in api.list(parent) if i["Name"] == name and i["IsDir"]]
            if len(made) != 1:
                raise OSError(tr('Folder {} tidak bisa dikenali setelah dibuat.').format(name))
            folders[item.rel], listings[made[0]["ID"]] = made[0]["ID"], set()
        else:
            api.upload(item.staged, parent, name)
            made = [i for i in api.list(parent) if i["Name"] == name and not i["IsDir"]]
            if len(made) != 1 or made[0].get("Size") != os.path.getsize(item.staged):
                raise OSError(tr('{}: hasil unggahan tidak bisa diverifikasi.').format(name))
            sent += 1
    return sent
