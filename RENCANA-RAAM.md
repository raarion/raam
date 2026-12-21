# Rencana Pengembangan RAAM v1.0

Tanggal: 2026-12-20 · Status: final · Sumber: `RAAM.md` (§1–§18) + skill AntiSlopUI v3.0.0

## 1. Keputusan yang sudah dikunci (20 Des 2026)

| Keputusan | Nilai | Konsekuensi |
|---|---|---|
| Nama proyek | **RAAM** (final) | Repo `raam`, paket Python `raam`, `RAAM.desktop`, CLI `raam` |
| AntiSlopUI | **Adaptasi ke GTK** — prinsip ban-filter & token diterjemahkan ke kontrak desain GTK CSS (`docs/KONTRAK-DESAIN.md`), bukan audit web mentah | Setiap milestone UI melewati checklist kontrak desain |
| Warna brand | **Deep teal `#0F766E`** (baris "productivity" tabel domain AntiSlopUI; dikonfirmasi generator) | Token warna di KONTRAK-DESAIN §1 |
| Toolkit UI | **GTK 3 + PyGObject** (sesuai §6.1) | `IconView`/`PopoverMenu` matang; migrasi GTK 4 setelah v1.0 |
| Target utama | **Ubuntu/Debian + GNOME** | GNOME Keyring, `gio trash`, Flatpak; KDE/Windows QA menyusul |
| Tempat kerja | **Repo GitHub `raam`** | Per fase = branch + PR; `main` selalu hijau |
| Pengujian | Unit test + mock subprocess + smoke xvfb di sandbox; **pengujian nyata di mesin pemilik** via checklist per fase | Script `scripts/raam-env-check.sh` menyiapkan mesin |

## 2. Prinsip kerja (tidak bisa dinegosiasikan)

1. Urutan prioritas §18: **Aman → Benar → Cepat → Ramping → Indah.**
2. §11 `RAAM.md` adalah **kontrak per fase**: `shell=False`, keyring, sanitasi output, validasi input, permission file — didisiplinkan sejak Fase 0, diuji otomatis sejak Fase 2.
3. Core layer test-first (pytest); subprocess `gh`/`git`/`rclone` **selalu di-mock** di unit test; integration test nyata hanya di mesin pemilik dengan akun sandbox.
4. Setiap fase ditutup PR berisi: gate fase lolos, CI hijau (ruff + black + mypy + pytest + pip-audit), checklist kontrak desain untuk semua UI baru.
5. Tidak ada fitur di luar §5.1 masuk v1.0 — usulan baru masuk Future Scope (§5.3).

## 3. Roadmap

### Fase 0 — Persiapan (± 1 hari kerja)

Deliverable: scaffolding `pyproject.toml` + struktur folder §6.2; pre-commit (ruff/black/mypy); CI GitHub Actions (lint + test + pip-audit); `.gitignore` default aplikasi (daftar §11.2.a); `LICENSE` GPL-3.0.

**Gate:** CI hijau pada commit pertama.

### Fase 1 — Inti + Lokal (minggu 1–4) — §14 Fase 1

Seluruh item §14 Fase 1: `Gtk.Application` + MainWindow, dashboard kartu Local (`Gtk.FlowBox`), `Gtk.Stack` navigasi, `LocalProvider` penuh, icon/list view lazy-load, breadcrumb + sidebar bookmark, context menu, shortcut dasar, editor teks, preview text/image, `MetadataCache` (sqlite), `AsyncRunner`, kontrak plugin + `Registry`.

**Gate fase:** (a) unit test `LocalProvider` + `MetadataCache` + `AsyncRunner`, coverage core ≥ 60%; (b) smoke test xvfb — window muncul, navigasi, toggle hidden files; (c) checklist kontrak desain untuk dashboard & file view; (d) folder 10.000+ file tetap responsif (lazy load, §11.4.e).

### Fase 2 — GitHub penuh (minggu 5–8) — §14 Fase 2

Seluruh item §14 Fase 2: `CredentialManager` (keyring) + dialog Manage Token; deteksi `gh`/`git` versi minimal; `GithubProvider` via `gh`+`git`; dialog Create Repo / Clone / Commit / PR / Branch; status bar branch + dirty + ahead/behind; rate-limit handling §8.5.

**Gate fase:** (a) `test_security.py` — token tidak pernah muncul di log/UI/config; (b) semua subprocess `shell=False` (lint custom + review); (c) URL remote bebas token (§11.2.b); (d) uji manual pemilik: create repo → push → edit → commit → push, verifikasi di github.com.

