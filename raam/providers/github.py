"""GithubProvider: penyimpanan GitHub via `gh` + `git` (RAAM.md §14 Fase 2).

Grammar path (relatif, tanpa '..', §11.2.d):
- ""                       -> daftar repo milik akun gh aktif
- "owner/repo"             -> akar repo pada branch default
- "owner/repo@branch"      -> akar repo pada branch tertentu
- "owner/repo@branch/dir"  -> folder di dalam repo

Kontrak keamanan (gate Fase 2):
- token TIDAK pernah masuk URL/argv/log/config; hanya env GH_TOKEN pada
  salinan env subprocess, dan output selalu disanitasi (gate 2a);
- URL remote dibangun tanpa kredensial (gate 2c, §11.2.b);
- operasi tulis remote (write/delete/rename/mkdir) DITOLAK sesuai §6.5 —
  perubahan memakai alur Clone -> Edit -> Commit & Push (Fase 2); draft
  queue menyusul di Fase 3.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from raam.core.errors import RaamError
from raam.core.git_client import GitClient, RepoStatus
from raam.core.plugin import StorageProvider
from raam.core.security import redact_secrets, safe_env, sanitize_remote_url
from raam.core.validators import validate_relative_path, validate_repo_name
from raam.models.file_entry import EntryKind, FileEntry

TIMEOUT_SECONDS = 30
RAW_ACCEPT = "application/vnd.github.raw"
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")

TokenGetter = Callable[[], str | None]
GhRunner = Callable[..., subprocess.CompletedProcess]


class RateLimitError(RaamError):
    """Kuota API GitHub habis (HTTP 403 + pesan rate limit, §8.5)."""


EntryList = list[FileEntry]  # alias: `list` tertutup oleh method list() di kelas


@dataclass(frozen=True)
class RepoRef:
    """Hasil parse grammar path GithubProvider."""

    owner: str = ""
    repo: str = ""
    branch: str | None = None
    directory: str = ""

    @property
    def is_repo(self) -> bool:
        """True bila path sudah menunjuk sebuah repo (bukan daftar repo)."""
        return bool(self.owner and self.repo)


def parse_repo_path(path: str) -> RepoRef:
    """Parse grammar di atas; tolak absolut, '..', '@' ganda, dan segmen kosong.

    Batasan: browsing memakai branch tanpa '/' (mis. main, v1.0-beta). Untuk
    branch ber-slash, gunakan dialog Branch/Commit pada clone lokal.
    """
    teks = path.strip().strip("/")
    if teks == "":
        return RepoRef()
    if "\x00" in teks:
        raise ValueError(f"Path '{path}' tidak sah — mengandung karakter NUL.")
    if "@" in teks:
        if teks.count("@") != 1:
            raise ValueError(
                f"Path '{path}' tidak sah — hanya boleh satu '@' pemisah branch — "
                "gunakan format owner/repo@branch/folder."
            )
        kiri, kanan = teks.split("@", 1)
        if not kanan:
            raise ValueError(
                f"Path '{path}' tidak sah — branch setelah '@' kosong — "
                "isi nama branch, mis. owner/repo@main."
            )
        potongan = kanan.split("/", 1)
        branch = potongan[0]
        directory = potongan[1] if len(potongan) > 1 else ""
        if any(c == "/" for c in branch) or not _BRANCH_RE.fullmatch(branch):
            raise ValueError(
                f"Branch '{branch}' tidak sah untuk browsing — hanya huruf, angka, "
                "'.', '_', '-' — untuk branch ber-slash gunakan dialog Branch/Commit "
                "pada clone lokal."
            )
        directory = validate_relative_path(directory) if directory else ""
    else:
        kiri, branch, directory = teks, None, ""
    bagian = kiri.split("/")
    if len(bagian) != 2 or not bagian[0] or not bagian[1]:
        raise ValueError(
            f"Path '{path}' tidak sah — bagian repo harus 'owner/repo' — "
            "contoh: 'raarion/raam' atau 'raarion/raam@main/src'."
        )
    validate_repo_name(bagian[0])
    validate_repo_name(bagian[1])
    return RepoRef(owner=bagian[0], repo=bagian[1], branch=branch, directory=directory)


@dataclass(frozen=True)
class RateLimit:
    """Kuota API inti GitHub dari `gh api rate_limit` (§8.5)."""

    limit: int
    remaining: int
    used: int
    reset_epoch: int


class GithubProvider(StorageProvider):
    """Provider GitHub: browse via `gh api`, mutasi via git di clone lokal."""

    id = "github"
    label = "GitHub"
    icon_name = "raam-github"

    def __init__(
        self,
        gh_runner: GhRunner = subprocess.run,
        git: GitClient | None = None,
        token_getter: TokenGetter | None = None,
        clone_root: Path | None = None,
    ) -> None:
        self._runner = gh_runner
        self._git = git if git is not None else GitClient()
        self._token_getter = token_getter
        self._clone_root = (
            clone_root if clone_root is not None else (Path.home() / ".cache" / "raam" / "clones")
        )
        self._branch_cache: dict[str, str] = {}

    def capabilities(self) -> set[str]:
        """Tanpa write/delete/rename/mkdir — mutasi remote via commit/draft (§6.5)."""
        return {"read", "clone", "commit", "push", "branch", "pr"}

    # -- infrastruktur subprocess --------------------------------------------------
    def _env(self) -> dict[str, str]:
        """Salinan env + GH_TOKEN bila CredentialManager punya token.

        Token hanya berada di env proses anak; tidak pernah di argv, URL,
        log, atau file (gate Fase 2a). Kegagalan keyring dianggap tanpa token.
        """
        env = safe_env()
        if self._token_getter is not None:
            try:
                token = self._token_getter()
            except Exception:  # noqa: BLE001 - keyring bermasalah = tanpa token
                token = None
            if token:
                env["GH_TOKEN"] = token
        return env

    def _run_gh(
        self,
        argv: list[str],
        cwd: str | Path | None = None,
        binary: bool = False,
        timeout: int = TIMEOUT_SECONDS,
    ) -> str | bytes:
        """Jalankan `gh <argv>` (shell=False); gagal -> RaamError/RateLimitError."""
        try:
            proc = self._runner(
                ["gh", *argv],
                capture_output=True,
                shell=False,
                timeout=timeout,
                check=False,
                cwd=None if cwd is None else str(cwd),
                env=self._env(),
            )
        except FileNotFoundError as exc:
            raise RaamError(
                "Perintah 'gh' tidak ditemukan",
                "GitHub CLI (gh) belum terpasang di sistem",
                "pasang gh (mis. `sudo apt install gh`) lalu jalankan `gh auth login`.",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise RaamError(
                "Perintah gh tidak merespons",
                f"perintah tidak selesai dalam {timeout} detik",
                "periksa jaringan, lalu coba lagi.",
            ) from exc
        if proc.returncode != 0:
            gabungan = (
                proc.stderr.decode("utf-8", errors="replace")
                + "\n"
                + proc.stdout.decode("utf-8", errors="replace")
            )
            if "rate limit" in gabungan.lower():
                raise self._rate_limit_error()
            detail = redact_secrets(gabungan.strip())
            raise RaamError(
                "Perintah gh gagal",
                detail or f"gh keluar dengan kode {proc.returncode}",
                "periksa koneksi dan login: jalankan `gh auth status` di terminal.",
            )
        return proc.stdout if binary else proc.stdout.decode("utf-8", errors="replace")

    def _rate_limit_error(self) -> RateLimitError:
        """Bangun pesan rate-limit §8.5; waktu reset dicari best-effort."""
        reset_text = ""
        try:
            info = self.rate_limit()
            if info.reset_epoch > 0:
                lokal = datetime.fromtimestamp(info.reset_epoch).astimezone()
                reset_text = f" Kuota reset sekitar pukul {lokal.strftime('%H:%M')} waktu Anda."
        except Exception:  # noqa: BLE001 - info reset bersifat tambahan
            reset_text = ""
        why = "batas permintaan API GitHub tercapai (HTTP 403 rate limit)." + reset_text
        return RateLimitError(
            "Kuota API GitHub habis",
            why,
            "tunggu kuota reset (±1 jam) atau periksa token/plan akun di "
            "github.com/settings/tokens.",
        )

    # -- gh api dasar ---------------------------------------------------------------
    def list_repos(self) -> list[dict[str, object]]:
        """Repo milik akun gh aktif (`gh repo list --json ...`)."""
        argv = [
            "repo",
            "list",
            "--limit",
            "100",
            "--json",
            "name,owner,isPrivate,updatedAt",
        ]
        out = self._run_gh(argv)
        assert isinstance(out, str)
        return list(json.loads(out))

    def default_branch(self, owner: str, repo: str) -> str:
        """Branch default repo (di-cache per sesi)."""
        kunci = f"{owner}/{repo}"
        if kunci in self._branch_cache:
            return self._branch_cache[kunci]
        argv = ["api", f"repos/{owner}/{repo}", "--jq", ".default_branch"]
        out = self._run_gh(argv)
        assert isinstance(out, str)
        branch = out.strip() or "main"
        self._branch_cache[kunci] = branch
        return branch

    def rate_limit(self) -> RateLimit:
        """Kuota API inti saat ini (§8.5; dipakai juga untuk pesan reset)."""
        argv = ["api", "rate_limit", "--jq", ".resources.core"]
        out = self._run_gh(argv)
        assert isinstance(out, str)
        data = json.loads(out)
        return RateLimit(
            limit=int(data.get("limit", 0)),
            remaining=int(data.get("remaining", 0)),
            used=int(data.get("used", 0)),
            reset_epoch=int(data.get("reset", 0)),
        )

    def auth_ok(self) -> bool:
        """True bila `gh auth status` keluar 0 (sudah login)."""
        try:
            proc = self._runner(
                ["gh", "auth", "status"],
                capture_output=True,
                shell=False,
                timeout=TIMEOUT_SECONDS,
                check=False,
                env=self._env(),
            )
        except Exception:  # noqa: BLE001 - gh tidak ada = belum autentikasi
            return False
        return proc.returncode == 0

    # -- StorageProvider: baca -------------------------------------------------------
    def list(self, path: str, show_hidden: bool = False) -> EntryList:
        """Daftar repo (path kosong) atau isi folder repo (grammar di atas)."""
        ref = parse_repo_path(path)
        if not ref.is_repo:
            return self._list_repos_entries()
        branch = ref.branch or self.default_branch(ref.owner, ref.repo)
        lokasi = f"repos/{ref.owner}/{ref.repo}/contents"
        if ref.directory:
            lokasi += "/" + quote(ref.directory)
        lokasi += f"?ref={quote(branch)}"
        argv = ["api", lokasi]
        out = self._run_gh(argv)
        assert isinstance(out, str)
        data = json.loads(out)
        if isinstance(data, dict):  # path menunjuk satu berkas, bukan folder
            data = [data]
        entries: list[FileEntry] = []
        for item in data:
            nama = str(item.get("name", ""))
            if nama.startswith(".") and not show_hidden:
                continue
            jenis = EntryKind.DIRECTORY if item.get("type") == "dir" else EntryKind.FILE
            ukuran = int(item.get("size", 0) or 0)
            sub = str(item.get("path", nama))
            entries.append(
                FileEntry(
                    name=nama,
                    path=f"{ref.owner}/{ref.repo}@{branch}/{sub}",
                    kind=jenis,
                    size=ukuran,
                    hidden=nama.startswith("."),
                )
            )
        entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
        return entries

    def _list_repos_entries(self) -> EntryList:
        """Daftar repo akun aktif sebagai entri folder (honest empty §8)."""
        hasil: list[FileEntry] = []
        for repo in self.list_repos():
            nama = str(repo.get("name", ""))
            pemilik = repo.get("owner") or {}
            login = str(pemilik.get("login", "")) if isinstance(pemilik, dict) else ""
            if not nama or not login:
                continue
            priv = bool(repo.get("isPrivate", False))
            hasil.append(
                FileEntry(
                    name=f"{login}/{nama}" + (" (privat)" if priv else ""),
                    path=f"{login}/{nama}",
                    kind=EntryKind.DIRECTORY,
                )
            )
        hasil.sort(key=lambda e: e.name.lower())
        return hasil

    def read(self, path: str) -> bytes:
        """Baca isi berkas dari GitHub (raw, Accept: application/vnd.github.raw)."""
        ref = parse_repo_path(path)
        if not ref.is_repo:
            raise RaamError(
                f"'{path}' tidak bisa dibaca",
                "path belum menunjuk berkas di dalam repo",
                "masuk repo lewat kartu GitHub dulu, lalu pilih berkasnya.",
            )
        branch = ref.branch or self.default_branch(ref.owner, ref.repo)
        if not ref.directory:
            raise RaamError(
                f"'{path}' tidak bisa dibaca",
                "itu adalah akar repo, bukan berkas",
                "pilih berkas di dalam repo untuk dibaca.",
            )
        lokasi = f"repos/{ref.owner}/{ref.repo}/contents/{quote(ref.directory)}"
        lokasi += f"?ref={quote(branch)}"
        out = self._run_gh(["api", "-H", f"Accept: {RAW_ACCEPT}", lokasi], binary=True)
        assert isinstance(out, bytes)
        return out

    def stat(self, path: str) -> FileEntry:
        """Metadata satu entri repo (berkas atau folder)."""
        ref = parse_repo_path(path)
        if not ref.is_repo or not ref.directory:
            raise RaamError(
                f"'{path}' tidak punya metadata terpisah",
                "stat memerlukan path berkas/folder di dalam repo",
                "masuk repo dulu, lalu pilih entri tertentu.",
            )
        branch = ref.branch or self.default_branch(ref.owner, ref.repo)
        lokasi = f"repos/{ref.owner}/{ref.repo}/contents/{quote(ref.directory)}"
        lokasi += f"?ref={quote(branch)}"
        out = self._run_gh(["api", lokasi])
        assert isinstance(out, str)
        item = json.loads(out)
        nama = str(item.get("name", ref.directory.rsplit("/", 1)[-1]))
        jenis = EntryKind.DIRECTORY if item.get("type") == "dir" else EntryKind.FILE
        return FileEntry(
            name=nama,
            path=f"{ref.owner}/{ref.repo}@{branch}/{item.get('path', ref.directory)}",
            kind=jenis,
            size=int(item.get("size", 0) or 0),
            hidden=nama.startswith("."),
        )

    # -- StorageProvider: tulis remote ditolak (§6.5) ---------------------------------
    def write(self, path: str, data: bytes) -> None:  # noqa: ARG002
        """Ditolak: perubahan remote lewat Clone -> Edit -> Commit & Push (§6.5)."""
        raise RaamError(
            f"Menulis langsung ke '{path}' belum tersedia",
            "perubahan pada GitHub memakai alur commit sesuai §6.5 "
            "(antrean draft menyusul di Fase 3)",
            "clone repo (menu GitHub -> Clone Repo), edit berkas lokalnya, "
            "lalu pakai menu GitHub -> Commit & Push.",
        )

    def delete(self, path: str, is_dir: bool = False) -> None:  # noqa: ARG002
        """Ditolak: hapus berkas GitHub lewat commit, bukan operasi langsung."""
        raise RaamError(
            f"Menghapus '{path}' langsung di GitHub belum tersedia",
            "perubahan remote memakai alur commit sesuai §6.5",
            "clone repo, hapus berkas lokalnya, lalu Commit & Push.",
        )

    def rename(self, src: str, dst: str) -> None:
        """Ditolak: rename di GitHub lewat commit pada clone lokal."""
        raise RaamError(
            f"Mengganti nama '{src}' langsung di GitHub belum tersedia",
            "perubahan remote memakai alur commit sesuai §6.5",
            "clone repo, ganti nama berkas lokalnya, lalu Commit & Push.",
        )

    def mkdir(self, path: str) -> None:
        """Ditolak: folder GitHub lahir dari commit berkas di dalamnya."""
        raise RaamError(
            f"Membuat folder '{path}' langsung di GitHub belum tersedia",
            "folder di GitHub hanya ada bila memuat berkas (alur §6.5)",
            "clone repo, buat folder + berkas lokal, lalu Commit & Push.",
        )

    # -- operasi git/gh tingkat repo ------------------------------------------------
    def clone(self, repo_spec: str, dest: Path | None = None) -> Path:
        """Clone repo ('owner/name' atau URL) ke dest (default: clone root RAAM).

        URL disanitasi agar bebas token (gate Fase 2c) dan argv tidak pernah
        memuat kredensial.
        """
        spec = sanitize_remote_url(repo_spec.strip())
        if "/" in spec and not spec.startswith(("http://", "https://", "git@")):
            bagian = spec.split("/")
            if len(bagian) == 2:
                validate_repo_name(bagian[0])
                validate_repo_name(bagian[1].removesuffix(".git"))
        tujuan = (
            dest
            if dest is not None
            else self._clone_root / spec.split("/")[-1].removesuffix(".git")
        )
        tujuan = Path(tujuan)
        if tujuan.exists() and any(tujuan.iterdir()):
            raise RaamError(
                f"Folder tujuan '{tujuan}' sudah terisi",
                "clone menolak menimpa folder yang tidak kosong",
                "pilih folder lain di dialog, atau hapus isi folder lama.",
            )
        tujuan.parent.mkdir(parents=True, exist_ok=True)
        self._run_gh(["repo", "clone", spec, str(tujuan)], timeout=300)
        return tujuan

    def create_repo(self, name: str, description: str, private: bool) -> str:
        """Buat repo baru di akun aktif; kembalikan URL dari output gh."""
        validate_repo_name(name)
        argv = ["repo", "create", name, "--private" if private else "--public"]
        if description.strip():
            argv += ["--description", description.strip()]
        out = self._run_gh(argv)
        assert isinstance(out, str)
        return sanitize_remote_url(out.strip()) or f"https://github.com/akun-aktif/{name}"

    def create_pull_request(
        self,
        clone_path: str | Path,
        title: str,
        body: str,
        base: str = "",
        head: str = "",
    ) -> str:
        """Buat PR dari folder clone (`gh pr create`, cwd = clone)."""
        judul = title.strip()
        if not judul:
            raise RaamError(
                "Judul PR kosong",
                "GitHub menolak PR tanpa judul",
                "tulis judul singkat, mis. 'tambah contoh konfigurasi'.",
            )
        argv = ["pr", "create", "--title", judul, "--body", body.strip()]
        if base.strip():
            argv += ["--base", base.strip()]
        if head.strip():
            argv += ["--head", head.strip()]
        out = self._run_gh(argv, cwd=clone_path)
        assert isinstance(out, str)
        return sanitize_remote_url(out.strip())

    # -- integrasi status bar (§14 Fase 2: branch + dirty + ahead/behind) ------------
    def clone_dir(self, path: str) -> Path | None:
        """Folder clone lokal untuk path repo, atau None bila grammar tak cocok."""
        try:
            ref = parse_repo_path(path)
        except ValueError:
            return None
        if not ref.is_repo:
            return None
        return self._clone_root / ref.repo

    def status_extra(self, path: str) -> str:
        """Teks git untuk status bar; dipanggil di thread latar (StoragePage)."""
        ref = parse_repo_path(path)
        if not ref.is_repo:
            return ""
        folder = self._clone_root / ref.repo
        if not folder.is_dir():
            return "belum ada clone lokal"
        try:
            status: RepoStatus = self._git.status(folder)
        except RaamError:
            return "clone lokal tidak terbaca"
        return status.summary()

    def git_client(self) -> GitClient:
        """GitClient milik provider (dipakai dialog Commit/Branch)."""
        return self._git
