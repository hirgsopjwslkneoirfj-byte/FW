from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Line, Ellipse, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.switch import Switch
from kivy.uix.widget import Widget
from kivy.core.audio import SoundLoader
from kivy.metrics import dp
import math
import time


SESSIONS = [
    ("Study 30", 30),
    ("Break 5", 5),
    ("Meditate 10", 10),
]
BREATH_SECONDS = 4
EYE_SECONDS = 20 * 60


class Ring(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.progress = 0
        with self.canvas:
            Color(0.91, 0.93, 0.90)
            self.bg = Line(circle=(0, 0, dp(80), 0, 360), width=dp(10))
            Color(0.51, 0.61, 0.51)
            self.arc = Line(circle=(0, 0, dp(80), 90, 90), width=dp(10))
        self.bind(pos=self.redraw, size=self.redraw)

    def redraw(self, *_):
        cx, cy = self.center
        self.bg.circle = (cx, cy, dp(80), 0, 360)
        self.arc.circle = (cx, cy, dp(80), 90, 90 - 359.9 * self.progress)

    def set_progress(self, value):
        self.progress = max(0, min(1, value))
        self.redraw()


class BreathingOrb(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.amount = 0
        self.bind(pos=self.draw, size=self.draw)

    def draw(self, *_):
        self.canvas.clear()
        cx, cy = self.center
        r = dp(14 + 26 * self.amount)
        with self.canvas:
            Color(0.88, 0.85, 0.93, 0.55)
            Ellipse(pos=(cx-r-dp(16), cy-r-dp(16)),
                    size=(2*(r+dp(16)), 2*(r+dp(16))))
            Color(0.82, 0.79, 0.90, 0.75)
            Ellipse(pos=(cx-r-dp(8), cy-r-dp(8)),
                    size=(2*(r+dp(8)), 2*(r+dp(8))))
            Color(0.62, 0.55, 0.77)
            Ellipse(pos=(cx-r, cy-r), size=(2*r, 2*r))

    def set_amount(self, value):
        self.amount = value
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
        self.eye_on = False
        self.timer_event = None
        self.breath_event = None
        self.breath_anim = None
        self.eye_event = None

        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
        root.background_color = (0.96, 0.95, 0.93, 1)

        top = BoxLayout(size_hint_y=None, height=dp(42))
        title = Label(text="Focus & Wellness", font_size="20sp",
                      bold=True, color=(0.16,0.18,0.17,1), halign="left")
        top.add_widget(title)
        self.sound_btn = Button(text="♪ On", size_hint_x=None, width=dp(65),
                                background_normal="", background_color=(1,1,1,0),
                                color=(0.57,0.58,0.56,1))
        self.sound_btn.bind(on_release=lambda *_: self.toggle_sound())
        top.add_widget(self.sound_btn)
        root.add_widget(top)

        card = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(7))
        card.add_widget(Label(text="", size_hint_y=None, height=dp(1)))
        self.ring = Ring(size_hint_y=None, height=dp(210))
        card.add_widget(self.ring)
        self.clock = Label(text="30:00", font_size="42sp", bold=True,
                           color=(0.16,0.18,0.17,1), size_hint_y=None, height=dp(55))
        card.add_widget(self.clock)
        self.mode = Label(text="STUDY 30", font_size="11sp", bold=True,
                          color=(0.57,0.58,0.56,1), size_hint_y=None, height=dp(24))
        card.add_widget(self.mode)
        self.status = Label(text="A little progress is enough.", font_size="11sp",
                            color=(0.57,0.58,0.56,1), size_hint_y=None, height=dp(28))
        card.add_widget(self.status)

        pills = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(7))
        for i, (name, mins) in enumerate(SESSIONS):
            b = Button(text=name, background_normal="", background_color=(0.91,0.93,0.90,1),
                       color=(0.16,0.18,0.17,1))
            b.bind(on_release=lambda _, i=i: self.start(i))
            pills.add_widget(b)
        card.add_widget(pills)

        controls = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(10))
        self.pause_btn = Button(text="Pause", background_normal="",
                                background_color=(0.91,0.93,0.90,1))
        self.pause_btn.bind(on_release=lambda *_: self.toggle_pause())
        reset = Button(text="Reset", background_normal="",
                       background_color=(0.91,0.93,0.90,1))
        reset.bind(on_release=lambda *_: self.reset())
        controls.add_widget(self.pause_btn)
        controls.add_widget(reset)
        card.add_widget(controls)
        root.add_widget(card)

        breath = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(5))
        breath.add_widget(Label(text="MINDFUL BREATHING", font_size="11sp",
                                bold=True, color=(0.57,0.58,0.56,1),
                                size_hint_y=None, height=dp(24)))
        self.orb = BreathingOrb(size_hint_y=None, height=dp(110))
        breath.add_widget(self.orb)
        self.breath_txt = Label(text="Ready", font_size="18sp", bold=True,
                                color=(0.16,0.18,0.17,1), size_hint_y=None, height=dp(30))
        breath.add_widget(self.breath_txt)
        breath.add_widget(Label(text="4 seconds in · 4 seconds out", font_size="11sp",
                                color=(0.57,0.58,0.56,1), size_hint_y=None, height=dp(24)))

        bb = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(10))
        startb = Button(text="Start", background_normal="", background_color=(0.62,0.55,0.77,1),
                        color=(1,1,1,1))
        startb.bind(on_release=lambda *_: self.start_breathing())
        stopb = Button(text="Stop", background_normal="", background_color=(1,1,1,1),
                       color=(0.16,0.18,0.17,1))
        stopb.bind(on_release=lambda *_: self.stop_breathing())
        bb.add_widget(startb)
        bb.add_widget(stopb)
        breath.add_widget(bb)

        eye = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        self.eye_switch = Switch(active=False, size_hint_x=None, width=dp(55))
        self.eye_switch.bind(active=self.eye_changed)
        eye.add_widget(self.eye_switch)
        eye.add_widget(Label(text="Remind me to rest my eyes every 20 min",
                             font_size="11sp", color=(0.57,0.58,0.56,1),
                             halign="left"))
        breath.add_widget(eye)
        breath.add_widget(Label(text="Your health comes before productivity.",
                                font_size="11sp", color=(0.57,0.58,0.56,1),
                                size_hint_y=None, height=dp(22)))
        root.add_widget(breath)

        return root

    def fmt(self, sec):
        sec = max(0, int(sec + 0.999))
        return f"{sec // 60:02}:{sec % 60:02}"

    def refresh(self, *_):
        self.clock.text = self.fmt(self.remaining)
        self.ring.set_progress(1 - self.remaining / self.total if self.total else 0)

    def start(self, i):
        self.active = i
        name, mins = SESSIONS[i]
        self.total = mins * 60
        self.remaining = float(self.total)
        self.mode.text = name.upper()
        self.status.text = "In progress"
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
        self.sound_btn.text = "♪ On" if self.sound_on else "♪ Off"

    def chime(self):
        if self.sound_on:
            try:
                from android.runnable import run_on_ui_thread
                # Android's system notification/vibration is intentionally kept
                # lightweight here; the app remains functional without audio.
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
        self.breath_anim = Clock.schedule_interval(self.animate_breath, 1/30)

    def animate_breath(self, *_):
        if not self.breathing:
            return
        elapsed = (time.monotonic() - self.breath_phase_start) / BREATH_SECONDS
        p = min(1.0, max(0.0, elapsed))
        p = p*p*(3-2*p)
        self.orb.set_amount(p if self.breath_phase == 0 else 1-p)

    def breath_tick(self, *_):
        if not self.breathing:
            return
        self.breath_phase = 1 - self.breath_phase
        self.breath_phase_start = time.monotonic()
        self.breath_txt.text = "Breathe in" if self.breath_phase == 0 else "Breathe out"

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
        self.eye_event = Clock.schedule_once(self.eye_reminder, EYE_SECONDS)


if __name__ == "__main__":
    FocusWellness().run()
