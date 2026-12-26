import hashlib
import tempfile
import unittest
from pathlib import Path

from raam.core.cache import Cache
from raam.core.drafts import Drafts
from raam.core.drive import OnlineDrive


class Server:
    """Drive tiruan: {id: [parent, nama, data|None untuk folder, versi]}"""

    def __init__(self):
        self.items = {"f": ["", "a.txt", b"a", 1], "d": ["", "dir", None, 1]}
        self.trashed, self.count = [], 0

    def list(self, parent="", hashes=False):
        return [{"ID": k, "Name": n, "IsDir": data is None, "ModTime": str(v),
                 "Size": -1 if data is None else len(data),
                 "Hashes": {} if data is None else {"md5": hashlib.md5(data).hexdigest()}}
                for k, (p, n, data, v) in self.items.items() if p == parent]

    def _find(self, parent, name):
        return next((k for k, i in self.items.items() if i[:2] == [parent, name]), None)

    def _add(self, parent, name, data):
        self.count += 1
        self.items[f"n{self.count}"] = [parent, name, data, 1]

    def mkdir(self, parent, name):
        self._add(parent, name, None)

    def upload(self, local, parent, name):
        data, found = Path(local).read_bytes(), self._find(parent, name)
        if found:
            self.items[found][2:] = [data, self.items[found][3] + 1]
        else:
            self._add(parent, name, data)

    def rename(self, parent, old, new):
        self.items[self._find(parent, old)][1] = new

    def trash(self, parent, name, folder):
        self.trashed.append(self.items.pop(self._find(parent, name))[1])


class SendTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = Server()
        self.drive = OnlineDrive(self.server, Cache(f"{tmp.name}/c"), Drafts(f"{tmp.name}/d"))
        self.drive.load_list("/@drive")

    def names(self, parent=""):
        return sorted(i["Name"] for i in self.server.list(parent))

    def test_everything_in_order(self):
        d = self.drive
        d.rename("/@drive/a.txt", "b.txt")
        d.write("/@drive/b.txt", b"baru", d.stat("/@drive/b.txt").revision)
        d.mkdir("/@drive/x")
        d.mkdir("/@drive/x/y")
        d.add("/@drive/x/y/z.txt", b"z")
        d.delete("/@drive/dir")
        self.assertEqual(self.names(), ["a.txt", "dir"])  # belum ada yang berubah
        self.assertEqual(d.send(), {})
        self.assertEqual(self.names(), ["b.txt", "x"])
        self.assertEqual(self.server.items["f"][2], b"baru")
        x = self.server._find("", "x")
        self.assertEqual(self.names(self.server._find(x, "y")), ["z.txt"])
        self.assertEqual((self.server.trashed, d.pending), (["dir"], {}))

    def test_changed_on_server_needs_permission(self):
        self.drive.write("/@drive/a.txt", b"punyaku")
        self.server.items["f"][2:] = [b"orang lain", 2]
        clashes = self.drive.send()
        self.assertIn("f", clashes)
        self.assertEqual(self.server.items["f"][2], b"orang lain")
        self.assertEqual(self.drive.send(["f"], force=("f",)), {})
        self.assertEqual(self.server.items["f"][2], b"punyaku")

    def test_duplicate_names_are_never_touched(self):
        self.drive.delete("/@drive/a.txt")
        self.server._add("", "a.txt", b"kembar")
        self.assertIn("f", self.drive.send())
        self.assertEqual(self.server.trashed, [])

    def test_deleting_new_folder_drops_its_children(self):
        self.drive.mkdir("/@drive/x")
        self.drive.create("/@drive/x/f")
        self.drive.delete("/@drive/x")
        self.assertEqual(self.drive.pending, {})


if __name__ == "__main__":
    unittest.main()
