"""Test GithubProvider: grammar path, list/read via gh api, rate-limit §8.5,
clone/create/pr, dan penolakan tulis remote (§6.5).

Runner `gh` di-mock penuh (subprocess selalu mock di unit test).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from raam.core.errors import RaamError
from raam.core.git_client import GitClient
from raam.models.file_entry import EntryKind
from raam.providers.github import GithubProvider, RateLimitError, parse_repo_path

REPOS_JSON = json.dumps(
    [
        {
            "name": "raam",
            "owner": {"login": "raarion"},
            "isPrivate": False,
            "updatedAt": "2026-12-20T00:00:00Z",
        },
        {
            "name": "catatan",
            "owner": {"login": "raarion"},
            "isPrivate": True,
            "updatedAt": "2026-12-19T00:00:00Z",
        },
    ]
)

CONTENTS_JSON = json.dumps(
    [
        {"name": "docs", "path": "docs", "type": "dir", "size": 0},
        {"name": "README.md", "path": "README.md", "type": "file", "size": 100},
        {"name": ".gitignore", "path": ".gitignore", "type": "file", "size": 10},
    ]
)


class FakeRunner:
    """Runner `gh` palsu: memetakan pola argv -> jawaban, merekam panggilan."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, argv: list[str], **kwargs: Any):  # noqa: ANN401
        self.calls.append({"argv": argv, **kwargs})
        gabungan = " ".join(argv).removeprefix("gh ")
        if gabungan.startswith("repo list"):
            out = REPOS_JSON.encode()
        elif gabungan.startswith("api rate_limit"):
            out = json.dumps({"limit": 5000, "remaining": 4999, "used": 1, "reset": 0}).encode()
        elif gabungan.startswith("api -H"):
            out = b"isi berkas mentah"
        elif gabungan.startswith("api repos/raarion/raam "):
            out = b"main\n"
        elif gabungan.startswith("api repos/raarion/raam/contents"):
            out = CONTENTS_JSON.encode()
        elif gabungan.startswith("repo create"):
            out = b"https://github.com/raarion/repo-baru\n"
        elif gabungan.startswith("pr create"):
            out = b"https://github.com/raarion/raam/pull/9\n"
        elif gabungan.startswith("repo clone"):
            out = b"Cloning into ...\n"
        else:
            raise AssertionError(f"argv tak terduga: {argv}")
        return type("Proc", (), {"returncode": 0, "stdout": out, "stderr": b""})()


@pytest.fixture()
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture()
def provider(runner: FakeRunner) -> GithubProvider:
    return GithubProvider(
        gh_runner=runner,
        git=GitClient(),
        token_getter=lambda: "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456",
        clone_root=Path("/tmp/raam-clones"),
    )


# -- grammar path ---------------------------------------------------------------
def test_parse_path_kosong_daftar_repo() -> None:
    ref = parse_repo_path("")
    assert not ref.is_repo


def test_parse_path_repo_dan_branch_dan_dir() -> None:
    ref = parse_repo_path("raarion/raam@main/src/ui")
    assert (ref.owner, ref.repo, ref.branch, ref.directory) == ("raarion", "raam", "main", "src/ui")


def test_parse_path_repo_tanpa_branch() -> None:
    ref = parse_repo_path("raarion/raam")
    assert ref.is_repo and ref.branch is None


def test_parse_path_tolak_traversal() -> None:
    with pytest.raises(ValueError):
        parse_repo_path("raarion/raam@main/../../etc")
    with pytest.raises(ValueError):
        parse_repo_path("../raarion/raam")


def test_parse_path_tolak_at_ganda_dan_branch_kosong() -> None:
    with pytest.raises(ValueError):
        parse_repo_path("raarion/raam@main@dev")
    with pytest.raises(ValueError):
        parse_repo_path("raarion/raam@")


