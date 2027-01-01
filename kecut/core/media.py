"""Membaca info file media (ffprobe, dengan cadangan lewat ffmpeg -i)."""
from __future__ import annotations

import json
import os
import re
import subprocess

from .paths import find_tool, popen_kwargs

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".3gp", ".m4v", ".flv", ".ts", ".mpg", ".mpeg"}
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac", ".wma"}
IMAGE_DEFAULT_SECONDS = 3.0
IMAGE_MAX_SECONDS = 30.0


class MediaError(Exception):
    pass


class MediaInfo(object):
    def __init__(self, path, kind, duration, has_audio, has_video, width=0, height=0):
        self.path = path
        self.kind = kind          # 'video' | 'image' | 'audio'
        self.duration = duration
        self.has_audio = has_audio
        self.has_video = has_video
        self.width = width
        self.height = height


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def is_image(path):
    return ext_of(path) in IMAGE_EXT


def run_tool(cmd, timeout=40):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout, **popen_kwargs())
    return r.returncode, r.stdout, r.stderr


def _probe_json(fp, path):
    rc, out, _ = run_tool([fp, "-v", "error", "-print_format", "json",
                           "-show_streams", "-show_format", path])
    if rc != 0:
        return None
    data = json.loads(out.decode("utf-8", "replace"))
    has_v = has_a = False
    w = h = 0
    for s in data.get("streams", []):
        t = s.get("codec_type")
        if t == "video" and not s.get("disposition", {}).get("attached_pic"):
            has_v = True
            w, h = int(s.get("width", 0) or 0), int(s.get("height", 0) or 0)
        elif t == "audio":
            has_a = True
    dur = 0.0
    try:
        dur = float(data.get("format", {}).get("duration"))
    except (TypeError, ValueError):
        pass
    return dur, has_a, has_v, w, h


def _probe_fallback(ff, path):
    _, _, err = run_tool([ff, "-hide_banner", "-i", path])
    text = err.decode("utf-8", "replace")
    dur = 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if m:
        dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    has_a = bool(re.search(r"Stream #.*Audio:", text))
    has_v = bool(re.search(r"Stream #.*Video:", text)) and "attached pic" not in text
    w = h = 0
    m = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", text)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
    if not (has_a or has_v):
        return None
    return dur, has_a, has_v, w, h


def probe(path):
    if not os.path.isfile(path):
        raise MediaError("File tidak ditemukan: %s" % path)
    fp, ff = find_tool("ffprobe"), find_tool("ffmpeg")
    if not fp and not ff:
        raise MediaError("FFmpeg tidak ditemukan. Pasang FFmpeg atau letakkan di folder engines/.")
    res = None
    if fp:
        try:
            res = _probe_json(fp, path)
        except Exception:
            res = None
    if res is None and ff:
        res = _probe_fallback(ff, path)
    if res is None:
        raise MediaError("File tidak bisa dibaca: %s" % os.path.basename(path))
    dur, has_a, has_v, w, h = res
    if is_image(path):
        return MediaInfo(path, "image", IMAGE_MAX_SECONDS, False, True, w, h)
    kind = "video" if has_v else "audio"
    if dur <= 0:
        raise MediaError("Durasi file tidak terbaca: %s" % os.path.basename(path))
    return MediaInfo(path, kind, dur, has_a, has_v, w, h)
