import math
import os
import struct
import time
import wave

from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.switch import Switch
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex as hx, platform

BG, CARD, INK, MUTED = "#F5F3EE", "#FFFFFF", "#292D2A", "#92958E"
SAGE, PALE, LAVENDER = "#829B83", "#E8EDE5", "#EAE6F2"
SKY, VIOLET = "#7FA8C9", "#9D8CC4"

SESSIONS = [("Study 30", 30, SAGE), ("Break 5", 5, SKY), ("Meditate 10", 10, VIOLET)]
BREATH_S = 4
EYE_S = 20 * 60

if platform not in ("android", "ios"):
    Window.size = (360, 700)  # desktop preview only


def fmt(sec):
    sec = max(0, int(sec + 0.999))
    return f"{sec // 60:02}:{sec % 60:02}"


def make_chime(path):
    rate = 22050
    frames = bytearray()
    for freq, ms in ((520, 90), (660, 120)):
        n = int(rate * ms / 1000)
        for i in range(n):
            env = min(1, i / 200, (n - i) / 400)
            frames += struct.pack("<h", int(9000 * env * math.sin(2 * math.pi * freq * i / rate)))
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def lbl(text, size=12, color=INK, bold=False, **kw):
    return Label(text=text, font_size=sp(size), color=hx(color), bold=bold, **kw)


class Card(BoxLayout):
    def __init__(self, color, **kw):
        super().__init__(orientation="vertical", padding=dp(12), spacing=dp(6), **kw)
        with self.canvas.before:
            Color(*hx(color))
            self._r = RoundedRectangle(radius=[dp(22)])
        self.bind(pos=self._u, size=self._u)

    def _u(self, *a):
        self._r.pos, self._r.size = self.pos, self.size


class Pill(Button):
    def __init__(self, bg=PALE, fg=INK, **kw):
        super().__init__(background_normal="", background_down="",
                         background_color=(0, 0, 0, 0), color=hx(fg),
                         bold=True, font_size=sp(13), **kw)
        self.bg = hx(bg)
        with self.canvas.before:
            self._c = Color(*self.bg)
            self._r = RoundedRectangle()
        self.bind(pos=self._u, size=self._u, state=self._s)

    def _u(self, *a):
        self._r.pos, self._r.size = self.pos, self.size
        self._r.radius = [self.height / 2]

    def _s(self, *a):
        self._c.rgba = [v * 0.93 for v in self.bg[:3]] + [1] if self.state == "down" else self.bg

    def style(self, bg, fg):
        self.bg = hx(bg)
        self._c.rgba = self.bg
        self.color = hx(fg)


