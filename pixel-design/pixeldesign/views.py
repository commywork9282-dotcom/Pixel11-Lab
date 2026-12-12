"""What is on the screen, as a list of elements with sizes in dp: the window manager's own dump, joined with accessibility text and the pixels."""
import io, re, struct, zipfile
import numpy as np
from . import device as dev
from .device import DENSITY as D


class Reader:
    """android.view.ViewHierarchyEncoder's stream: a type letter, then the value; a map ends at key 0."""
    def __init__(self, b): self.b, self.p = b, 0

    def num(self, f):
        v = struct.unpack_from(">" + f, self.b, self.p)[0]
        self.p += struct.calcsize(">" + f)
        return v

    def value(self):
        t = chr(self.num("B"))
        if t == "Z": return bool(self.num("b"))
        if t in "BSIJFD": return self.num({"B": "b", "S": "h", "I": "i", "J": "q", "F": "f", "D": "d"}[t])
        if t == "R":
            n = self.num("H")
            self.p += n
            return self.b[self.p - n:self.p].decode("utf8", "replace")
        if t == "M":
            o = {}
            while (k := self.value()) != 0: o[k] = self.value()
            return o
        raise ValueError("type %r at %d" % (t, self.p))


def decode(b):
    r, top = Reader(b), []
    while r.p < len(b): top.append(r.value())
    maps = [x for x in top if isinstance(x, dict)]
    names = maps[-1]
    def named(o): return {names.get(k, k): named(v) if isinstance(v, dict) else v for k, v in o.items()}
    return (top[1], top[3]), named(maps[0])


def short(cls): return cls.split(".")[-1].split("$")[-1]


def walk(v, out, window, ox, oy, sx, sy, alpha, depth, clip):
    g = v.get
    if g("misc:visibility", 0) != 0: return
    alpha *= g("drawing:alpha", 1) * g("drawing:transitionAlpha", 1)
    if alpha < 0.02: return
    w, h = g("layout:width", 0), g("layout:height", 0)
    vx, vy = g("drawing:scaleX", 1), g("drawing:scaleY", 1)
    ox += sx * (g("drawing:translationX", 0) + g("drawing:pivotX", 0) * (1 - vx))
    oy += sy * (g("drawing:translationY", 0) + g("drawing:pivotY", 0) * (1 - vy))
    sx, sy = sx * vx, sy * vy
    rect = (ox, oy, w * sx, h * sy)
    seen = (max(rect[0], clip[0]), max(rect[1], clip[1]), min(rect[0] + rect[2], clip[2]), min(rect[1] + rect[3], clip[3]))
    lp = g("layoutParams") or {}
    e = {"window": window, "depth": depth, "class": short(g("meta:__name__", "?")), "id": g("id", "").replace("NO_ID", "").split("/")[-1], "rect": rect, "alpha": alpha,
         "shown": seen[2] - seen[0] >= 1 and seen[3] - seen[1] >= 1, "pad": [g("padding:padding" + s, 0) for s in ("Left", "Top", "Right", "Bottom")],
         "margin": [lp.get(s + "Margin", 0) for s in ("left", "top", "right", "bottom")], "elevation": g("drawing:elevation", 0) + g("drawing:translationZ", 0),
         "clickable": g("misc:clickable", False), "selected": g("misc:selected", False), "activated": g("misc:activated", False), "scale": sx, "rotation": g("drawing:rotation", 0)}
    if e["id"].startswith("0x"): e["id"] = ""
    if "text:textSize" in v:
        e["sp"] = v["text:textSize"] / D
        e["color"] = "#%08X" % (v["text:curTextColor"] & 0xffffffff)
        e["style"] = v.get("text:typefaceStyle", 0)
    out.append(e)
    scrolled = (ox - sx * g("scrolling:scrollX", 0), oy - sy * g("scrolling:scrollY", 0))
    inner = seen if g("drawing:clipChildren", True) else clip
    if not e["shown"] and g("drawing:clipChildren", True): return
    for i in range(g("meta:__childCount__", 0)):
        c = v.get("meta:__child__%d" % i)
        if c: walk(c, out, window, scrolled[0] + sx * c.get("layout:left", 0), scrolled[1] + sy * c.get("layout:top", 0), sx, sy, alpha, depth + 1, inner)


