import json, os, subprocess, threading
import pytest

from kecut.core import media as M
from kecut.core import paths as P
from kecut.core.effects import EFFECTS
from kecut.core.exporter import export, build_command, ExportError
from kecut.core.preview import grab_frame, PreviewStream, grab_thumb
from kecut.core.project import Project, Clip, TextItem, Music, output_size
from conftest import needs_ffmpeg, FF


def info_duration(path):
    fp = P.find_tool("ffprobe")
    if fp:
        out = subprocess.check_output([fp, "-v", "error", "-show_entries", "format=duration",
                                       "-of", "json", path])
        return float(json.loads(out)["format"]["duration"])
    return M.probe(path).duration


def has_stream(path, kind):
    fp = P.find_tool("ffprobe")
    if not fp:
        return True
    out = subprocess.check_output([fp, "-v", "error", "-select_streams", kind[0],
                                   "-show_entries", "stream=codec_type", "-of", "csv=p=0", path])
    return kind in out.decode()


def test_output_size():
    assert output_size("9:16", 720) == (720, 1280)
    assert output_size("16:9", 720) == (1280, 720)
    assert output_size("1:1", 480) == (480, 480)
    assert output_size("4:5", 720) == (720, 900)


def _p(n=1):
    p = Project()
    for _ in range(n):
        p.clips.append(Clip("x.mp4", "video", 10.0, 0.0, 10.0, True))
    return p


def test_split_delete_move_duplicate():
    p = _p()
    assert p.split_at(4.0)
    assert len(p.clips) == 2
    assert p.clips[0].src_end == pytest.approx(4.0) and p.clips[1].src_start == pytest.approx(4.0)
    assert p.total_duration() == pytest.approx(10.0)
    assert not p.split_at(0.05)          # terlalu dekat tepi
    assert p.move(0, 1) == 1
    assert p.clips[0].src_start == pytest.approx(4.0)
    p.duplicate(0)
    assert len(p.clips) == 3
    assert p.delete(1) and len(p.clips) == 2


def test_speed_and_split_with_speed():
    p = _p()
    p.set_speed(0, 2.0)
    assert p.total_duration() == pytest.approx(5.0)
    assert p.split_at(2.0)               # 2 dtk timeline = 4 dtk sumber
    assert p.clips[0].src_end == pytest.approx(4.0)
    assert p.locate(2.5)[0] == 1


def test_trim_clamps():
    p = _p()
    p.set_trim(0, -5, 99)
    assert (p.clips[0].src_start, p.clips[0].src_end) == (0.0, 10.0)
    p.set_trim(0, 9.99, 10.0)
    assert p.clips[0].src_end - p.clips[0].src_start >= 0.2 - 1e-6


def test_save_load(tmp_path):
    p = _p(2)
    p.music = Music("m.mp3", 30.0, 0.5, 1.0)
    p.add_text(TextItem("Halo", 0, 2))
    f = str(tmp_path / "p.json")
    p.save(f)
    q = Project.load(f)
    assert len(q.clips) == 2 and q.music.volume == 0.5 and q.texts[0].text == "Halo"


@needs_ffmpeg
def test_probe(media):
    a = M.probe(media["v1"])
    assert a.kind == "video" and a.has_audio and 2.5 < a.duration < 3.5
    b = M.probe(media["v2"])
    assert not b.has_audio
    assert M.probe(media["music"]).kind == "audio"
    assert M.probe(media["img"]).kind == "image"


@needs_ffmpeg
def test_probe_fallback_without_ffprobe(media, monkeypatch):
    real = P.find_tool
    monkeypatch.setattr(M, "find_tool", lambda n: None if n == "ffprobe" else real(n))
    a = M.probe(media["v1"])
    assert a.has_audio and a.has_video and 2.5 < a.duration < 3.5 and a.width == 320
    assert not M.probe(media["v2"]).has_audio


def _project(media, effect="none"):
    p = Project(ratio="9:16", resolution=240)
    p.add_clip(M.probe(media["v1"]))
    p.add_clip(M.probe(media["v2"]))
    p.add_clip(M.probe(media["img"]))
    p.clips[0].effect = effect
    return p


