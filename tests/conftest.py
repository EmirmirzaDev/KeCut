import os, subprocess, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kecut.core.paths import find_tool  # noqa: E402

FF = find_tool("ffmpeg")
needs_ffmpeg = pytest.mark.skipif(FF is None, reason="ffmpeg tidak tersedia")


def _run(args):
    subprocess.run([FF, "-y", "-v", "error", "-nostdin"] + args, check=True)


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    if FF is None:
        pytest.skip("ffmpeg tidak tersedia")
    d = tmp_path_factory.mktemp("media")
    v1, v2, mus, img = str(d / "a.mp4"), str(d / "b_noaudio.mp4"), str(d / "m.wav"), str(d / "i.png")
    _run(["-f", "lavfi", "-i", "testsrc=s=320x240:r=25:d=3", "-f", "lavfi",
          "-i", "sine=frequency=440:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-shortest", v1])
    _run(["-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=2", "-c:v", "libx264",
          "-pix_fmt", "yuv420p", "-an", v2])
    _run(["-f", "lavfi", "-i", "sine=frequency=220:duration=2", mus])
    _run(["-f", "lavfi", "-i", "color=c=blue:s=200x200", "-frames:v", "1", img])
    return {"v1": v1, "v2": v2, "music": mus, "img": img, "dir": str(d)}