def windows():
    """Every visible window's views, flat and in drawing order."""
    b = dev.adb("exec-out", "cmd window dump-visible-window-views", raw=True, timeout=30)
    try: z = zipfile.ZipFile(io.BytesIO(b))
    except zipfile.BadZipFile: raise dev.PixelError("the guest gave no view dump: %r" % b[:200])
    out = []
    for n in z.namelist():
        data = z.read(n)
        if not data: continue
        (x, y), root = decode(data)
        title = n.split(" ", 1)[-1]
        if "ScreenDecor" in title: continue
        walk(root, out, title.split("/")[-1].split(".")[-1], x, y, 1, 1, 1, 0, (0, 0, 1080, 2424))
    return out



def hexa(c): return "#%02X%02X%02X" % tuple(int(v) for v in c)


def rgb(h): return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def far(a, b): return int(np.abs(np.asarray(a, int) - np.asarray(b, int)).max())


def radius(inside, side):
    """The radius that best fits a corner. inside[y][x] is true for the shape's pixels, the corner at 0,0."""
    n = min(inside.shape[0], inside.shape[1])
    first = np.array([int(np.argmax(r)) if r.any() else n for r in inside[:n]], float)
    if n < 2: return 0.0
    if first[0] <= 1 and first[:3].max() <= 1: return 0.0
    y = np.arange(n) + 0.5
    best, which = None, 0.0
    for r in np.arange(0, side + 0.5, 0.5):
        want = np.where(y < r, r - np.sqrt(np.maximum(0, r * r - (r - y) ** 2)), 0)
        err = np.minimum(np.abs(np.minimum(want, n) - first), 12).mean()
        if best is None or err < best - 1e-6: best, which = err, r
    return which if best < 2.5 else None


