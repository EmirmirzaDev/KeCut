"""Model proyek: klip, teks, musik, simpan/muat JSON."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Tuple

from .media import MediaInfo, IMAGE_DEFAULT_SECONDS

RATIOS = {"9:16": (9, 16), "16:9": (16, 9), "1:1": (1, 1), "4:5": (4, 5)}
RESOLUTIONS = [480, 720, 1080]
MIN_CLIP = 0.2
SPEED_MIN, SPEED_MAX = 0.25, 4.0


def _even(n):
    n = int(round(n))
    return n if n % 2 == 0 else n + 1


def output_size(ratio, short_side):
    rw, rh = RATIOS.get(ratio, RATIOS["9:16"])
    if rw <= rh:
        w, h = short_side, short_side * rh / float(rw)
    else:
        h, w = short_side, short_side * rw / float(rh)
    return _even(w), _even(h)


@dataclass
class Clip:
    path: str
    kind: str = "video"            # 'video' | 'image'
    src_duration: float = 0.0      # durasi penuh berkas
    src_start: float = 0.0
    src_end: float = 0.0
    has_audio: bool = True
    speed: float = 1.0
    volume: float = 1.0
    effect: str = "none"
    fade: bool = False
    rotate: int = 0                # 0 | 90 | 180 | 270 derajat

    @property
    def duration(self):
        return max(0.0, (self.src_end - self.src_start) / self.speed)


@dataclass
class TextItem:
    text: str
    start: float = 0.0
    end: float = 3.0
    pos: str = "bottom"            # top | center | bottom
    color: str = "#FFFFFF"
    size: int = 56                 # relatif terhadap sisi pendek 1080


@dataclass
class Music:
    path: str
    duration: float = 0.0
    volume: float = 0.6
    offset: float = 0.0


@dataclass
class Project:
    clips: List[Clip] = field(default_factory=list)
    texts: List[TextItem] = field(default_factory=list)
    music: Optional[Music] = None
    ratio: str = "9:16"
    resolution: int = 720
    fill: bool = False

    # ---- waktu ----
    def total_duration(self):
        return sum(c.duration for c in self.clips)

    def clip_start(self, index):
        return sum(c.duration for c in self.clips[:index])

    def locate(self, t):
        """Timeline t -> (indeks klip, detik lokal di klip). None jika kosong."""
        if not self.clips:
            return None
        acc = 0.0
        for i, c in enumerate(self.clips):
            if t < acc + c.duration or i == len(self.clips) - 1:
                return i, min(max(t - acc, 0.0), c.duration)
            acc += c.duration

    def source_time(self, index, local):
        c = self.clips[index]
        return c.src_start + local * c.speed

    def output_size(self, short_side=None):
        return output_size(self.ratio, short_side or self.resolution)

    # ---- suntingan ----
    def add_clip(self, info: MediaInfo):
        if info.kind == "image":
            c = Clip(info.path, "image", info.duration, 0.0, IMAGE_DEFAULT_SECONDS, False)
        else:
            c = Clip(info.path, "video", info.duration, 0.0, info.duration, info.has_audio)
        self.clips.append(c)
        return len(self.clips) - 1

    def split_at(self, t):
        loc = self.locate(t)
        if not loc:
            return False
        i, local = loc
        c = self.clips[i]
        if local < MIN_CLIP or c.duration - local < MIN_CLIP:
            return False
        cut = self.source_time(i, local)
        right = Clip(**asdict(c))
        right.src_start = cut
        c.src_end = cut
        right.fade = c.fade
        self.clips.insert(i + 1, right)
        return True

    def delete(self, i):
        if 0 <= i < len(self.clips):
            del self.clips[i]
            return True
        return False

    def duplicate(self, i):
        if 0 <= i < len(self.clips):
            self.clips.insert(i + 1, Clip(**asdict(self.clips[i])))
            return True
        return False

    def move(self, i, delta):
        j = i + delta
        if 0 <= i < len(self.clips) and 0 <= j < len(self.clips):
            self.clips[i], self.clips[j] = self.clips[j], self.clips[i]
            return j
        return i

    def set_trim(self, i, start, end):
        c = self.clips[i]
        lim = c.src_duration if c.src_duration > 0 else max(end, 1.0)
        start = min(max(0.0, start), lim)
        end = min(max(0.0, end), lim)
        if end - start < MIN_CLIP * c.speed:
            end = min(lim, start + MIN_CLIP * c.speed)
            start = max(0.0, end - MIN_CLIP * c.speed)
        c.src_start, c.src_end = start, end

    def set_speed(self, i, speed):
        c = self.clips[i]
        c.speed = 1.0 if c.kind == "image" else min(max(speed, SPEED_MIN), SPEED_MAX)

    def add_text(self, item: TextItem):
        self.texts.append(item)

    def remove_text(self, i):
        if 0 <= i < len(self.texts):
            del self.texts[i]

    # ---- simpan/muat ----
    def to_dict(self):
        d = asdict(self)
        d["version"] = 1
        return d

    @staticmethod
    def from_dict(d):
        p = Project()
        p.clips = [Clip(**c) for c in d.get("clips", [])]
        p.texts = [TextItem(**t) for t in d.get("texts", [])]
        m = d.get("music")
        p.music = Music(**m) if m else None
        p.ratio = d.get("ratio", "9:16")
        p.resolution = int(d.get("resolution", 720))
        p.fill = bool(d.get("fill", False))
        return p

    def save(self, path):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    @staticmethod
    def load(path):
        with open(path, "r", encoding="utf-8") as f:
            return Project.from_dict(json.load(f))

    def missing_files(self):
        paths = [c.path for c in self.clips] + ([self.music.path] if self.music else [])
        return [p for p in paths if not os.path.isfile(p)]
