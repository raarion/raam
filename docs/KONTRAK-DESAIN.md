> **Diperbarui (v0.12):** warna identitas kini burgundy (`#7A1C35`, gelap `#E8899B`), menggantikan teal.
> Merah `#B3261E` khusus untuk aksi hapus. Palet lengkap ada di `raam/ui/theme.py`.

# Kontrak Desain UI RAAM

Adaptasi skill **AntiSlopUI v3.0.0** untuk aplikasi desktop GTK 3. Prinsip mengikat; nilai teknis GTK adalah penerjemahannya. Sumber prinsip: `SKILL.md` AntiSlopUI (ban-filter, motion table, tabel domain, authored defaults).

## 0. Cara pakai dokumen ini

- Sebelum menulis/mereview UI: baca bagian yang relevan.
- Setiap milestone UI: jalankan checklist §9, laporkan `PASS`/`FAIL`/`N-A`/`UNVERIFIED` + bukti per item. P0 fail = PR tidak merge.
- Jika dokumen ini bertentangan dengan `RAAM.md` soal visual, dokumen ini menang; untuk keamanan dan fungsionalitas, `RAAM.md` tetap menang.

## 1. Warna (GTK CSS tokens)

Brand: **deep teal `#0F766E`** — baris "productivity" tabel domain AntiSlopUI; dikonfirmasi generator (`OVERRIDE: vendor primary → #0F766E [domain table]`).

```css
/* raam/resources/ui/raam.css — token global */
@define-color brand        #0F766E;  /* primer: tombol utama, kartu aktif, fokus */
@define-color brand-hover  #115E59;  /* hover (teal-800) */
@define-color brand-active #134E4A;  /* pressed (teal-900) */
@define-color page         #F8FAFC;  /* latar jendela */
@define-color card         #FFFFFF;  /* latar kartu */
@define-color border       #E2E8F0;
@define-color text         #0F172A;
@define-color text-muted   #475569;
@define-color staged       #B45309;  /* badge draft/staged (clay) */
@define-color success      #15803D;
@define-color error        #B91C1C;
@define-color warning      #B45309;
```

Pasangan kontras terverifikasi (dari skill): teks `#0F172A` di `#F8FAFC` = 17.1:1 · muted `#475569` di `#F8FAFC` = 7.2:1 · putih di `#0F766E` = 5.5:1. Aturan: teks body ≥ 4.5:1, teks besar/UI ≥ 3:1.

Keputusan tema: **v1.0 light theme saja** (pilihan eksplisit, mengikuti audit AntiSlopUI "ship light and state that choice"); dark mode menyusul sebagai token set kedua setelah v1.0.

Larangan warna (ban-filter): tanpa ungu/indigo/violet sebagai aksen; tanpa gradient text; maksimal satu elemen gradient per jendela (idealnya nol); status tidak pernah ditandai warna saja.

## 2. Tipografi

| Peran | Font | Ukuran | Berat |
|---|---|---|---|
| Judul jendela | Bricolage Grotesque | 15px | 600 |
| Judul kartu dashboard | Bricolage Grotesque | 14px | 600 |
| Body / daftar berkas | Inter | 13px | 400 |
| Label sekunder / status | Inter | 11–12px | 400–500 |
| Path / monospace | JetBrains Mono / monospace | 12px | 400 |

Aturan: display face ≠ body face (maks dua keluarga); ≤ 3 berat (400/500/600); tanpa gradient text. Font di-load via `font-family: "Bricolage Grotesque", "Inter", "Adwaita Sans", sans-serif` dengan fallback sistem bila font tidak terpasang (bundel font opsional di packaging).

## 3. Radius scale (satu skala — tidak ada nilai lain)

| Komponen | Radius |
|---|---|
| Badge / chip status | pill (999px) |
| Tombol, input, popover | 6px |
| Kartu dashboard, kontainer list/tabel | 8px |
| Modal, dialog, drawer | 12px |
| Window | mengikuti tema sistem |

## 4. Motion (kanon tunggal — satu tabel, tidak ada durasi lain)

| Kelas | Durasi | Implementasi GTK |
|---|---|---|
| Hover / press | 100–150ms | CSS `transition` pada background/border — **bukan** perubahan ukuran |
| Entrance / exit (panel, preview) | 150–250ms | `Gtk.Revealer` dengan `transition-duration` di rentang ini |
| Pergantian tab / halaman | ≤ 300ms | `Gtk.Stack` crossfade (default 200ms) |
| Ambient | maksimal 1 per jendela, berhenti saat hover/focus | spinner progress saja |

