# KeCut

Editor video ringan dan open-source, terinspirasi CapCut: **potong video, tambah musik, teks, dan efek gratis — tanpa watermark.**
Dirancang untuk perangkat jadul (RAM 2 GB). Satu kode Python (Kivy + FFmpeg) untuk tiga platform.

Repo: https://github.com/EmirmirzaDev/KeCut

| Platform | Syarat minimal |
|---|---|
| Linux / Debian | Debian 10/11/12 64-bit (juga Ubuntu), RAM 2 GB |
| Windows | Windows 7 SP1 64-bit atau lebih baru |
| Android | Android 7.0 (API 24) |

## Fitur
- Tambah banyak video dan foto; **Split** di posisi playhead, **Potong** (trim), hapus, salin, geser urutan.
- Kecepatan 0,25x–4x, volume per klip, transisi fade.
- **Musik latar** (diulang otomatis, atur volume dan titik mulai), **teks** (posisi, warna, ukuran, waktu tampil).
- **15 efek gratis**: Hitam Putih, Sepia, Vintage, Cerah, Sinematik, Hangat, Dingin, Blur, Tajam, Negatif, Vignette, Cermin, Pixel, Film Jadul.
- Ekspor MP4 (H.264 + AAC), rasio 9:16 / 16:9 / 1:1 / 4:5, 480p / 720p / 1080p, mode isi-penuh atau dengan bar hitam.
- **Pratinjau bersuara** (suara klip dan musik), urungkan/ulangi, putar 90°, zoom timeline.
- Beranda berisi daftar proyek; setiap proyek tersimpan otomatis.

## Unduh & pakai
Ambil ZIP terbaru di tab **Releases**.
- **Linux (Debian/Ubuntu)**: ekstrak ZIP, klik dua kali file `.deb` → *Install* → buka **KeCut** dari menu aplikasi. Tanpa terminal.
- **Linux portabel** (distro lain): ekstrak `.tar.gz`, klik dua kali `KeCut/KeCut` (butuh paket `ffmpeg`).
- **Windows**: ekstrak, buka `KeCut.exe`.
- **Android**: ekstrak, pasang `.apk`, beri izin penyimpanan. Hasil ekspor di `Movies/KeCut`.

## Menjalankan dari sumber
```bash
sudo apt install ffmpeg          # Linux; Windows: taruh ffmpeg.exe di folder engines/
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python main.py                   # jalankan aplikasi
python -m pytest tests           # jalankan tes (butuh ffmpeg)
xvfb-run -a python main.py --selftest   # uji GUI + ekspor tanpa layar
```

## Struktur
```
kecut/core/    mesin tanpa GUI: proyek, efek, probe, ekspor (FFmpeg), pratinjau
kecut/ui/      antarmuka Kivy (app.py, widgets.py)
packaging/     Linux (.deb + portabel), Windows (PyInstaller), Android (build FFmpeg), catatan rilis
build.yml      workflow GitHub Actions (salin ke .github/workflows/build.yml)
tests/         tes pytest memakai FFmpeg asli
```
Menambah efek: cukup satu baris di `kecut/core/effects.py` (filter FFmpeg).

## Rilis otomatis
Push tag `v0.1.0` (atau jalankan workflow **Build & Release** manual dari tab Actions) → GitHub Actions menjalankan tes,
membangun Linux, Windows, dan Android secara terpisah, membuat ZIP + `SHA256SUMS.txt`, lalu menerbitkan Release
berbahasa Indonesia. Bila satu platform gagal, platform lain tetap dirilis.
```bash
git tag v0.1.0 && git push origin v0.1.0
```

## Batasan saat ini
- Saat pertama memutar setelah mengubah klip atau musik, ada jeda singkat untuk menyiapkan suara.
- Satu track video; belum ada keyframe, stiker, atau transisi antar-klip selain fade.
- Windows 7 membutuhkan SP1 dan pembaruan UCRT; jika `ffmpeg.exe` bawaan tidak jalan di Win7,
  ubah `FFMPEG_WIN_VERSION` di `release.yml` ke versi lebih lama.

## Lisensi
Kode KeCut: MIT (lihat `LICENSE`). Paket Windows dan Android menyertakan FFmpeg yang dikompilasi dengan x264
(**GPL**), sehingga biner yang dibagikan mengikuti ketentuan GPL; sumbernya ada di proyek FFmpeg dan x264.