def test_parse_path_branch_ber_slash_tak_bisa_browsing() -> None:
    # Terdokumentasi: segmen sebelum '/' pertama dibaca sebagai branch, sisanya
    # folder. Branch ber-slash (mis. feature/x) tidak terjangkau via grammar —
    # API akan menolaknya dengan RaamError; gunakan dialog Branch/Commit.
    ref = parse_repo_path("raarion/raam@feature/x")
    assert (ref.branch, ref.directory) == ("feature", "x")


# -- list ---------------------------------------------------------------------
def test_list_repos_entries(provider: GithubProvider, runner: FakeRunner) -> None:
    entries = provider.list("")
    names = [e.name for e in entries]
    assert names == ["raarion/catatan (privat)", "raarion/raam"]
    assert all(e.kind == EntryKind.DIRECTORY for e in entries)


def test_list_isi_folder(provider: GithubProvider, runner: FakeRunner) -> None:
    entries = provider.list("raarion/raam@main")
    nama = {e.name for e in entries}
    assert nama == {"docs", "README.md"}  # .gitignore disembunyikan default
    docs = next(e for e in entries if e.name == "docs")
    assert docs.kind == EntryKind.DIRECTORY
    assert docs.path.startswith("raarion/raam@main/docs")


def test_list_show_hidden(provider: GithubProvider, runner: FakeRunner) -> None:
    entries = provider.list("raarion/raam@main", show_hidden=True)
    assert ".gitignore" in {e.name for e in entries}


def test_list_argv_bersih_shell_false(provider: GithubProvider, runner: FakeRunner) -> None:
    provider.list("raarion/raam@main")
    panggil = runner.calls[-1]
    assert panggil["argv"][0] == "gh"
    assert panggil["shell"] is False
    argv_text = " ".join(panggil["argv"])
    assert "ghp_" not in argv_text  # token tidak pernah di argv (gate 2a)


def test_read_berkas_raw(provider: GithubProvider, runner: FakeRunner) -> None:
    data = provider.read("raarion/raam@main/README.md")
    assert data == b"isi berkas mentah"
    panggil = runner.calls[-1]
    assert any("application/vnd.github.raw" in str(a) for a in panggil["argv"])


def test_read_path_tak_cocok_ditolak(provider: GithubProvider) -> None:
    with pytest.raises(RaamError):
        provider.read("")
    with pytest.raises(RaamError):
        provider.read("raarion/raam")


# -- rate limit §8.5 -----------------------------------------------------------
def test_rate_limit_error_dari_403(runner: FakeRunner) -> None:
    def gagal(argv, **kwargs):  # type: ignore[no-untyped-def]
        return type(
            "Proc",
            (),
            {
                "returncode": 1,
                "stdout": b"",
                "stderr": b"gh: API rate limit exceeded for 1.2.3.4.",
            },
        )()

    provider = GithubProvider(gh_runner=gagal)
    with pytest.raises(RateLimitError) as caught:
        provider.list("")
    assert "Kuota" in caught.value.what
    assert caught.value.action


def test_rate_limit_info(provider: GithubProvider, runner: FakeRunner) -> None:
    info = provider.rate_limit()
    assert info.limit == 5000 and info.remaining == 4999


# -- kegagalan umum --------------------------------------------------------------
def test_gh_tidak_terpasang() -> None:
    def hilang(argv, **kwargs):  # type: ignore[no-untyped-def]
        raise FileNotFoundError("gh")

    provider = GithubProvider(gh_runner=hilang)
    with pytest.raises(RaamError) as caught:
        provider.list("")
    assert "gh" in caught.value.why


def test_gh_gagal_output_disanitasi() -> None:
    token = "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456"

    def gagal(argv, **kwargs):  # type: ignore[no-untyped-def]
        return type(
            "Proc",
            (),
            {"returncode": 1, "stdout": b"", "stderr": f"bad credential {token}".encode()},
        )()

    provider = GithubProvider(gh_runner=gagal)
    with pytest.raises(RaamError) as caught:
        provider.list("")
    assert token not in caught.value.why  # gate Fase 2a


