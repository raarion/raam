"""GitClient: operasi git pada folder clone (RAAM.md §14 Fase 2).

Kontrak (gate Fase 2):
- semua subprocess memakai daftar argumen + shell=False (gate 2b, "lint
  custom" menguji ini di tests/test_subprocess_contract.py);
- stdout/stderr yang gagal disanitasi lewat redact_secrets sebelum masuk
  pesan RaamError, sehingga token tidak pernah tampil di dialog (gate 2a);
- URL remote tidak pernah dibangun dengan token (gate 2c).
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from raam.core.errors import RaamError
from raam.core.security import redact_secrets

TIMEOUT_SECONDS = 120
Runner = Callable[..., subprocess.CompletedProcess]

_AHEAD_RE = re.compile(r"ahead (\d+)")
_BEHIND_RE = re.compile(r"behind (\d+)")


@dataclass(frozen=True)
class RepoStatus:
    """Ringkasan `git status` untuk status bar & dialog Commit (§14 Fase 2)."""

    branch: str = ""
    ahead: int = 0
    behind: int = 0
    changed: list[str] = field(default_factory=list)  # unstaged / untracked
    staged: list[str] = field(default_factory=list)  # sudah di-index

    @property
    def dirty(self) -> int:
        """Jumlah berkas berubah (staged + unstaged, tanpa duplikat)."""
        return len(set(self.changed) | set(self.staged))

    def summary(self) -> str:
        """Baris status bar: 'branch main · ↑1 ↓2 · 3 perubahan' (teks, §9.8)."""
        if not self.branch:
            return ""
        return f"branch {self.branch} · ↑{self.ahead} ↓{self.behind} · {self.dirty} perubahan"


def parse_status(text: str) -> RepoStatus:
    """Parse output `git status --porcelain --branch` (format v1).

    Format baris entri: `XY <path>` (XY = X staged, Y unstaged; `??` untracked;
    rename `R  lama -> baru` diambil sisi barunya).
    """
    branch = ""
    ahead = 0
    behind = 0
    changed: list[str] = []
    staged: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            rest = line[3:]
            if rest.startswith("No commits yet on "):
                branch = rest[len("No commits yet on ") :].strip()
                continue
            if rest.startswith("HEAD (no branch)"):
                branch = "(detached)"
                continue
            utama = rest.split("...", 1)[0].strip()
            bracket = rest[rest.find("[") : rest.find("]") + 1] if "[" in rest else ""
            if match := _AHEAD_RE.search(bracket):
                ahead = int(match.group(1))
            if match := _BEHIND_RE.search(bracket):
                behind = int(match.group(1))
            branch = utama or branch
        elif line.startswith("?? "):
            changed.append(line[3:].strip())
        elif len(line) >= 3:
            xy = line[:2]
            path = line[3:].strip()
            if "->" in path:
                path = path.split("->", 1)[1].strip()
            if not path:
                continue
            if xy[0] not in (" ", "?", "!"):
                staged.append(path)
            if xy[1] not in (" ", "!"):
                changed.append(path)
    return RepoStatus(branch=branch, ahead=ahead, behind=behind, changed=changed, staged=staged)


class GitClient:
    """Operasi git lokal (status/add/commit/push/branch) di folder clone."""

    def __init__(self, runner: Runner = subprocess.run) -> None:
        self._runner = runner

    # -- infrastruktur ----------------------------------------------------------
    def _run(
        self,
        argv: list[str],
        cwd: str | Path,
        timeout: int = TIMEOUT_SECONDS,
    ) -> subprocess.CompletedProcess:
        """Jalankan git dengan daftar argumen (shell=False, gate Fase 2b)."""
        try:
            return self._runner(
                argv,
                capture_output=True,
                shell=False,
                timeout=timeout,
                check=False,
                cwd=str(cwd),
            )
        except FileNotFoundError as exc:
            raise RaamError(
                "Perintah 'git' tidak ditemukan",
                "git belum terpasang di sistem",
                "pasang git (mis. `sudo apt install git`) lalu coba lagi.",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise RaamError(
                f"Perintah '{argv[0]} {argv[1] if len(argv) > 1 else ''}' tidak merespons",
                f"git tidak selesai dalam {timeout} detik",
                "coba lagi; bila berulang, periksa jaringan atau kunci file.",
            ) from exc

    def _check(self, proc: subprocess.CompletedProcess, argv: list[str]) -> str:
        """Lempar RaamError bila git gagal; kembalikan stdout bersih."""
        if proc.returncode != 0:
            stderr = redact_secrets(proc.stderr.decode("utf-8", errors="replace").strip())
            raise RaamError(
                f"Perintah git '{argv[1] if len(argv) > 1 else argv[0]}' gagal",
                stderr or f"git keluar dengan kode {proc.returncode}",
                "baca penyebab di atas, lalu coba lagi setelah diperbaiki.",
            )
        return proc.stdout.decode("utf-8", errors="replace")

    # -- status -------------------------------------------------------------------
    def status(self, repo_path: str | Path) -> RepoStatus:
        """Status repo: branch, ahead/behind, daftar berkas berubah."""
        argv = ["git", "status", "--porcelain", "--branch"]
        return parse_status(self._check(self._run(argv, repo_path), argv))

    # -- commit & push ---------------------------------------------------------------
    def add(self, repo_path: str | Path, paths: Iterable[str]) -> None:
        """Stage berkas (`git add -- <path>`; path datang dari status, bukan user)."""
        argv = ["git", "add", "--", *paths]
        self._check(self._run(argv, repo_path), argv)

    def commit(self, repo_path: str | Path, message: str) -> str:
        """Commit pesan; tolak pesan kosong dan tree bersih."""
        message = message.strip()
        if not message:
            raise RaamError(
                "Pesan commit kosong",
                "git menolak commit tanpa pesan",
                "tulis pesan commit singkat, mis. 'perbaiki tautan README'.",
            )
        argv = ["git", "commit", "-m", message]
        return self._check(self._run(argv, repo_path), argv).strip()

    def push(self, repo_path: str | Path) -> str:
        """Push ke upstream; URL tetap bebas token (credential helper gh)."""
        argv = ["git", "push"]
        proc = self._run(argv, repo_path, timeout=300)
        if proc.returncode != 0:
            stderr = redact_secrets(proc.stderr.decode("utf-8", errors="replace").strip())
            if "could not read Username" in stderr or "Authentication failed" in stderr:
                raise RaamError(
                    "Push ditolak: autentikasi belum siap",
                    "git belum punya kredensial untuk github.com",
                    "jalankan `gh auth login` lalu `gh auth setup-git` sekali di terminal.",
                )
            raise RaamError(
                "Push gagal",
                stderr or f"git push keluar dengan kode {proc.returncode}",
                "tarik perubahan (`git pull --rebase`) bila remote lebih baru, lalu coba lagi.",
            )
        return proc.stdout.decode("utf-8", errors="replace").strip()

    # -- branch ----------------------------------------------------------------------
    def branches(self, repo_path: str | Path) -> list[str]:
        """Daftar branch lokal; branch aktif diberi tanda '*' (dihapus)."""
        argv = ["git", "branch", "--list"]
        out = self._check(self._run(argv, repo_path), argv)
        hasil: list[str] = []
        for line in out.splitlines():
            nama = line.strip().lstrip("*").strip()
            if nama:
                hasil.append(nama)
        return hasil

    def create_branch(self, repo_path: str | Path, name: str) -> None:
        """Buat branch baru sekaligus pindah (`git switch -c <nama>`)."""
        argv = ["git", "switch", "-c", name]
        self._check(self._run(argv, repo_path), argv)

    def switch_branch(self, repo_path: str | Path, name: str) -> None:
        """Pindah ke branch yang sudah ada (`git switch <nama>`)."""
        argv = ["git", "switch", name]
        self._check(self._run(argv, repo_path), argv)
