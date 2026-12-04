from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Line, Ellipse, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.switch import Switch
from kivy.uix.widget import Widget
from kivy.uix.scrollview import ScrollView
from kivy.core.audio import SoundLoader
from kivy.metrics import dp
from kivy.utils import platform
import math
import os
import struct
import time
import wave


# Focus & Wellness — responsive Kivy/Android implementation.
SESSIONS = [
    ("Study 30", 30, (0.32, 0.48, 0.34, 1)),
    ("Break 5", 5, (0.34, 0.53, 0.68, 1)),
    ("Meditate 10", 10, (0.48, 0.40, 0.62, 1)),
]
BG = (0.96, 0.95, 0.92, 1)
CARD = (1, 1, 1, 1)
INK = (0.16, 0.18, 0.17, 1)
MUTED = (0.55, 0.57, 0.54, 1)
PALE = (0.91, 0.93, 0.90, 1)
LAVENDER = (0.92, 0.90, 0.96, 1)
VIOLET = (0.48, 0.40, 0.62, 1)
BREATH_SECONDS = 4
EYE_SECONDS = 20 * 60


class Panel(BoxLayout):
    """Rounded card background that follows its widget size."""
    def __init__(self, color=CARD, radius=dp(20), **kwargs):
        super().__init__(**kwargs)
        self.panel_color = color
        self.radius = radius
        with self.canvas.before:
            Color(*self.panel_color)
            self.shape = RoundedRectangle(pos=self.pos, size=self.size,
                                          radius=[self.radius])
        self.bind(pos=self._update_shape, size=self._update_shape)

    def _update_shape(self, *_):
        self.shape.pos = self.pos
        self.shape.size = self.size


