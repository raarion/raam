import tempfile
import unittest
from urllib.parse import unquote

from raam.core.drafts import Drafts
from raam.core.online import describe, with_branch
from raam.plugins.github import GitHubStorage


class Fake(GitHubStorage):
    def __init__(self):
        super().__init__()
        self.calls = []

    def _request(self, method, url, body=None):
        self.calls.append((method, unquote(url), body))
        if "/git/ref/heads/" in url:
            return {"object": {"sha": "head"}}
        if "/git/commits/" in url:
            return {"tree": {"sha": "root"}}
        if "/git/trees/" in url:
            return {"tree": []}
        if url == "/repos/a/b":
            return {"default_branch": "main"}
        return {"sha": "new"}


class BranchTest(unittest.TestCase):
    def test_keys(self):
        key = with_branch("a/b", "fitur/x@1")
        self.assertEqual(key.count("/"), 1)
        self.assertEqual(GitHubStorage.branch_of(key), "fitur/x@1")
        self.assertEqual(describe(key), "a/b (branch fitur/x@1)")
        self.assertEqual(with_branch(key), "a/b")
        self.assertIsNone(GitHubStorage.branch_of("a/b/c@d"))

    def test_commit_goes_to_chosen_branch_only(self):
        for branch in ("fitur/x", None):
            api = Fake()
            change = {"f": {"sha": "s" * 40, "base": None, "mode": "100644", "type": "blob"}}
            api.commit(with_branch("a/b", branch), change, "m", lambda _s: b"x")
            patched = [url for method, url, _ in api.calls if method == "PATCH"]
            self.assertEqual(patched, [f"/repos/a/b/git/refs/heads/{branch or 'main'}"])

    def test_create_branch(self):
        api = Fake()
        api.create_branch("a/b@dev", "baru")
        self.assertEqual(api.calls[-1], ("POST", "/repos/a/b/git/refs", {"ref": "refs/heads/baru", "sha": "head"}))

    def test_drafts_stay_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            drafts = Drafts(tmp)
            drafts.stage("a/b@dev", "f", None, drafts.put_blob(b"x"))
            self.assertEqual(drafts.pending("a/b"), {})

    def test_contents_api_refuses_branch(self):
        with self.assertRaises(ValueError):
            Fake().write("a/b@dev/f", b"x", create=True)
