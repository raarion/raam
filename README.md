# RAAM

> File manager & hub lintas penyimpanan — lokal, GitHub, Google Drive. *One room. Every storage.*

Aplikasi desktop **Python 3 + GTK 3 (PyGObject)** untuk mengelola berkas di tiga dunia penyimpanan dari satu jendela: disk lokal, repositori GitHub (via `gh` + `git`), dan Google Drive (via `rclone`). Dibangun dengan urutan prioritas **Aman → Benar → Cepat → Ramping → Indah** (§18 `RAAM.md`).

## Status

**Fase 0–3 selesai** — inti + lokal, GitHub penuh, Google Drive + draft/staged sudah ter-merge ke `main`. Fase 4 dipecah menjadi dua bagian mandiri: **4a — Polish + installer** (berjalan) dan **4b — Rilis** (packaging + changelog; ditunda sampai 4a tuntas).

## Pemasangan cepat (installer satu berkas)

Jalankan langsung dari terminal — tanpa clone/unduh manual:

```bash
curl -fsSL https://raw.githubusercontent.com/raarion/raam/main/install-raam.sh -o install-raam.sh
bash install-raam.sh
```

Installer melakukan pengecekan dependensi **cerdas**: yang sudah ada dilewati, yang belum ada dipasang otomatis (Python ≥ 3.10 + venv, GTK 3 + PyGObject, git, curl/wget; `gh`, `rclone`, `gnome-keyring` opsional — ditanya dulu). Ia juga yang mengatur, membuat, dan menyalin/mengunduh semua file & folder ke lokasi tepat: sumber → `~/.local/share/raam/src`, virtualenv → `~/.local/share/raam/venv`, launcher → `~/.local/bin/raam`, ikon + entri menu `RAAM.desktop`. Idempoten: boleh dijalankan ulang; `bash install-raam.sh --uninstall` untuk mencopot.

Opsi: `--yes` (tanpa pertanyaan) · `--no-optional` · `--branch NAMA` · `--prefix DIR` / `--bin DIR` · `--dev` · `--force`.

## Dokumen proyek

| Dokumen | Isi |
|---|---|
| [`RENCANA-RAAM.md`](RENCANA-RAAM.md) | Rencana pengembangan v1.0: keputusan terkunci, prinsip kerja, roadmap 4 fase + gate, risiko |
| [`docs/KONTRAK-DESAIN.md`](docs/KONTRAK-DESAIN.md) | Kontrak desain UI GTK (adaptasi skill AntiSlopUI): token warna, tipografi, motion, layout anti-monotoni, checklist audit |
| [`install-raam.sh`](install-raam.sh) | Pemasang satu berkas: cek dependensi pintar (skip/pasang otomatis), pasang launcher + ikon + entri menu |
| [`scripts/raam-env-check.sh`](scripts/raam-env-check.sh) | Cek kesiapan lingkungan mesin pengembang: Python, GTK 3, git, gh, rclone, keyring |

Brief lengkap proyek (`RAAM.md`, §1–§18: fitur, arsitektur, kontrak keamanan, Definition of Done) disimpan oleh pemilik dan menjadi sumber kebenaran fungsional & keamanan.

## Roadmap singkat

| Fase | Isi | Gate utama |
|---|---|---|
| 0 — Persiapan | scaffolding `pyproject.toml`, CI (ruff/black/mypy/pytest/pip-audit), pre-commit, LICENSE GPL-3.0 | CI hijau pada commit pertama |
| 1 — Inti + Lokal | MainWindow, dashboard kartu, `LocalProvider`, `MetadataCache` (sqlite), `AsyncRunner`, kontrak plugin | coverage core ≥ 60%, smoke xvfb, folder 10k+ file responsif |
| 2 — GitHub | keyring, `GithubProvider` via `gh`+`git`, dialog repo/clone/commit/PR/branch | token tak pernah muncul di log/UI/config (`test_security.py`) |
| 3 — Drive + draft/staged | `GDriveProvider`, `DraftQueue`, tombol **Sinkron**, cross-provider copy via staging cache | queue crash-resume, staging cache auto-cleanup |
| 4a — Polish + installer | `install-raam.sh` (dependensi pintar, idempoten), error manusiawi 20+ failure mode, plugin bawaan, `SECURITY.md` | installer teruji di mesin pemilik + CI hijau |
| 4b — Rilis (menyusul) | packaging Flatpak/deb/AppImage, changelog v1.0.0 | checklist rilis §11.5 + DoD §15 (12 poin) |

## Lingkungan target

- Ubuntu/Debian + GNOME
- Python ≥ 3.10 · GTK 3 + PyGObject · git ≥ 2.23 · gh ≥ 2.0 · rclone ≥ 1.60
- Pasang sekali jalan aplikasi + dependensi: `bash install-raam.sh` (sudah ada → dilewati)
- Verifikasi di mesinmu: `bash scripts/raam-env-check.sh` (aman dijalankan berulang, tidak mengubah sistem)

## Lisensi

GPL-3.0 — ditambahkan saat Fase 0.
