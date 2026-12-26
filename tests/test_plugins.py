import tempfile
import unittest
from pathlib import Path

from raam.core.plugins import PluginManager

DEMO = '''PLUGIN = {"id": "demo", "name": "Demo"}
def register(api):
    api.add_action("Halo", lambda w, p: None)
'''


class PluginTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def manager(self):
        m = PluginManager(config_dir=self.root / "cfg")
        m.load()
        return m

    def labels(self):
        return [a[0] for a in self.manager().actions]

    def test_install_disable_remove(self):
        src = self.root / "x.py"
        src.write_text(DEMO)
        self.manager().install(src)
        self.assertIn("Halo", self.labels())
        m = self.manager()
        info = next(i for i in m.discover() if i.id == "demo")
        m.set_enabled(info, False)
        self.assertNotIn("Halo", self.labels())
        m.remove(info)
        self.assertNotIn("demo", [i.id for i in m.discover()])

    def test_dropped_file_is_not_run(self):
        folder = self.root / "cfg" / "plugins"
        folder.mkdir(parents=True)
        (folder / "demo.py").write_text(DEMO + "raise SystemExit('dijalankan')\n")
        self.assertIn("local", self.manager().providers)

    def test_broken_plugin_is_reported(self):
        src = self.root / "x.py"
        src.write_text('PLUGIN = {"id": "rusak", "name": "Rusak"}\n1/0\n')
        self.manager().install(src)
        self.assertEqual(len(self.manager().errors), 1)


if __name__ == "__main__":
    unittest.main()
