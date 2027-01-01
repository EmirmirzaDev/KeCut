# Berkontribusi

1. Fork, buat cabang, ubah kode.
2. Jalankan `python -m pytest tests` (butuh `ffmpeg`) dan, bila menyentuh UI, `xvfb-run -a python main.py --selftest`.
3. Jaga kode tetap kompatibel Python 3.7+ (Debian 10). Logika non-UI taruh di `kecut/core/` agar mudah dites.
4. Buka Pull Request dengan deskripsi singkat.
