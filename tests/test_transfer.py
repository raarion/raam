import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from raam.core import copytree, progress
from raam.core.cache import Cache
from raam.core.direct import send_direct
from raam.core.drafts import Drafts, blob_sha
from raam.plugins.gdrive import RcloneDrive

FAKE_RCLONE = """#!/usr/bin/env python3
import sys, time
for percent in (10, 50):
    print(f"Transferred: 1 GiB / 2 GiB, {percent}%, 1 MiB/s", file=sys.stderr, flush=True)
if "lambat" in " ".join(sys.argv):
    for _ in range(100):
        time.sleep(0.1)
        print("masih, 50%", file=sys.stderr, flush=True)
"""


class BigFileTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.big = self.root / "besar.bin"
        with open(self.big, "wb") as fh:
            fh.truncate(120 * 1024 * 1024)

    def test_draft_and_cache_without_loading_into_memory(self):
        drafts = Drafts(self.root / "d")
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("dimuat ke memori")):
            sha = drafts.put_file(self.big)
            cached = Cache(self.root / "c").put_file("a1", "besar.bin", drafts.blob(sha))
        self.assertEqual(cached.stat().st_size, self.big.stat().st_size)
        small = self.root / "s"
        small.write_bytes(b"isi")
        self.assertEqual(drafts.put_file(small), blob_sha(b"isi"))

    def test_limits_per_destination(self):
        self.assertIsNone(copytree.limit_for("/home/x"))
        self.assertGreater(copytree.limit_for("/@drive"), self.big.stat().st_size)
        self.assertLess(copytree.limit_for("/@github/u/r"), self.big.stat().st_size)
        with self.assertRaises(OSError):
            copytree.check_space(self.root, 1 << 60)

    def test_direct_send_never_overwrites(self):
        uploaded, big = [], self.big

        class Api:
            def list(self, parent):
                return [{"Name": n, "ID": n, "IsDir": False, "Size": 1 if n == "besar.bin" else os.path.getsize(big)}
                        for n in ["besar.bin", *uploaded]]

            def upload(self, local, parent, name):
                uploaded.append(name)

        job = copytree.Plan([copytree.Item(("besar.bin",), str(self.big), False, 1, str(self.big))])
        self.assertEqual(send_direct(job, Api(), ""), 1)
        self.assertEqual(uploaded, ["besar (2).bin"])

    def test_rclone_progress_and_cancel(self):
        script = self.root / "rclone"
        script.write_text(FAKE_RCLONE)
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
        with mock.patch.dict(os.environ, {"PATH": f"{self.root}:{os.environ['PATH']}"}):
            state = progress.Progress("uji")
            with progress.bind(state):
                RcloneDrive()._transfer("copyto", "cepat")
                threading.Timer(0.5, state.cancel.set).start()
                with self.assertRaises(progress.Cancelled):
                    RcloneDrive()._transfer("copyto", "lambat")


if __name__ == "__main__":
    unittest.main()