@needs_ffmpeg
def test_export_full(media, tmp_path):
    p = _project(media, "sepia")
    p.clips[0].speed = 2.0
    p.clips[0].fade = True
    p.clips[1].volume = 0.5
    p.music = Music(media["music"], 2.0, 0.5, 0.0)
    png = str(tmp_path / "t.png")
    subprocess.run([FF, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red@0.6:s=120x40",
                    "-frames:v", "1", "-pix_fmt", "rgba", png], check=True)
    p.add_text(TextItem("Tes", 0.5, 2.0, "center"))
    out = str(tmp_path / "out.mp4")
    prog = []
    export(p, out, [png], progress=prog.append)
    assert os.path.getsize(out) > 1000
    assert abs(info_duration(out) - p.total_duration()) < 0.4
    assert has_stream(out, "video") and has_stream(out, "audio")
    assert prog and prog[-1] == 1.0


@needs_ffmpeg
@pytest.mark.parametrize("eid", [e[0] for e in EFFECTS])
def test_each_effect(media, tmp_path, eid):
    p = Project(ratio="1:1", resolution=240)
    p.add_clip(M.probe(media["v2"]))
    p.clips[0].src_end = 1.0
    p.clips[0].effect = eid
    out = str(tmp_path / ("%s.mp4" % eid))
    export(p, out)
    assert os.path.getsize(out) > 500


@needs_ffmpeg
def test_export_cancel_and_errors(media, tmp_path):
    with pytest.raises(ExportError):
        export(Project(), str(tmp_path / "x.mp4"))
    p = _project(media)
    ev = threading.Event()
    ev.set()
    with pytest.raises(ExportError):
        export(p, str(tmp_path / "c.mp4"), cancel=ev)
    assert not os.path.exists(str(tmp_path / "c.mp4"))


@needs_ffmpeg
def test_fill_mode_and_ratios(media, tmp_path):
    for ratio in ("16:9", "4:5"):
        p = Project(ratio=ratio, resolution=240, fill=True)
        p.add_clip(M.probe(media["v1"]))
        out = str(tmp_path / ("f%s.mp4" % ratio.replace(":", "_")))
        export(p, out)
        assert os.path.getsize(out) > 500


@needs_ffmpeg
def test_preview(media):
    p = _project(media)
    jpg = grab_frame(p, 0, 1.0)
    assert jpg and jpg[:2] == b"\xff\xd8"
    assert grab_frame(p, 2, 0.5)
    assert grab_thumb(p.clips[0])
    s = PreviewStream(p, 0, 0.0)
    frames = list(s.frames())
    assert len(frames) >= 10 and all(f[:2] == b"\xff\xd8" for f in frames)


# ---------------------------------------------------------------- tes tambahan (penangkal bug)
@needs_ffmpeg
@pytest.mark.parametrize("speed", [0.25, 0.5, 3.0, 4.0])
def test_speed_extremes_keep_duration(media, tmp_path, speed):
    p = Project(ratio="16:9", resolution=240)
    p.add_clip(M.probe(media["v1"]))
    p.set_trim(0, 0.5, 2.5)
    p.set_speed(0, speed)
    out = str(tmp_path / "s.mp4")
    export(p, out)
    assert abs(info_duration(out) - p.total_duration()) < 0.4
    assert has_stream(out, "audio")


@needs_ffmpeg
def test_unicode_and_space_paths(media, tmp_path):
    d = tmp_path / "Vidéo ünï & kata"
    d.mkdir()
    src = str(d / "klip ku.mp4")
    import shutil
    shutil.copy(media["v1"], src)
    p = Project(resolution=240)
    p.add_clip(M.probe(src))
    out = str(tmp_path / "Hasil ekspor" / "é ü.mp4")
    export(p, out)
    assert os.path.getsize(out) > 500


