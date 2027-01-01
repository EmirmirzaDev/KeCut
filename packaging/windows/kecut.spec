# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 5.13.x + Python 3.8 (agar jalan di Windows 7).
import os
from kivy_deps import sdl2, glew
from kivy.tools.packaging.pyinstaller_hooks import get_deps_minimal, hookspath, runtime_hooks

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
try:
    from kivy_deps import angle
    ANGLE = list(angle.dep_bins)
except Exception:
    ANGLE = []

deps = get_deps_minimal(video=None, audio=None, camera=None, spelling=None)
EXCL = ['numpy', 'PIL', 'tkinter', 'matplotlib', 'scipy', 'pandas']
deps['excludes'] = list(deps.get('excludes', [])) + EXCL
deps["excludes"] = list(deps.get("excludes", [])) + ["numpy", "PIL", "tkinter", "matplotlib", "pytest"]
a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "assets"), "assets")],
    hookspath=hookspath(),
    runtime_hooks=runtime_hooks(),
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    noarchive=False,
    **deps
)
pyz = PYZ(a.pure, a.zipped_data)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="KeCut", debug=False,
          strip=False, upx=False, console=False,
          icon=os.path.join(ROOT, "assets", "icon.ico"))
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas,
               *[Tree(p) for p in (sdl2.dep_bins + glew.dep_bins + ANGLE)],
               strip=False, upx=False, name="KeCut")
