"""Widget bantu: tombol, slider berlabel, pemilih file, timeline."""
from __future__ import annotations

import os

from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle, Triangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget
from kivy.core.window import Window

from ..core.effects import effect_label
from ..core import media as M
from ..core.paths import start_browse_dir

BG = (0.07, 0.07, 0.07, 1)
BG2 = (0.10, 0.10, 0.11, 1)
PANEL = (0.13, 0.13, 0.14, 1)
PANEL2 = (0.19, 0.19, 0.21, 1)
ACCENT = (0.0, 0.82, 0.78, 1)
TEXT = (0.94, 0.94, 0.95, 1)
GRAY = (0.55, 0.55, 0.58, 1)
CLIPC = (0.22, 0.26, 0.33, 1)
SELC = (0.0, 0.50, 0.50, 1)
MUSICC = (0.20, 0.62, 0.38, 1)
TEXTC = (0.85, 0.52, 0.18, 1)


def mk_button(text, cb=None, accent=False, **kw):
    b = Button(text=text, background_normal="", background_down="",
               background_color=ACCENT if accent else PANEL2,
               color=(0, 0, 0, 1) if accent else TEXT, font_size=sp(13), **kw)
    if cb:
        b.bind(on_release=lambda *_: cb())
    return b


def mk_label(text, **kw):
    kw.setdefault("color", TEXT)
    kw.setdefault("font_size", sp(13))
    return Label(text=text, **kw)


def mk_popup(title, content, size_hint=(0.92, 0.8)):
    p = Popup(title=title, content=content, size_hint=size_hint, background="",
              background_color=PANEL, separator_color=ACCENT, title_color=TEXT,
              auto_dismiss=True)
    return p


class SliderRow(BoxLayout):
    """Label + slider dengan nilai terformat."""

    def __init__(self, title, vmin, vmax, value, step, fmt, on_change, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(56), **kw)
        self.fmt = fmt
        self.lbl = mk_label("", halign="left", size_hint_y=None, height=dp(22))
        self.lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.title = title
        self.slider = Slider(min=vmin, max=max(vmax, vmin + 0.01), value=value, step=step,
                             cursor_size=(dp(24), dp(24)), value_track=True,
                             value_track_color=ACCENT)
        self.on_change = on_change
        self.slider.bind(value=self._changed)
        self.add_widget(self.lbl)
        self.add_widget(self.slider)
        self._refresh()

    def _refresh(self):
        self.lbl.text = "%s: %s" % (self.title, self.fmt(self.slider.value))

    def _changed(self, _w, v):
        self._refresh()
        self.on_change(v)


class FilePicker(Popup):
    """Pemilih file sederhana, jalan sama di Android/Windows/Linux."""

    def __init__(self, kinds, on_pick, multiselect=True, **kw):
        exts = set()
        if "video" in kinds:
            exts |= M.VIDEO_EXT
        if "image" in kinds:
            exts |= M.IMAGE_EXT
        if "audio" in kinds:
            exts |= M.AUDIO_EXT
        self._exts = exts
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        self.chooser = FileChooserListView(path=start_browse_dir(), multiselect=multiselect,
                                           filters=[self._accept], dirselect=False)
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        row.add_widget(mk_button("Batal", self.dismiss))
        row.add_widget(mk_button("Pilih", self._ok, accent=True))
        box.add_widget(self.chooser)
        box.add_widget(row)
        self._on_pick = on_pick
        super().__init__(title="Pilih file", content=box, size_hint=(0.96, 0.92), background="",
                         background_color=PANEL, separator_color=ACCENT, title_color=TEXT, **kw)

    def _accept(self, folder, name):
        return os.path.splitext(name)[1].lower() in self._exts or os.path.isdir(os.path.join(folder, name))

    def _ok(self):
        sel = [p for p in self.chooser.selection if os.path.isfile(p)]
        self.dismiss()
        if sel:
            self._on_pick(sel)


