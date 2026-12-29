"""Pindah antar folder di dalam Drive (langsung di server, tanpa unduh-unggah)."""
from ..i18n import tr
from . import progress


def move(drive, sources, folder):
    """drive: OnlineDrive. Thread latar. Langsung diterapkan."""
    def real_path(path):
        parts, built, item = [], "/@drive", None
        for name in str(path)[len("/@drive"):].strip("/").split("/"):
            if not name:
                continue
            drive.load_list(built)
            built = f"{built}/{name}"
            item = drive._resolve(built)
            siblings = drive.server[item["parent"]]
            if sum(i["Name"] == item["real"] for i in siblings) != 1 or "\t" in item["id"]:
                raise OSError(tr('{}: nama kembar atau pintasan; rapikan di Drive dulu.').format(name))
            parts.append(item["real"])
        return "/".join(parts), item

    if drive.pending:
        raise OSError(tr('Kirim atau buang draft Drive dulu sebelum memindahkan.'))
    drive.server.clear()
    drive.load_list(folder)
    target, _ = real_path(folder)
    taken = {e.name for e in drive.list(folder)}
    plan = []
    for source in map(str, sources):
        if str(folder) == source or str(folder).startswith(source + "/"):
            raise OSError(tr('Folder tidak bisa dipindahkan ke dalam dirinya sendiri.'))
        path, item = real_path(source)
        name = item["real"]
        if name in taken:
            raise OSError(tr('{} sudah ada di folder tujuan.').format(name))
        taken.add(name)
        plan.append((path, f"{target}/{name}" if target else name, name))
    try:
        for number, (old, new, name) in enumerate(plan):
            progress.step(name, number / len(plan))
            drive.api.move(old, new)
    finally:
        drive.server.clear()
