import tempfile
import unittest

from raam.core.cache import Cache
from raam.core.drafts import Drafts, blob_sha
from raam.core.online import OnlineGitHub
from raam.plugins.github import GitHubStorage

R = "/@github/u/r"


class Server(GitHubStorage):
    """GitHub tiruan untuk endpoint Git Data."""

    def __init__(self):
        super().__init__()
        self.blobs, self.commits = {}, 0
        self.files = {"a.txt": self.add_blob(b"a"), "d/x": self.add_blob(b"x"), "d/y": self.add_blob(b"y")}

    def add_blob(self, data):
        self.blobs[blob_sha(data)] = data
        return blob_sha(data)

    def _request(self, method, url, body=None):
        if url == "/repos/u/r":
            return {"default_branch": "main"}
        if "/git/ref/" in url:
            return {"object": {"sha": f"c{self.commits}"}}
        if "/git/commits/" in url:
            return {"tree": {"sha": "t"}}
        if method == "GET" and "/git/trees/" in url:
            return {"tree": [{"path": p, "sha": s, "size": 1, "mode": "100644", "type": "blob"}
                             for p, s in self.files.items()]}
        if url.endswith("/git/blobs"):
            import base64
            return {"sha": self.add_blob(base64.b64decode(body["content"]))}
        if url.endswith("/git/trees"):
            self.next = dict(self.files)
            for item in body["tree"]:
                if item["sha"]:
                    assert item["sha"] in self.blobs
                    self.next[item["path"]] = item["sha"]
                else:
                    del self.next[item["path"]]
            return {"sha": "t2"}
        if method == "POST":
            return {"sha": "new"}
        assert method == "PATCH" and body["force"] is False
        self.files, self.commits = self.next, self.commits + 1


class DraftTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = Server()
        self.online = self.open()

    def open(self):
        o = OnlineGitHub(self.server, Cache(f"{self.tmp.name}/c"), Drafts(f"{self.tmp.name}/d"))
        o.load_list(R)
        return o

    def names(self, path=R):
        return sorted(e.name for e in self.online.list(path))

    def test_stage_survives_restart_then_one_commit(self):
        o = self.online
        o.rename(f"{R}/d", "e")
        o.write(f"{R}/a.txt", b"A", blob_sha(b"a"))
        o.mkdir(f"{R}/kosong")
        self.assertEqual(self.server.commits, 0)
        self.online = o = self.open()  # aplikasi dibuka ulang
        self.assertEqual(self.names(), ["a.txt", "e", "kosong"])
        o.send("u/r", "pesan")
        self.assertEqual(self.server.commits, 1)
        self.assertEqual(sorted(self.server.files), ["a.txt", "e/x", "e/y", "kosong/.gitkeep"])
        self.assertEqual(o.drafts.changes, {})

    def test_server_change_is_not_overwritten(self):
        self.online.write(f"{R}/a.txt", b"punyaku")
        theirs = self.server.files["a.txt"] = self.server.add_blob(b"orang lain")
        with self.assertRaises(OSError):
            self.online.send("u/r", "pesan")
        self.assertEqual(self.server.files["a.txt"], theirs)
        self.assertIn("a.txt", self.online.drafts.pending("u/r"))

    def test_no_overwrite_and_undo(self):
        with self.assertRaises(FileExistsError):
            self.online.add(f"{R}/a.txt", b"z")
        with self.assertRaises(FileExistsError):
            self.online.rename(f"{R}/a.txt", "d")
        self.online.delete(f"{R}/a.txt")
        self.online.drafts.discard("u/r")
        self.assertEqual(self.names(), ["a.txt", "d"])


if __name__ == "__main__":
    unittest.main()
