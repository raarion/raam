import base64
import unittest

from raam.core.storage import Conflict
from raam.plugins.github import GitHubError, GitHubStorage


class Fake(GitHubStorage):
    def __init__(self, *replies):
        super().__init__()
        self.replies, self.calls = list(replies), []

    def _request(self, method, url, body=None):
        self.calls.append((method, url, body))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class GitHubTest(unittest.TestCase):
    def test_read_and_save(self):
        gh = Fake({"type": "file", "encoding": "base64", "content": base64.b64encode(b"hai").decode(), "sha": "s1"},
                  {"content": {"sha": "s2"}})
        self.assertEqual(gh.read("u/r/a b.txt"), (b"hai", "s1"))
        self.assertEqual(gh.write("u/r/a b.txt", b"x", "s1"), "s2")
        self.assertEqual(gh.calls[1][1], "/repos/u/r/contents/a%20b.txt")
        self.assertEqual(gh.calls[1][2]["sha"], "s1")

    def test_never_overwrites(self):
        gh = Fake(GitHubError(422, '"sha" wasn\'t supplied.'))
        with self.assertRaises(Conflict):
            gh.write("u/r/a.txt", b"x", create=True)
        self.assertNotIn("sha", gh.calls[0][2])

    def test_rejects_traversal(self):
        with self.assertRaises(ValueError):
            Fake().read("u/r/../../user")

    def test_create_repo(self):
        gh = Fake({"full_name": "u/baru"})
        self.assertEqual(gh.create_repo("baru"), "u/baru")
        self.assertTrue(gh.calls[0][2]["private"])


if __name__ == "__main__":
    unittest.main()