### Fase 3 — Google Drive + draft/staged (minggu 9–12) — §14 Fase 3

Seluruh item §14 Fase 3: deteksi `rclone` + dialog setup remote; `GDriveProvider`; kartu Drive; tab Drive + breadcrumb; `DraftQueue` (sqlite) enqueue/list/cancel; `SyncDialog` preview + eksekusi berurutan; tombol **Sinkron** + badge staged; operasi upload/download/delete/rename/mkdir via draft; cross-provider copy 4 arah via staging cache `~/.cache/raam/staging/` (mode 0700) + auto-cleanup.

**Gate fase:** (a) test `DraftQueue` — enqueue/execute/retry/cancel/resume setelah crash; (b) test cache cleanup otomatis (§11.2.m); (c) test path rclone anti `..` (§11.2.d); (d) uji manual pemilik: upload draft → Sinkron → verifikasi drive.google.com; copy Drive → GitHub → Sinkron.

### Fase 4 — Polish + rilis (minggu 13–16) — §14 Fase 4

> **Pemecahan dua bagian mandiri (2026-12-21):** **4a — Polish** dan **4b — Rilis** (ditunda; tidak dijalankan bersamaan dengan 4a). Keduanya tetap dalam ruang lingkup §14 Fase 4.

**4a — Polish (berjalan):** installer satu berkas `install-raam.sh` — dijalankan langsung dari terminal tanpa unduh/clone manual; mengatur, membuat, menyalin/mengunduh semua file & folder ke lokasi tepat (sumber → `~/.local/share/raam/src`, virtualenv → `venv`, launcher `raam` → ikon → entri menu `RAAM.desktop`), dengan pengecekan dependensi cerdas (sudah ada → skip, belum ada → pasang otomatis: Python ≥ 3.10 + venv, GTK 3 + PyGObject, git, curl/wget; `gh`, `rclone`, `gnome-keyring` opsional — ditanya dulu); idempoten + `--uninstall`. Selain itu seluruh item polish §14 Fase 4: dialog token semua provider + panduan scope; dialog konfirmasi destruktif (ketik nama repo); error manusiawi 20+ failure mode (§11.4.f); progress + cancel semua operasi panjang; ikon tema konsisten; plugin bawaan (archive zip/tar/7z, preview, gitignore helper); trust dialog plugin pihak ketiga; coverage 60% core; `SECURITY.md`/`README`/`USAGE`/`PLUGINS`.

**4b — Rilis (menyusul):** packaging Flatpak + `.deb` + AppImage; changelog v1.0.0.

**Gate fase:** 4a — installer idempoten teruji di mesin pemilik + CI hijau + audit kontrak desain untuk UI baru. 4b — checklist rilis §11.5 penuh + Definition of Done §15 (12 poin).

## 4. Metode kerja per fase

1. Kode + unit test ditulis di sandbox, di-push ke branch `fase/N-*`, lalu PR ke `main`.
2. CI wajib hijau sebelum merge; saya lampirkan checklist uji manual di deskripsi PR.
3. Pemilik review & merge; hasil uji manual menjadi issue yang masuk fase berjalan.
4. Setiap PR yang menyentuh UI menautkan item kontrak desain yang dipenuhi (PASS/FAIL/N-A/UNVERIFIED).

## 5. Risiko paling mengancam fase awal (dari §16)

| Risiko | Fase | Mitigasi konkret |
|---|---|---|
| Token bocor via URL remote / log | 2 | `gh` credential helper, sanitasi output, `test_security.py` |
| Draft queue korup mid-sync | 3 | transaksi sqlite per item, resume on restart |
| Performa folder besar | 1 | `TreeModelFilter`/`FlowBox` + lazy load + cache pixbuf |
| Breaking changes `gh`/`rclone` | 2–3 | deteksi versi minimal (git ≥ 2.23, gh ≥ 2.0, rclone ≥ 1.60) + pesan error jelas |
| Plugin pihak ketiga berbahaya | 4 | trust dialog + dokumentasi model ancaman |

## 6. Ditunda ke v1.1+ (§5.3)

GitLab/Gitea/Bitbucket/Dropbox/OneDrive/WebDAV; konflik resolver kaya; plugin marketplace; search konten (ripgrep); sharing link; multi-akun per provider; sandbox plugin (`sys.addaudithook`); migrasi GTK 4.
