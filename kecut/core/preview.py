"""Pratinjau: ambil satu frame atau streaming frame JPEG rendah-resolusi."""
from __future__ import annotations

import subprocess

from .effects import effect_filter
from .exporter import ROTATE, scale_chain
from .paths import find_tool, popen_kwargs
from .project import output_size

PREVIEW_SHORT_SIDE = 360
PREVIEW_FPS = 8


def _vf(project, clip, w, h, with_speed=False):
    parts = []
    if with_speed:
        parts.append("setpts=(PTS-STARTPTS)/%.4f" % clip.speed)
        parts.append("fps=%d" % PREVIEW_FPS)
    if clip.rotate in ROTATE:
        parts.append(ROTATE[clip.rotate])
    parts.append(scale_chain(w, h, project.fill))
    e = effect_filter(clip.effect, w, h)
    if e:
        parts.append(e)
    return ",".join(parts)


def grab_frame(project, index, local, short_side=PREVIEW_SHORT_SIDE, timeout=30):
    """JPEG bytes satu frame pada posisi lokal klip, atau None."""
    ff = find_tool("ffmpeg")
    if not ff:
        return None
    c = project.clips[index]
    w, h = output_size(project.ratio, short_side)
    cmd = [ff, "-v", "error", "-nostdin"]
    if c.kind != "image":
        cmd += ["-ss", "%.3f" % project.source_time(index, local)]
    cmd += ["-i", c.path, "-an", "-frames:v", "1", "-vf", _vf(project, c, w, h),
            "-pix_fmt", "yuvj420p", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "5", "pipe:1"]
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, **popen_kwargs())
    except Exception:
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


def grab_thumb(clip, height=112):
    ff = find_tool("ffmpeg")
    if not ff:
        return None
    cmd = [ff, "-v", "error", "-nostdin"]
    if clip.kind != "image":
        cmd += ["-ss", "%.3f" % clip.src_start]
    cmd += ["-i", clip.path, "-an", "-frames:v", "1", "-vf", "scale=-2:%d" % height,
            "-pix_fmt", "yuvj420p", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "6", "pipe:1"]
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=30, **popen_kwargs())
    except Exception:
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


def iter_jpegs(stream):
    buf = b""
    while True:
        chunk = stream.read1(65536) if hasattr(stream, "read1") else stream.read(65536)
        if not chunk:
            break
        buf += chunk
        while True:
            s = buf.find(b"\xff\xd8")
            if s < 0:
                buf = b""
                break
            e = buf.find(b"\xff\xd9", s + 2)
            if e < 0:
                buf = buf[s:]
                break
            yield buf[s:e + 2]
            buf = buf[e + 2:]


class PreviewStream(object):
    """Streaming frame JPEG untuk satu klip mulai dari detik lokal tertentu."""

    def __init__(self, project, index, local, short_side=PREVIEW_SHORT_SIDE):
        self.proc = None
        self.closed = False
        ff = find_tool("ffmpeg")
        if not ff:
            raise RuntimeError("FFmpeg tidak ditemukan")
        c = project.clips[index]
        w, h = output_size(project.ratio, short_side)
        cmd = [ff, "-v", "error", "-nostdin"]
        if c.kind == "image":
            remain = max(c.duration - local, 0.1)
            cmd += ["-loop", "1", "-framerate", str(PREVIEW_FPS), "-t", "%.3f" % remain, "-i", c.path]
        else:
            start = project.source_time(index, local)
            cmd += ["-ss", "%.3f" % start, "-t", "%.3f" % max(c.src_end - start, 0.1), "-i", c.path]
        cmd += ["-an", "-vf", _vf(project, c, w, h, with_speed=True), "-pix_fmt", "yuvj420p",
                "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "7", "pipe:1"]
        self.cmd = cmd

    def frames(self):
        self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     **popen_kwargs())
        try:
            for jpg in iter_jpegs(self.proc.stdout):
                if self.closed:
                    break
                yield jpg
        finally:
            self.close()

    def close(self):
        self.closed = True
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                p.kill()
            except OSError:
                pass
