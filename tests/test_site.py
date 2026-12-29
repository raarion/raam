"""Situs: hasil build sesuai sumber dan tidak ada tautan lokal yang putus."""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ("index.html", "id.html", "privacy.html", "privacy-id.html", "terms.html", "terms-id.html")


class SiteTest(unittest.TestCase):
    def test_pages_are_built_from_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("tools", "raam"):
                shutil.copytree(ROOT / name, Path(tmp) / name, ignore=shutil.ignore_patterns("__pycache__"))
            subprocess.run([sys.executable, f"{tmp}/tools/build_site.py"], check=True)
            for page in PAGES:
                self.assertEqual((ROOT / page).read_text(), (Path(tmp) / page).read_text(),
                                 f"{page} basi: jalankan python3 tools/build_site.py")

    def test_local_links_exist(self):
        for page in PAGES:
            for target in re.findall(r'(?:href|src|data-shot)="([^"]+)"', (ROOT / page).read_text()):
                target = target.split("#")[0]
                if not target or ":" in target:  # jangkar, atau alamat luar
                    continue
                self.assertTrue((ROOT / target).exists(), f"{page}: {target}")


if __name__ == "__main__":
    unittest.main()
