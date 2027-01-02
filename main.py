"""Titik masuk KeCut (dipakai desktop, PyInstaller, dan buildozer/Android)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("KIVY_NO_ARGS", "1")
if "--selftest" in sys.argv:
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")   # runner CI tidak punya kartu suara


def _window_defaults():
    """Jendela desktop 1000x640: muat di layar kecil (mis. 1366x768)."""
    if "ANDROID_ARGUMENT" in os.environ or "--selftest" in sys.argv or "--version" in sys.argv:
        return
    from kivy.config import Config
    Config.set("graphics", "width", "1000")
    Config.set("graphics", "height", "640")
    Config.set("graphics", "minimum_width", "420")
    Config.set("graphics", "minimum_height", "520")
    Config.set("graphics", "resizable", "1")


_window_defaults()

from kecut.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
