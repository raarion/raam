"""Fungsi keamanan lintas modul: redaksi token & URL bersih (RAAM.md §11.2).

Gate Fase 2 (a) "token tidak pernah muncul di log/UI/config" dan (c) "URL
remote bebas token". Semua teks yang berasal dari output subprocess
(stdout/stderr) wajib melewati `redact_secrets()` sebelum ditampilkan di UI,
dicatat, atau dimasukkan ke pesan RaamError.
"""

from __future__ import annotations

import os
import re

MASK = "***"

# Token GitHub resmi: ghp_ (PAT klasik), gho_/ghu_/ghs_/ghr_ (App/OAuth),
# dan github_pat_ (fine-grained). Panjang minimum longgar agar tidak salah
# redaksi teks biasa yang kebetulan berawalan sama.
_TOKEN_RE = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{16,}"  # token klasik GitHub
    r"|github_pat_[A-Za-z0-9_]{22,}"  # fine-grained PAT
    r"|[A-Za-z0-9+/_=-]{40,}(?=[@\s'\"]|$)"  # heuristik token panjang 40+
)

# URL dengan kredensial pada bagian userinfo:
#   https://ghp_xxx@github.com/...   atau
#   https://x-access-token:ghp_xxx@github.com/...
_USERINFO_RE = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)[^/@\s]+@")

# Token OAuth rclone pada output JSON (debug/dump rclone, §11.2.c):
#   "access_token": "ya29....",  "refresh_token": "1//0g..."
_RCLONE_TOKEN_RE = re.compile(r'("(?:access_token|refresh_token)"\s*:\s*")[^"]+"')


def mask_token(token: str) -> str:
    """Bentuk tersamar token untuk UI/status: hanya 4 karakter terakhir.

    Token penuh tidak pernah dikembalikan oleh fungsi ini (gate Fase 2a).
    """
    token = token.strip()
    if not token:
        return "(kosong)"
    if len(token) <= 8:
        return MASK
    return f"{MASK}{token[-4:]}"


def redact_secrets(text: str) -> str:
    """Hapus token dan kredensial URL dari teks log/pesan error.

    Dipakai pada seluruh output subprocess (stderr/stdout) sebelum masuk
    dialog, status bar, atau log (gate Fase 2a).
    """
    teks = _TOKEN_RE.sub(MASK, text)
    teks = _RCLONE_TOKEN_RE.sub(r'\1***"', teks)
    teks = _USERINFO_RE.sub(r"\1", teks)
    return teks


def sanitize_remote_url(url: str) -> str:
    """Pastikan URL remote bebas kredensial (gate Fase 2c, §11.2.b).

    URL yang sah untuk remote GitHub: https://github.com/owner/repo.git —
    token tidak boleh tertanam di URL; autentikasi lewat credential helper gh.
    """
    return _USERINFO_RE.sub(r"\1", url.strip())


def safe_env() -> dict[str, str]:
    """Salinan os.environ untuk subprocess tanpa tambahan apa pun.

    Fungsi ini sengaja tidak memasukkan rahasia. Pemanggil yang memang butuh
    GH_TOKEN (GithubProvider) menambahkannya sendiri pada salinan env — nilai
    itu tidak pernah ditulis ke log atau file apa pun.
    """
    return dict(os.environ)
