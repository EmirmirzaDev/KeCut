"""Lokasi file, pencarian FFmpeg, dan helper subprocess lintas-platform."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile

IS_ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def app_dir():
    """Folder induk aplikasi (berisi assets/ dan engines/)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(os.path.dirname(here))


def assets_dir():
    """assets/ ada di sebelah exe (PyInstaller 5) atau di _internal (PyInstaller 6)."""
    for base in (app_dir(), getattr(sys, "_MEIPASS", None)):
        if base and os.path.isdir(os.path.join(base, "assets")):
            return os.path.join(base, "assets")
    return os.path.join(app_dir(), "assets")


def popen_kwargs():
    """Sembunyikan jendela konsol di Windows."""
    kw = {}
    if os.name == "nt":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        kw["startupinfo"] = si
        kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    return kw


def android_abis():
    abis = []
    try:
        from jnius import autoclass  # type: ignore
        build = autoclass("android.os.Build")
        abis = [str(a) for a in build.SUPPORTED_ABIS]
    except Exception:
        m = platform.machine().lower()
        abis = ["arm64-v8a", "armeabi-v7a"] if ("64" in m or "arm" in m) else ["armeabi-v7a"]
    return abis


_cache = {}


def _works(path):
    try:
        r = subprocess.run([path, "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=15, **popen_kwargs())
        return r.returncode == 0
    except Exception:
        return False


def find_tool(name):
    """Cari 'ffmpeg' / 'ffprobe'. Urutan: env KECUT_<NAMA>, folder engines/, PATH sistem."""
    if name in _cache:
        return _cache[name]
    exe = name + (".exe" if os.name == "nt" else "")
    cands = []
    env = os.environ.get("KECUT_" + name.upper())
    if env:
        cands.append(env)
    eng = os.path.join(app_dir(), "engines")
    if IS_ANDROID:
        for abi in android_abis():
            cands.append(os.path.join(eng, "android", abi, name))
    else:
        cands.append(os.path.join(eng, exe))
        found = shutil.which(name)
        if found:
            cands.append(found)
    for c in cands:
        if c and os.path.isfile(c):
            if os.name != "nt":
                try:
                    os.chmod(c, 0o755)
                except OSError:
                    pass
            if _works(c):
                _cache[name] = c
                return c
    _cache[name] = None
    return None


def reset_tool_cache():
    _cache.clear()


def output_dir():
    if IS_ANDROID:
        base = None
        for p in ("/storage/emulated/0/Movies", "/sdcard/Movies"):
            if os.path.isdir(os.path.dirname(p)):
                base = p
                break
        base = base or os.path.join(os.path.expanduser("~"), "Movies")
    else:
        base = os.path.join(os.path.expanduser("~"), "Videos")
    d = os.path.join(base, "KeCut")
    try:
        os.makedirs(d, exist_ok=True)
        return d
    except OSError:
        d = os.path.join(tempfile.gettempdir(), "KeCut")
        os.makedirs(d, exist_ok=True)
        return d


def start_browse_dir():
    if IS_ANDROID:
        for p in ("/storage/emulated/0", "/sdcard"):
            if os.path.isdir(p):
                return p
    return os.path.expanduser("~")