@needs_ffmpeg
def test_many_clips_long_graph(media, tmp_path):
    p = Project(ratio="1:1", resolution=240)
    info = M.probe(media["v1"])
    for _ in range(25):
        p.add_clip(info)
        p.set_trim(len(p.clips) - 1, 0.0, 1.0)
    out = str(tmp_path / "many.mp4")
    export(p, out)
    assert abs(info_duration(out) - 25.0) < 0.6


@needs_ffmpeg
def test_music_offset_loop_and_video_as_music(media, tmp_path):
    p = Project(resolution=240)
    p.add_clip(M.probe(media["v2"]))           # 2 dtk tanpa suara
    p.add_clip(M.probe(media["v2"]))           # total 4 dtk, musik 2 dtk => harus diulang
    p.music = Music(media["music"], 2.0, 0.8, 0.5)
    out = str(tmp_path / "m.mp4")
    export(p, out)
    assert abs(info_duration(out) - 4.0) < 0.4 and has_stream(out, "audio")
    p.music = Music(media["v1"], 3.0, 0.5, 0.0)   # video dipakai sebagai sumber musik
    out2 = str(tmp_path / "m2.mp4")
    export(p, out2)
    assert has_stream(out2, "audio")


@needs_ffmpeg
def test_text_positions(media, tmp_path):
    p = Project(resolution=240)
    p.add_clip(M.probe(media["v1"]))
    png = str(tmp_path / "t.png")
    subprocess.run([FF, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=white@0.8:s=100x30",
                    "-frames:v", "1", "-pix_fmt", "rgba", png], check=True)
    for pos in ("top", "center", "bottom"):
        p.add_text(TextItem(pos, 0.2, 1.5, pos))
    out = str(tmp_path / "pos.mp4")
    export(p, out, [png, png, png])
    assert abs(info_duration(out) - p.total_duration()) < 0.4


def test_release_notes_only_lists_existing_files(tmp_path):
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    (tmp_path / "KeCut-1.2.3-Windows7-x64.zip").write_bytes(b"x")
    (tmp_path / "KeCut-1.2.3-Linux-Debian.zip").write_bytes(b"x")
    out = subprocess.check_output([sys.executable, os.path.join(root, "packaging", "make_release_notes.py"),
                                   "v1.2.3", "https://github.com/x/y", str(tmp_path)]).decode()
    assert "KeCut 1.2.3" in out and "Windows7-x64.zip" in out and "Linux-Debian.zip" in out
    assert "Android7.zip" not in out and "{{" not in out


def test_project_missing_files_and_roundtrip(tmp_path):
    p = _p()
    assert p.missing_files() == ["x.mp4"]
    p.ratio, p.fill, p.resolution = "4:5", True, 1080
    f = str(tmp_path / "p.json")
    p.save(f)
    q = Project.load(f)
    assert (q.ratio, q.fill, q.resolution) == ("4:5", True, 1080)


@needs_ffmpeg
def test_preview_audio_and_rotate(media, tmp_path):
    import wave
    from kecut.core.audio import AudioCache
    p = _project(media)
    p.clips[0].speed = 2.0
    p.music = Music(media["music"], 2.0, 0.5, 0.0)
    cache = AudioCache()
    with wave.open(cache.segment(p, 1.0)) as w:
        assert abs(w.getnframes() / float(w.getframerate()) - (p.total_duration() - 1.0)) < 0.2
        assert any(w.readframes(44100))          # bukan hening
    cache.clear()
    for deg in (90, 180, 270):
        p.clips[0].rotate = deg
        assert grab_frame(p, 0, 0.5)
    export(p, str(tmp_path / "r.mp4"))


def test_history_and_library(tmp_path):
    from kecut.core.history import History
    from kecut.core.library import Library
    p = _p()
    h = History(p)
    p.split_at(4.0)
    h.push(p)
    assert len(h.undo().clips) == 1 and h.undo() is None
    assert len(h.redo().clips) == 2 and h.redo() is None
    p.save(str(tmp_path / "last_project.json"))
    lib = Library(str(tmp_path))                 # proyek 0.1.0 ikut terbawa
    (path, q, _), = lib.list()
    assert len(q.clips) == 2 and not (tmp_path / "last_project.json").exists()
    lib.delete(path)
    assert lib.list() == []
