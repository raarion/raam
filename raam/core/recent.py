"""File yang terakhir dibuka. Hanya path dan waktu, disimpan lokal."""
import json
import os
import time
from pathlib import Path

LIMIT = 8


class Recent:
    def __init__(self, path=None):
        self.path = Path(path) if path else Path.home() / ".local" / "share" / "raam" / "recent.json"
        try:
            self.items = [i for i in json.loads(self.path.read_text()) if isinstance(i.get("path"), str)]
        except (OSError, ValueError, AttributeError, TypeError):
            self.items = []

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.items))
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def add(self, path):
        path = str(path)
        self.items = [{"path": path, "when": time.time()}] + [i for i in self.items if i["path"] != path]
        del self.items[LIMIT:]
        self._save()

    def forget(self, prefix):
        self.items = [i for i in self.items if not i["path"].startswith(prefix)]
        self._save()