class Ring(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.progress, self.col = 0.0, hx(SAGE)
        self.bind(pos=self.draw, size=self.draw)

    def set(self, progress, col):
        self.progress, self.col = progress, hx(col)
        self.draw()

    def draw(self, *a):
        self.canvas.clear()
        cx, cy = self.center
        r = min(self.size) / 2 - dp(8)
        with self.canvas:
            Color(*hx(PALE))
            Line(circle=(cx, cy, r), width=dp(5))
            if self.progress > 0.001:
                Color(*self.col)
                Line(circle=(cx, cy, r, 0, 360 * min(self.progress, 0.999)),
                     width=dp(5), cap="round")


class Orb(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.s = 0.0
        self.bind(pos=self.draw, size=self.draw)

    def set(self, s):
        self.s = s
        self.draw()

    def draw(self, *a):
        self.canvas.clear()
        cx, cy = self.center
        k = min(self.size) / 2 / 56
        r = 14 + 26 * self.s
        with self.canvas:
            for extra, col in ((16, "#E0DAEE"), (8, "#D1C9E6"), (0, VIOLET)):
                rr = (r + extra) * k
                Color(*hx(col))
                Ellipse(pos=(cx - rr, cy - rr), size=(2 * rr, 2 * rr))


class FocusApp(App):
    def build(self):
        self.title = "Focus & Wellness"
        self.total, self.remaining = 1800, 1800.0
        self.end_time = None
        self.running = False
        self.timer_ev = None
        self.accent, self.active = SAGE, 0

        self.breathing = False
        self.breath_ev = self.anim_ev = self.eye_ev = None
        self.phase, self.phase_start = "IN", 0.0
        self.sound_on = True

        path = os.path.join(self.user_data_dir, "chime.wav")
        try:
            make_chime(path)
            self.snd = SoundLoader.load(path)
        except Exception:
            self.snd = None

        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        with root.canvas.before:
            Color(*hx(BG))
            self._bg = Rectangle()
        root.bind(pos=lambda *a: setattr(self._bg, "pos", root.pos),
                  size=lambda *a: setattr(self._bg, "size", root.size))

        # header
        head = BoxLayout(size_hint_y=None, height=dp(36))
        title = lbl("Focus & Wellness", 20, INK, True, halign="left")
        title.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.sound_btn = Button(text="Sound: On", size_hint_x=None, width=dp(100),
                                background_normal="", background_color=(0, 0, 0, 0),
                                color=hx(MUTED), font_size=sp(12), on_release=self.toggle_sound)
        head.add_widget(title)
        head.add_widget(self.sound_btn)
        root.add_widget(head)

        # timer card
        t = Card(CARD, size_hint_y=0.52)
        ringbox = FloatLayout(size_hint_y=0.55)
        self.ring = Ring(size_hint=(1, 1))
        self.clock = lbl("30:00", 40, INK, True, pos_hint={"center_x": .5, "center_y": .56})
        self.mode = lbl("STUDY 30", 10, MUTED, True, pos_hint={"center_x": .5, "center_y": .30})
        for w in (self.ring, self.clock, self.mode):
            ringbox.add_widget(w)
        t.add_widget(ringbox)
        self.status = lbl("A little progress is enough.", 11, MUTED, size_hint_y=None, height=dp(20))
        t.add_widget(self.status)

        row = BoxLayout(spacing=dp(6), size_hint_y=None, height=dp(40))
        self.pills = []
        for i, (name, mins, col) in enumerate(SESSIONS):
            p = Pill(text=name)
            p.bind(on_release=lambda w, i=i: self.start(i))
            self.pills.append(p)
            row.add_widget(p)
        t.add_widget(row)
        self.style_pills()

        ctr = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(40),
                        padding=[dp(40), 0])
        self.pause_btn = Pill(text="Pause", on_release=lambda w: self.toggle_pause())
        ctr.add_widget(self.pause_btn)
        ctr.add_widget(Pill(text="Reset", on_release=lambda w: self.reset()))
        t.add_widget(ctr)
        root.add_widget(t)

        # breathing card
        b = Card(LAVENDER, size_hint_y=0.38)
        b.add_widget(lbl("MINDFUL BREATHING", 10, MUTED, True, size_hint_y=None, height=dp(18)))
        self.orb = Orb()
        b.add_widget(self.orb)
        self.breath_txt = lbl("Ready", 17, INK, True, size_hint_y=None, height=dp(26))
        b.add_widget(self.breath_txt)
        b.add_widget(lbl("4 seconds in · 4 seconds out", 10, MUTED, size_hint_y=None, height=dp(16)))
        br = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(40), padding=[dp(40), 0])
        br.add_widget(Pill(VIOLET, "#FFFFFF", text="Start", on_release=lambda w: self.start_breathing()))
        br.add_widget(Pill(CARD, INK, text="Stop", on_release=lambda w: self.stop_breathing()))
        b.add_widget(br)
        root.add_widget(b)

        # eye reminder
        eye = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(8))
        self.eye_sw = Switch(size_hint_x=None, width=dp(80))
        self.eye_sw.bind(active=self.toggle_eye)
        txt = lbl("Rest my eyes every 20 min", 12, MUTED, halign="left")
        txt.bind(size=lambda w, s: setattr(w, "text_size", s))
        eye.add_widget(self.eye_sw)
        eye.add_widget(txt)
        root.add_widget(eye)
        root.add_widget(lbl("Your health comes before productivity.", 11, MUTED,
                            size_hint_y=None, height=dp(18)))

        self.refresh()
        return root

    # ---------- sound ----------
    def toggle_sound(self, *a):
        self.sound_on = not self.sound_on
        self.sound_btn.text = "Sound: On" if self.sound_on else "Sound: Off"

    def chime(self):
        if self.sound_on and self.snd:
            self.snd.stop()
            self.snd.play()

    # ---------- timer ----------
    def style_pills(self):
        for i, p in enumerate(self.pills):
            on = i == self.active
            p.style(SESSIONS[i][2] if on else PALE, "#FFFFFF" if on else INK)

    def refresh(self):
        self.clock.text = fmt(self.remaining)
        done = 1 - (self.remaining / self.total if self.total else 0)
        self.ring.set(done, self.accent)

    def cancel_timer(self):
        if self.timer_ev:
            self.timer_ev.cancel()
            self.timer_ev = None

    def start(self, i):
        name, mins, col = SESSIONS[i]
        self.cancel_timer()
        self.active, self.accent = i, col
        self.total, self.remaining = mins * 60, float(mins * 60)
        self.mode.text = name.upper()
        self.status.text = "In progress"
        self.style_pills()
        self.resume()

    def resume(self):
        if self.remaining <= 0:
            return
        self.running = True
        self.end_time = time.monotonic() + self.remaining
        self.pause_btn.text = "Pause"
        self.cancel_timer()
        self.timer_ev = Clock.schedule_interval(self.tick, 0.2)

    def tick(self, dt):
        self.remaining = max(0.0, self.end_time - time.monotonic())
        self.refresh()
        if self.remaining <= 0:
            self.running = False
            self.cancel_timer()
            self.chime()
            self.status.text = "Session complete. Take a breath."

    def toggle_pause(self):
        if self.running:
            self.running = False
            self.cancel_timer()
            self.status.text = "Paused"
            self.pause_btn.text = "Resume"
        elif self.remaining > 0:
            self.status.text = "In progress"
            self.resume()

    def reset(self):
        self.running = False
        self.cancel_timer()
        self.remaining = float(self.total)
        self.pause_btn.text = "Pause"
        self.status.text = "Ready when you are."
        self.refresh()

    # ---------- breathing ----------
    def animate(self, dt):
        p = min(1.0, (time.monotonic() - self.phase_start) / BREATH_S)
        p = p * p * (3 - 2 * p)
        self.orb.set(p if self.phase == "IN" else 1 - p)

    def breath_tick(self, dt=None):
        self.phase = "OUT" if self.phase == "IN" else "IN"
        self.breath_txt.text = "Breathe in" if self.phase == "IN" else "Breathe out"
        self.phase_start = time.monotonic()
        self.chime()

    def start_breathing(self):
        if self.breathing:
            return
        self.breathing = True
        self.phase = "OUT"
        self.breath_tick()
        self.breath_ev = Clock.schedule_interval(self.breath_tick, BREATH_S)
        self.anim_ev = Clock.schedule_interval(self.animate, 1 / 30)

    def stop_breathing(self):
        self.breathing = False
        for ev in (self.breath_ev, self.anim_ev):
            if ev:
                ev.cancel()
        self.breath_ev = self.anim_ev = None
        self.orb.set(0)
        self.breath_txt.text = "Ready"

    # ---------- eye reminder ----------
    def toggle_eye(self, sw, active):
        if self.eye_ev:
            self.eye_ev.cancel()
            self.eye_ev = None
        if active:
            self.status.text = "Eye-rest reminder enabled."
            self.eye_ev = Clock.schedule_interval(self.eye_reminder, EYE_S)
        else:
            self.status.text = "Eye-rest reminder disabled."

    def eye_reminder(self, dt):
        self.chime()
        self.status.text = "Rest your eyes for 20 seconds."

    # ---------- lifecycle ----------
    def on_pause(self):
        return True  # keep app alive in background (Android)

    def on_resume(self):
        pass


if __name__ == "__main__":
    FocusApp().run()
