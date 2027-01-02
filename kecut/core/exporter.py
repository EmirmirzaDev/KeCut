"""Membangun perintah FFmpeg dan mengekspor proyek ke MP4 (tanpa watermark)."""
from __future__ import annotations

import os
import subprocess
import tempfile

from .effects import effect_filter
from .paths import find_tool, popen_kwargs
from .project import Project

FPS = 30
FADE = 0.4


class ExportError(Exception):
    pass


def scale_chain(w, h, fill):
    if fill:
        s = "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (w, h, w, h)
    else:
        s = ("scale=%d:%d:force_original_aspect_ratio=decrease,"
             "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black" % (w, h, w, h))
    return s + ",setsar=1"


def atempo_chain(speed):
    parts = []
    s = speed
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    if abs(s - 1.0) > 1e-3:
        parts.append("atempo=%.4f" % s)
    return parts


_enc_cache = {}


def encoder_args(ff):
    if ff not in _enc_cache:
        try:
            r = subprocess.run([ff, "-hide_banner", "-encoders"], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=20, **popen_kwargs())
            _enc_cache[ff] = "libx264" in r.stdout.decode("utf-8", "replace")
        except Exception:
            _enc_cache[ff] = False
    if _enc_cache[ff]:
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]
    return ["-c:v", "mpeg4", "-q:v", "4"]


ROTATE = {90: "transpose=1", 180: "hflip,vflip", 270: "transpose=2"}
_STEREO = "aformat=sample_fmts=fltp:channel_layouts=stereo"


def clip_audio_filters(c):
    """Filter suara satu klip (kecepatan, volume, fade), sepanjang durasi klip."""
    dur = c.duration
    af = ["asetpts=PTS-STARTPTS", "aresample=44100", _STEREO] + atempo_chain(c.speed)
    if abs(c.volume - 1.0) > 1e-3:
        af.append("volume=%.3f" % c.volume)
    if c.fade and dur > 2 * FADE + 0.2:
        af += ["afade=t=in:st=0:d=%.2f" % FADE, "afade=t=out:st=%.3f:d=%.2f" % (dur - FADE, FADE)]
    return af + ["apad", "atrim=end=%.3f" % dur, "asetpts=PTS-STARTPTS"]


