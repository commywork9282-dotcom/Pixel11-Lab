"""The guest phone: adb, screen frames, input, and getting it to a given screen."""
import io, json, mmap, os, re, struct, subprocess, time, zlib
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(HERE, "kit")
OUT = os.environ.get("PIXEL_OUT", os.path.join(HERE, "out"))
SERIAL = os.environ.get("PIXEL_SERIAL", "127.0.0.1:5555")
FRAMES = os.environ.get("PIXEL_FRAMES", "/dev/shm/cubs/screen")
DENSITY = 420 / 160


class PixelError(Exception): pass


OFF = ("The Pixel guest is not running. Start it with `%s vm start` (about 2 minutes), or work offline from %s."
       % (os.path.join(HERE, "pixel-design"), KIT))


def adb(*args, timeout=60, raw=False):
    try: r = subprocess.run(["adb", "-s", SERIAL, *args], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except FileNotFoundError: raise PixelError("adb is not installed")
    except subprocess.TimeoutExpired: raise PixelError("the guest did not answer in %d s: %s" % (timeout, " ".join(args)[:120]))
    if r.returncode and (b"not found" in r.stderr and b"device" in r.stderr or b"offline" in r.stderr or b"cannot connect" in r.stderr): raise PixelError(OFF)
    return r.stdout if raw else r.stdout.decode("utf8", "replace")


def sh(cmd, timeout=60): return adb("shell", cmd, timeout=timeout)


def ready():
    """Connected and booted, or a PixelError that says what to do."""
    for again in range(2):
        try:
            if adb("shell", "getprop sys.boot_completed", timeout=10).strip() == "1": return True
        except PixelError as e:
            if again: raise PixelError(OFF) from e
        subprocess.run(["adb", "connect", SERIAL], capture_output=True, timeout=10)
    raise PixelError("The Pixel guest is still booting, or not running. " + OFF)


def quote(s): return "'" + s.replace("'", "'\\''") + "'"



def screenshot():
    """What the apps draw, as an RGB image of 1080x2424: no cutout and no rounded display corners in it."""
    b = adb("exec-out", "screencap", raw=True, timeout=30)
    if len(b) < 16: raise PixelError("no screenshot")
    w, h, fmt, _ = struct.unpack_from("<4I", b)
    if fmt != 1 or len(b) < 16 + w * h * 4: raise PixelError("no screenshot: " + b[:200].decode("utf8", "replace"))
    return Image.frombuffer("RGBX", (w, h), b[16:16 + w * h * 4]).convert("RGB")


class Frames:
    """The host side of the guest's display, for following movement. seq is odd while a frame is being written."""
    def __init__(self):
        try: fd = os.open(FRAMES, os.O_RDONLY)
        except OSError: raise PixelError("no live frames at %s: was the guest started with --frames?" % FRAMES)
        try: self.m = mmap.mmap(fd, os.fstat(fd).st_size, prot=mmap.PROT_READ)
        finally: os.close(fd)
        magic, _, _, self.w, self.h, self.stride, fmt = struct.unpack_from("<7I", self.m, 0)
        if magic != 0x53425543: raise PixelError("%s is not a frame file" % FRAMES)
        self.rgb = fmt >> 16 & 0xff == 3
        self.a = np.frombuffer(self.m, np.uint8, self.stride * self.h, 4096).reshape(self.h, self.stride)[:, :self.w * 4].reshape(self.h, self.w, 4)

    def seq(self): return struct.unpack_from("<I", self.m, 4)[0]

    def take(self, step=1, area=None):
        x, y, w, h = area or (0, 0, self.w, self.h)
        for _ in range(20):
            s = self.seq()
            f = self.a[y:y + h:step, x:x + w:step, :3].copy()
            if not s & 1 and s == self.seq(): break
            time.sleep(0.002)
        return f if self.rgb else f[:, :, ::-1]


def settle(quiet=0.8, limit=12.0):
    """Waits until the picture has stopped changing. Returns seconds waited."""
    t0 = time.time()
    try: f = Frames()
    except PixelError:
        time.sleep(3); return 3.0
    last, since = None, t0
    while time.time() - t0 < limit:
        h = zlib.crc32(f.take(6).tobytes())
        now = time.time()
        if h != last: last, since = h, now
        elif now - since >= quiet: break
        time.sleep(0.08)
    return time.time() - t0


def foreground():
    m = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([^}]+)\}", sh("dumpsys window | grep -m1 mCurrentFocus"))
    return m.group(1) if m else "?"


