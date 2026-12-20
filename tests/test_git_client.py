"""Test GitClient: status/commit/push/branch dengan runner git di-mock.

Kontrak yang diverifikasi: argv berupa daftar (shell=False), output gagal
disanitasi (token tidak pernah masuk pesan), pesan error tiga komponen.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from raam.core.errors import RaamError
from raam.core.git_client import GitClient, parse_status

PORCELAIN = (
    "## main...origin/main [ahead 1, behind 2]\n"
    " M README.md\n"
    "A  baru.txt\n"
    "R  lama.txt -> ganti.txt\n"
    "?? catatan.txt\n"
    "!! diabaikan.log\n"
)


def test_parse_status_branch_ahead_behind() -> None:
    status = parse_status(PORCELAIN)
    assert status.branch == "main"
    assert status.ahead == 1
    assert status.behind == 2


def test_parse_status_staged_dan_changed() -> None:
    status = parse_status(PORCELAIN)
    assert "baru.txt" in status.staged
    assert "ganti.txt" in status.staged  # rename diambil sisi baru
    assert "lama.txt" not in status.staged
    assert "README.md" in status.changed
    assert "catatan.txt" in status.changed
    assert "diabaikan.log" not in status.changed
    assert status.dirty == 4  # baru, ganti, README, catatan


def test_parse_status_tanpa_upstream() -> None:
    status = parse_status("## main\n")
    assert status.branch == "main"
    assert status.ahead == 0 and status.behind == 0
    assert status.summary() == "branch main · ↑0 ↓0 · 0 perubahan"


def test_parse_status_no_commits_yet() -> None:
    status = parse_status("## No commits yet on main\n")
    assert status.branch == "main"


def test_parse_status_detached() -> None:
    assert parse_status("## HEAD (no branch)\n").branch == "(detached)"


def test_status_memanggil_git_porcelain(tmp_path: Path) -> None:
    captured: dict = {}

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return type("Proc", (), {"returncode": 0, "stdout": PORCELAIN.encode(), "stderr": b""})()

    status = GitClient(runner=fake_run).status(tmp_path)
    assert captured["argv"] == ["git", "status", "--porcelain", "--branch"]
    assert captured["kwargs"]["shell"] is False
    assert status.dirty == 4


def test_commit_argv_dan_shell_false(tmp_path: Path) -> None:
    captured: dict = {}

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return type("Proc", (), {"returncode": 0, "stdout": b"", "stderr": b""})()

    GitClient(runner=fake_run).commit(tmp_path, "perbaiki README")
    assert captured["argv"] == ["git", "commit", "-m", "perbaiki README"]
    assert captured["kwargs"]["shell"] is False


def test_commit_pesan_kosong_ditolak(tmp_path: Path) -> None:
    with pytest.raises(RaamError):
        GitClient().commit(tmp_path, "   ")


def test_commit_gagal_pesan_manusiawi(tmp_path: Path) -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        return type("Proc", (), {"returncode": 1, "stdout": b"", "stderr": b"nothing to commit"})()

    with pytest.raises(RaamError) as caught:
        GitClient(runner=fake_run).commit(tmp_path, "pesan")
    assert "commit" in caught.value.what.lower()
    assert "nothing to commit" in caught.value.why


def test_push_gagal_redaksi_token(tmp_path: Path) -> None:
    token = "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456"

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        stderr = f"remote: Invalid username or password {token}".encode()
        return type("Proc", (), {"returncode": 1, "stdout": b"", "stderr": stderr})()

    with pytest.raises(RaamError) as caught:
        GitClient(runner=fake_run).push(tmp_path)
    assert token not in caught.value.why  # gate Fase 2a
    assert "***" in caught.value.why


def test_push_butuh_auth_pesan_jelas(tmp_path: Path) -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        stderr = b"fatal: could not read Username for 'https://github.com': No error"
        return type("Proc", (), {"returncode": 1, "stdout": b"", "stderr": stderr})()

    with pytest.raises(RaamError) as caught:
        GitClient(runner=fake_run).push(tmp_path)
    assert "gh auth" in caught.value.action


def test_add_argv(tmp_path: Path) -> None:
    captured: dict = {}

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        captured["argv"] = argv
        return type("Proc", (), {"returncode": 0, "stdout": b"", "stderr": b""})()

    GitClient(runner=fake_run).add(tmp_path, ["a.txt", "b.txt"])
    assert captured["argv"] == ["git", "add", "--", "a.txt", "b.txt"]


def test_branches_dan_create(tmp_path: Path) -> None:
    outputs = iter(
        [
            b"* main\n  dev\n",
            b"",  # switch -c
            b"* fitur\n  main\n",
        ]
    )
    captured: list[list[str]] = []

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        captured.append(argv)
        return type("Proc", (), {"returncode": 0, "stdout": next(outputs), "stderr": b""})()

    client = GitClient(runner=fake_run)
    assert client.branches(tmp_path) == ["main", "dev"]
    client.create_branch(tmp_path, "fitur")
    assert captured[1] == ["git", "switch", "-c", "fitur"]
    assert client.branches(tmp_path) == ["fitur", "main"]


def test_bukan_repo_pesan_manusiawi(tmp_path: Path) -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        stderr = b"fatal: not a git repository (or any of the parent directories)"
        return type("Proc", (), {"returncode": 128, "stdout": b"", "stderr": stderr})()

    with pytest.raises(RaamError) as caught:
        GitClient(runner=fake_run).status(tmp_path)
    assert caught.value.what and caught.value.why and caught.value.action
