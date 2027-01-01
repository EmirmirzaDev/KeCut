"""Aplikasi KeCut (Kivy): satu layar editor, cocok untuk HP dan desktop."""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from functools import partial

from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.text import Label as CoreLabel
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.checkbox import CheckBox
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.modalview import ModalView
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from .. import APP_NAME, __version__, REPO_URL
from ..core import media as M
from ..core.effects import EFFECTS
from ..core.exporter import ExportError, export
from ..core.paths import IS_ANDROID, assets_dir, find_tool, output_dir
from ..core.preview import PREVIEW_FPS, PreviewStream, grab_frame, grab_thumb
from ..core.project import Music, Project, RATIOS, RESOLUTIONS, TextItem, output_size
from .widgets import (ACCENT, BG, GRAY, PANEL, PANEL2, TEXT, FilePicker, SliderRow,
                      TimelineCanvas, mk_button, mk_label, mk_popup)

TEXT_COLORS = [("Putih", "#FFFFFF"), ("Kuning", "#FFD60A"), ("Merah", "#FF3B30"),
               ("Cyan", "#00E5D4"), ("Hitam", "#000000")]
TEXT_POS = [("Bawah", "bottom"), ("Tengah", "center"), ("Atas", "top")]


def fmt_time(t):
    t = max(t, 0.0)
    return "%02d:%04.1f" % (int(t // 60), t % 60)


def hex_rgba(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) + (1,)


def render_text_png(item, out_w, out_h, path):
    """Render teks ke PNG transparan memakai Kivy (tanpa drawtext/fontconfig)."""
    px = max(12, int(item.size * min(out_w, out_h) / 1080.0))
    outline = max(2, px // 10)
    lb = CoreLabel(text=item.text, font_size=px, color=hex_rgba(item.color), halign="center",
                   text_size=(int(out_w * 0.9), None), outline_width=outline,
                   outline_color=(0, 0, 0, 1))
    lb.refresh()
    lb.texture.save(path, flipped=False)
    return path


class PreviewView(FloatLayout):
    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            Color(0, 0, 0, 1)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)
        self.img = Image(fit_mode="contain", pos_hint={"x": 0, "y": 0})
        self.add_widget(self.img)
        self.hint = Label(text="Tambahkan video atau foto\nlewat tombol Tambah", color=GRAY,
                          halign="center", font_size=sp(14), pos_hint={"x": 0, "y": 0})
        self.add_widget(self.hint)
        self.labels = []

    def _sync(self, *_):
        self._bg.pos, self._bg.size = self.pos, self.size

    def set_frame(self, texture):
        self.img.texture = texture
        self.hint.opacity = 0 if texture else 1

    def set_texts(self, items):
        """items: daftar TextItem yang sedang tampil."""
        for lb in self.labels:
            self.remove_widget(lb)
        self.labels = []
        if not self.img.texture:
            return
        aw, ah = self.img.norm_image_size
        cx, cy = self.img.center_x, self.img.center_y
        for it in items:
            fs = max(8, it.size * min(aw, ah) / 1080.0)
            lb = Label(text=it.text, color=hex_rgba(it.color), font_size=fs, halign="center",
                       outline_width=max(1, int(fs / 10)), outline_color=(0, 0, 0, 1),
                       text_size=(aw * 0.9, None), size_hint=(None, None))
            lb.texture_update()
            lb.size = (aw * 0.9, lb.texture_size[1])
            lb.center_x = cx
            if it.pos == "top":
                lb.top = cy + ah / 2 - ah * 0.08
            elif it.pos == "center":
                lb.center_y = cy
            else:
                lb.y = cy - ah / 2 + ah * 0.10
            self.add_widget(lb)
            self.labels.append(lb)


class KeCutApp(App):
    title = APP_NAME

    def __init__(self, selftest=False, **kw):
        super().__init__(**kw)
        self.selftest = selftest
        self.selftest_ok = None
        self.project = Project()
        self.selected = -1
        self.playhead = 0.0
        self.playing = False
        self._play_gen = 0
        self._stream = None
        self._frame_gen = 0
        self._thumbs = {}
        self._thumb_loading = set()
        self._save_ev = None
        self._frame_ev = None
        self._updating_slider = False

    # ---------------- bangun UI ----------------
    def build(self):
        self.icon = os.path.join(assets_dir(), "icon.png")
        Window.clearcolor = BG
        if IS_ANDROID:
            Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._on_keyboard)
        if sys.platform.startswith("linux") and not IS_ANDROID:
            # Kivy hanya membuat folder terakhir; ~/.config bisa belum ada di akun baru
            os.makedirs(os.path.expanduser(os.environ.get("XDG_CONFIG_HOME", "~/.config")), exist_ok=True)
        self.autosave_path = os.path.join(self.user_data_dir, "last_project.json")
        root = BoxLayout(orientation="vertical")

        top = BoxLayout(size_hint_y=None, height=dp(48), padding=(dp(10), dp(6)), spacing=dp(8))
        with top.canvas.before:
            Color(*PANEL)
            self._top_bg = Rectangle(pos=top.pos, size=top.size)
        top.bind(pos=lambda w, v: setattr(self._top_bg, "pos", v),
                 size=lambda w, v: setattr(self._top_bg, "size", v))
        logo = os.path.join(assets_dir(), "logo_white.png")
        top.add_widget(Image(source=logo, size_hint_x=None, width=dp(34), fit_mode="contain"))
        top.add_widget(mk_label("KeCut", bold=True, font_size=sp(17), halign="left", size_hint_x=1))
        top.add_widget(mk_button("Baru", self.new_project, size_hint_x=None, width=dp(64)))
        top.add_widget(mk_button("Ekspor", self.open_export, accent=True, size_hint_x=None, width=dp(84)))
        root.add_widget(top)

        self.preview = PreviewView(size_hint_y=1.0)
        root.add_widget(self.preview)

        tr = BoxLayout(size_hint_y=None, height=dp(44), padding=(dp(8), dp(4)), spacing=dp(6))
        tr.add_widget(mk_button("-1s", lambda: self.seek(self.playhead - 1), size_hint_x=None, width=dp(48)))
        self.play_btn = mk_button("Putar", self.toggle_play, accent=True, size_hint_x=None, width=dp(72))
        tr.add_widget(self.play_btn)
        tr.add_widget(mk_button("+1s", lambda: self.seek(self.playhead + 1), size_hint_x=None, width=dp(48)))
        self.seek_slider = Slider(min=0, max=1, value=0, cursor_size=(dp(22), dp(22)),
                                  value_track=True, value_track_color=ACCENT)
        self.seek_slider.bind(value=self._on_slider)
        tr.add_widget(self.seek_slider)
        self.time_lbl = mk_label("00:00.0 / 00:00.0", size_hint_x=None, width=dp(118), font_size=sp(11))
        tr.add_widget(self.time_lbl)
        root.add_widget(tr)

        self.tl_scroll = ScrollView(size_hint_y=None, height=dp(132), do_scroll_y=False,
                                    bar_width=dp(3), bar_color=ACCENT, scroll_type=["bars", "content"])
        self.timeline = TimelineCanvas(self)
        self.tl_scroll.add_widget(self.timeline)
        self.tl_scroll.bind(width=lambda *_: self.refresh_timeline())
        root.add_widget(self.tl_scroll)

        tools = [("Tambah", self.tool_add), ("Split", self.tool_split), ("Hapus", self.tool_delete),
                 ("Potong", self.tool_trim), ("Efek", self.tool_effect), ("Kecepatan", self.tool_speed),
                 ("Volume", self.tool_volume), ("Musik", self.tool_music), ("Teks", self.tool_text),
                 ("Geser <", lambda: self.tool_move(-1)), ("Geser >", lambda: self.tool_move(1)),
                 ("Salin", self.tool_dup)]
        tsv = ScrollView(size_hint_y=None, height=dp(58), do_scroll_y=False, bar_width=0)
        row = BoxLayout(size_hint_x=None, spacing=dp(6), padding=(dp(8), dp(7)))
        row.bind(minimum_width=row.setter("width"))
        for name, cb in tools:
            row.add_widget(mk_button(name, cb, size_hint_x=None, width=dp(86)))
        tsv.add_widget(row)
        root.add_widget(tsv)

        self.status = mk_label("Siap. Pratinjau tanpa suara; musik & suara klip ikut saat ekspor.",
                               size_hint_y=None, height=dp(22), font_size=sp(11), color=GRAY,
                               halign="left", padding=(dp(8), 0))
        self.status.bind(size=lambda w, s: setattr(w, "text_size", s))
        root.add_widget(self.status)

        self._load_last()
        Clock.schedule_once(lambda dt: self.refresh_all(), 0.1)
        if IS_ANDROID:
            try:
                from android.permissions import request_permissions, Permission  # type: ignore
                request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE])
            except Exception:
                pass
        return root

    def _on_keyboard(self, _win, key, *_args):
        """Tombol Back/Esc: tutup dialog yang terbuka dulu, baru keluar aplikasi."""
        if key == 27:
            for w in list(Window.children):
                if isinstance(w, ModalView):
                    w.dismiss()
                    return True
        return False

    def on_start(self):
        if not find_tool("ffmpeg"):
            self.alert("FFmpeg tidak ditemukan",
                       "KeCut butuh FFmpeg.\nLinux: sudo apt install ffmpeg\n"
                       "Windows/Android: sudah disertakan di paket rilis.")
        if self.selftest:
            Clock.schedule_once(self._selftest_step1, 1.0)

    def on_pause(self):
        self.save_now()
        return True

    def on_stop(self):
        self._play_gen += 1
        self.save_now()

    # ---------------- utilitas ----------------
    def say(self, msg):
        self.status.text = msg

    def alert(self, title, msg):
        box = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(8))
        lb = mk_label(msg, halign="left", valign="top")
        lb.bind(size=lambda w, s: setattr(w, "text_size", s))
        box.add_widget(lb)
        p = mk_popup(title, box, (0.9, 0.5))
        box.add_widget(mk_button("Tutup", p.dismiss, accent=True, size_hint_y=None, height=dp(44)))
        p.open()
        return p

    def ui(self, fn, *a):
        Clock.schedule_once(lambda dt: fn(*a), 0)

    def _load_last(self):
        try:
            if os.path.isfile(self.autosave_path):
                p = Project.load(self.autosave_path)
                if not p.missing_files():
                    self.project = p
        except Exception:
            pass

    def save_now(self, *_):
        try:
            os.makedirs(self.user_data_dir, exist_ok=True)
            self.project.save(self.autosave_path)
        except Exception:
            pass

    def changed(self):
        if self._save_ev:
            self._save_ev.cancel()
        self._save_ev = Clock.schedule_once(self.save_now, 1.5)
        self.refresh_all()

    def thumb_for(self, clip):
        key = (clip.path, round(clip.src_start, 2))
        if key in self._thumbs:
            return self._thumbs[key]
        if key not in self._thumb_loading:
            self._thumb_loading.add(key)

            def work():
                data = grab_thumb(clip)
                if data:
                    self.ui(self._set_thumb, key, data)
            threading.Thread(target=work, daemon=True).start()
        return None

    def _set_thumb(self, key, data):
        try:
            self._thumbs[key] = CoreImage(io.BytesIO(data), ext="jpg").texture
        except Exception:
            self._thumbs[key] = None
        self.timeline.redraw()

    # ---------------- refresh ----------------
    def refresh_timeline(self):
        self.timeline.fit_width(self.tl_scroll.width)
        self.timeline.redraw()

    def refresh_all(self):
        total = self.project.total_duration()
        self.playhead = min(self.playhead, total)
        if self.selected >= len(self.project.clips):
            self.selected = len(self.project.clips) - 1
        self._updating_slider = True
        self.seek_slider.max = max(total, 0.1)
        self.seek_slider.value = self.playhead
        self._updating_slider = False
        self.refresh_timeline()
        self._update_time_label()
        self.request_frame()

    def _update_time_label(self):
        self.time_lbl.text = "%s / %s" % (fmt_time(self.playhead), fmt_time(self.project.total_duration()))

    def request_frame(self, delay=0.08):
        if self._frame_ev:
            self._frame_ev.cancel()
        self._frame_ev = Clock.schedule_once(lambda dt: self._grab(), delay)

    def _grab(self):
        if self.playing:
            return
        self._visible_texts()
        loc = self.project.locate(self.playhead)
        if not loc:
            self.preview.set_frame(None)
            self.preview.set_texts([])
            return
        self._frame_gen += 1
        gen = self._frame_gen
        proj_snapshot = self.project

        def work():
            data = grab_frame(proj_snapshot, loc[0], loc[1])
            if data:
                self.ui(self._show_jpeg, data, gen)
        threading.Thread(target=work, daemon=True).start()

    def _show_jpeg(self, data, gen=None):
        if gen is not None and gen != self._frame_gen:
            return
        try:
            tex = CoreImage(io.BytesIO(data), ext="jpg", nocache=True).texture
        except Exception:
            return
        self.preview.set_frame(tex)
        Clock.schedule_once(lambda dt: self.preview.set_texts(self._visible_texts()), 0)

    def _visible_texts(self):
        return [t for t in self.project.texts if t.start <= self.playhead <= t.end]

    # ---------------- posisi & pemutaran ----------------
    def seek(self, t, from_slider=False):
        if self.playing:
            self.pause()
        t = min(max(t, 0.0), self.project.total_duration())
        self.playhead = t
        if not from_slider:
            self._updating_slider = True
            self.seek_slider.value = t
            self._updating_slider = False
        self._update_time_label()
        self.timeline.redraw()
        self._follow()
        self.request_frame()

    def _follow(self):
        view_w, cont_w = self.tl_scroll.width, self.timeline.width
        if cont_w <= view_w:
            return
        px = self.timeline.pad + self.playhead * self.timeline.pps
        left = self.tl_scroll.scroll_x * (cont_w - view_w)
        if px < left + dp(20) or px > left + view_w - dp(20):
            self.tl_scroll.scroll_x = min(max((px - view_w / 2.0) / (cont_w - view_w), 0.0), 1.0)

    def _on_slider(self, _w, v):
        if not self._updating_slider:
            self.seek(v, from_slider=True)

    def on_timeline_tap(self, t, in_clip_row):
        total = self.project.total_duration()
        if in_clip_row and t <= total and self.project.clips:
            self.selected = self.project.locate(t)[0]
        elif in_clip_row:
            self.selected = -1
        self.seek(t)

    def toggle_play(self):
        if self.playing:
            self.pause()
        else:
            self.play()

    def play(self):
        total = self.project.total_duration()
        if not self.project.clips:
            return
        if self.playhead >= total - 0.05:
            self.playhead = 0.0
        self.playing = True
        self.play_btn.text = "Jeda"
        self._play_gen += 1
        threading.Thread(target=self._play_loop, args=(self._play_gen, self.playhead, self.project),
                         daemon=True).start()

    def pause(self):
        self.playing = False
        self._play_gen += 1
        self.play_btn.text = "Putar"
        if self._stream:
            self._stream.close()
        self.request_frame(0.05)

    def _play_loop(self, gen, t0, proj):
        t = t0
        total = proj.total_duration()
        try:
            while gen == self._play_gen and t < total - 0.02:
                i, local = proj.locate(t)
                clip = proj.clips[i]
                cstart = proj.clip_start(i)
                stream = PreviewStream(proj, i, local)
                self._stream = stream
                wall0, k = time.time(), 0
                for jpg in stream.frames():
                    if gen != self._play_gen:
                        break
                    wait = wall0 + k / float(PREVIEW_FPS) - time.time()
                    if wait > 0:
                        time.sleep(wait)
                    self.ui(self._on_play_frame, jpg, cstart + local + k / float(PREVIEW_FPS), gen)
                    k += 1
                stream.close()
                t = cstart + clip.duration
        except Exception as e:  # noqa
            self.ui(self.say, "Pratinjau gagal: %s" % e)
        self.ui(self._on_play_done, gen)

    def _on_play_frame(self, jpg, t, gen):
        if gen != self._play_gen:
            return
        self.playhead = min(t, self.project.total_duration())
        self._show_jpeg(jpg)
        self._updating_slider = True
        self.seek_slider.value = self.playhead
        self._updating_slider = False
        self._update_time_label()
        self.timeline.redraw()
        self._follow()

    def _on_play_done(self, gen):
        if gen == self._play_gen:
            self.playing = False
            self.play_btn.text = "Putar"

    # ---------------- alat ----------------
    def need_clip(self):
        if not self.project.clips:
            self.say("Belum ada klip. Tekan Tambah dulu.")
            return None
        if not (0 <= self.selected < len(self.project.clips)):
            self.selected = self.project.locate(self.playhead)[0]
            self.timeline.redraw()
        return self.selected

    def tool_add(self):
        FilePicker(["video", "image"], self._add_files).open()

    def _add_files(self, paths):
        self.say("Membaca %d file..." % len(paths))

        def work():
            infos, errs = [], []
            for p in paths:
                try:
                    inf = M.probe(p)
                    if inf.kind == "audio":
                        errs.append("%s adalah audio (pakai menu Musik)" % os.path.basename(p))
                    else:
                        infos.append(inf)
                except Exception as e:
                    errs.append(str(e))
            self.ui(self._add_done, infos, errs)
        threading.Thread(target=work, daemon=True).start()

    def _add_done(self, infos, errs):
        for inf in infos:
            self.selected = self.project.add_clip(inf)
        self.say("%d klip ditambahkan." % len(infos) + ("  " + errs[0] if errs else ""))
        if infos:
            self.playhead = self.project.clip_start(self.selected)
        self.changed()

    def tool_split(self):
        if self.need_clip() is None:
            return
        if self.project.split_at(self.playhead):
            self.selected = self.project.locate(self.playhead + 0.01)[0]
            self.say("Klip dipotong di %s." % fmt_time(self.playhead))
            self.changed()
        else:
            self.say("Geser playhead ke tengah klip dulu (jangan terlalu dekat tepi).")

    def tool_delete(self):
        i = self.need_clip()
        if i is None:
            return
        self.project.delete(i)
        self.selected = min(i, len(self.project.clips) - 1)
        self.changed()

    def tool_dup(self):
        i = self.need_clip()
        if i is not None:
            self.project.duplicate(i)
            self.changed()

    def tool_move(self, d):
        i = self.need_clip()
        if i is not None:
            self.selected = self.project.move(i, d)
            self.changed()

    def tool_trim(self):
        i = self.need_clip()
        if i is None:
            return
        c = self.project.clips[i]
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        lim = c.src_duration if c.src_duration > 0 else c.src_end
        st = SliderRow("Mulai", 0, lim, c.src_start, 0.1, lambda v: "%.1f dtk" % v, lambda v: None)
        en = SliderRow("Selesai", 0, lim, c.src_end, 0.1, lambda v: "%.1f dtk" % v, lambda v: None)
        info = mk_label("", size_hint_y=None, height=dp(24), color=GRAY)

        def upd(*_):
            info.text = "Durasi hasil: %.1f dtk" % max(en.slider.value - st.slider.value, 0)
        st.slider.bind(value=upd)
        en.slider.bind(value=upd)
        upd()
        box.add_widget(st)
        box.add_widget(en)
        box.add_widget(info)
        p = mk_popup("Potong klip", box, (0.92, 0.5))

        def ok():
            self.project.set_trim(i, st.slider.value, en.slider.value)
            p.dismiss()
            self.changed()
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        row.add_widget(mk_button("Batal", p.dismiss))
        row.add_widget(mk_button("Terapkan", ok, accent=True))
        box.add_widget(row)
        p.open()

    def tool_effect(self):
        i = self.need_clip()
        if i is None:
            return
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        sv = ScrollView()
        grid = GridLayout(cols=3, spacing=dp(6), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        p = mk_popup("Efek (gratis, tanpa watermark)", box, (0.92, 0.8))

        def pick(eid):
            self.project.clips[i].effect = eid
            p.dismiss()
            self.changed()
        cur = self.project.clips[i].effect
        for eid, label, _ in EFFECTS:
            b = mk_button(label, partial(pick, eid), accent=(eid == cur), size_hint_y=None, height=dp(48))
            grid.add_widget(b)
        sv.add_widget(grid)
        box.add_widget(sv)
        fade = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        cb = CheckBox(active=self.project.clips[i].fade, size_hint_x=None, width=dp(40))
        cb.bind(active=lambda w, v: (setattr(self.project.clips[i], "fade", v), self.changed()))
        fade.add_widget(cb)
        fade.add_widget(mk_label("Transisi fade masuk/keluar", halign="left"))
        box.add_widget(fade)
        box.add_widget(mk_button("Tutup", p.dismiss, size_hint_y=None, height=dp(44)))
        p.open()

    def tool_speed(self):
        i = self.need_clip()
        if i is None:
            return
        c = self.project.clips[i]
        if c.kind == "image":
            self.say("Foto tidak punya kecepatan. Atur durasinya lewat Potong.")
            return
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        row = SliderRow("Kecepatan", 0.25, 4.0, c.speed, 0.25, lambda v: "%.2fx" % v, lambda v: None)
        box.add_widget(row)
        box.add_widget(Label())
        p = mk_popup("Kecepatan klip", box, (0.92, 0.36))

        def ok():
            self.project.set_speed(i, row.slider.value)
            p.dismiss()
            self.changed()
        r = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        r.add_widget(mk_button("Batal", p.dismiss))
        r.add_widget(mk_button("Terapkan", ok, accent=True))
        box.add_widget(r)
        p.open()

    def tool_volume(self):
        i = self.need_clip()
        if i is None:
            return
        c = self.project.clips[i]
        if c.kind == "image" or not c.has_audio:
            self.say("Klip ini tidak punya suara.")
            return
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        row = SliderRow("Volume klip", 0, 2.0, c.volume, 0.05, lambda v: "%d%%" % round(v * 100), lambda v: None)
        box.add_widget(row)
        box.add_widget(Label())
        p = mk_popup("Volume klip", box, (0.92, 0.36))

        def ok():
            c.volume = row.slider.value
            p.dismiss()
            self.changed()
        r = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        r.add_widget(mk_button("Batal", p.dismiss))
        r.add_widget(mk_button("Terapkan", ok, accent=True))
        box.add_widget(r)
        p.open()

    def tool_music(self):
        m = self.project.music
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        p = mk_popup("Musik latar", box, (0.92, 0.6))
        name = mk_label(os.path.basename(m.path) if m else "Belum ada musik", halign="left",
                        size_hint_y=None, height=dp(28))
        name.bind(size=lambda w, s: setattr(w, "text_size", s))
        box.add_widget(name)

        def choose():
            p.dismiss()
            FilePicker(["audio", "video"], self._set_music, multiselect=False).open()
        box.add_widget(mk_button("Pilih lagu / audio", choose, accent=True, size_hint_y=None, height=dp(46)))
        if m:
            box.add_widget(SliderRow("Volume musik", 0, 1.0, m.volume, 0.05, lambda v: "%d%%" % round(v * 100),
                                     lambda v: (setattr(m, "volume", v), self.save_now())))
            box.add_widget(SliderRow("Mulai dari detik", 0, max(m.duration - 1, 1), m.offset, 0.5,
                                     lambda v: "%.1f dtk" % v,
                                     lambda v: (setattr(m, "offset", v), self.save_now())))

            def rm():
                self.project.music = None
                p.dismiss()
                self.changed()
            box.add_widget(mk_button("Hapus musik", rm, size_hint_y=None, height=dp(44)))
        box.add_widget(Label())
        box.add_widget(mk_button("Selesai", lambda: (p.dismiss(), self.changed()), size_hint_y=None, height=dp(44)))
        p.open()

    def _set_music(self, paths):
        def work():
            try:
                inf = M.probe(paths[0])
                if not inf.has_audio:
                    self.ui(self.say, "File itu tidak punya suara.")
                    return
                self.ui(self._music_ready, inf)
            except Exception as e:
                self.ui(self.say, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _music_ready(self, inf):
        self.project.music = Music(inf.path, inf.duration, 0.6, 0.0)
        self.say("Musik dipasang (diulang otomatis jika lebih pendek dari video).")
        self.changed()

    def tool_text(self):
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        p = mk_popup("Teks", box, (0.94, 0.92))
        total = max(self.project.total_duration(), 1.0)
        ti = TextInput(hint_text="Ketik teks di sini", multiline=True, size_hint_y=None, height=dp(72),
                       background_color=PANEL2, foreground_color=TEXT, cursor_color=ACCENT)
        box.add_widget(ti)
        st = SliderRow("Muncul di", 0, total, min(self.playhead, total), 0.1, lambda v: "%.1f dtk" % v, lambda v: None)
        en = SliderRow("Hilang di", 0, total, min(self.playhead + 3, total), 0.1, lambda v: "%.1f dtk" % v, lambda v: None)
        sz = SliderRow("Ukuran", 24, 120, 56, 2, lambda v: "%d" % v, lambda v: None)
        box.add_widget(st)
        box.add_widget(en)
        box.add_widget(sz)
        sp_row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        pos_sp = Spinner(text="Bawah", values=[a for a, _ in TEXT_POS], background_normal="",
                         background_color=PANEL2, color=TEXT)
        col_sp = Spinner(text="Putih", values=[a for a, _ in TEXT_COLORS], background_normal="",
                         background_color=PANEL2, color=TEXT)
        sp_row.add_widget(pos_sp)
        sp_row.add_widget(col_sp)
        box.add_widget(sp_row)
        lst = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        lst.bind(minimum_height=lst.setter("height"))
        sv = ScrollView()
        sv.add_widget(lst)

        def fill_list():
            lst.clear_widgets()
            for k, it in enumerate(self.project.texts):
                r = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
                r.add_widget(mk_label("%s  (%.1f-%.1f)" % (it.text.replace("\n", " ")[:22], it.start, it.end),
                                      halign="left"))
                r.add_widget(mk_button("Hapus", partial(rm, k), size_hint_x=None, width=dp(64)))
                lst.add_widget(r)

        def rm(k):
            self.project.remove_text(k)
            fill_list()
            self.changed()

        def add():
            txt = ti.text.strip()
            if not txt:
                return
            pos = dict(TEXT_POS)[pos_sp.text]
            col = dict(TEXT_COLORS)[col_sp.text]
            s, e = st.slider.value, max(en.slider.value, st.slider.value + 0.3)
            self.project.add_text(TextItem(txt, s, e, pos, col, int(sz.slider.value)))
            ti.text = ""
            fill_list()
            self.changed()
        box.add_widget(mk_button("Tambah teks", add, accent=True, size_hint_y=None, height=dp(44)))
        box.add_widget(sv)
        fill_list()
        box.add_widget(mk_button("Tutup", p.dismiss, size_hint_y=None, height=dp(44)))
        p.open()

    # ---------------- proyek baru & ekspor ----------------
    def new_project(self):
        self.pause()
        self.project = Project()
        self.selected = -1
        self.playhead = 0.0
        self.changed()
        self.say("Proyek baru.")

    def open_export(self):
        if not self.project.clips:
            self.say("Belum ada klip untuk diekspor.")
            return
        self.pause()
        pr = self.project
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        p = mk_popup("Ekspor video (MP4, tanpa watermark)", box, (0.94, 0.78))
        r1 = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        ratio = Spinner(text=pr.ratio, values=list(RATIOS.keys()), background_normal="", background_color=PANEL2, color=TEXT)
        res = Spinner(text="%dp" % pr.resolution, values=["%dp" % r for r in RESOLUTIONS],
                      background_normal="", background_color=PANEL2, color=TEXT)
        r1.add_widget(mk_label("Rasio"))
        r1.add_widget(ratio)
        r1.add_widget(mk_label("Kualitas"))
        r1.add_widget(res)
        box.add_widget(r1)
        r2 = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        fill = CheckBox(active=pr.fill, size_hint_x=None, width=dp(40))
        r2.add_widget(fill)
        r2.add_widget(mk_label("Isi penuh layar (potong tepi, tanpa bar hitam)", halign="left"))
        box.add_widget(r2)
        name = TextInput(text=datetime.now().strftime("KeCut_%Y%m%d_%H%M%S"), multiline=False,
                         size_hint_y=None, height=dp(42), background_color=PANEL2,
                         foreground_color=TEXT, cursor_color=ACCENT)
        box.add_widget(mk_label("Nama file (.mp4) di: %s" % output_dir(), halign="left",
                                size_hint_y=None, height=dp(34), font_size=sp(11), color=GRAY))
        box.add_widget(name)
        bar = ProgressBar(max=1, value=0, size_hint_y=None, height=dp(14))
        msg = mk_label("", size_hint_y=None, height=dp(60), halign="left", valign="top", font_size=sp(12))
        msg.bind(size=lambda w, s: setattr(w, "text_size", s))
        box.add_widget(bar)
        box.add_widget(msg)
        box.add_widget(Label())
        cancel_ev = threading.Event()
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        b_close = mk_button("Tutup", lambda: (cancel_ev.set(), p.dismiss()))
        b_go = mk_button("Mulai ekspor", None, accent=True)
        row.add_widget(b_close)
        row.add_widget(b_go)
        box.add_widget(row)

        def go():
            pr.ratio, pr.resolution, pr.fill = ratio.text, int(res.text[:-1]), fill.active
            fn = "".join(ch for ch in name.text.strip() if ch not in '\\/:*?"<>|') or "KeCut"
            out = os.path.join(output_dir(), fn + ".mp4")
            b_go.disabled = True
            cancel_ev.clear()
            msg.text = "Mengekspor..."
            self.run_export(out, bar, msg, b_go, cancel_ev)
        b_go.bind(on_release=lambda *_: go())
        p.open()

    def run_export(self, out, bar=None, msg=None, btn=None, cancel=None, on_done=None):
        pr = self.project
        W, H = pr.output_size()
        pngs = []
        try:
            for k, t in enumerate(pr.texts):
                pth = os.path.join(tempfile.gettempdir(), "kecut_text_%d_%d.png" % (os.getpid(), k))
                pngs.append(render_text_png(t, W, H, pth))
        except Exception as e:
            pngs = []
            self.say("Teks gagal dirender: %s" % e)
        cancel = cancel or threading.Event()

        def work():
            err = None
            try:
                export(pr, out, pngs, progress=lambda f: self.ui(self._prog, bar, msg, f), cancel=cancel,
                       threads=2)
            except ExportError as e:
                err = str(e)
            except Exception as e:
                err = "Kesalahan: %s" % e
            finally:
                for x in pngs:
                    try:
                        os.remove(x)
                    except OSError:
                        pass
            self.ui(self._export_done, out, err, msg, btn, on_done)
        threading.Thread(target=work, daemon=True).start()

    def _prog(self, bar, msg, f):
        if bar is not None:
            bar.value = f
        if msg is not None:
            msg.text = "Mengekspor... %d%%" % int(f * 100)

    def _export_done(self, out, err, msg, btn, on_done):
        if btn is not None:
            btn.disabled = False
        if err:
            if msg is not None:
                msg.text = err
            self.say("Ekspor gagal.")
        else:
            if msg is not None:
                msg.text = "Selesai! Tersimpan di:\n%s" % out
            self.say("Ekspor selesai: %s" % out)
            self._scan_media(out)
        if on_done:
            on_done(out, err)

    def _scan_media(self, path):
        if not IS_ANDROID:
            return
        try:
            from jnius import autoclass  # type: ignore
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            autoclass("android.media.MediaScannerConnection").scanFile(act, [path], None, None)
        except Exception:
            pass

    # ---------------- selftest (dipakai CI) ----------------
    def _selftest_step1(self, dt):
        try:
            tmp = tempfile.mkdtemp(prefix="kecut_self_")
            ff = find_tool("ffmpeg")
            v = os.path.join(tmp, "a.mp4")
            mus = os.path.join(tmp, "m.wav")
            subprocess.check_call([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x240:r=25:d=3",
                                   "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:v", "libx264",
                                   "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", v])
            subprocess.check_call([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=2", mus])
            self.project = Project(ratio="9:16", resolution=240)
            self._add_done([M.probe(v)], [])
            self.project.clips[0].effect = "sepia"
            self.project.split_at(1.5)
            self.project.add_text(TextItem("Halo KeCut", 0.5, 2.5, "bottom", "#FFD60A", 64))
            self.project.music = Music(mus, 2.0, 0.5, 0.0)
            self.selected = 0
            self.playhead = 1.0
            self.changed()
            self._selftest_tmp = tmp
            Clock.schedule_once(self._selftest_step2, 2.5)
        except Exception as e:
            self._selftest_fail("step1: %r" % (e,))

    def _selftest_step2(self, dt):
        try:
            shot = os.environ.get("KECUT_SELFTEST_SHOT") or os.path.join(self._selftest_tmp, "shot.png")
            Window.screenshot(name=shot)
            print("SELFTEST screenshot:", shot)
            out = os.path.join(self._selftest_tmp, "out.mp4")
            self.run_export(out, on_done=self._selftest_step3)
        except Exception as e:
            self._selftest_fail("step2: %r" % (e,))

    def _selftest_step3(self, out, err):
        if err or not os.path.isfile(out) or os.path.getsize(out) < 1000:
            self._selftest_fail("export: %s" % err)
            return
        print("SELFTEST OK export=%s bytes=%d" % (out, os.path.getsize(out)))
        self.selftest_ok = True
        self.stop()

    def _selftest_fail(self, why):
        print("SELFTEST FAIL:", why)
        self.selftest_ok = False
        self.stop()