class TimelineCanvas(Widget):
    """Timeline digambar lewat canvas: penggaris, klip, musik, teks, playhead."""

    def __init__(self, app, **kw):
        super().__init__(size_hint=(None, 1), width=dp(300), **kw)
        self.app = app
        self.pps = dp(46)           # piksel per detik
        self.pad = dp(14)
        self._tex = {}
        self.bind(pos=self.redraw, size=self.redraw)

    def _text(self, txt, size=11, color=(1, 1, 1, 1)):
        key = (txt, size, color)
        if key not in self._tex:
            if len(self._tex) > 300:
                self._tex.clear()
            lb = CoreLabel(text=txt, font_size=sp(size), color=color)
            lb.refresh()
            self._tex[key] = lb.texture
        return self._tex[key]

    def fit_width(self, viewport_w):
        total = self.app.project.total_duration()
        self.width = max(viewport_w, self.pad * 2 + total * self.pps + dp(80))

    def redraw(self, *_):
        p = self.app.project
        self.canvas.clear()
        h, top = self.height, self.y + self.height
        ruler_h, track_h, small_h, gap = dp(20), dp(56), dp(18), dp(5)
        y_vid = top - ruler_h - gap - track_h
        y_mus = y_vid - gap - small_h
        y_txt = y_mus - gap - small_h
        x0 = self.x + self.pad
        with self.canvas:
            Color(*BG2)
            Rectangle(pos=self.pos, size=self.size)
            n_sec = int((self.width - self.pad) / self.pps) + 1
            for s in range(n_sec + 1):
                x = x0 + s * self.pps
                Color(*GRAY)
                Line(points=[x, top - ruler_h + dp(4), x, top - ruler_h + dp(10 if s % 5 else 16)], width=1)
                if s % 5 == 0:
                    tex = self._text("%d:%02d" % (s // 60, s % 60), 10, GRAY)
                    Color(1, 1, 1, 1)
                    Rectangle(texture=tex, pos=(x + dp(3), top - ruler_h + dp(1)), size=tex.size)
            x = x0
            for i, c in enumerate(p.clips):
                w = max(c.duration * self.pps - dp(2), dp(4))
                sel = (i == self.app.selected)
                Color(*(SELC if sel else CLIPC))
                RoundedRectangle(pos=(x, y_vid), size=(w, track_h), radius=[dp(6)])
                tx = x + dp(5)
                th = self.app.thumb_for(c)
                if th is not None and w > dp(60):
                    tw = min(th.width * (track_h - dp(4)) / float(th.height), w - dp(4))
                    Color(1, 1, 1, 1)
                    Rectangle(texture=th, pos=(x + dp(2), y_vid + dp(2)), size=(tw, track_h - dp(4)))
                    tx = x + tw + dp(6)
                if w > dp(70):
                    name = os.path.basename(c.path)
                    name = name if len(name) <= 14 else name[:12] + ".."
                    t1 = self._text("%s  %.1fs" % (name, c.duration), 10)
                    Color(1, 1, 1, 1)
                    Rectangle(texture=t1, pos=(tx, y_vid + track_h - dp(17)), size=t1.size)
                    tags = []
                    if c.effect != "none":
                        tags.append(effect_label(c.effect))
                    if abs(c.speed - 1) > 1e-3:
                        tags.append("%.2gx" % c.speed)
                    if tags:
                        t2 = self._text(" | ".join(tags), 10, (0.7, 1, 0.95, 1))
                        Color(1, 1, 1, 1)
                        Rectangle(texture=t2, pos=(tx, y_vid + dp(5)), size=t2.size)
                if sel:
                    Color(1, 1, 1, 1)
                    Line(rounded_rectangle=(x, y_vid, w, track_h, dp(6)), width=dp(1.4))
                x += c.duration * self.pps
            total = p.total_duration()
            if p.music and total > 0:
                mw = min(max(p.music.duration - p.music.offset, 0.5), total) * self.pps
                Color(*MUSICC)
                RoundedRectangle(pos=(x0, y_mus), size=(mw, small_h), radius=[dp(4)])
                t3 = self._text("Musik: " + os.path.basename(p.music.path)[:24], 10)
                Color(1, 1, 1, 1)
                Rectangle(texture=t3, pos=(x0 + dp(5), y_mus + dp(3)), size=t3.size)
            for it in p.texts:
                Color(*TEXTC)
                RoundedRectangle(pos=(x0 + it.start * self.pps, y_txt),
                                 size=(max((it.end - it.start) * self.pps, dp(8)), small_h), radius=[dp(4)])
                t4 = self._text("T: " + it.text.replace("\n", " ")[:16], 10)
                Color(1, 1, 1, 1)
                Rectangle(texture=t4, pos=(x0 + it.start * self.pps + dp(4), y_txt + dp(3)), size=t4.size)
            px = x0 + self.app.playhead * self.pps
            Color(1, 1, 1, 1)
            Rectangle(pos=(px - dp(1), self.y), size=(dp(2), h))
            Triangle(points=[px - dp(6), top, px + dp(6), top, px, top - dp(9)])

    # ---- sentuhan: ketuk untuk memilih klip & memindah playhead ----
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.ud["kc_tap"] = (touch.sx, touch.sy)
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        start = touch.ud.get("kc_tap")
        if start and self.collide_point(*touch.pos):
            moved = max(abs(touch.sx - start[0]) * Window.width, abs(touch.sy - start[1]) * Window.height)
            if moved < dp(8):
                t = max(0.0, (touch.x - self.x - self.pad) / self.pps)
                self.app.on_timeline_tap(t, touch.y > self.y + self.height - dp(20) - dp(5) - dp(56) - dp(8))
        return super().on_touch_up(touch)