def night(): return "yes" in sh("cmd uimode night")



SETTINGS = {
    "root": "SETTINGS", "wifi": "WIFI_SETTINGS", "network": "WIRELESS_SETTINGS", "bluetooth": "BLUETOOTH_SETTINGS", "apps": "APPLICATION_SETTINGS",
    "notifications": "NOTIFICATION_SETTINGS", "battery": "BATTERY_SAVER_SETTINGS", "storage": "INTERNAL_STORAGE_SETTINGS", "sound": "SOUND_SETTINGS",
    "display": "DISPLAY_SETTINGS", "accessibility": "ACCESSIBILITY_SETTINGS", "security": "SECURITY_SETTINGS", "privacy": "PRIVACY_SETTINGS",
    "location": "LOCATION_SOURCE_SETTINGS", "date": "DATE_SETTINGS", "language": "LOCALE_SETTINGS", "about": "DEVICE_INFO_SETTINGS",
    "developer": "APPLICATION_DEVELOPMENT_SETTINGS"}
APPS = {"calculator": "com.google.android.calculator", "clock": "com.google.android.deskclock", "dialer": "com.google.android.dialer",
        "contacts": "com.google.android.contacts", "photos": "com.google.android.apps.photos", "wallpaper": "action:android.intent.action.SET_WALLPAPER -p com.google.android.apps.wallpaper"}
PLACES = ["home", "apps", "notifications", "quick_settings", "recents", "volume", "lock", "settings", "settings:<page>", "<app>", "<package>", "<package>/<activity>", "action:<intent action>"]
KEYS = {"home": 3, "back": 4, "recents": 187, "power": 26, "volume_up": 24, "volume_down": 25, "enter": 66, "sleep": 223, "wake": 224, "delete": 67}


def collapse(): sh("cmd statusbar collapse")


def go(place):
    """The shell command that brings a place up. The shade is put away first, so that places do not depend on one another."""
    p = place.strip()
    k = p.lower().replace(" ", "_").replace("-", "_")
    shut = "cmd statusbar collapse; "
    if k == "home": return shut + "input keyevent 3"
    if k == "apps": return shut + "input keyevent 3; sleep 3; input swipe 540 1900 540 500 500"
    if k in ("notifications", "shade"): return "cmd statusbar expand-notifications"
    if k in ("quick_settings", "qs"): return "cmd statusbar expand-settings"
    if k == "recents": return shut + "input keyevent 187"
    if k == "volume": return shut + "settings put secure volume_dialog_dismiss_timeout 30000; sleep 1; input keyevent 24"
    if k == "lock": return shut + "input keyevent 223; sleep 2; input keyevent 224"
    if k == "settings": k = "settings:root"
    if k.startswith("settings:"):
        page = k.split(":", 1)[1]
        if page not in SETTINGS: raise PixelError("no settings page %r; there are: %s" % (page, ", ".join(SETTINGS)))
        return shut + "am start -W -a android.settings.%s -f 0x10008000" % SETTINGS[page]
    p = APPS.get(k, p)
    if p.startswith("action:"): return shut + "am start -W -f 0x10008000 -a " + " ".join(map(quote, p[7:].split()))
    if not re.fullmatch(r"[A-Za-z0-9_.$]+(/[A-Za-z0-9_.$]+)?", p) or "." not in p: raise PixelError("unknown place %r; use one of: %s; apps: %s" % (place, ", ".join(PLACES), ", ".join(APPS)))
    if "/" in p: return shut + "am start -W -n " + quote(p)
    return shut + "am start -W -f 0x10200000 -n $(cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER %s | tail -1)" % quote(p)


def px(dp): return int(round(float(dp) * DENSITY))