Larangan: animasi scale; parallax; typewriter; animasi yang tidak mati saat `gtk-enable-animations=false` (reduced-motion wajib dihormati — gate MO10/P0).

## 5. Ikon

- **SVG icon set** (Adwaita symbolic + Lucide untuk ikon yang tidak ada) di `raam/resources/icons/`, ukuran 16/24px.
- **Emoji dilarang sebagai ikon fungsional** (gate I1): kartu dashboard memakai SVG per provider — bukan `📁 🐙 ☁` seperti mockup lama §7.1 (bagian ikon mockup itu dibatalkan).
- Kontrol ikon-only wajib punya nama aksesibilitas (a11y label / tooltip).

## 6. Layout & anti-monotoni

- **Dashboard bukan grid 3 kartu identik** (gate K1). Anatomia usulan default (final saat review mockup Fase 1):
  - Kartu **Local** dominan — span penuh baris pertama, tinggi lebih besar (pintu utama).
  - Kartu **GitHub** dan **Drive** lebih kecil, baris kedua 2 kolom.
  - Kartu "+ Tambah penyimpanan" sebagai ghost card di akhir.
- Variasi padding antar area: header padat (12px), konten lapang (24–32px) — ruang "Skriptorium".
- Satu elemen dominan per layar; tidak semua kartu sama padat.
- Lebar teks: panel preview/editor maksimal ±72 karakter per baris (padanan `max-w-prose`).

## 7. Komponen kunci (keputusan tetap)

- Tombol: solid teal untuk primer ("Sinkron"), outline/flat untuk sekunder; pill hanya untuk badge status.
- Badge status kartu: dot warna + teks + ikon ("● 3 staged" + ikon jam) — warna bukan indikator tunggal.
- Context menu: `Gtk.PopoverMenu`, radius 6px, item ikon + label, separator antar grup.
- Error dialog: tiga komponen wajib — apa yang salah / mengapa / langkah user (§11.4.f); tanpa stack trace kecuali mode debug.
- Chip dashboard (jumlah penyimpanan, plugin, staged): pill outline, klik membuka halaman terkait tanpa jendela baru.

## 8. Copy

- Tanpa hype ("Supercharge", "Blazing fast") — label fungsional saja.
- Angka dari cache selalu "≈ N berkas (perkiraan)" — jangan tampilkan seolah real-time (§6.7).
- Tanpa konten buatan: nama akun / jumlah dari data nyata; bila kosong, tampilkan state kosong jujur ("Belum ada repo — hubungkan GitHub"), bukan angka rekayasa.

## 9. Checklist audit per milestone UI

Adaptasi Pre-Delivery Audit AntiSlopUI. Laporkan `PASS`/`FAIL`/`N-A`/`UNVERIFIED` + bukti per item. P0 = blokir merge.

1. (P0) Tidak ada ungu/indigo sebagai aksen; warna hanya dari token §1.
2. (P0) Kontras body ≥ 4.5:1 dan UI ≥ 3:1 (pasangan terverifikasi atau dihitung).
3. (P0) Animasi hormat `gtk-enable-animations` — statis saat nonaktif.
4. (P0) Tidak ada durasi animasi di luar tabel §4.
5. (HIGH) Tidak ada emoji sebagai ikon; semua ikon dari SVG set §5.
6. (HIGH) Tidak ada hover yang mengubah ukuran; feedback = warna/border/shadow.
7. (HIGH) Fokus keyboard terlihat di semua kontrol; semua aksi bisa keyboard (tabel §7.4).
8. (HIGH) Status tidak pernah warna saja (selalu ada teks/ikon).
9. (HIGH) Radius hanya dari skala §3.
10. (HIGH) Struktur mengikuti anti-monotoni §6.
11. (MEDIUM) Copy lolos §8 (tanpa hype; angka ≈ dari cache).
12. (MEDIUM) Error dialog punya tiga komponen §7.
13. (MEDIUM) Logo-swap test: bila semua warna brand dihapus, RAAM masih dikenali dari struktur/konten (catat `WARN-BRAND-SWAP` bila tidak).
14. (MEDIUM) Label a11y ada untuk kontrol ikon-only.

## 10. Yang tidak diadaptasi (dengan alasan)

Aturan web-only AntiSlopUI — ukuran kontainer Tailwind (`max-w-*`), `<dialog>`, `dangerouslySetInnerHTML`, dsb. — tidak berlaku. Padanannya: §6 lebar teks; sanitasi preview Markdown/SVG (§11.2.j `RAAM.md`); audit kode P0 digantikan gate keamanan §11 `RAAM.md` yang lebih ketat untuk konteks desktop.