class Ring(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.progress = 0
        with self.canvas:
            Color(*PALE)
            self.bg = Line(circle=(0, 0, dp(78), 0, 360), width=dp(10))
            self.arc_color = Color(*SESSIONS[0][2])
            self.arc = Line(circle=(0, 0, dp(78), 90, 90), width=dp(10))
        self.bind(pos=self.redraw, size=self.redraw)

    def redraw(self, *_):
        cx, cy = self.center
        radius = min(dp(78), self.width * 0.34, self.height * 0.42)
        self.bg.circle = (cx, cy, radius, 0, 360)
        self.arc.circle = (cx, cy, radius, 90, 90 - 359.9 * self.progress)

    def set_progress(self, value):
        self.progress = max(0, min(1, value))
        self.redraw()

    def set_accent(self, color):
        self.arc_color.rgba = color
        self.redraw()


class BreathingOrb(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.amount = 0
        self.bind(pos=self.draw, size=self.draw)

    def draw(self, *_):
        self.canvas.clear()
        cx, cy = self.center
        max_r = min(dp(40), self.height * 0.34, self.width * 0.18)
        r = dp(14) + max(0, max_r - dp(14)) * self.amount
        with self.canvas:
            Color(0.88, 0.85, 0.93, 0.55)
            Ellipse(pos=(cx-r-dp(15), cy-r-dp(15)),
                    size=(2*(r+dp(15)), 2*(r+dp(15))))
            Color(0.82, 0.79, 0.90, 0.75)
            Ellipse(pos=(cx-r-dp(8), cy-r-dp(8)),
                    size=(2*(r+dp(8)), 2*(r+dp(8))))
            Color(0.62, 0.55, 0.77)
            Ellipse(pos=(cx-r, cy-r), size=(2*r, 2*r))

    def set_amount(self, value):
        self.amount = max(0, min(1, value))
        self.draw()


class FocusWellness(App):
    def build(self):
        self.title = "Focus & Wellness"
        self.remaining = 1800.0
        self.total = 1800.0
        self.running = False
        self.active = 0
        self.end_time = 0
        self.breathing = False
        self.breath_phase = 0
        self.breath_phase_start = time.monotonic()
        self.sound_on = True
        self.chime_sound = None
        self.eye_on = False
        self.timer_event = self.breath_event = self.breath_anim = self.eye_event = None

        self._prepare_chime()

        # Scrollable content prevents controls being clipped on smaller phones.
        self.root_layout = BoxLayout(orientation="vertical", size_hint_y=None,
                                     padding=[dp(16), dp(10)], spacing=dp(10))
        self.root_layout.bind(minimum_height=self.root_layout.setter("height"))
        self.root_layout.bind(size=self._adapt_layout)

        top = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        title = Label(text="Focus & Wellness", font_size="20sp", bold=True,
                      color=INK, halign="left", valign="middle")
        title.bind(size=lambda w, s: setattr(w, "text_size", s))
        top.add_widget(title)
        self.sound_btn = self._button("♪ Sound on", PALE, INK, width=dp(104))
        self.sound_btn.bind(on_release=lambda *_: self.toggle_sound())
        top.add_widget(self.sound_btn)
        self.root_layout.add_widget(top)

        self.timer_card = Panel(orientation="vertical", padding=[dp(14), dp(12)],
                                spacing=dp(5), size_hint_y=None, height=dp(385))
        self.timer_card.add_widget(Widget(size_hint_y=None, height=dp(2)))
        self.ring = Ring(size_hint_y=None, height=dp(150))
        self.timer_card.add_widget(self.ring)
        self.clock = Label(text="30:00", font_size="38sp", bold=True,
                           color=INK, size_hint_y=None, height=dp(52))
        self.timer_card.add_widget(self.clock)
        self.mode = Label(text="STUDY 30", font_size="11sp", bold=True,
                          color=MUTED, size_hint_y=None, height=dp(22))
        self.timer_card.add_widget(self.mode)
        self.status = Label(text="A little progress is enough.", font_size="11sp",
                            color=MUTED, size_hint_y=None, height=dp(24))
        self.timer_card.add_widget(self.status)

        pills = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(7))
        self.session_buttons = []
        for i, (name, mins, accent) in enumerate(SESSIONS):
            b = self._button(name, PALE, INK)
            b.bind(on_release=lambda _, i=i: self.start(i))
            pills.add_widget(b)
            self.session_buttons.append(b)
        self.timer_card.add_widget(pills)

        controls = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(10))
        self.pause_btn = self._button("Pause", PALE, INK)
        self.pause_btn.bind(on_release=lambda *_: self.toggle_pause())
        reset = self._button("Reset", PALE, INK)
        reset.bind(on_release=lambda *_: self.reset())
        controls.add_widget(self.pause_btn)
        controls.add_widget(reset)
        self.timer_card.add_widget(controls)
        self.root_layout.add_widget(self.timer_card)

        breath = Panel(orientation="vertical", color=LAVENDER,
                       padding=[dp(14), dp(10)], spacing=dp(4),
                       size_hint_y=None, height=dp(270))
        breath.add_widget(Label(text="MINDFUL BREATHING", font_size="11sp",
                                bold=True, color=MUTED,
                                size_hint_y=None, height=dp(24)))
        self.orb = BreathingOrb(size_hint_y=None, height=dp(100))
        breath.add_widget(self.orb)
        self.breath_txt = Label(text="Ready", font_size="17sp", bold=True,
                                color=INK, size_hint_y=None, height=dp(28))
        breath.add_widget(self.breath_txt)
        breath.add_widget(Label(text="4 seconds in · 4 seconds out", font_size="11sp",
                                color=MUTED, size_hint_y=None, height=dp(22)))
        bb = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(10))
        startb = self._button("Start", VIOLET, (1, 1, 1, 1))
        startb.bind(on_release=lambda *_: self.start_breathing())
        stopb = self._button("Stop", CARD, INK)
        stopb.bind(on_release=lambda *_: self.stop_breathing())
        bb.add_widget(startb)
        bb.add_widget(stopb)
        breath.add_widget(bb)

        eye = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        self.eye_switch = Switch(active=False, size_hint_x=None, width=dp(54))
        self.eye_switch.bind(active=self.eye_changed)
        eye.add_widget(self.eye_switch)
        eye_label = Label(text="Remind me to rest my eyes every 20 min",
                          font_size="11sp", color=MUTED, halign="left",
                          valign="middle")
        eye_label.bind(size=lambda w, s: setattr(w, "text_size", s))
        eye.add_widget(eye_label)
        breath.add_widget(eye)
        breath.add_widget(Label(text="Your health comes before productivity.",
                                font_size="11sp", color=MUTED,
                                size_hint_y=None, height=dp(20)))
        self.root_layout.add_widget(breath)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(3), scroll_type=["bars", "content"])
        scroll.add_widget(self.root_layout)
        self.refresh()
        self._style_sessions()
        return scroll

    def _adapt_layout(self, *_):
        # Keep the cards readable while allowing them to use the available width.
        if hasattr(self, "ring"):
            self.ring.width = self.root_layout.width - dp(30)

    def _button(self, text, bg, fg, width=None):
        b = Button(text=text, background_normal="", background_down="",
                   background_color=bg, color=fg, font_size="12sp",
                   bold=True, size_hint_x=1)
        if width is not None:
            b.size_hint_x = None
            b.width = width
        return b

    def _prepare_chime(self):
        """Create a tiny two-tone WAV in app storage, then load it with Kivy audio."""
        try:
            path = os.path.join(self.user_data_dir, "focus_chime.wav")
            sample_rate = 22050
            duration = 0.32
            with wave.open(path, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(sample_rate)
                samples = []
                for n in range(int(sample_rate * duration)):
                    t = n / sample_rate
                    freq = 523.25 if t < duration / 2 else 659.25
                    fade = min(1.0, n / 500, (sample_rate * duration - n) / 1200)
                    value = int(5000 * max(0, fade) * math.sin(2 * math.pi * freq * t))
                    samples.append(struct.pack("<h", value))
                wav.writeframes(b"".join(samples))
            self.chime_sound = SoundLoader.load(path)
        except Exception:
            self.chime_sound = None

    def fmt(self, sec):
        sec = max(0, int(sec + 0.999))
        return f"{sec // 60:02}:{sec % 60:02}"

    def refresh(self, *_):
        self.clock.text = self.fmt(self.remaining)
        self.ring.set_progress(1 - self.remaining / self.total if self.total else 0)

    def _style_sessions(self):
        for i, button in enumerate(self.session_buttons):
            active = i == self.active
            button.background_color = SESSIONS[i][2] if active else PALE
            button.color = (1, 1, 1, 1) if active else INK
        self.ring.set_accent(SESSIONS[self.active][2])

    def start(self, i):
        self.active = i
        name, mins, _ = SESSIONS[i]
        self.total = mins * 60
        self.remaining = float(self.total)
        self.mode.text = name.upper()
        self.status.text = "In progress"
        self._style_sessions()
        self.refresh()
        self.resume()

    def resume(self):
        if self.remaining <= 0:
            return
        self.running = True
        self.end_time = time.monotonic() + self.remaining
        self.pause_btn.text = "Pause"
        if self.timer_event:
            self.timer_event.cancel()
        self.timer_event = Clock.schedule_interval(self.tick, 0.2)

    def tick(self, *_):
        if not self.running:
            return
        self.remaining = max(0, self.end_time - time.monotonic())
        self.refresh()
        if self.remaining <= 0:
            self.running = False
            self.status.text = "Session complete. Take a breath."
            self.chime()
            if self.timer_event:
                self.timer_event.cancel()
                self.timer_event = None

    def toggle_pause(self):
        if self.running:
            self.running = False
            if self.timer_event:
                self.timer_event.cancel()
                self.timer_event = None
            self.status.text = "Paused"
            self.pause_btn.text = "Resume"
        elif self.remaining > 0:
            self.status.text = "In progress"
            self.resume()

    def reset(self):
        self.running = False
        if self.timer_event:
            self.timer_event.cancel()
            self.timer_event = None
        self.remaining = float(self.total)
        self.pause_btn.text = "Pause"
        self.status.text = "Ready when you are."
        self.refresh()

    def toggle_sound(self):
        self.sound_on = not self.sound_on
        self.sound_btn.text = "♪ Sound on" if self.sound_on else "♪ Sound off"

    def chime(self):
        if not self.sound_on or not self.chime_sound:
            return
        try:
            self.chime_sound.stop()
            self.chime_sound.play()
        except Exception:
            pass

    def start_breathing(self):
        if self.breathing:
            return
        self.breathing = True
        self.breath_phase = 0
        self.breath_phase_start = time.monotonic()
        self.breath_txt.text = "Breathe in"
        self.breath_event = Clock.schedule_interval(self.breath_tick, BREATH_SECONDS)
        self.breath_anim = Clock.schedule_interval(self.animate_breath, 1 / 30)

    def animate_breath(self, *_):
        if not self.breathing:
            return
        elapsed = (time.monotonic() - self.breath_phase_start) / BREATH_SECONDS
        p = min(1.0, max(0.0, elapsed))
        p = p * p * (3 - 2 * p)
        self.orb.set_amount(p if self.breath_phase == 0 else 1 - p)

    def breath_tick(self, *_):
        if not self.breathing:
            return
        self.breath_phase = 1 - self.breath_phase
        self.breath_phase_start = time.monotonic()
        self.breath_txt.text = "Breathe in" if self.breath_phase == 0 else "Breathe out"
        self.chime()

    def stop_breathing(self):
        self.breathing = False
        if self.breath_event:
            self.breath_event.cancel()
            self.breath_event = None
        if self.breath_anim:
            self.breath_anim.cancel()
            self.breath_anim = None
        self.orb.set_amount(0)
        self.breath_txt.text = "Ready"

    def eye_changed(self, _, active):
        self.eye_on = active
        if self.eye_event:
            self.eye_event.cancel()
            self.eye_event = None
        if active:
            self.status.text = "Eye-rest reminder enabled."
            self.eye_event = Clock.schedule_once(self.eye_reminder, EYE_SECONDS)
        else:
            self.status.text = "Eye-rest reminder disabled."

    def eye_reminder(self, *_):
        if not self.eye_on:
            return
        self.status.text = "Rest your eyes for 20 seconds."
        self.chime()
        self.eye_event = Clock.schedule_once(self.eye_reminder, EYE_SECONDS)

    def on_stop(self):
        for event_name in ("timer_event", "breath_event", "breath_anim", "eye_event"):
            event = getattr(self, event_name, None)
            if event:
                event.cancel()
                setattr(self, event_name, None)
        if self.chime_sound:
            self.chime_sound.stop()


if __name__ == "__main__":
    FocusWellness().run()
