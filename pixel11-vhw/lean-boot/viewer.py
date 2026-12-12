#!/usr/bin/python3
"""Ordinary window onto the lab guest's screen. Closing it does not stop the guest.

viewer.py SCREEN TOUCH: SCREEN is the file boot.py --frames made QEMU draw into, TOUCH a QMP socket.
Never on top, never full screen, takes no focus and grabs neither mouse nor keyboard.
A left click or drag becomes a touch on the guest's multitouch screen.
"""
import ctypes, json, mmap, os, socket, struct, sys, time
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib

SCREEN, QMP = sys.argv[1], sys.argv[2]
PIXELS = 4096
gl = ctypes.CDLL("libGL.so.1")
gl.glTexSubImage2D.argtypes = [ctypes.c_uint] + [ctypes.c_int] * 5 + [ctypes.c_uint] * 2 + [ctypes.c_void_p]
gl.glTexImage2D.argtypes = [ctypes.c_uint] + [ctypes.c_int] * 5 + [ctypes.c_uint] * 2 + [ctypes.c_void_p]
gl.glClearColor.argtypes = [ctypes.c_float] * 4
TEXTURE_2D, RGBA, BGRA, RGBA8, UBYTE, LINEAR = 0x0DE1, 0x1908, 0x80E1, 0x8058, 0x1401, 0x2601
LINEAR_MIPMAP_NEAREST, READ_FB, DRAW_FB, COLOR0, COLOR_BIT = 0x2701, 0x8CA8, 0x8CA9, 0x8CE0, 0x4000


class Guest:
    """The QMP connection: carries touches, and its end tells that the guest is gone."""
    def __init__(self): self.s = None

    def alive(self):
        if self.s is None:
            try:
                s = socket.socket(socket.AF_UNIX); s.settimeout(1); s.connect(QMP)
                s.sendall(b'{"execute":"qmp_capabilities"}\n'); s.setblocking(False)
                self.s = s
            except OSError:
                return False
        try:
            while True:
                if not self.s.recv(65536): raise OSError
        except BlockingIOError: return True
        except OSError:
            self.s = None
            return False

    def send(self, events):
        if self.alive():
            try: self.s.sendall(json.dumps({"execute": "input-send-event", "arguments": {"events": events}}).encode() + b"\n")
            except OSError: self.s = None


class Screen:
    """The shared file: a head of seven words, pixels at 4096. seq is odd while a frame is being written."""
    def __init__(self): self.map = self.raw = None; self.size = (0, 0); self.ino = None

    def open(self):
        try:
            st = os.stat(SCREEN)
            if self.map is not None and self.ino == (st.st_ino, st.st_size): return True
            self.map = self.raw = None
            fd = os.open(SCREEN, os.O_RDWR)
            try: m = mmap.mmap(fd, st.st_size)
            finally: os.close(fd)
        except (OSError, ValueError): return False
        magic, _, _, w, h, stride, fmt = struct.unpack_from("<7I", m, 0)
        if magic != 0x53425543 or PIXELS + stride * h > st.st_size: return False
        self.map, self.ino, self.size = m, (st.st_ino, st.st_size), (w, h)
        self.address = ctypes.addressof(ctypes.c_char.from_buffer(m))
        return True

    def seq(self): return struct.unpack_from("<I", self.map, 4)[0]
    def order(self): return RGBA if struct.unpack_from("<I", self.map, 24)[0] >> 16 & 0xff == 3 else BGRA
    def active(self): return struct.unpack_from("<I", self.map, 8)[0]


