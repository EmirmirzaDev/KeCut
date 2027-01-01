#!/usr/bin/env bash
# Dijalankan DI DALAM kontainer debian:10 (glibc lama => .deb jalan di Debian 10, 11, 12, Ubuntu).
# Pemakaian: build_in_container.sh <versi>   (repo di-mount di /src)
set -euo pipefail
VER="${1:?versi}"
cd /src
if [ "$(. /etc/os-release; echo "$VERSION_ID")" = "10" ]; then
  sed -i 's|deb.debian.org|archive.debian.org|g; s|security.debian.org|archive.debian.org|g' /etc/apt/sources.list
  sed -i '/buster-updates/d' /etc/apt/sources.list
  echo 'Acquire::Check-Valid-Until false;' > /etc/apt/apt.conf.d/99no-check
fi
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv python3-pip \
  binutils dpkg-dev libgl1 ffmpeg tar gzip \
  xvfb xauth libgl1-mesa-dri libmtdev1 >/dev/null
python3 -m venv /tmp/venv
/tmp/venv/bin/python -m pip install -q --upgrade pip
/tmp/venv/bin/python -m pip install -q "kivy==2.3.0" pyinstaller==5.13.2
# spec memuat Kivy yang membuka jendela, jadi perlu layar virtual
xvfb-run -a /tmp/venv/bin/pyinstaller packaging/linux/kecut.spec --noconfirm --distpath /tmp/dist --workpath /tmp/build
mkdir -p /src/dist
bash packaging/linux/build_deb.sh "$VER" /tmp/dist/KeCut "/src/dist/kecut_${VER}_amd64.deb"
tar -C /tmp/dist -czf "/src/dist/KeCut-${VER}-Linux-Portable.tar.gz" KeCut
# uji pasang + jalankan
apt-get install -y -qq "/src/dist/kecut_${VER}_amd64.deb" >/dev/null
kecut --version
xvfb-run -a kecut --selftest && echo "SELFTEST GUI OK" || echo "PERINGATAN: selftest GUI gagal di kontainer (lihat log)"
