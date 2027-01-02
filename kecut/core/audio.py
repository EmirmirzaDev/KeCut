"""Suara pratinjau: campur audio seluruh timeline ke WAV, lalu potong dari playhead."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import wave

from .exporter import add_music, clip_audio_filters, silence_input
from .paths import find_tool, popen_kwargs


def signature(project):
    """Berubah hanya bila ada perubahan yang memengaruhi suara."""
    clips = [[c.path, c.kind, c.src_start, c.src_end, c.speed, c.volume, c.has_audio, c.fade]
             for c in project.clips]
    m = project.music
    return json.dumps([clips, [m.path, m.volume, m.offset] if m else None])


def render(project, out_wav, timeout=600):
    ff = find_tool("ffmpeg")
    if not ff or not project.clips:
        raise RuntimeError("Tidak ada yang bisa diputar")
    inputs, lines = [], []
    for n, c in enumerate(project.clips):
        if c.kind == "video" and c.has_audio:
            inputs += ["-ss", "%.3f" % c.src_start, "-t", "%.3f" % (c.src_end - c.src_start), "-i", c.path]
            af = clip_audio_filters(c)
        else:
            inputs += silence_input(c.duration)
            af = ["asetpts=PTS-STARTPTS", "aformat=sample_fmts=fltp:channel_layouts=stereo"]
        lines.append("[%d:a]%s[a%d]" % (n, ",".join(af), n))
    lines.append("%sconcat=n=%d:v=0:a=1[acat]" % (
        "".join("[a%d]" % n for n in range(len(project.clips))), len(project.clips)))
    total = project.total_duration()
    add_music(project, inputs, lines, len(project.clips), total)
    script = out_wav + ".graph"
    with open(script, "w", encoding="utf-8") as f:
        f.write(";\n".join(lines))
    try:
        cmd = [ff, "-y", "-v", "error", "-nostdin"] + inputs + [
            "-filter_complex_script", script, "-map", "[aout]", "-c:a", "pcm_s16le",
            "-ar", "44100", "-t", "%.3f" % total, out_wav]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout, **popen_kwargs())
    finally:
        os.remove(script)
    return out_wav


def slice_wav(src, out, start):
    with wave.open(src, "rb") as r, wave.open(out, "wb") as w:
        w.setparams(r.getparams())
        r.setpos(min(max(int(start * r.getframerate()), 0), r.getnframes()))
        while True:
            data = r.readframes(65536)
            if not data:
                break
            w.writeframes(data)
    return out


class AudioCache(object):
    def __init__(self):
        self.dir = None
        self.sig = None
        self.count = 0

    def segment(self, project, start):
        """Path WAV berisi suara timeline mulai dari detik `start`."""
        if not self.dir or not os.path.isdir(self.dir):
            self.dir, self.sig = tempfile.mkdtemp(prefix="kecut_audio_"), None
        full = os.path.join(self.dir, "full.wav")
        sig = signature(project)
        if sig != self.sig or not os.path.isfile(full):
            self.sig = None
            render(project, full)
            self.sig = sig
        self.count += 1
        old = os.path.join(self.dir, "seg%d.wav" % (self.count - 2))
        if os.path.isfile(old):
            try:
                os.remove(old)
            except OSError:
                pass
        return slice_wav(full, os.path.join(self.dir, "seg%d.wav" % self.count), start)

    def clear(self):
        if self.dir:
            shutil.rmtree(self.dir, ignore_errors=True)
        self.dir = self.sig = None
