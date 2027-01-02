[app]
title = KeCut
package.name = kecut
package.domain = dev.emirmirza
source.dir = .
source.include_exts = py,png,jpg,kv,json,txt
source.include_patterns = engines/*,assets/*
source.exclude_dirs = tests,bin,build,dist,.github,packaging,.git,.venv,.buildozer,.pytest_cache
source.exclude_patterns = LICENSE,*.md
version = 0.2.0
requirements = python3,kivy==2.3.0,pyjnius,android
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
# targetSdk 28 sengaja dipilih: FFmpeg dijalankan dari folder data aplikasi & akses file bebas
android.api = 28
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = True
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
