"""Pemuat plugin. Plugin = satu file .py berisi dict PLUGIN dan fungsi register(api)."""
from ..i18n import tr
import ast
from collections import namedtuple
import importlib.util
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

BUILTIN_DIR = Path(__file__).resolve().parent.parent / "plugins"
CONFIG_DIR = Path.home() / ".config" / "raam"


@dataclass
class Info:
    id: str
    name: str
    description: str
    path: Path
    builtin: bool
    required: bool


def read_info(path, builtin=False):
    """Baca PLUGIN tanpa menjalankan kode plugin."""
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "PLUGIN" for t in node.targets):
            meta = ast.literal_eval(node.value)
            if not re.fullmatch(r"[a-z0-9_-]+", meta["id"]):
                raise ValueError(tr('id plugin hanya boleh huruf kecil, angka, - dan _'))
            return Info(meta["id"], tr(meta["name"]), tr(meta.get("description", "")), path,
                        builtin, builtin and meta.get("required", False))
    raise ValueError(tr('bukan plugin RAAM: dict PLUGIN tidak ditemukan'))


Panel = namedtuple("Panel", "title factory accel")


class _Api:
    def __init__(self):
        self.providers, self.actions, self.panels = [], [], []

    def add_provider(self, provider):
        self.providers.append(provider)

    def add_panel(self, title, factory, accel):
        self.panels.append(Panel(title, factory, accel))

    def add_action(self, label, callback, available=None):
        """callback(window, paths); available(paths) -> bool."""
        self.actions.append((label, callback, available or (lambda paths: True)))


class PluginManager:
    def __init__(self, config_dir=CONFIG_DIR, builtin_dir=BUILTIN_DIR):
        self.user_dir = Path(config_dir) / "plugins"
        self.state_file = Path(config_dir) / "plugins.json"
        self.builtin_dir = Path(builtin_dir)
        self.providers, self.actions, self.panels, self.errors = {}, [], [], []
        try:
            self.state = json.loads(self.state_file.read_text())
        except (OSError, ValueError):
            self.state = {}

    def discover(self):
        found = {}
        for folder, builtin in ((self.builtin_dir, True), (self.user_dir, False)):
            for path in sorted(folder.glob("*.py")):
                if path.name == "__init__.py":
                    continue
                try:
                    info = read_info(path, builtin)
                    found.setdefault(info.id, info)  # bawaan tidak bisa ditimpa
                except Exception as exc:
                    self.errors.append(f"{path.name}: {exc}")
        return list(found.values())

    def is_enabled(self, info):
        if info.required:
            return True
        if info.builtin:
            return info.id not in self.state.get("disabled", [])
        return info.id in self.state.get("enabled", [])  # pihak ketiga: harus diizinkan

    def set_enabled(self, info, on):
        key = "disabled" if info.builtin else "enabled"
        ids = set(self.state.get(key, []))
        if on != info.builtin:
            ids.add(info.id)
        else:
            ids.discard(info.id)
        self.state[key] = sorted(ids)
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(self.state, indent=2))

    def load(self):
        for info in self.discover():
            if not self.is_enabled(info):
                continue
            try:
                name = f"raam.plugins.{info.path.stem}" if info.builtin else f"raam_user_{info.id}"
                if info.builtin:
                    module = importlib.import_module(name)
                else:
                    spec = importlib.util.spec_from_file_location(name, info.path)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                api = _Api()
                module.register(api)
                self.providers.update({p.id: p for p in api.providers})
                self.actions.extend(api.actions)
                self.panels.extend(api.panels)
            except Exception as exc:  # plugin rusak tidak boleh menjatuhkan aplikasi
                self.errors.append(f"{info.name}: {exc}")

    def install(self, source):
        info = read_info(Path(source))
        if any(p.id == info.id for p in self.discover()):
            raise ValueError(tr("plugin '{}' sudah ada").format(info.id))
        self.user_dir.mkdir(parents=True, exist_ok=True)
        info.path = Path(shutil.copy(source, self.user_dir / f"{info.id}.py"))
        self.set_enabled(info, True)
        return info

    def remove(self, info):
        if info.builtin:
            raise ValueError(tr('plugin bawaan tidak bisa dihapus'))
        self.set_enabled(info, False)
        info.path.unlink(missing_ok=True)
