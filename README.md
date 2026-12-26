# RAAM

> File manager & hub penyimpanan: lokal, GitHub, Google Drive.
> *One room. Every storage.*

---

Python 3 + GTK 3, berbasis plugin.

Riwayat perubahan ada di [CHANGELOG.md](CHANGELOG.md).

## Pemasangan

```bash
curl -fsSL https://raw.githubusercontent.com/raarion/raam/main/install-raam.sh -o install-raam.sh
bash install-raam.sh
```

Dibutuhkan juga: `git`, `gir1.2-secret-1` (menyimpan token), `rclone` (Google Drive).
`gh CLI` tidak lagi dibutuhkan — GitHub sekarang diakses langsung lewat `token` dan `REST API`.

## Pengembangan


Jalankan dari folder ini:

```bash
python3 -m raam
```

Uji:

```bash
xvfb-run -a python3 -m unittest discover -s tests -t .
```

- `raam/core/storage.py`     kontrak StorageProvider
- `raam/plugins/local_fs.py` penyedia file sistem
- `raam/core/`               konstanta dan helper
- `raam/ui/`                 jendela, dipecah per fitur (mixin)

Sudah lewat `StorageProvider`: daftar folder, baca/simpan di editor, Trash, hapus permanen.
Masih langsung ke file lokal: preview, salin/pindah, rename, file/folder baru, arsip.

## Plugin

Menu **Alat** > **Kelola plugin**. Plugin pribadi disimpan di `~/.config/raam/plugins/`.

### Contoh plugin

```python
PLUGIN = {
    "id": "hitung",
    "name": "Hitung pilihan",
    "description": "Jumlah item terpilih.",
}

def register(api):
    api.add_action(
        "Hitung pilihan",
        lambda window, paths: window.status_label.set_text(f"{len(paths)} item"),
    )
```

## GitHub

Dashboard > GitHub > Hubungkan (token), lalu Daftar repo. Butuh git: sudo apt install git
Token disimpan lewat `gir1.2-secret-1` dan `gh CLI` tidak lagi dibutuhkan. Jadi agar token tersimpan,lakukan instalasi:

```bash
sudo apt install gir1.2-secret-1
```

Repo diunduh ke `~/RAAM/github/pemilik/repo` dan dibuka di panel file biasa.
Perubahan baru sampai ke GitHub setelah tombol Sinkronkan ditekan.

## GitHub online (v0.6+)

Klik dua kali repo di Daftar repo untuk menjelajah tanpa clone (branch utama).

**Cache**: `~/.cache/raam/files`, maksimal 200 MB; dibersihkan lewat dashboard atau saat **Putuskan**.

Perubahan online disimpan sebagai draft di ~/.local/share/raam/drafts sampai **Kirim draft**.

Draft tidak ikut terhapus saat cache dibersihkan atau saat Putuskan, dan tidak ikut ke **Simpan offline**.

## Penyimpanan

Menu Alat > Kelola penyimpanan: batas cache, ukuran salinan offline, dan penghapusannya.

## Draft menjadi satu commit

Semua perubahan dalam satu sesi draft digabung menjadi **satu commit** saat dikirim.

## Google Drive

Butuh `rclone` dengan remote bertipe `drive` (nama "`gdrive`" diutamakan).

**Dashboard** > **Google Drive** > **Buka**.

Fitur: jelajah, draft, unggah, ganti nama, hapus ke Sampah Drive.

Draft Drive: `~/.local/share/raam/drafts-drive`. Dikirim satu per satu; yang gagal tetap jadi draft.

> ⚠️ Perintah tulis Google Drive belum diverifikasi menyeluruh pada akun asli.
>

## Menyimpan file online

- Ctrl+S menyimpan ke draft.
- Tombol "Simpan ke…" (GitHub dan Drive): unduh ke perangkat, perbarui server, atau keduanya.

Draft Drive: `~/.local/share/raam/drafts-drive`. Dikirim satu per satu; yang gagal tetap jadi draft.
Hapus masuk Sampah Drive. Ganti nama/edit Google Docs sementara saat v0.10 ini belum didukung.

## Penyimpanan

Menu **Alat** > **Kelola penyimpanan**: batas cache, ukuran salinan offline, dan penghapusannya.

## Yang dihapus (sementara, dan akan ada lagi di versi selanjutnya)

- Pull request dari aplikasi
- Salin antar-penyimpanan
- Tampilan ikon

## Keterbatasan

- Belum bisa unggah folder atau memindahkan file antar folder di tampilan online
- Perintah tulis Google Drive belum diverifikasi menyeluruh pada akun asli.

---