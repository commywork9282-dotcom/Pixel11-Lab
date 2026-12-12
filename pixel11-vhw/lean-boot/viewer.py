#!/usr/bin/python3
import argparse
import ctypes, json, mmap, os, shutil, socket, struct, time
from pathlib import Path
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib

PIXELS = 4096
gl = ctypes.CDLL("libGL.so.1")
gl.glTexSubImage2D.argtypes = [ctypes.c_uint] + [ctypes.c_int] * 5 + [ctypes.c_uint] * 2 + [ctypes.c_void_p]
gl.glTexImage2D.argtypes = [ctypes.c_uint] + [ctypes.c_int] * 5 + [ctypes.c_uint] * 2 + [ctypes.c_void_p]
gl.glClearColor.argtypes = [ctypes.c_float] * 4
TEXTURE_2D, RGBA, BGRA, RGBA8, UBYTE, LINEAR = 0x0DE1, 0x1908, 0x80E1, 0x8058, 0x1401, 0x2601
LINEAR_MIPMAP_NEAREST, READ_FB, DRAW_FB, COLOR0, COLOR_BIT = 0x2701, 0x8CA8, 0x8CA9, 0x8CE0, 0x4000


class Guest:
    def __init__(self, path):
        self.path = path
        self.s = None

    def alive(self):
        if self.s is None:
            try:
                s = socket.socket(socket.AF_UNIX); s.settimeout(1); s.connect(self.path)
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
    def __init__(self, path):
        self.path = path
        self.map = None
        self.size = (0, 0)
        self.ino = None

    def open(self):
        try:
            st = os.stat(self.path)
            if self.map is not None and self.ino == (st.st_ino, st.st_size): return True
            self.map = None
            fd = os.open(self.path, os.O_RDWR)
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


class Console(Gtk.Window):
    def __init__(self, parent, boot_log, adb_serial):
        super().__init__(title="Консоль Pixel 11", transient_for=parent, destroy_with_parent=True)
        self.set_default_size(720, 440)
        self.boot_log = boot_log
        self.log_version = None
        self.log_timer = None
        self.pages = Gtk.Notebook()
        self.add(self.pages)
        if adb_serial:
            self.add_terminal(adb_serial)
        if boot_log:
            self.log_view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True)
            self.add_page(self.log_view, "Журнал загрузки")
            self.update_log()
            self.log_timer = GLib.timeout_add(750, self.update_log)
        if not adb_serial:
            self.add_page(Gtk.Label(label="Для терминала запусти VM с --adb-port 5555."), "Android")
        self.connect("destroy", self.stop_log)
        self.show_all()

    def add_page(self, widget, label):
        scroller = Gtk.ScrolledWindow()
        scroller.add(widget)
        self.pages.append_page(scroller, Gtk.Label(label=label))

    def add_terminal(self, serial):
        adb = shutil.which("adb")
        try:
            gi.require_version("Vte", "2.91")
            from gi.repository import Vte
        except (ImportError, ValueError):
            Vte = None
        if not adb or Vte is None:
            self.add_page(Gtk.Label(label="Для терминала нужны adb и GTK VTE 2.91."), "Android")
            return
        terminal = Vte.Terminal()
        terminal.set_scrollback_lines(2000)
        self.add_page(terminal, "Android")
        command = ["/bin/sh", "-c", '"$1" connect "$2"; exec "$1" -s "$2" shell',
                   "pixel11-console", adb, serial]
        terminal.spawn_async(Vte.PtyFlags.DEFAULT, None, command, None,
                             GLib.SpawnFlags.DEFAULT, None, None, -1, None, self.terminal_started, None)

    def terminal_started(self, terminal, _pid, error, *_):
        if error:
            terminal.feed((str(error) + "\r\n").encode())

    def update_log(self):
        try:
            with self.boot_log.open("rb") as log:
                stat = os.fstat(log.fileno())
                version = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
                if self.log_version == version:
                    return True
                log.seek(max(stat.st_size - 65536, 0))
                output = log.read(65536).decode(errors="replace")
        except OSError:
            return True
        self.log_version = version
        buffer = self.log_view.get_buffer()
        buffer.set_text(output)
        self.log_view.scroll_to_iter(buffer.get_end_iter(), 0, False, 0, 0)
        return True

    def stop_log(self, _):
        if self.log_timer is not None:
            GLib.source_remove(self.log_timer)