def nodes(limit=40):
    """The accessibility tree of every window, as plain dicts: text is here and nowhere else."""
    b = adb("exec-out", "uiautomator dump --windows /data/local/tmp/pd-ui.xml >/dev/null 2>&1; cat /data/local/tmp/pd-ui.xml; rm -f /data/local/tmp/pd-ui.xml", raw=True, timeout=limit)
    try: root = ET.fromstring(b)
    except ET.ParseError: return []
    out = []
    for w in root.iter("window"):
        layer = int(w.get("layer", 0))
        for n in w.iter("node"):
            l, t, r, b_ = map(int, re.findall(r"-?\d+", n.get("bounds")))
            out.append({"window": w.get("title", ""), "layer": layer, "active": w.get("active") == "true", "package": n.get("package"), "class": n.get("class", "").split(".")[-1],
                        "id": n.get("resource-id", "").split("/")[-1], "text": n.get("text", ""), "desc": n.get("content-desc", ""), "rect": (l, t, r - l, b_ - t),
                        "clickable": n.get("clickable") == "true", "checked": n.get("checked") == "true", "checkable": n.get("checkable") == "true", "selected": n.get("selected") == "true"})
    return out


def plain(s):
    """For comparing: Google writes curly quotes, people type straight ones."""
    return s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').strip().lower()


def locate(what):
    """Pixel centre of something named by its text, description or id, or of 'X,Y' in dp."""
    m = re.fullmatch(r"\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*", what)
    if m: return px(m.group(1)), px(m.group(2))
    w = plain(what)
    all_ = [n for n in nodes() if n["rect"][2] > 0 and n["rect"][3] > 0]
    for test in (lambda s: plain(s) == w, lambda s: w in plain(s)):
        hit = [n for n in all_ if any(s and test(s) for s in (n["text"], n["desc"], n["id"]))]
        if hit:
            n = max(hit, key=lambda n: (n["layer"], n["clickable"]))
            l, t, ww, hh = n["rect"]
            return l + ww // 2, t + hh // 2
    seen = sorted({n["text"] or n["desc"] for n in all_ if n["text"] or n["desc"]})
    raise PixelError("nothing on screen is called %r. On screen now: %s" % (what, ", ".join(seen)[:900]))


def command(action):
    """One action, written as text, as a shell command:
    open PLACE | tap WHAT | hold WHAT | swipe X1,Y1 X2,Y2 [MS] | scroll up/down | key NAME | type TEXT      (WHAT: a name on screen, or X,Y in dp)"""
    verb, _, rest = action.strip().partition(" ")
    verb, rest = verb.lower(), rest.strip()
    if verb == "open": return go(rest)
    if verb == "tap": return "input tap %d %d" % locate(rest)
    if verb == "hold":
        x, y = locate(rest)
        return "input swipe %d %d %d %d 900" % (x, y, x, y)
    if verb == "swipe":
        m = re.fullmatch(r"([\d.]+),([\d.]+)\s+([\d.]+),([\d.]+)(?:\s+(\d+))?", rest)
        if not m: raise PixelError("swipe X1,Y1 X2,Y2 [MS], in dp")
        return "input swipe %d %d %d %d %s" % (*map(px, m.groups()[:4]), m.group(5) or 300)
    if verb == "scroll":
        if rest not in ("up", "down"): raise PixelError("scroll up or scroll down")
        return "input swipe 540 1700 540 700 350" if rest == "down" else "input swipe 540 700 540 1700 350"
    if verb == "key":
        k = rest.lower().replace(" ", "_")
        if k not in KEYS: raise PixelError("no key %r; there are: %s" % (rest, ", ".join(KEYS)))
        return "input keyevent %d" % KEYS[k]
    if verb == "type": return "input text " + quote(rest.replace(" ", "%s"))
    raise PixelError("unknown action %r. " % action + command.__doc__)


def do(actions):
    """Runs actions one after the other, waiting for the screen to rest in between."""
    for a in [actions] if isinstance(actions, str) else actions:
        out = sh("{ %s\n} 2>&1" % command(a), timeout=60)
        if re.search(r"^Error|^Exception occurred|No activities found|does not exist", out, re.M): raise PixelError("%s: %s" % (a, "that package has nothing to open" if "Bad component name: No" in out else out.strip()[:300]))
        settle()
        for _ in range(10):
            if foreground() != "?": break
            time.sleep(0.8)
        else: continue
        settle(0.6, 6)


def save(image, name):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, re.sub(r"[^\w.-]+", "-", name).strip("-"))
    image.save(p)
    return p
