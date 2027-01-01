#!/usr/bin/env python3
"""Isi template catatan rilis (Bahasa Indonesia).

Pemakaian: make_release_notes.py VERSI [REPO_URL] [FOLDER_DIST] > catatan.md
Tabel unduhan hanya memuat berkas yang benar-benar ada di FOLDER_DIST.
Changelog diambil dari riwayat git sejak tag sebelumnya (jika ada).
"""
import datetime
import os
import subprocess
import sys

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
         "September", "Oktober", "November", "Desember"]

# (akhiran nama berkas, nama platform, syarat minimal, cara pasang)
PLATFORMS = [
    ("-Linux-Debian.zip", "Linux Debian / Ubuntu (ZIP berisi .deb)", "Debian 10/11/12 64-bit, RAM 2 GB",
     "**Linux**: ekstrak ZIP, klik dua kali file `.deb`, klik *Install*, lalu buka **KeCut** dari menu aplikasi."),
    ("-Linux-Portable.tar.gz", "Linux portabel (tanpa pemasangan)", "Linux 64-bit glibc 2.28+, paket `ffmpeg` terpasang",
     "**Linux portabel**: ekstrak, lalu klik dua kali `KeCut/KeCut`."),
    ("-Windows7-x64.zip", "Windows", "Windows 7 SP1 64-bit atau lebih baru",
     "**Windows**: ekstrak ZIP, buka `KeCut.exe`. Tidak perlu memasang apa pun lagi."),
    ("-Android7.zip", "Android (ZIP berisi APK)", "Android 7.0 (API 24) atau lebih baru",
     "**Android**: ekstrak ZIP, pasang file `.apk` (izinkan sumber tidak dikenal), beri izin penyimpanan."),
]


def git(*args):
    try:
        return subprocess.check_output(("git",) + args, stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return ""


def changelog():
    tags = [t for t in git("tag", "--sort=-creatordate").splitlines() if t.strip()]
    head = git("describe", "--tags", "--exact-match", "HEAD")
    prev = next((t for t in tags if t != head), "")
    rng = "%s..HEAD" % prev if prev else "HEAD"
    lines = [l for l in git("log", rng, "--no-merges", "--pretty=format:- %s").splitlines() if l.strip()]
    return "\n".join(lines[:40]) if lines else "- Rilis perdana KeCut."


def downloads(version, dist):
    names = sorted(os.listdir(dist)) if dist and os.path.isdir(dist) else None
    rows, steps = [], []
    for suffix, label, req, how in PLATFORMS:
        fname = "KeCut-%s%s" % (version, suffix)
        if names is not None and fname not in names:
            continue
        rows.append("| %s | `%s` | %s |" % (label, fname, req))
        steps.append("- " + how)
    if not rows:
        return "_Belum ada berkas._", "-"
    table = "| Platform | Berkas | Syarat minimal |\n|---|---|---|\n" + "\n".join(rows)
    return table, "\n".join(steps)


def main():
    version = (sys.argv[1] if len(sys.argv) > 1 else "0.0.0").lstrip("v")
    repo = sys.argv[2] if len(sys.argv) > 2 else "https://github.com/EmirmirzaDev/KeCut"
    dist = sys.argv[3] if len(sys.argv) > 3 else None
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "packaging", "release_notes_template.md"), encoding="utf-8") as f:
        text = f.read()
    d = datetime.date.today()
    tanggal = "%d %s %d" % (d.day, BULAN[d.month - 1], d.year)
    table, steps = downloads(version, dist)
    for k, v in (("{{VERSION}}", version), ("{{TANGGAL}}", tanggal), ("{{REPO}}", repo.rstrip("/")),
                 ("{{CHANGELOG}}", changelog()), ("{{UNDUH}}", table), ("{{CARA}}", steps)):
        text = text.replace(k, v)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
