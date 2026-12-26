# Kesimpulan dari RAAM lama untuk RAAM baru

Sumber: github.com/raarion/raam, branch `main`, ditinjau 25 Des 2026. Yang dibaca: rencana, kontrak desain,
dan bagian utama kode. Kode dan tesnya tidak dijalankan.

## Gambaran singkat
RAAM lama sudah cukup jauh: GTK3, provider Lokal, GitHub (`gh` + `git`), Google Drive (`rclone`),
antrean draft, salin antar-penyimpanan, installer, dan tes.

- GitHub dijelajahi online (baca saja). Untuk mengubah: clone, edit, commit, push.
- Drive: baca langsung; semua penulisan masuk antrean draft, dikirim saat menekan "Sinkron".
- Clone disimpan di `~/.cache/raam/clones`. Saya tidak menemukan pembersihannya, jadi masalah disk
  yang kita bahas juga ada di sana.
- Saya tidak menemukan drag and drop.

## Ambil dan adaptasi

| No | Mekanisme (file lama) | Penerapan di RAAM baru |
|----|----------------------|------------------------|
| 1 | Jelajah online, clone hanya bila diminta (`providers/github.py`) | Kembalikan sebagai bawaan; ruang kerja jadi pilihan |
| 2 | Antrean draft SQLite: pending, running, done, failed (`core/draft_queue.py`) | Perubahan online dikumpulkan, ditinjau, lalu dikirim |
| 3 | Cache staging mode 0700, file 0600, dibersihkan saat start setelah 24 jam (`core/staging.py`) | Cache pratinjau dan edit, ditambah batas ukuran |
| 4 | Path `pemilik/repo@branch/folder` | Pilih branch tanpa clone |
| 5 | Validasi path dan nama, redaksi token di pesan error (`core/validators.py`, `security.py`) | Pasang di semua provider dan dialog error |
| 6 | Pesan error tiga bagian: apa, mengapa, langkah (`core/errors.py`) | Ganti dialog "Error" generik |
| 7 | Drive lewat `rclone` (`providers/gdrive.py`) | Dasar plugin Drive |
| 8 | Salin antar-penyimpanan lewat staging (`core/cross_copy.py`) | Drag and drop lokal ↔ cloud |
| 9 | Pull request dari aplikasi | Menu Git, setelah dasar stabil |
| 10 | CI, smoke test, installer (`install-raam.sh`) | Dipakai saat menjelang rilis |
| 11 | Kontrak desain: satu aksen teal `#0F766E`, kartu tidak seragam, status tidak hanya warna | Acuan merapikan dashboard |

## Jangan dibawa apa adanya
- **Clone memakai nama repo saja** sebagai folder: dua pemilik dengan nama repo sama akan bertabrakan.
  RAAM baru sudah memakai `pemilik/repo`.
- **Wajib `gh`**: RAAM baru cukup API + `git`, satu dependensi lebih sedikit.
- **Daftar repo dibatasi 100.** RAAM baru sudah memakai halaman bertingkat.
- **Cache staging dibersihkan hanya saat start dan hanya file.** Perlu batas ukuran dan tombol bersihkan.
- **Draft yang terputus:** sebelum diulang, cek dulu apakah operasinya sudah sempat terjadi di server.

## Rancangan yang diusulkan
Butir 1–3 dari RAAM lama. Penulisan online lewat Git Data API adalah usulan baru, bukan dari RAAM lama.

1. **Online (bawaan).** Panel yang sama dengan File sistem. Isi file diunduh saat dibuka, ke cache terbatas.
2. **Draft.** Edit, ganti nama, hapus, unggah ditandai "belum dikirim". Satu tombol mengirim semuanya
   sebagai satu commit. Draft belum terkirim tidak boleh ikut terhapus saat cache dibersihkan.
3. **Simpan offline (opsional).** Ruang kerja git seperti v0.4, dengan info ukuran.
4. **Kelola penyimpanan.** Ukuran cache dan ruang kerja, hapus, peringatan bila ada yang belum terkirim.

## Google Drive: catatan penting
`rclone` mengurus login dan transfer. Namun client_id bawaan rclone sedang dipensiunkan selama 2026
(https://rclone.org/drive/), jadi kamu perlu membuat client_id Google sendiri. RAAM baru sebaiknya
memandu langkah itu.

## Urutan kerja
1. Antarmuka penyimpanan diperluas (mkdir, rename, delete folder) dan panel utama memakainya.
2. GitHub online + cache.
3. Draft + satu commit.
4. Kelola penyimpanan.
5. Drive lewat rclone.
6. Salin antar-penyimpanan.

Langkah 1 paling berisiko bagi fitur lokal yang sudah mulus, jadi dikerjakan bertahap dengan tes.
