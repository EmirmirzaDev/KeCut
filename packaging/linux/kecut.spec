# -*- mode: python ; coding: utf-8 -*-
import os
from kivy.tools.packaging.pyinstaller_hooks import get_deps_minimal, hookspath, runtime_hooks

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
deps = get_deps_minimal(video=None, audio=None, camera=None, spelling=None)
# kecilkan ukuran: KeCut tidak memakai numpy/PIL/tkinter
deps["excludes"] = list(deps.get("excludes", [])) + ["numpy", "PIL", "tkinter", "matplotlib", "scipy", "pygments", "docutils"]
EXCL = ['numpy', 'PIL', 'tkinter', 'matplotlib', 'scipy', 'pandas']
deps['excludes'] = list(deps.get('excludes', [])) + EXCL
deps["excludes"] = list(deps.get("excludes", [])) + ["numpy", "PIL", "tkinter", "matplotlib", "pytest"]
a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "assets"), "assets")],
    hookspath=hookspath(),
    runtime_hooks=runtime_hooks(),
    noarchive=False,
    **deps
)
pyz = PYZ(a.pure, a.zipped_data)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="KeCut", debug=False,
          strip=False, upx=False, console=False)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False, name="KeCut")
