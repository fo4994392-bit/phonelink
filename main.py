import io, json, queue, threading
from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.utils import platform
from core import Link

KV = """
BoxLayout:
    orientation: "vertical"
    BoxLayout:
        id: top
        orientation: "vertical"
        size_hint_y: None
        height: "200dp"
        Label:
            id: status
            text: "Not connected"
            color: 1, 0, 0, 1
        TextInput:
            id: relay
            hint_text: "Relay address"
            multiline: False
        BoxLayout:
            Button:
                text: "Connect to PC"
                on_release: app.ask()
            Button:
                text: "Full screen"
                on_release: app.full(True)
        TextInput:
            id: typing
            hint_text: "Type here, then Enter to send"
            multiline: False
            on_text_validate: app.cmd("text", self.text); self.text = ""
        Slider:
            value: 80
            on_value: app.level = self.value / 100
    Image:
        id: view
        fit_mode: "contain"
"""

class Phone(App):
    link, level = None, 0.8

    def build(self):
        Window.bind(on_keyboard=self.back)
        self.ui = Builder.load_string(KV)
        self.ui.ids.view.bind(on_touch_down=lambda w, t: self.touch(t, "down"),
                              on_touch_move=lambda w, t: self.touch(t, "move"),
                              on_touch_up=lambda w, t: self.touch(t, "up"))
        return self.ui

    def full(self, on):
        top = self.ui.ids.top
        top.height, top.opacity, top.disabled = (0, 0, True) if on else ("200dp", 1, False)
        Window.fullscreen = "auto" if on else False

    def back(self, window, key, *args):
        if key == 27 and self.ui.ids.top.disabled:
            self.full(False)
            return True

    def ask(self):
        from kivy.uix.popup import Popup
        from kivy.uix.textinput import TextInput
        box = TextInput(hint_text="Code from PC, then Enter", multiline=False)
        pop = Popup(title="Connect to PC", content=box, size_hint=(0.9, 0.25))
        def go(*_):
            pop.dismiss()
            if self.link: self.link.close()
            threading.Thread(target=self.run_link, args=(self.ui.ids.relay.text, box.text), daemon=True).start()
        box.bind(on_text_validate=go)
        pop.open()

    def status(self, color, text):
        def apply(dt):
            label = self.ui.ids.status
            label.color, label.text = color, text
        Clock.schedule_once(apply)

    def cmd(self, *msg):
        if self.link:
            try: self.link.send(b"C", json.dumps(msg).encode())
            except OSError: pass

    def touch(self, t, action):
        v = self.ui.ids.view
        w, h = v.norm_image_size
        if not v.texture or not w: return
        x = (t.x - (v.center_x - w / 2)) / w
        y = 1 - (t.y - (v.center_y - h / 2)) / h
        if 0 <= x <= 1 and 0 <= y <= 1:
            self.cmd("mouse", action, x, y, "left")

    def show(self, data):
        self.ui.ids.view.texture = CoreImage(io.BytesIO(data), ext="jpg", nocache=True).texture

    def play(self, sound, link):
        if platform != "android": return
        from jnius import autoclass
        Track = autoclass("android.media.AudioTrack")
        size = Track.getMinBufferSize(48000, 4, 2)
        track = Track(3, 48000, 4, 2, size * 2, 1)  # music, mono, 16-bit, stream
        track.play()
        while self.link is link:
            try: data = sound.get(timeout=1)
            except queue.Empty: continue
            track.setVolume(float(self.level))
            track.write(bytearray(data), 0, len(data))
        track.release()

    def run_link(self, relay, code):
        link = None
        try:
            link = self.link = Link(relay, code, b"V")
            self.status((0, 1, 0, 1), "Connected")
            sound = queue.Queue(maxsize=10)
            threading.Thread(target=self.play, args=(sound, link), daemon=True).start()
            while True:
                kind, data = link.recv()
                if kind == b"F": Clock.schedule_once(lambda dt, d=data: self.show(d))
                elif kind == b"A" and not sound.full(): sound.put(data)
        except Exception as ex:
            if link is None or link is self.link:
                self.status((1, 0, 0, 1), f"Offline or cannot connect ({ex})")

Phone().run()
