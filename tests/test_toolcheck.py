"""Test deteksi alat git/gh + versi minimal (RENCANA §5, gate Fase 2).

Semua runner di-mock; tidak ada subprocess nyata.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from raam.core.errors import RaamError
from raam.core.toolcheck import (
    MIN_GH,
    MIN_GIT,
    check_tools,
    detect_tool,
    parse_version,
)


def _proc(returncode: int = 0, stdout: object = "", stderr: object = ""):
    return type("Proc", (), {"returncode": returncode, "stdout": stdout, "stderr": stderr})()


def _runner_ok_git_gh() -> Callable:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        if argv[0] == "git":
            return _proc(stdout="git version 2.43.0\n")
        return _proc(stdout="gh version 2.62.0 (2024-10-07)\n")

    return fake_run


def test_parse_version_git_dan_gh() -> None:
    assert parse_version("git version 2.43.0") == (2, 43, 0)
    assert parse_version("gh version 2.62.0 (2024-10-07)") == (2, 62, 0)
    assert parse_version("git version 2.43") == (2, 43, 0)
    assert parse_version("tidak ada versi") is None


def test_check_tools_lolos() -> None:
    git_info, gh_info = check_tools(runner=_runner_ok_git_gh())
    assert git_info.name == "git"
    assert git_info.version >= (MIN_GIT[0], MIN_GIT[1], 0)
    assert gh_info.name == "gh"
    assert gh_info.version >= (MIN_GH[0], MIN_GH[1], 0)


def test_git_tidak_ada_pesan_manusiawi() -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        raise FileNotFoundError("git")

    with pytest.raises(RaamError) as caught:
        detect_tool("git", ["git", "--version"], MIN_GIT, runner=fake_run)
    assert "git" in caught.value.what
    assert "pasang" in caught.value.action


def test_gh_terlalu_lama() -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        return _proc(stdout="gh version 1.14.0\n")

    with pytest.raises(RaamError) as caught:
        detect_tool("gh", ["gh", "--version"], MIN_GH, runner=fake_run)
    assert "terlalu lama" in caught.value.what
    assert "2.0" in caught.value.why or "2.0" in caught.value.action


def test_git_gagal_keluar() -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        return _proc(returncode=1, stderr=b"rusak")

    with pytest.raises(RaamError) as caught:
        detect_tool("git", ["git", "--version"], MIN_GIT, runner=fake_run)
    assert "rusak" in caught.value.why


def test_output_versi_tak_dibaca() -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        return _proc(stdout=b"output aneh tanpa versi\n")

    with pytest.raises(RaamError) as caught:
        detect_tool("git", ["git", "--version"], MIN_GIT, runner=fake_run)
    assert "Versi" in caught.value.what


def test_pesan_error_tiga_komponen() -> None:
    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        raise FileNotFoundError("gh")

    with pytest.raises(RaamError) as caught:
        detect_tool("gh", ["gh", "--version"], MIN_GH, runner=fake_run)
    assert caught.value.what and caught.value.why and caught.value.action


def test_shell_selalu_false() -> None:
    captured: dict = {}

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        captured.update(kwargs)
        return _proc(stdout="git version 2.43.0\n")

    detect_tool("git", ["git", "--version"], MIN_GIT, runner=fake_run)
    assert captured["shell"] is False
    assert captured["timeout"] > 0


# -- Fase 3: deteksi rclone >= 1.60 -----------------------------------------------
def test_check_rclone_lolos() -> None:
    from raam.core.toolcheck import MIN_RCLONE, check_rclone

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        assert argv == ["rclone", "version"]
        return _proc(stdout="rclone v1.66.0\n- os/version: ubuntu 24.04\n")

    info = check_rclone(runner=fake_run)
    assert info.name == "rclone"
    assert info.version >= (MIN_RCLONE[0], MIN_RCLONE[1], 0)
    assert "v1.66.0" in info.version_text


def test_check_rclone_terlalu_lama() -> None:
    from raam.core.toolcheck import check_rclone

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        return _proc(stdout="rclone v1.52.3\n")

    with pytest.raises(RaamError) as exc:
        check_rclone(runner=fake_run)
    pesan = exc.value.message()
    assert "terlalu lama" in pesan and "1.60" in pesan


def test_check_rclone_tidak_terpasang_pesan_aksi() -> None:
    from raam.core.toolcheck import check_rclone

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        raise FileNotFoundError("rclone")

    with pytest.raises(RaamError) as exc:
        check_rclone(runner=fake_run)
    assert "rclone" in exc.value.what
    assert "apt install rclone" in exc.value.action