def silence_input(dur):
    return ["-f", "lavfi", "-t", "%.3f" % dur, "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]


def add_music(project, inputs, lines, idx, total):
    """Campur musik latar dengan [acat] menjadi [aout]."""
    m = project.music
    if not m:
        lines.append("[acat]anull[aout]")
        return
    inputs += ["-stream_loop", "-1"]
    if m.offset > 0:
        inputs += ["-ss", "%.3f" % m.offset]
    inputs += ["-t", "%.3f" % (total + 0.5), "-i", m.path]
    mf = ["aresample=44100", _STEREO, "volume=%.3f" % m.volume]
    if total > 4:
        mf.append("afade=t=out:st=%.3f:d=2" % (total - 2))
    lines.append("[%d:a]%s[mus]" % (idx, ",".join(mf)))
    lines.append("[acat][mus]amix=inputs=2:duration=first:dropout_transition=0,"
                 "volume=2,alimiter=limit=0.95[aout]")


def build_command(project, out_path, ff, script_path, text_pngs=None, threads=2):
    """Kembalikan (cmd, graph_text, total_detik)."""
    clips = project.clips
    if not clips:
        raise ExportError("Belum ada klip di timeline.")
    W, H = project.output_size()
    total = project.total_duration()
    inputs, lines = [], []
    idx = 0
    for n, c in enumerate(clips):
        dur = c.duration
        if c.kind == "image":
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", "%.3f" % dur, "-i", c.path]
        else:
            inputs += ["-ss", "%.3f" % c.src_start, "-t", "%.3f" % (c.src_end - c.src_start),
                       "-i", c.path]
        vi = idx
        idx += 1
        vf = ["setpts=(PTS-STARTPTS)/%.4f" % c.speed, "fps=%d" % FPS,
              ROTATE.get(c.rotate, ""), scale_chain(W, H, project.fill), effect_filter(c.effect, W, H)]
        if c.fade and dur > 2 * FADE + 0.2:
            vf += ["fade=t=in:st=0:d=%.2f" % FADE, "fade=t=out:st=%.3f:d=%.2f" % (dur - FADE, FADE)]
        vf += ["trim=end=%.3f" % dur, "setpts=PTS-STARTPTS", "format=yuv420p"]
        lines.append("[%d:v]%s[v%d]" % (vi, ",".join(f for f in vf if f), n))

        if c.kind == "video" and c.has_audio:
            ai, af = vi, clip_audio_filters(c)
        else:
            inputs += silence_input(dur)
            ai = idx
            idx += 1
            af = ["asetpts=PTS-STARTPTS", _STEREO]
        lines.append("[%d:a]%s[a%d]" % (ai, ",".join(af), n))

    seg = "".join("[v%d][a%d]" % (n, n) for n in range(len(clips)))
    lines.append("%sconcat=n=%d:v=1:a=1[vcat][acat]" % (seg, len(clips)))

    vlast = "vcat"
    pngs = text_pngs or []
    for j, t in enumerate(project.texts):
        if j >= len(pngs) or not pngs[j] or t.end <= t.start:
            continue
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", "%.3f" % total, "-i", pngs[j]]
        ti = idx
        idx += 1
        y = {"top": "H*0.08", "center": "(H-h)/2"}.get(t.pos, "H-h-H*0.10")
        nxt = "vt%d" % j
        lines.append("[%s][%d:v]overlay=x=(W-w)/2:y=%s:enable='between(t,%.3f,%.3f)':shortest=1[%s]"
                     % (vlast, ti, y, t.start, t.end, nxt))
        vlast = nxt
    lines.append("[%s]format=yuv420p[vout]" % vlast)

    add_music(project, inputs, lines, idx, total)

    graph = ";\n".join(lines)
    cmd = [ff, "-y", "-hide_banner", "-v", "error", "-nostdin", "-progress", "pipe:1", "-nostats"]
    cmd += inputs
    cmd += ["-filter_complex_script", script_path, "-map", "[vout]", "-map", "[aout]"]
    cmd += encoder_args(ff)
    cmd += ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
            "-movflags", "+faststart", "-t", "%.3f" % total, "-threads", str(threads), out_path]
    return cmd, graph, total


def export(project, out_path, text_pngs=None, progress=None, cancel=None, threads=2):
    """Ekspor proyek. progress(fraksi 0..1) dipanggil berkala; cancel = threading.Event."""
    ff = find_tool("ffmpeg")
    if not ff:
        raise ExportError("FFmpeg tidak ditemukan.")
    missing = project.missing_files()
    if missing:
        raise ExportError("File hilang: %s" % os.path.basename(missing[0]))
    fd, script = tempfile.mkstemp(suffix=".txt", prefix="kecut_graph_")
    os.close(fd)
    fd, logp = tempfile.mkstemp(suffix=".log", prefix="kecut_ffmpeg_")
    os.close(fd)
    proc = None
    try:
        cmd, graph, total = build_command(project, out_path, ff, script, text_pngs, threads)
        with open(script, "w", encoding="utf-8") as f:
            f.write(graph)
        d = os.path.dirname(out_path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(logp, "w") as logf:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=logf,
                                    universal_newlines=True, **popen_kwargs())
            for line in proc.stdout:
                if cancel is not None and cancel.is_set():
                    proc.terminate()
                    break
                line = line.strip()
                if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                    try:
                        sec = int(line.split("=", 1)[1]) / 1e6
                        if progress and total > 0:
                            progress(min(max(sec / total, 0.0), 1.0))
                    except ValueError:
                        pass
            proc.wait()
        if cancel is not None and cancel.is_set():
            if os.path.exists(out_path):
                os.remove(out_path)
            raise ExportError("Dibatalkan.")
        if proc.returncode != 0:
            with open(logp, "r", errors="replace") as f:
                tail = f.read()[-700:]
            raise ExportError("FFmpeg gagal (kode %s):\n%s" % (proc.returncode, tail))
        if progress:
            progress(1.0)
        return out_path
    finally:
        for p in (script, logp):
            try:
                os.remove(p)
            except OSError:
                pass
        if proc is not None and proc.poll() is None:
            proc.kill()
