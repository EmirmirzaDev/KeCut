# engines/

Folder ini diisi otomatis oleh GitHub Actions dengan FFmpeg untuk tiap platform:

- Windows: `engines/ffmpeg.exe`, `engines/ffprobe.exe`
- Android: `engines/android/<abi>/ffmpeg`
- Linux: memakai FFmpeg bawaan sistem (`apt install ffmpeg`)

Untuk menjalankan dari sumber di Windows/macOS, taruh `ffmpeg` di folder ini atau di PATH,
atau set variabel lingkungan `KECUT_FFMPEG` / `KECUT_FFPROBE` ke lokasi file-nya.
