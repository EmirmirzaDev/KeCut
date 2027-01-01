#!/usr/bin/env bash
# Membangun FFmpeg (dengan libx264) untuk Android.  Pemakaian: build_ffmpeg.sh <arm64-v8a|armeabi-v7a>
# Hasil: engines/android/<abi>/ffmpeg.   Butuh Android NDK (ANDROID_NDK_HOME), git, make, pkg-config.
set -euo pipefail
ABI="${1:?abi}"
API=24
FFMPEG_TAG="${FFMPEG_TAG:-n6.1.1}"
NDK="${ANDROID_NDK_HOME:?ANDROID_NDK_HOME belum diset}"
TC="$NDK/toolchains/llvm/prebuilt/linux-x86_64"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="$ROOT/build/ffmpeg-$ABI"
PREFIX="$WORK/prefix"
mkdir -p "$WORK" "$PREFIX"

case "$ABI" in
  arm64-v8a)
    HOST=aarch64-linux-android; CLANG="aarch64-linux-android$API-clang"; ARCH=aarch64
    CPUFLAGS=""; X264_ASM="" ;;
  armeabi-v7a)
    HOST=arm-linux-androideabi; CLANG="armv7a-linux-androideabi$API-clang"; ARCH=arm
    CPUFLAGS="-march=armv7-a -mfpu=neon -mfloat-abi=softfp"; X264_ASM="--disable-asm" ;;
  *) echo "ABI tidak dikenal: $ABI"; exit 1 ;;
esac
export PATH="$TC/bin:$PATH"

echo "==> x264 ($ABI)"
cd "$WORK"
[ -d x264 ] || git clone --depth 1 --branch stable https://code.videolan.org/videolan/x264.git
cd x264
CC="$TC/bin/$CLANG" ./configure --prefix="$PREFIX" --host="$HOST" --cross-prefix="$TC/bin/llvm-" \
  --sysroot="$TC/sysroot" --enable-static --enable-pic --disable-cli --disable-opencl \
  $X264_ASM --extra-cflags="$CPUFLAGS"
make -j"$(nproc)"
make install

echo "==> FFmpeg $FFMPEG_TAG ($ABI)"
cd "$WORK"
[ -d FFmpeg ] || git clone --depth 1 --branch "$FFMPEG_TAG" https://github.com/FFmpeg/FFmpeg.git
cd FFmpeg
export PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig"
./configure --prefix="$PREFIX/ff" --target-os=android --arch="$ARCH" --enable-cross-compile \
  --cc="$TC/bin/$CLANG" --cxx="$TC/bin/${CLANG}++" --ar="$TC/bin/llvm-ar" --nm="$TC/bin/llvm-nm" \
  --ranlib="$TC/bin/llvm-ranlib" --strip="$TC/bin/llvm-strip" --sysroot="$TC/sysroot" \
  --enable-gpl --enable-libx264 --enable-pic --disable-autodetect --disable-doc --disable-debug \
  --disable-ffplay --disable-ffprobe --disable-network --pkg-config=pkg-config --pkg-config-flags=--static \
  --extra-cflags="-I$PREFIX/include $CPUFLAGS" --extra-ldflags="-L$PREFIX/lib" --extra-libs="-lm"
make -j"$(nproc)" ffmpeg
OUT="$ROOT/engines/android/$ABI"
mkdir -p "$OUT"
cp ffmpeg "$OUT/ffmpeg"
"$TC/bin/llvm-strip" "$OUT/ffmpeg" || true
chmod +x "$OUT/ffmpeg"
ls -la "$OUT"