class Window(Gtk.Window):
    def __init__(self, screen, qmp, boot_log=None, adb_serial=None):
        super().__init__(title="Pixel 11 — виртуалка")
        display = self.get_display()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        height = int(monitor.get_workarea().height * 0.92) if monitor else 943
        self.set_default_size(round(height * 1080 / 2424), height)
        self.set_focus_on_map(False)
        self.guest, self.screen, self.down, self.track = Guest(qmp), Screen(screen), False, 0
        self.boot_log, self.adb_serial = boot_log, adb_serial
        self.console = None
        self.fullscreen_active = False
        self.last, self.texture, self.fb, self.shown, self.frames = None, None, None, None, 0
        header = Gtk.HeaderBar(title=self.get_title(), show_close_button=True)
        header.pack_start(self.console_button())
        header.pack_end(self.fullscreen_button("view-fullscreen-symbolic", "На весь экран (F11)"))
        self.set_titlebar(header)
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
        overlay = Gtk.Overlay()
        overlay.add(self.stack)
        self.full_controls = Gtk.Box(spacing=6, halign=Gtk.Align.END, valign=Gtk.Align.START,
                                    margin_top=8, margin_end=8)
        self.full_controls.pack_start(self.console_button(), False, False, 0)
        self.full_controls.pack_start(self.fullscreen_button("view-restore-symbolic", "Выйти из полноэкранного режима (Esc)"),
                                      False, False, 0)
        self.full_controls.set_no_show_all(True)
        overlay.add_overlay(self.full_controls)
        self.add(overlay)
        self.connect("window-state-event", self.change_window_state)
        self.connect("key-press-event", self.key_press)
        self.connect("destroy", Gtk.main_quit)
        self.show_all()
        self.stack.set_visible_child_name("wait")
        self.look()
        GLib.timeout_add(1500, self.look)
        GLib.timeout_add(7, self.poll)

    def console_button(self):
        button = Gtk.Button(label="Консоль")
        button.connect("clicked", self.open_console)
        return button

    def fullscreen_button(self, icon, tooltip):
        button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        button.set_tooltip_text(tooltip)
        button.connect("clicked", self.toggle_fullscreen)
        return button

    def open_console(self, *_):
        if self.console is None:
            self.console = Console(self, self.boot_log, self.adb_serial)
            self.console.connect("destroy", self.close_console)
        self.console.present()

    def close_console(self, _):
        self.console = None

    def toggle_fullscreen(self, *_):
        if self.fullscreen_active:
            self.unfullscreen()
        else:
            self.fullscreen()

    def change_window_state(self, _, event):
        self.fullscreen_active = bool(event.new_window_state & Gdk.WindowState.FULLSCREEN)
        self.full_controls.set_no_show_all(not self.fullscreen_active)
        if self.fullscreen_active:
            self.full_controls.show_all()
        else:
            self.full_controls.hide()

    def key_press(self, _, event):
        if event.keyval == Gdk.KEY_F11:
            self.toggle_fullscreen()
        elif event.keyval == Gdk.KEY_Escape and self.fullscreen_active:
            self.unfullscreen()
        else:
            return False
        return True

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
        level = 1 if max(aw / w, ah / h) <= 0.6 else 0
        gl.glBindFramebuffer(READ_FB, self.fb)
        gl.glFramebufferTexture2D(READ_FB, COLOR0, TEXTURE_2D, self.texture, level)
        gl.glBindFramebuffer(DRAW_FB, out.value)
        gl.glBlitFramebuffer(0, 0, w >> level, h >> level, 0, ah, aw, 0, COLOR_BIT, LINEAR)
        gl.glBindFramebuffer(0x8D40, out.value)
        return True

    def place(self, event):
        a = self.box.get_allocation()
        x, y = event.x / max(1, a.width), event.y / max(1, a.height)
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
    parser = argparse.ArgumentParser(description="Display the Pixel 11 guest and its console.")
    parser.add_argument("screen")
    parser.add_argument("qmp")
    parser.add_argument("--boot-log", type=Path)
    parser.add_argument("--adb", metavar="SERIAL")
    args = parser.parse_args()
    Window(args.screen, args.qmp, args.boot_log, args.adb)
    Gtk.main()
