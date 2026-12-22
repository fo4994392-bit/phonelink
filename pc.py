import io, json, queue, threading, tkinter as tk
from tkinter import messagebox, simpledialog
import mss, numpy as np, soundcard as sc
from PIL import Image, ImageTk
from pynput import keyboard, mouse
from core import Link, new_code

RATE = 48000
KEYS = {"Return": "enter", "BackSpace": "backspace", "Tab": "tab", "Escape": "esc",
        "space": "space", "Delete": "delete", "Up": "up", "Down": "down",
        "Left": "left", "Right": "right", "Shift_L": "shift", "Shift_R": "shift",
        "Control_L": "ctrl", "Control_R": "ctrl", "Alt_L": "alt", "Alt_R": "alt",
        "Home": "home", "End": "end", "Prior": "page_up", "Next": "page_down"}

class App:
    def __init__(self):
        self.root = r = tk.Tk()
        r.title("Remote Link"); r.geometry("900x600")
        self.link, self.ui, self.vol = None, queue.Queue(), tk.DoubleVar(value=80)
        self.level, self.size = 0.8, (1, 1)
        bar = tk.Frame(r); bar.pack(fill="x")
        self.dot = tk.Label(bar, text="●", fg="red", font=("", 18)); self.dot.pack(side="left")
        self.status = tk.Label(bar, text="Not connected"); self.status.pack(side="left")
        for text, cmd in [("Connect to…", self.connect_to), ("Connect from…", self.connect_from),
                          ("Disconnect", self.stop), ("Full screen (F11)", self.full),
                          ("Remote vol −", lambda: self.cmd("vol", "down")),
                          ("Remote vol +", lambda: self.cmd("vol", "up"))]:
            tk.Button(bar, text=text, command=cmd, takefocus=0).pack(side="left", padx=2)
        tk.Scale(bar, from_=0, to=100, orient="horizontal", variable=self.vol, label="Volume",
                 command=lambda v: setattr(self, "level", float(v) / 100)).pack(side="right")
        tk.Label(r, text="Relay address:").pack()
        self.relay = tk.Entry(r); self.relay.insert(0, "127.0.0.1"); self.relay.pack()
        self.view = tk.Label(r, bg="black"); self.view.pack(fill="both", expand=True)
        self.view.bind("<Motion>", lambda e: self.pointer(e, "move"))
        for n, name in [(1, "left"), (2, "middle"), (3, "right")]:
            self.view.bind(f"<ButtonPress-{n}>", lambda e, b=name: self.pointer(e, "down", b))
            self.view.bind(f"<ButtonRelease-{n}>", lambda e, b=name: self.pointer(e, "up", b))
        self.view.bind("<MouseWheel>", lambda e: self.cmd("scroll", 1 if e.delta > 0 else -1))
        r.bind("<KeyPress>", lambda e: self.key(e, True))
        r.bind("<KeyRelease>", lambda e: self.key(e, False))
        r.bind("<F11>", lambda e: self.full())
        self.poll(); r.mainloop()

    # ---- interface ----
    def poll(self):
        while not self.ui.empty():
            kind, val = self.ui.get()
            if kind == "status":
                self.dot.config(fg=val[0]); self.status.config(text=val[1])
            else:
                img = Image.open(io.BytesIO(val))
                img.thumbnail((max(self.view.winfo_width() - 4, 100), max(self.view.winfo_height() - 4, 100)))
                self.size, self.photo = img.size, ImageTk.PhotoImage(img)
                self.view.config(image=self.photo)
        self.root.after(30, self.poll)

    def set(self, color, text):
        self.ui.put(("status", (color, text)))

    def full(self):
        self.root.attributes("-fullscreen", not self.root.attributes("-fullscreen"))

    def cmd(self, *msg):
        if self.link and self.link.role == b"V":
            try: self.link.send(b"C", json.dumps(msg).encode())
            except OSError: pass

    def pointer(self, e, action, button=None):
        self.view.focus_set()
        w, h = self.size
        x = (e.x - (self.view.winfo_width() - w) / 2) / w
        y = (e.y - (self.view.winfo_height() - h) / 2) / h
        if 0 <= x <= 1 and 0 <= y <= 1:
            self.cmd("mouse", action, x, y, button)

    def key(self, e, down):
        if e.widget is not self.relay and e.keysym != "F11":
            k = KEYS.get(e.keysym) or e.char
            if k: self.cmd("key", k, down)

    def stop(self):
        link, self.link = self.link, None
        if link: link.close()
        self.set("red", "Not connected")

    def connect_to(self):
        code = simpledialog.askstring("Connect to", "Code shown on the other device:")
        if code: self.start(code, b"V")

    def connect_from(self):
        code = new_code()
        self.start(code, b"H")
        messagebox.showinfo("Connect from", f"Enter this code on the other device:\n\n{code}\n\n"
                            "Whoever has it can control this computer.")

    def start(self, code, role):
        self.stop()
        threading.Thread(target=self.run, args=(self.relay.get(), code, role), daemon=True).start()

    # ---- network ----
    def run(self, relay, code, role):
        link = None
        try:
            self.set("red", "Waiting for other device…")
            link = self.link = Link(relay, code, role)
            self.set("green", "BEING CONTROLLED" if role == b"H" else "Connected")
            if role == b"H": self.host(link)
            else: self.viewer(link)
        except Exception as ex:
            if link is None or link is self.link:
                self.set("red", f"Offline or cannot connect ({ex})")
        finally:
            if link: link.close()

    def viewer(self, link):
        sound = queue.Queue(maxsize=10)
        def play():
            with sc.default_speaker().player(samplerate=RATE, channels=1) as out:
                while self.link is link:
                    try: data = sound.get(timeout=1)
                    except queue.Empty: continue
                    out.play(np.frombuffer(data, np.int16) / 32768 * self.level)
        threading.Thread(target=play, daemon=True).start()
        while True:
            kind, data = link.recv()
            if kind == b"F" and self.ui.qsize() < 3: self.ui.put(("frame", data))
            elif kind == b"A" and not sound.full(): sound.put(data)

    def host(self, link):
        done = threading.Event()
        def screen():
            with mss.mss() as grab:
                while not done.wait(0.08):
                    shot = grab.grab(grab.monitors[1])
                    img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                    img.thumbnail((1280, 720))
                    out = io.BytesIO(); img.save(out, "JPEG", quality=55)
                    link.send(b"F", out.getvalue())
        def audio():
            speaker = sc.default_speaker()
            loop = sc.get_microphone(speaker.id, include_loopback=True)
            with loop.recorder(samplerate=RATE, channels=1) as rec:
                while not done.is_set():
                    pcm = (np.clip(rec.record(1920), -1, 1) * 32767).astype(np.int16)
                    link.send(b"A", pcm.tobytes())
        for f in (screen, audio):
            threading.Thread(target=f, daemon=True).start()
        ms, kb = mouse.Controller(), keyboard.Controller()
        with mss.mss() as grab:
            mon = grab.monitors[1]
        try:
            while True:
                kind, data = link.recv()
                if kind != b"C": continue
                name, *a = json.loads(data)
                if name == "mouse":
                    action, x, y, button = a
                    ms.position = (mon["left"] + int(x * (mon["width"] - 1)),
                                   mon["top"] + int(y * (mon["height"] - 1)))
                    if action == "down": ms.press(mouse.Button[button])
                    if action == "up": ms.release(mouse.Button[button])
                elif name == "scroll": ms.scroll(0, a[0])
                elif name == "vol": kb.tap(keyboard.Key["media_volume_" + a[0]])
                elif name == "key":
                    k = a[0] if len(a[0]) == 1 else keyboard.Key[a[0]]
                    (kb.press if a[1] else kb.release)(k)
                elif name == "text": kb.type(a[0])
        finally:
            done.set()

App()
