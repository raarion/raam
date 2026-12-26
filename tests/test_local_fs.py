import os
import tempfile
import unittest

from raam.core.storage import Conflict
from raam.plugins.local_fs import LocalStorage


class LocalStorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fs, self.file = LocalStorage(), os.path.join(self.tmp.name, "a.txt")
        with open(self.file, "wb") as fh:
            fh.write(b"lama")

    def test_list_read_write(self):
        self.assertEqual([e.name for e in self.fs.list(self.tmp.name)], ["a.txt"])
        os.chmod(self.file, 0o600)
        data, rev = self.fs.read(self.file)
        self.fs.write(self.file, b"baru", rev)
        self.assertEqual(self.fs.read(self.file)[0], b"baru")
        self.assertEqual(os.stat(self.file).st_mode & 0o777, 0o600)

    def test_conflict_keeps_file(self):
        _, rev = self.fs.read(self.file)
        os.utime(self.file, ns=(1, 1))
        with self.assertRaises(Conflict):
            self.fs.write(self.file, b"timpa", rev)
        self.assertEqual(self.fs.read(self.file)[0], b"lama")
        self.assertEqual(os.listdir(self.tmp.name), ["a.txt"])

    def test_delete(self):
        self.fs.delete(self.file)
        self.assertFalse(os.path.exists(self.file))




class LocalOpsTest(unittest.TestCase):
    def test_mkdir_create_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            fs = LocalStorage()
            fs.mkdir(f"{tmp}/d")
            fs.create(f"{tmp}/d/a")
            with self.assertRaises(FileExistsError):
                fs.create(f"{tmp}/d/a")
            fs.create(f"{tmp}/d/b")
            with self.assertRaises(FileExistsError):
                fs.rename(f"{tmp}/d/a", "b")  # tidak boleh menimpa
            fs.rename(f"{tmp}/d/a", "c")
            self.assertEqual(sorted(e.name for e in fs.list(f"{tmp}/d")), ["b", "c"])
            fs.delete(f"{tmp}/d")
            self.assertFalse(fs.is_dir(f"{tmp}/d"))


if __name__ == "__main__":
    unittest.main()
