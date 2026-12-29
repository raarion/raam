import ast
import re
import unittest
from pathlib import Path

from raam.locale_en import EN

ROOT = Path(__file__).resolve().parent.parent / "raam"


class I18nTest(unittest.TestCase):
    def test_every_tr_text_has_english(self):
        missing = []
        for path in ROOT.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr"
                        and node.args and isinstance(node.args[0], ast.Constant)):
                    text = re.sub(r"\{(![rsa])?(:[^{}]*)?\}", "{}", node.args[0].value)
                    if text not in EN:
                        missing.append(f"{path.name}: {text}")
        self.assertEqual(missing, [])

    def test_placeholders_match(self):
        for source, english in EN.items():
            self.assertEqual(source.count("{}"), english.count("{}"), source)

    def test_plugin_manifests_stay_literal(self):
        for path in (ROOT / "plugins").glob("*.py"):
            for node in ast.parse(path.read_text()).body:
                if isinstance(node, ast.Assign) and node.targets[0].id == "PLUGIN":
                    meta = ast.literal_eval(node.value)
                    self.assertIn(meta["name"], {*EN, "GitHub", "Google Drive"})
