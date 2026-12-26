# RAAM

> File manager & hub penyimpanan: lokal, GitHub, Google Drive. *One room. Every storage.*

Python 3 + GTK 3, berbasis plugin. Riwayat perubahan ada di [CHANGELOG.md](CHANGELOG.md).

## Pemasangan

    curl -fsSL https://raw.githubusercontent.com/raarion/raam/main/install-raam.sh -o install-raam.sh
    bash install-raam.sh

Dibutuhkan juga: git, gir1.2-secret-1 (menyimpan token), rclone (Google Drive).

## Pengembangan


Jalankan dari folder ini:   python3 -m raam
Uji:                        xvfb-run -a python3 -m unittest discover -s tests -t .

- raam/core/storage.py     kontrak StorageProvider
- raam/plugins/local_fs.py penyedia file sistem
- raam/core/               konstanta dan helper
- raam/ui/                 jendela, dipecah per fitur (mixin)

Sudah lewat StorageProvider: daftar folder, baca/simpan di editor, Trash, hapus permanen.
Masih langsung ke file lokal: preview, salin/pindah, rename, file/folder baru, arsip.
Plugin: menu Alat > Kelola plugin. Plugin pribadi disimpan di ~/.config/raam/plugins/.

## Contoh plugin

    PLUGIN = {"id": "hitung", "name": "Hitung pilihan", "description": "Jumlah item terpilih."}

    def register(api):
        api.add_action("Hitung pilihan",
                       lambda window, paths: window.status_label.set_text(f"{len(paths)} item"))

## GitHub

Dashboard > GitHub > Hubungkan (token), lalu Daftar repo. Butuh git: sudo apt install git
Agar token tersimpan: sudo apt install gir1.2-secret-1

Repo diunduh ke ~/RAAM/github/pemilik/repo dan dibuka di panel file biasa.
Perubahan baru sampai ke GitHub setelah tombol Sinkronkan ditekan.

## GitHub online (v0.6)

Klik dua kali repo di Daftar repo untuk menjelajah tanpa clone (branch utama).
Cache: ~/.cache/raam/files, maksimal 200 MB; dibersihkan lewat dashboard atau saat Putuskan.
Perubahan online disimpan sebagai draft di ~/.local/share/raam/drafts sampai "Kirim draft".
Draft tidak ikut terhapus saat cache dibersihkan atau saat Putuskan, dan tidak ikut ke Simpan offline.

## Penyimpanan

Menu Alat > Kelola penyimpanan: batas cache, ukuran salinan offline, dan penghapusannya.

## Google Drive

Butuh rclone dengan remote bertipe drive (nama "gdrive" diutamakan). Dashboard > Google Drive > Buka.

## Menyimpan file online

Ctrl+S menyimpan ke draft. Tombol "Simpan ke…" (GitHub dan Drive): unduh ke perangkat, perbarui server, atau keduanya.

Draft Drive: ~/.local/share/raam/drafts-drive. Dikirim satu per satu; yang gagal tetap jadi draft.
Hapus masuk Sampah Drive. Ganti nama/edit Google Docs belum didukung.