def test_token_getter_mengisi_env_gh(runner: FakeRunner) -> None:
    provider = GithubProvider(gh_runner=runner, token_getter=lambda: "ghp_XYZ12345678901234")
    provider.list("")
    env = runner.calls[-1]["env"]
    assert env.get("GH_TOKEN") == "ghp_XYZ12345678901234"


# -- tulis remote ditolak (§6.5) -------------------------------------------------
def test_write_delete_rename_mkdir_ditolak(provider: GithubProvider) -> None:
    with pytest.raises(RaamError):
        provider.write("raarion/raam@main/x.txt", b"data")
    with pytest.raises(RaamError):
        provider.delete("raarion/raam@main/README.md")
    with pytest.raises(RaamError):
        provider.rename("raarion/raam@main/a.md", "raarion/raam@main/b.md")
    with pytest.raises(RaamError):
        provider.mkdir("raarion/raam@main/folder-baru")


def test_capabilities_tanpa_tulis_remote(provider: GithubProvider) -> None:
    cap = provider.capabilities()
    assert "read" in cap
    assert "write" not in cap and "delete" not in cap and "rename" not in cap


# -- clone / create repo / PR ------------------------------------------------------
def test_clone_argv_tanpa_token(
    provider: GithubProvider, runner: FakeRunner, tmp_path: Path
) -> None:
    tujuan = provider.clone("raarion/raam", tmp_path / "raam")
    assert tujuan == tmp_path / "raam"
    panggil = runner.calls[-1]
    assert panggil["argv"] == ["gh", "repo", "clone", "raarion/raam", str(tmp_path / "raam")]
    assert panggil["shell"] is False


def test_clone_url_disanitasi(provider: GithubProvider, runner: FakeRunner, tmp_path: Path) -> None:
    kotor = "https://ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456@github.com/raarion/raam.git"
    provider.clone(kotor, tmp_path / "raam")
    argv = runner.calls[-1]["argv"]
    assert "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456" not in " ".join(argv)  # gate 2c
    assert any("https://github.com/raarion/raam.git" == a for a in argv)


def test_clone_tujuan_sudah_terisi_ditolak(provider: GithubProvider, tmp_path: Path) -> None:
    isi = tmp_path / "ada"
    isi.mkdir()
    (isi / "x.txt").write_text("x")
    with pytest.raises(RaamError):
        provider.clone("raarion/raam", isi)


def test_create_repo_argv(provider: GithubProvider, runner: FakeRunner) -> None:
    url = provider.create_repo("repo-baru", "deskripsi singkat", private=True)
    assert url == "https://github.com/raarion/repo-baru"
    assert runner.calls[-1]["argv"][:4] == ["gh", "repo", "create", "repo-baru"]
    assert "--private" in runner.calls[-1]["argv"]


def test_create_repo_nama_tidak_sah(provider: GithubProvider) -> None:
    with pytest.raises(ValueError):
        provider.create_repo("nama tidak sah!", "", False)


def test_create_pull_request_argv(
    provider: GithubProvider, runner: FakeRunner, tmp_path: Path
) -> None:
    url = provider.create_pull_request(tmp_path, "Tambah fitur", "isi deskripsi", base="main")
    assert url.endswith("/pull/9")
    panggil = runner.calls[-1]
    assert panggil["argv"][:3] == ["gh", "pr", "create"]
    assert "--title" in panggil["argv"]
    assert panggil.get("cwd") == str(tmp_path)


def test_create_pr_judul_kosong_ditolak(provider: GithubProvider, tmp_path: Path) -> None:
    with pytest.raises(RaamError):
        provider.create_pull_request(tmp_path, "", "isi")


# -- status bar ekstra (§14 Fase 2) ------------------------------------------------
def test_status_extra_belum_ada_clone(provider: GithubProvider, tmp_path: Path) -> None:
    provider_tanpa_clone = GithubProvider(gh_runner=FakeRunner(), clone_root=tmp_path / "clones")
    assert provider_tanpa_clone.status_extra("raarion/raam@main") == "belum ada clone lokal"


def test_status_extra_bukan_repo(provider: GithubProvider) -> None:
    assert provider.status_extra("") == ""
