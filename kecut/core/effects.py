"""Efek gratis (semua berbasis filter FFmpeg, tanpa watermark)."""
from __future__ import annotations

# id -> (label Indonesia, filter FFmpeg atau None). {W}/{H} diganti ukuran output.
EFFECTS = [
    ("none", "Normal", None),
    ("bw", "Hitam Putih", "hue=s=0"),
    ("sepia", "Sepia", "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131"),
    ("vintage", "Vintage", "curves=preset=vintage"),
    ("bright", "Cerah", "eq=brightness=0.06:saturation=1.3"),
    ("cinema", "Sinematik", "eq=contrast=1.25:saturation=0.85:gamma=0.95,vignette=PI/5"),
    ("warm", "Hangat", "colorbalance=rs=.12:gs=.02:bs=-.12:rh=.08:bh=-.08"),
    ("cool", "Dingin", "colorbalance=rs=-.1:bs=.15:rh=-.05:bh=.1"),
    ("blur", "Blur", "boxblur=6:2"),
    ("sharp", "Tajam", "unsharp=5:5:1.2:5:5:0.0"),
    ("negative", "Negatif", "negate"),
    ("vignette", "Vignette", "vignette=PI/4"),
    ("mirror", "Cermin", "hflip"),
    ("pixel", "Pixel", "scale=trunc(iw/24)*2:trunc(ih/24)*2,scale={W}:{H}:flags=neighbor"),
    ("film", "Film Jadul", "noise=alls=12:allf=t+u,curves=preset=vintage"),
]
_BY_ID = dict((e[0], e) for e in EFFECTS)


def effect_label(eid):
    return _BY_ID.get(eid, _BY_ID["none"])[1]


def effect_filter(eid, width, height):
    f = _BY_ID.get(eid, _BY_ID["none"])[2]
    if not f:
        return ""
    return f.replace("{W}", str(int(width))).replace("{H}", str(int(height)))
