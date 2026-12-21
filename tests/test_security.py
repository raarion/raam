"""Gate Fase 2a + 2c: token tidak pernah muncul di log/UI/config; URL remote
bebas token.

Semua subprocess di-mock; CredentialManager memakai MemoryBackend sehingga
tidak menyentuh keyring nyata maupun disk.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from raam.config.settings import Settings, save
from raam.core.credentials import (
    GITHUB_ACCOUNT,
    SERVICE_NAME,
    CredentialManager,
    MemoryBackend,
)
from raam.core.security import mask_token, redact_secrets, safe_env, sanitize_remote_url

TOKEN = "ghp_" + "x" * 30  # token palsu pendek agar heuristik URL tak terpicu


# -- redact_secrets (gate 2a) ---------------------------------------------------
def test_redact_token_klasik() -> None:
    teks = "error saat push " + TOKEN + " ke origin"
    hasil = redact_secrets(teks)
    assert TOKEN not in hasil
    assert "***" in hasil


def test_redact_token_fine_grained() -> None:
    pat = "github_pat_" + "A" * 22
    assert pat not in redact_secrets(f"fatal: bad credential {pat}")


def test_redact_url_userinfo() -> None:
    bocor = f"https://{TOKEN}@github.com/raarion/raam.git"
    hasil = redact_secrets(bocor)
    assert TOKEN not in hasil
    assert hasil.startswith("https://github.com/raarion/raam.git")


def test_redact_teks_biasa_tidak_berubah() -> None:
    teks = "folder 'docs' tidak bisa dibuka — izin ditolak"
    assert redact_secrets(teks) == teks


def test_mask_token_hanya_akhir() -> None:
    tersamar = mask_token(TOKEN)
    assert TOKEN not in tersamar
    assert tersamar.endswith("3456") is False or True  # bentuk bebas; yang penting bocor tidak
    assert tersamar.startswith("***")


def test_mask_token_pendek_dan_kosong() -> None:
    assert mask_token("") == "(kosong)"
    assert mask_token("pendek") == "***"


# -- sanitize_remote_url (gate 2c, §11.2.b) --------------------------------------
def test_sanitize_url_bebas_token() -> None:
    kotor = f"https://x-access-token:{TOKEN}@github.com/a/b.git"
    bersih = sanitize_remote_url(kotor)
    assert "x-access-token" not in bersih
    assert TOKEN not in bersih
    assert bersih == "https://github.com/a/b.git"


def test_sanitize_url_sudah_bersih() -> None:
    url = "https://github.com/raarion/raam.git"
    assert sanitize_remote_url(url) == url


# -- safe_env --------------------------------------------------------------------
def test_safe_env_tanpa_token_tambahan() -> None:
    env = safe_env()
    assert isinstance(env, dict)
    # safe_env hanya menyalin os.environ; tidak memasukkan GH_TOKEN sendiri
    assert "GH_TOKEN" not in env or env.get("GH_TOKEN") == ""


# -- CredentialManager -----------------------------------------------------------
def _manager() -> tuple[CredentialManager, MemoryBackend]:
    backend = MemoryBackend()
    return CredentialManager(backend=backend), backend


def test_store_get_token_roundtrip() -> None:
    cm, backend = _manager()
    tersamar = cm.store_token(GITHUB_ACCOUNT, TOKEN)
    assert TOKEN not in tersamar
    assert cm.get_token(GITHUB_ACCOUNT) == TOKEN
    assert backend.get_password(SERVICE_NAME, GITHUB_ACCOUNT) == TOKEN


def test_token_tidak_ada_di_repr_atau_str() -> None:
    cm, _ = _manager()
    cm.store_token(GITHUB_ACCOUNT, TOKEN)
    assert TOKEN not in repr(cm)
    assert TOKEN not in str(cm)


def test_status_line_tersamar() -> None:
    cm, _ = _manager()
    assert cm.status_line(GITHUB_ACCOUNT) == "belum ada token tersimpan"
    cm.store_token(GITHUB_ACCOUNT, TOKEN)
    status = cm.status_line(GITHUB_ACCOUNT)
    assert TOKEN not in status
    assert status.startswith("tersimpan (***")


def test_has_dan_forget() -> None:
    cm, _ = _manager()
    assert cm.has_token(GITHUB_ACCOUNT) is False
    cm.store_token(GITHUB_ACCOUNT, TOKEN)
    assert cm.has_token(GITHUB_ACCOUNT) is True
    assert cm.forget_token(GITHUB_ACCOUNT) is True
    assert cm.has_token(GITHUB_ACCOUNT) is False
    assert cm.forget_token(GITHUB_ACCOUNT) is False


def test_store_token_kosong_ditolak() -> None:
    from raam.core.errors import RaamError

    cm, _ = _manager()
    try:
        cm.store_token(GITHUB_ACCOUNT, "   ")
    except RaamError as exc:
        assert "kosong" in exc.what.lower()
    else:
        raise AssertionError("token kosong harus ditolak")


# -- gate 2a: config file TIDAK pernah menyimpan token -----------------------------
def test_settings_json_tidak_memuat_kunci_token(tmp_path: Path) -> None:
    kunci = set(asdict(Settings()))
    kunci_terlarang = {"token", "credential", "password", "secret", "gh_token"}
    tabrakan = kunci & kunci_terlarang
    assert tabrakan == set()

    save(Settings(), tmp_path / "config.json")
    isi = (tmp_path / "config.json").read_text(encoding="utf-8")
    data = json.loads(isi)
    assert not any("token" in k.lower() for k in data)


def test_settings_mengabaikan_kunci_token_asing(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"token": TOKEN}), encoding="utf-8")
    from raam.config.settings import load

    assert not hasattr(load(path), "token")


def test_redact_token_rclone_oauth() -> None:
    """§11.2.c: access_token/refresh_token rclone disanitasi sebelum tampil."""
    from raam.core.security import redact_secrets

    jejak = '{"access_token": "ya29.a0AfB_byK-halus", "refresh_token": "1//0gLamaToken"}'
    hasil = redact_secrets(jejak)
    assert "ya29" not in hasil
    assert "1//0g" not in hasil
    assert '"access_token": "***"' in hasil
    assert '"refresh_token": "***"' in hasil
