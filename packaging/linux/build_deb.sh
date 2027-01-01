#!/usr/bin/env bash
# Membuat paket .deb dari hasil PyInstaller.
# Pemakaian: build_deb.sh <versi> <folder-dist/KeCut> <file-keluaran.deb>
set -euo pipefail
VER="${1:?versi}"; SRC="${2:?folder dist/KeCut}"; OUT="${3:?file .deb}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PKG="$(mktemp -d)/kecut_${VER}_amd64"

mkdir -p "$PKG/DEBIAN" "$PKG/opt/kecut" "$PKG/usr/bin" \
         "$PKG/usr/share/applications" "$PKG/usr/share/icons/hicolor/512x512/apps"
cp -a "$SRC/." "$PKG/opt/kecut/"
install -m 644 "$ROOT/assets/icon.png" "$PKG/usr/share/icons/hicolor/512x512/apps/kecut.png"
cat > "$PKG/usr/bin/kecut" <<'LAUNCH'
#!/bin/sh
exec /opt/kecut/KeCut "$@"
LAUNCH
chmod 755 "$PKG/usr/bin/kecut" "$PKG/opt/kecut/KeCut"
cat > "$PKG/usr/share/applications/kecut.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=KeCut
GenericName=Editor Video
Comment=Editor video ringan tanpa watermark
Exec=/usr/bin/kecut
Icon=kecut
Terminal=false
Categories=AudioVideo;Video;AudioVideoEditing;
DESK
SIZE="$(du -sk "$PKG/opt" | cut -f1)"
cat > "$PKG/DEBIAN/control" <<CTRL
Package: kecut
Version: ${VER}
Section: video
Priority: optional
Architecture: amd64
Depends: ffmpeg, libgl1
Installed-Size: ${SIZE}
Maintainer: EmirmirzaDev <noreply@github.com>
Homepage: https://github.com/EmirmirzaDev/KeCut
Recommends: libmtdev1 | libmtdev1t64
Description: Editor video ringan tanpa watermark
 KeCut memotong, menggabung, memberi musik, teks, dan efek pada video.
 Ringan untuk komputer lama (RAM 2 GB). Ekspor MP4 tanpa watermark.
CTRL
cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
exit 0
POST
chmod 755 "$PKG/DEBIAN/postinst"
dpkg-deb --build --root-owner-group "$PKG" "$OUT"
dpkg-deb -I "$OUT" | head -15
