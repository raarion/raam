"""Operasi git untuk ruang kerja. Token dikirim lewat environment, tidak ditulis ke disk."""
from ..i18n import tr
import base64
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

WORKSPACE = Path.home() / "RAAM" / "github"


class GitError(OSError):
    pass


def run(folder, *args, token=None, check=True):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C.UTF-8")
    if token:  # header hanya berlaku untuk https://github.com/
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
                   GIT_CONFIG_VALUE_0=f"AUTHORIZATION: basic {basic}")
    try:
        res = subprocess.run(["git", "-C", str(folder), *args], env=env, capture_output=True,
                             text=True, errors="replace", timeout=900)
    except FileNotFoundError as exc:
        raise GitError(tr('git belum terpasang. Jalankan: sudo apt install git')) from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(tr('git terlalu lama, dihentikan.')) from exc
    if check and res.returncode:
        raise GitError(res.stderr.strip() or res.stdout.strip() or tr('git {} gagal').format(args[0]))
    return res.stdout if check else res


def find_repo(path, root=WORKSPACE):
    """Folder repo yang memuat path, hanya di dalam ruang kerja RAAM."""
    path, root = Path(path), Path(root)
    for folder in (path, *path.parents):
        if folder == root or not folder.is_relative_to(root):
            return None
        if (folder / ".git").is_dir():
            return folder
    return None


def clone(url, dest, token=None):
    dest = Path(dest)
    if (dest / ".git").is_dir():
        return dest
    if dest.exists():
        raise GitError(tr('{} sudah ada tetapi bukan repo git.').format(dest))
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=dest.parent, prefix=".unduh-")
    try:
        run(dest.parent, "clone", "--filter=blob:none", "--", url, tmp, token=token)
        os.rename(tmp, dest)  # hanya muncul kalau unduhan lengkap
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dest


def branch(repo):
    return run(repo, "symbolic-ref", "--short", "HEAD", check=False).stdout.strip()


def changes(repo):
    return run(repo, "status", "--porcelain", "--untracked-files=all").splitlines()


def branches(repo):
    refs = run(repo, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes/origin").split()
    names = {r.removeprefix("refs/heads/").removeprefix("refs/remotes/origin/") for r in refs}
    return sorted(names - {"HEAD"})


def switch(repo, name, create=False, token=None):
    run(repo, "check-ref-format", "--branch", name)
    run(repo, "switch", *(["-c"] if create else []), name, token=token)


def diff(repo):
    status = "\n".join(changes(repo))
    detail = run(repo, "diff", "HEAD", check=False).stdout
    return f"{status or tr('Tidak ada perubahan.')}\n\n{detail}"


def _has_upstream(repo, name):
    return run(repo, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{name}", check=False).returncode == 0


def pull(repo, token=None):
    """Hanya maju lurus: tidak pernah menimpa perubahan lokal."""
    run(repo, "fetch", "--prune", "origin", token=token)
    name = branch(repo)
    if _has_upstream(repo, name):
        run(repo, "merge", "--ff-only", f"origin/{name}", token=token)


def sync(repo, message, user, token=None):
    """Commit semua perubahan, gabungkan dengan server, lalu push."""
    name = branch(repo)
    if not name:
        raise GitError(tr('Repo tidak sedang berada di branch.'))
    identity = []
    if not run(repo, "config", "user.email", check=False).stdout.strip():
        identity = ["-c", f"user.name={user}", "-c", f"user.email={user}@users.noreply.github.com"]
    if changes(repo):
        run(repo, "add", "-A")
        run(repo, *identity, "commit", "-m", message)
    run(repo, "fetch", "--prune", "origin", token=token)
    if _has_upstream(repo, name):
        res = run(repo, *identity, "rebase", f"origin/{name}", token=token, check=False)
        if res.returncode:
            run(repo, "rebase", "--abort", check=False)
            raise GitError(tr('Bentrok dengan perubahan di server. Commit-mu aman di komputer ini. Buat branch baru (menu Git), lalu Sinkronkan untuk mengirimnya ke sana.'))
    run(repo, "push", "-u", "origin", name, token=token)