class Window(Gtk.Window):
    def __init__(self):
        super().__init__(title="Pixel 11 — виртуалка")
        self.set_default_size(420, 943)
        self.set_focus_on_map(False)
        self.guest, self.screen, self.down, self.track = Guest(), Screen(), False, 0
        self.last, self.texture, self.fb, self.shown, self.frames = None, None, None, None, 0
        self.stack = Gtk.Stack()
        self.label = Gtk.Label(label="Виртуалка не запущена.\nОкно подключится само.", justify=Gtk.Justification.CENTER)
        self.area = Gtk.GLArea()
        self.area.set_auto_render(False)
        self.area.connect("render", self.render)
        self.area.connect("realize", self.realized)
        self.box = Gtk.EventBox(above_child=True)
        self.box.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK)
        self.box.connect("button-press-event", self.press)
        self.box.connect("motion-notify-event", self.move)
        self.box.connect("button-release-event", self.release)
        self.box.add(self.area)
        self.stack.add_named(self.label, "wait"); self.stack.add_named(self.box, "screen")
        self.add(self.stack)
        self.connect("destroy", Gtk.main_quit)
        self.show_all()
        self.stack.set_visible_child_name("wait")
        self.look()
        GLib.timeout_add(1500, self.look)
        GLib.timeout_add(7, self.poll)

    def look(self):
        ok = self.guest.alive() and self.screen.open()
        self.stack.set_visible_child_name("screen" if ok else "wait")
        if ok: self.area.queue_render()
        return True

    def poll(self):
        if self.screen.map is not None:
            seq = self.screen.seq()
            if seq != self.last and not seq & 1:
                self.last = seq
                self.area.queue_render()
        return True

    def realized(self, area):
        self.texture = None

    def render(self, area, _):
        out = ctypes.c_int()
        gl.glGetIntegerv(0x8CA6, ctypes.byref(out))
        if self.texture is None:
            t, f = ctypes.c_uint(), ctypes.c_uint()
            gl.glGenTextures(1, ctypes.byref(t)); gl.glGenFramebuffers(1, ctypes.byref(f))
            self.texture, self.fb, self.shown = t.value, f.value, None
        gl.glClearColor(0, 0, 0, 1); gl.glClear(COLOR_BIT)
        if self.screen.map is None or not self.screen.active(): return True
        w, h = self.screen.size
        gl.glBindTexture(TEXTURE_2D, self.texture)
        pixels = ctypes.c_void_p(self.screen.address + PIXELS)
        if self.shown != (w, h):
            gl.glTexImage2D(TEXTURE_2D, 0, RGBA8, w, h, 0, self.screen.order(), UBYTE, None)
            gl.glGenerateMipmap(TEXTURE_2D)
            self.shown, self.drawn = (w, h), None
        if self.drawn != self.screen.seq():
            for _ in range(4):
                before = self.screen.seq()
                gl.glTexSubImage2D(TEXTURE_2D, 0, 0, 0, w, h, self.screen.order(), UBYTE, pixels)
                if before == self.screen.seq() and not before & 1: break
                time.sleep(0.002)
            self.drawn = before
            gl.glGenerateMipmap(TEXTURE_2D)
            self.frames += 1
        k = area.get_scale_factor()
        aw, ah = area.get_allocated_width() * k, area.get_allocated_height() * k
        s = min(aw / w, ah / h)
        dw, dh = int(w * s), int(h * s)
        x, y = (aw - dw) // 2, (ah - dh) // 2
        level = 1 if s <= 0.6 else 0
        gl.glBindFramebuffer(READ_FB, self.fb)
        gl.glFramebufferTexture2D(READ_FB, COLOR0, TEXTURE_2D, self.texture, level)
        gl.glBindFramebuffer(DRAW_FB, out.value)
        gl.glBlitFramebuffer(0, 0, w >> level, h >> level, x, y + dh, x + dw, y, COLOR_BIT, LINEAR)
        gl.glBindFramebuffer(0x8D40, out.value)
        return True

    def place(self, event):
        w, h = self.screen.size
        a = self.box.get_allocation()
        k = min(a.width / w, a.height / h)
        x = (event.x - (a.width - w * k) / 2) / (w * k); y = (event.y - (a.height - h * k) / 2) / (h * k)
        return [max(0, min(32767, int(v * 32767))) for v in (x, y)]

    def mtt(self, kind, axis="x", value=0):
        return {"type": "mtt", "data": {"type": kind, "slot": 0, "tracking-id": -1 if kind == "end" else self.track, "axis": axis, "value": value}}

    def contact(self, event, begin):
        x, y = self.place(event)
        events = [self.mtt("begin")] if begin else [self.mtt("update")]
        if begin: events.insert(0, {"type": "btn", "data": {"button": "touch", "down": True}})
        self.guest.send(events + [self.mtt("data", "x", x), self.mtt("data", "y", y)])

    def press(self, _, event):
        if event.button == 1 and event.type == Gdk.EventType.BUTTON_PRESS and self.screen.map is not None:
            self.down, self.track = True, (self.track + 1) % 10
            self.contact(event, True)

    def move(self, _, event):
        if self.down and self.screen.map is not None: self.contact(event, False)

    def release(self, _, event):
        if event.button == 1 and self.down:
            self.down = False
            self.guest.send([{"type": "btn", "data": {"button": "touch", "down": False}}, self.mtt("end")])


if __name__ == "__main__":
    Window()
    Gtk.main()
