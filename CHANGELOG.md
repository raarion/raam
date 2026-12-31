# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id-ID/1.1.0/).

## [0.13.1] - 2026-12-31
### Diperbaiki
- Draft tidak lagi hilang jika file diedit saat "pindah ke GitHub" sedang mengirim; edit ditolak sampai selesai.
- Daftar draft yang rusak tidak lagi membuat RAAM gagal dibuka; file dan isinya diamankan di folder `rusak-…`.
- Memindahkan file ke repo yang sedang dibuka tidak lagi memunculkan "Repo belum dimuat".
- Daftar file tidak lagi dimuat ulang terus-menerus saat ada file yang sedang ditulis; posisi gulir tetap.

### Diubah
- CI menguji plugin Terminal Panel (VTE) dan me-lint `contrib/`.

## [0.13.0] - 2026-12-30
### Ditambahkan
- Pilih dan buat branch di GitHub online (tombol Branch…). Draft terpisah per branch.
- Draft untuk branch yang sudah dihapus di GitHub bisa dibuang.

## [0.12.4] - 2026-12-30
### Ditambahkan
- Plugin bisa menyediakan panel bawah (`api.add_panel`).
- Plugin contoh `contrib/terminal_panel.py`: terminal interaktif yang mengikuti folder (Ctrl+Shift+F12).

### Diperbaiki
- Dashboard tidak lagi terpotong di kanan pada bahasa Inggris; jumlah kolom mengikuti lebar kartu.

## [0.12.3] - 2026-12-29
### Ditambahkan
- Antarmuka bahasa Inggris. Mengikuti bahasa sistem; bisa diganti di menu Tampilan.

### Diubah
- Teks menu klik kanan yang tadinya berbahasa Inggris kini mengikuti bahasa yang dipilih.

## [0.12.2] - 2026-12-29
### Diubah
- Nama pengguna dibaca dari akun sesi login; sapaan dashboard menjadi "Boss <nama>".
- Draft dan riwayat pindah ke `~/.local/share/raam-data` (otomatis), terpisah dari instalasi.
- Menjalankan ulang installer kini memperbarui RAAM.

### Diperbaiki
- Draft tidak bisa dibuang saat proses lain berjalan; isi draft yang sedang ditambahkan tidak ikut terhapus.
- Blob draft Drive yang sudah terkirim atau dibuang kini dihapus.
- Traceback pewaktu auto-refresh setelah jendela ditutup.

## [0.12.1] - 2026-12-29
### Diperbaiki
- `install-raam.sh --uninstall` tidak lagi menghapus draft yang belum dikirim.

### Diubah
- Landing page baru (Inggris dan Indonesia), tangkapan layar asli, dan README ditulis ulang.

## [0.12.0] - 2026-12-27
### Diubah
- Tema baru Champagne & Burgundy (terang) dan Velvet & Rose (gelap), termasuk dialog dan jendela progres.
- Dashboard baru: kartu penyimpanan, pusat draft, aksi cepat, dan file terakhir dibuka.
- Panel file diselaraskan: bilah GitHub/Drive ringkas, pintasan penyimpanan di sidebar, ikon folder beraksen.
- Logo baru bernuansa burgundy, baris merek dengan pencarian cepat (Ctrl+K), dan dashboard sesuai mockup.
- Ikon SVG buatan sendiri dan logo RAAM (jendela, dashboard, Tentang, menu aplikasi).

## [0.11.0] - 2026-12-26
### Ditambahkan
- Salin file dan folder antara komputer, GitHub, dan Google Drive (Salin/Tempel, "Kirim ke…", seret lokal ke online).
- Unggah folder ke GitHub dan Drive.
- Transfer file besar bertahap (Drive hingga 5 GB, GitHub 100 MB) dengan progres dan tombol Batal.
- Kirim langsung ke Drive tanpa draft untuk salinan besar.

- Pindah antar penyimpanan (sumber dihapus setelah tujuan terbukti utuh) dan antar folder online.
- Unggah folder dari tombol.
- Jendela progres untuk semua proses panjang, bisa disembunyikan.

### Keterbatasan
- Saat menyalin, tujuan online masuk draft dulu; saat memindahkan, tujuan langsung dikirim.
- File di atas 100 MB belum bisa masuk GitHub. Maksimal 10000 item sekali salin.

## [0.10.0] - 2026-12-26
Ditulis ulang di atas kerangka MiniFM v3. Kode lama tersimpan di tag `legacy-v0.1`.

### Ditambahkan
- Panel file (dari MiniFM): pratinjau, editor, Trash, arsip, bookmark, tema.
- Dashboard penyimpanan, menu bar, drag and drop, pemuat plugin.
- GitHub: jelajah online, draft menjadi satu commit, repo baru, ruang kerja offline (git).
- Google Drive lewat rclone: jelajah, draft, unggah, ganti nama, hapus ke Sampah.
- Cache berbatas dan dialog Kelola penyimpanan.
- "Simpan ke…": perangkat, server, atau keduanya.

### Diubah
- GitHub memakai token dan REST API; `gh` tidak lagi dibutuhkan.
- Installer menawarkan libsecret, bukan `gh`.

### Dihapus (belum ada penggantinya)
- Pull request dari aplikasi, salin antar-penyimpanan, tampilan ikon.

### Keterbatasan
- Belum bisa unggah folder atau memindahkan file antar folder di tampilan online.
- Perintah tulis Google Drive belum diverifikasi menyeluruh pada akun asli.

## [0.1.0]
RAAM generasi pertama.