def mode(p):
    """The commonest colour of some pixels, and the share of them that have it."""
    q, c = np.unique(p.reshape(-1, 3) >> 1, axis=0, return_counts=True)
    top = q[c.argmax()] * 2
    near = p.reshape(-1, 3)[np.abs(p.reshape(-1, 3).astype(int) - top).max(1) <= 3]
    return np.median(near, axis=0).astype(int), len(near) / max(1, p.size // 3)


def surface(img, rect):
    """The plain-coloured shape that fills a box or most of it, if it stands out from what is around: colour, box, corner radii, all in pixels."""
    H, W = img.shape[:2]
    l, t, r, b = (int(round(v)) for v in (rect[0], rect[1], rect[0] + rect[2], rect[1] + rect[3]))
    l, t, r, b = max(l, 0), max(t, 0), min(r, W), min(b, H)
    if r - l < 16 or b - t < 16: return None
    fill, share = mode(img[t:b:2, l:r:2])
    if share < 0.35: return None
    same = np.abs(img[t:b, l:r].astype(int) - fill).max(2) <= 5
    h3, w3 = (b - t) // 3, (r - l) // 3
    cols, rows = np.where(same[h3:b - t - h3].mean(0) > 0.45)[0], np.where(same[:, w3:r - l - w3].mean(1) > 0.45)[0]
    if not len(cols) or not len(rows): return None
    l, r, t, b = l + cols[0], l + cols[-1] + 1, t + rows[0], t + rows[-1] + 1
    if r - l < 16 or b - t < 16 or (r - l) * (b - t) < 0.5 * rect[2] * rect[3]: return None
    same = np.abs(img[t:b, l:r].astype(int) - fill).max(2) <= 5
    if same.mean() < 0.5: return None
    mid = same[:, same.shape[1] // 16:-(same.shape[1] // 16) or None].mean(0), same[same.shape[0] // 16:-(same.shape[0] // 16) or None].mean(1)
    if min(m.min() for m in mid) < 0.1: return None
    xs, ys = [l + (r - l) * k // 8 for k in (3, 4, 5)], [t + (b - t) * k // 8 for k in (3, 4, 5)]
    edges = [(t - 4 >= 0, [img[max(t - 4, 0), x] for x in xs]), (b + 3 < H, [img[min(b + 3, H - 1), x] for x in xs]), (l - 4 >= 0, [img[y, max(l - 4, 0)] for y in ys]), (r + 3 < W, [img[y, min(r + 3, W - 1)] for y in ys])]
    apart = [sum(far(fill, o) > 3 for o in out) >= 2 for ok, out in edges if ok]
    if len(apart) < 2 or sum(apart) < min(3, len(apart)): return None
    faint = max(max(far(fill, o) for o in out) for ok, out in edges if ok) <= 8
    side = min(r - l, b - t) / 2
    n = int(min(side, 130))
    part = img[t:b, l:r].astype(int)
    to_fill = np.abs(part - fill).sum(2)
    radii = []
    for turn in (lambda m: m, lambda m: m[:, ::-1], lambda m: m[::-1, ::-1], lambda m: m[::-1]):
        c, d = turn(part)[:n, :n], turn(to_fill)[:n, :n]
        radii.append(0.0 if far(c[0, 0], fill) <= 5 else radius(d <= np.abs(c - c[0, 0]).sum(2), side))
    if faint and not any(radii): return None
    return {"fill": hexa(fill), "radii": radii, "box": (l, t, r - l, b - t)}


def ink(img, rect, fill=None):
    """The colour furthest from the background in a box: what its text or icon is drawn in."""
    ix, iy = rect[2] * 0.15, rect[3] * 0.15
    l, t, r, b = (int(v) for v in (max(rect[0] + ix, 0), max(rect[1] + iy, 0), rect[0] + rect[2] - ix, rect[1] + rect[3] - iy))
    p = img[t:b, l:r].reshape(-1, 3).astype(int)
    if len(p) < 9: return None
    q, c = np.unique(p >> 2, axis=0, return_counts=True)
    back = np.array([int(fill[i:i + 2], 16) for i in (1, 3, 5)]) if fill else q[c.argmax()] * 4 + 2
    d = np.abs(q * 4 + 2 - back).sum(1) * (c >= max(3, len(p) // 2000))
    if d.max() < 24: return None
    near = p[(np.abs(p - (q[d.argmax()] * 4 + 2)).max(1) <= 3)]
    return hexa(np.median(near, axis=0)) if len(near) else None



def elements(img=None, text=True):
    """All visible elements. Each: window, class, id, text, rect in dp, and what is known of padding, type, colour, surface."""
    views = [e for e in windows() if e["shown"] and e["rect"][2] >= 1 and e["rect"][3] >= 1]
    shade = {"NotificationShade", "StatusBar"}
    if any(e["window"] == "NotificationShade" for e in views) and dev.foreground() == "NotificationShade":
        views = [e for e in views if e["window"] in shade]
    acc = dev.nodes() if text else []
    used = set()
    def key(r): return tuple(int(round(v)) for v in r)
    spots = {}
    for e in views: spots.setdefault(key(e["rect"]), []).append(e)
    for i, n in enumerate(acc):
        same = [e for e in spots.get(tuple(n["rect"]), []) if not e.get("node")]
        pick = next((e for e in same if n["id"] and e["id"] == n["id"]), None) or next((e for e in same if e["class"] == n["class"] or "sp" in e), None) or (same[0] if same and (n["text"] or n["desc"]) else None)
        if pick:
            pick["node"] = n
            used.add(i)
    hosts = [e for e in views if "ComposeView" in e["class"] or "ComposeView" in e.get("id", "")]
    extra = []
    for i, n in enumerate(acc):
        l, t, w, h = n["rect"]
        if i in used or w < 1 or h < 1: continue
        host = next((e for e in reversed(hosts) if e["rect"][0] - 2 <= l and e["rect"][1] - 2 <= t and l + w <= e["rect"][0] + e["rect"][2] + 2 and t + h <= e["rect"][1] + e["rect"][3] + 2), None)
        if host is None or (l, t, w, h) == key(host["rect"]): continue
        extra.append({"window": host["window"], "depth": host["depth"] + 1, "class": "compose:" + n["class"], "id": n["id"], "rect": tuple(map(float, n["rect"])), "alpha": 1, "pad": [0] * 4, "margin": [0] * 4,
                      "elevation": 0, "clickable": n["clickable"], "selected": n["selected"], "activated": False, "scale": 1, "rotation": 0, "node": n, "host": id(host)})
    merged = {}
    for x in extra:
        k = (x["host"], x["rect"])
        if k not in merged: merged[k] = x; continue
        m, n = merged[k], dict(merged[k]["node"])
        o = x["node"]
        for f in ("text", "desc", "id"): n[f] = n[f] or o[f]
        for f in ("clickable", "selected"): n[f] = n[f] or o[f]
        if o["checkable"]: n["checkable"], n["checked"] = True, o["checked"]
        m["node"], m["id"], m["clickable"], m["selected"] = n, n["id"], n["clickable"], n["selected"]
        if m["class"] == "compose:View": m["class"] = x["class"]
    extra = list(merged.values())
    all_ = []
    for e in views:
        all_.append(e)
        all_ += [x for x in extra if x["host"] == id(e)]
    a = None if img is None else np.asarray(img)
    stack = []
    for e in all_:
        n = e.pop("node", None)
        e.pop("host", None)
        e["text"] = n["text"] if n else ""
        e["desc"] = n["desc"] if n else ""
        if n:
            e["clickable"] = e["clickable"] or n["clickable"]
            if n["checkable"]: e["checked"] = n["checked"]
        if a is not None:
            s = surface(a, e["rect"])
            while stack and stack[-1][0] >= e["depth"]: stack.pop()
            if s and not any(d_fill[0] == e["window"] and far(rgb(d_fill[1]), rgb(s["fill"])) <= 3 for _, d_fill in stack[-1:]):
                e["fill"], e["radii"], e["box"] = s["fill"], s["radii"], s["box"]
                stack.append((e["depth"], (e["window"], s["fill"])))
            if "sp" not in e and (e["class"].startswith("compose:") and e["text"] or "Image" in e["class"]) and e["rect"][3] < 400:
                c = ink(a, e["rect"], e.get("fill"))
                if c: e["ink"] = c
    return all_


def dp(v):
    v = round(v / D, 1)
    return "%d" % v if v == int(v) else "%.1f" % v


def corner(radii):
    if any(r is None for r in radii): known = [dp(r) if r is not None else "?" for r in radii]
    else: known = [dp(round(r)) for r in radii]
    return known[0] if len(set(known)) == 1 else "/".join(known)


def describe(e, roles=None):
    roles = roles or {}
    def named(c):
        rgb = c[-6:].upper()
        r = roles.get(rgb)
        a = "" if len(c) < 9 or c[1:3] == "FF" else " alpha %d%%" % round(int(c[1:3], 16) / 2.55)
        return "#" + rgb + (" " + r if r else "") + a
    x, y, w, h = e["rect"]
    s = [e["class"] + ("#" + e["id"] if e["id"] else "")]
    if e["text"]: s.append('"%s"' % e["text"].replace("\n", " ⏎ ")[:90])
    elif e["desc"]: s.append("(%s)" % e["desc"].replace("\n", " ")[:70])
    s.append("@%s,%s %s×%s" % (dp(x), dp(y), dp(w), dp(h)))
    if "sp" in e and (e["text"] or "Button" not in e["class"]): s.append("text %gsp %s%s" % (round(e["sp"]) if abs(e["sp"] - round(e["sp"])) < 0.2 else round(e["sp"], 1), named(e["color"]), {1: " bold", 2: " italic"}.get(e["style"], "")))
    if "ink" in e: s.append("ink " + named(e["ink"]))
    if "fill" in e:
        inset = max(abs(p - q) for p, q in zip(e["box"], e["rect"])) > 4
        s.append("fill %s%s radius %s" % (named(e["fill"]), " drawn @%s,%s %s×%s" % tuple(dp(v) for v in e["box"]) if inset else "", corner(e["radii"])))
    if any(e["pad"]): s.append("pad " + ",".join(dp(v) for v in e["pad"]))
    if any(e["margin"]): s.append("margin " + ",".join(dp(v) for v in e["margin"]))
    if e["elevation"]: s.append("elevation " + dp(e["elevation"]))
    if e["alpha"] < 0.98: s.append("alpha %.2f" % e["alpha"])
    if abs(e["scale"] - 1) > 0.01: s.append("scale %.2f" % e["scale"])
    if e["clickable"]: s.append("clickable")
    if "checked" in e: s.append("on" if e["checked"] else "off")
    if e["selected"]: s.append("selected")
    return "  ".join(s)


def plain(e):
    """A wrapper that says nothing about the design."""
    return not (e["text"] or e["desc"] or "fill" in e or "sp" in e or "ink" in e or any(e["pad"]) or e["elevation"] or e["clickable"] or (e["id"] and any(e["margin"])) or "Image" in e["class"])


def listing(els, roles=None, only=None, everything=False, img=None):
    lines, window = [], None
    stack = []
    want = re.compile(re.escape(only), re.I) if only else None
    for e in els:
        if e["window"] != window:
            window, stack = e["window"], []
            head = "\n[%s]" % window
            big = max((x for x in els if x["window"] == window), key=lambda x: x["rect"][2] * x["rect"][3])["rect"]
            if img is not None and big[3] > 1200:
                c, share = mode(np.asarray(img)[300::4, ::4])
                if share > 0.1: head += "  commonest colour %s %s, %d%% of the screen" % (hexa(c), (roles or {}).get(hexa(c)[1:], ""), share * 100)
        while stack and stack[-1] >= e["depth"]: stack.pop()
        if not everything and plain(e): continue
        d = describe(e, roles)
        level = len(stack)
        stack.append(e["depth"])
        if want and not want.search(d + " " + window): continue
        if head: lines.append(head); head = None
        lines.append("  " * (level + 1) + d)
    return "\n".join(lines).strip()
