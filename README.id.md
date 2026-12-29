# RAAM

**One room. Every storage.** Pengelola file Linux untuk komputer, GitHub, dan Google Drive.

[Situs](https://raarion.github.io/raam/id.html) · [English](README.md) · [Catatan rilis](CHANGELOG.md)

![Dashboard RAAM](assets/screens/dashboard-light.webp)

## Apa yang bisa dilakukan

- **Komputer:** jelajah, pratinjau, edit teks, Trash, arsip, bookmark, seret dan lepas.
- **GitHub:** jelajah tanpa clone, edit, unggah, kirim sebagai satu commit, salinan offline bila perlu.
- **Google Drive:** lewat rclone; edit, ganti nama, unggah, pindah folder, hapus ke Sampah.
- Salin dan pindah antar ketiganya. Sumber baru dihapus setelah tujuan terbukti utuh.
- Perubahan online menunggu sebagai draft sampai kamu tinjau dan kirim.

## Pasang

Linux dengan Python 3.10+ dan GTK 3.

```bash
curl -fsSL https://raw.githubusercontent.com/raarion/raam/main/install-raam.sh -o install-raam.sh
bash install-raam.sh
raam
```

`--uninstall` tidak menghapus draft yang belum dikirim.

## Hubungkan penyimpanan

- **GitHub:** buat personal access token dengan izin **Contents: write** (ditambah izin pembuatan repo bila perlu), lalu Dashboard, GitHub, Hubungkan.
- **Google Drive:** buat client ID sendiri ([panduan rclone](https://rclone.org/drive/#making-your-own-client-id)), lalu `rclone config` dengan remote tipe `drive` bernama `gdrive`.

## Perlu diketahui

Batas GitHub 100 MiB per file repo. Google Docs/Sheets/Slides tidak bisa diedit. RAAM masih muda, jadi tetap simpan cadangan.

Petunjuk pengembangan ada di [README bahasa Inggris](README.md#develop). Lisensi [GPL-3.0](LICENSE).
