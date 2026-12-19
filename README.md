# RAAM

> File manager & hub lintas penyimpanan — lokal, GitHub, Google Drive. *One room. Every storage.*

Aplikasi desktop **Python 3 + GTK 3 (PyGObject)** untuk mengelola berkas di tiga dunia penyimpanan dari satu jendela: disk lokal, repositori GitHub (via `gh` + `git`), dan Google Drive (via `rclone`). Dibangun dengan urutan prioritas **Aman → Benar → Cepat → Ramping → Indah** (§18 `RAAM.md`).

## Status

**Tahap perencanaan** — rencana pengembangan v1.0 sudah final dan dikunci (2026-12-20); implementasi Fase 0 belum dimulai.

## Dokumen proyek

| Dokumen | Isi |
|---|---|
| [`RENCANA-RAAM.md`](RENCANA-RAAM.md) | Rencana pengembangan v1.0: keputusan terkunci, prinsip kerja, roadmap 4 fase + gate, risiko |
| [`docs/KONTRAK-DESAIN.md`](docs/KONTRAK-DESAIN.md) | Kontrak desain UI GTK (adaptasi skill AntiSlopUI): token warna, tipografi, motion, layout anti-monotoni, checklist audit |
| [`scripts/raam-env-check.sh`](scripts/raam-env-check.sh) | Cek kesiapan lingkungan mesin pengembang: Python, GTK 3, git, gh, rclone, keyring |

Brief lengkap proyek (`RAAM.md`, §1–§18: fitur, arsitektur, kontrak keamanan, Definition of Done) disimpan oleh pemilik dan menjadi sumber kebenaran fungsional & keamanan.

## Roadmap singkat

| Fase | Isi | Gate utama |
|---|---|---|
| 0 — Persiapan | scaffolding `pyproject.toml`, CI (ruff/black/mypy/pytest/pip-audit), pre-commit, LICENSE GPL-3.0 | CI hijau pada commit pertama |
| 1 — Inti + Lokal | MainWindow, dashboard kartu, `LocalProvider`, `MetadataCache` (sqlite), `AsyncRunner`, kontrak plugin | coverage core ≥ 60%, smoke xvfb, folder 10k+ file responsif |
| 2 — GitHub | keyring, `GithubProvider` via `gh`+`git`, dialog repo/clone/commit/PR/branch | token tak pernah muncul di log/UI/config (`test_security.py`) |
| 3 — Drive + draft/staged | `GDriveProvider`, `DraftQueue`, tombol **Sinkron**, cross-provider copy via staging cache | queue crash-resume, staging cache auto-cleanup |
| 4 — Polish + rilis | error manusiawi 20+ failure mode, plugin bawaan, `SECURITY.md`, packaging Flatpak/deb/AppImage | checklist rilis §11.5 + DoD §15 (12 poin) |

## Lingkungan target

- Ubuntu/Debian + GNOME
- Python ≥ 3.10 · GTK 3 + PyGObject · git ≥ 2.23 · gh ≥ 2.0 · rclone ≥ 1.60
- Verifikasi di mesinmu: `bash scripts/raam-env-check.sh` (aman dijalankan berulang, tidak mengubah sistem)

## Lisensi

GPL-3.0 — ditambahkan saat Fase 0.
