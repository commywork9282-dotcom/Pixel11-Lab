"""What an agent can ask for. Every function returns (text, [images]); the command line and the MCP server are two faces of these."""
import glob, os, re, subprocess, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import device as dev, motion as film, tokens as tok, views


def status():
    dev.ready()
    t = tok.theme()
    return "running; on screen: %s; %s theme, style %s, seed %s (%s); 411x923 dp, 1 dp = 2.625 px; files go to %s; offline reference: %s" % (
        dev.foreground(), "dark" if t["dark"] else "light", t["style"], t["seed"], t["spec"], dev.OUT, dev.KIT), []


def screen(name=None):
    dev.ready()
    img = dev.screenshot()
    return "%s\nsaved: %s" % (dev.foreground(), dev.save(img, (name or "screen") + ".png")), [img]


def do(actions, look=True):
    dev.ready()
    dev.do(actions)
    return screen() if look else ("done; on screen: " + dev.foreground(), [])


def elements(find=None, everything=False):
    dev.ready()
    img = dev.screenshot()
    text = views.listing(views.elements(img), tok.by_colour(), find, everything, img)
    return (text or "nothing found") + "\n\n(@x,y width×height in dp; a fill or radius is measured from the picture, the rest comes from the system)", []


def parse_box(s):
    m = re.fullmatch(r"\s*(-?[\d.]+)[,\s]+(-?[\d.]+)[,\s]+([\d.]+)[,\sx×]+([\d.]+)\s*", s)
    return tuple(float(v) * dev.DENSITY for v in m.groups()) if m else None


def colours(a, names, n=8):
    p = a.reshape(-1, 3)
    q, idx, c = np.unique(p >> 1, axis=0, return_inverse=True, return_counts=True)
    out = []
    for i in c.argsort()[::-1]:
        col = views.hexa(np.median(p[idx.ravel() == i], axis=0))
        if any(views.far(views.rgb(col), views.rgb(o[0])) < 10 for o in out): continue
        out.append((col, 100 * c[i] / len(p)))
        if len(out) == n: break
    lines = []
    for col, share in out:
        near = min(names, key=lambda k: views.far(views.rgb("#" + k), views.rgb(col)))
        d = views.far(views.rgb("#" + near), views.rgb(col))
        lines.append("  %s %5.1f%%  %s" % (col, share, names[near] if d <= 1 else "close to %s #%s" % (names[near], near) if d <= 6 else ""))
    return lines


def measure(target):
    """target: 'x,y,w,h' in dp, or the text, description or id of something on screen."""
    dev.ready()
    img = dev.screenshot()
    names = tok.by_colour()
    pt = re.fullmatch(r"\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*", target)
    if pt: return point(img, float(pt.group(1)), float(pt.group(2)), names)
    rect = parse_box(target)
    els = views.elements(img)
    lines = []
    if rect is None:
        w = dev.plain(target)
        fits = lambda f: [e for e in els if any(f(dev.plain(str(e.get(k, "")))) for k in ("text", "desc", "id") if e.get(k))]
        hit = fits(lambda s: s == w) or fits(lambda s: w in s)
        if not hit: raise dev.PixelError("nothing on screen is called %r; ask for the elements, or give x,y,w,h in dp" % target)
        rect = hit[0]["rect"]
        lines += [views.describe(e, names) for e in hit[:6]]
    x, y, w, h = rect
    around = [e for e in els if e["rect"][0] <= x + 1 and e["rect"][1] <= y + 1 and e["rect"][0] + e["rect"][2] >= x + w - 1 and e["rect"][1] + e["rect"][3] >= y + h - 1 and "fill" in e and e["rect"] != rect]
    if around: lines.append("lies on: " + views.describe(around[-1], names))
    a = np.asarray(img)
    s = views.surface(a, rect)
    lines.append("surface: " + ("%s %s, corner radius %s dp (top left/top right/bottom right/bottom left)" % (s["fill"], names.get(s["fill"][1:], ""), "/".join("?" if r is None else views.dp(round(r)) for r in s["radii"])) if s else "not a separate surface"))
    l, t, r, b = max(int(x), 0), max(int(y), 0), min(int(x + w), img.width), min(int(y + h), img.height)
    if r - l < 1 or b - t < 1: raise dev.PixelError("that box is off the screen")
    lines += ["colours in the box:"] + colours(a[t:b, l:r], names)
    crop = img.crop((max(l - 12, 0), max(t - 12, 0), min(r + 12, img.width), min(b + 12, img.height)))
    k = max(1, min(6, 900 // max(crop.size)))
    if k > 1: crop = crop.resize((crop.width * k, crop.height * k), Image.NEAREST)
    lines.append("crop, %d times enlarged: %s" % (k, dev.save(crop, "measure.png")))
    return "\n".join(lines), [crop]


def point(img, x, y, names):
    """Everything under one point, outermost first, and the colour there."""
    X, Y = x * dev.DENSITY, y * dev.DENSITY
    if not (0 <= X < img.width and 0 <= Y < img.height): raise dev.PixelError("%g,%g is off the screen, which is 411x923 dp" % (x, y))
    els = views.elements(img)
    under = [e for e in els if e["rect"][0] <= X < e["rect"][0] + e["rect"][2] and e["rect"][1] <= Y < e["rect"][1] + e["rect"][3]]
    c = views.hexa(img.getpixel((int(X), int(Y))))
    lines = ["at %g,%g dp the picture is %s %s" % (x, y, c, names.get(c[1:], ""))]
    if not under: lines.append("no element: only the background or wallpaper")
    for e in under: lines.append("  " * min(e["depth"], 12) + views.describe(e, names))
    return "\n".join(lines), []


def press(target):
    """What pressing does to an element: the state layer's colour, strength and shape. The finger is lifted by cancelling, so nothing is clicked."""
    dev.ready()
    X, Y = dev.locate(target)
    names = tok.by_colour()
    img = dev.screenshot()
    els = views.elements(img)
    hit = [e for e in els if e["clickable"] and e["rect"][0] <= X < e["rect"][0] + e["rect"][2] and e["rect"][1] <= Y < e["rect"][1] + e["rect"][3]]
    el = min(hit, key=lambda e: e["rect"][2] * e["rect"][3]) if hit else None
    l, t, w, h = el["rect"] if el else (X - 120, Y - 120, 240, 240)
    pad = 24
    box = (int(max(0, l - pad)), int(max(0, t - pad)), int(min(1080, l + w + pad)), int(min(2424, t + h + pad)))
    area = (box[0], box[1], box[2] - box[0], box[3] - box[1])
    f = dev.Frames()
    old = dev.sh("settings get secure long_press_timeout").strip()
    try:
        dev.sh("settings put secure long_press_timeout 20000")
        before = f.take(1, area).astype(np.int16)
        p_ = subprocess.Popen(["adb", "-s", dev.SERIAL, "shell", "input motionevent DOWN %d %d" % (X, Y)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0, first, last, prev, quiet = time.time(), None, None, before, time.time()
        while time.time() - t0 < 6:
            now, cur = time.time(), f.take(1, area).astype(np.int16)
            if np.abs(cur - prev).max() > 3:
                first = first or now
                last, quiet, prev = now, now, cur
            elif first and now - quiet > 0.8: break
            time.sleep(0.01)
        p_.wait(10)
        held = prev
    finally:
        dev.sh("input motionevent CANCEL %d %d; settings put secure long_press_timeout %s" % (X, Y, old if old.isdigit() else 400))
    diff = np.abs(held - before).max(2) > 3
    lines = ["pressing " + (views.describe(el, names) if el else "%s (nothing clickable there)" % target)]
    if first is None or diff.mean() < 0.001:
        lines.append("nothing changed while it was held: no pressed state, or one too faint to see")
    else:
        lines.append("the pressed state builds up over %d ms" % ((last - first) * 1000))
        ys, xs = np.where(diff)
        lines.append("what changed lies within @%s,%s %s×%s dp" % (views.dp(area[0] + xs.min()), views.dp(area[1] + ys.min()), views.dp(xs.max() - xs.min() + 1), views.dp(ys.max() - ys.min() + 1)))
        q, inv, cnt = np.unique(before[diff] >> 2, axis=0, return_inverse=True, return_counts=True)
        group = diff.copy()
        group[diff] = inv.ravel() == cnt.argmax()
        B = np.median(before[group], axis=0)
        pq, pc = np.unique(held[group] >> 1, axis=0, return_counts=True)
        P = np.median(held[group][np.abs(held[group] - pq[pc.argmax()] * 2).max(1) <= 3], axis=0)
        cands = []
        for col, role in list(tok_roles().items()) + [("#000000", "black"), ("#FFFFFF", "white")]:
            L = np.array(views.rgb(col), float)
            d = L - B
            if (d * d).sum() < 300: continue
            al = float((d * (P - B)).sum() / (d * d).sum())
            if 0.01 < al <= 1: cands.append((float(np.abs(B + al * d - P).max()), al, role, col))
        cands.sort()
        lines.append("over %s %s it turns %s %s" % (views.hexa(B), names.get(views.hexa(B)[1:], ""), views.hexa(P), names.get(views.hexa(P)[1:], "")))
        if cands and cands[0][0] <= 4:
            e_, al, role, col = cands[0]
            lines.append("that is %s %s laid over at %.0f%%%s" % (role, col, al * 100, " (or " + ", ".join("%s %.0f%%" % (r, a_ * 100) for e2, a_, r, _ in cands[1:3] if e2 <= 4) + ")" if any(c[0] <= 4 for c in cands[1:3]) else ""))
        else: lines.append("no theme colour laid over it explains the change: the shape or colour itself changes")
        layer = group & (np.abs(held - P).max(2) <= 4)
        if layer.sum() > 30:
            ly, lx = np.where(layer)
            w_, h_ = lx.max() - lx.min() + 1, ly.max() - ly.min() + 1
            s_ = views.surface(held.astype(np.uint8), (max(0, lx.min() - 6), max(0, ly.min() - 6), min(area[2], w_ + 12), min(area[3], h_ + 12)))
            lines.append("the layer: @%s,%s %s×%s dp%s" % (views.dp(area[0] + lx.min()), views.dp(area[1] + ly.min()), views.dp(w_), views.dp(h_), ", corner radius %s dp" % views.corner(s_["radii"]) if s_ and None not in s_["radii"] else ""))
        rest = diff & ~layer & ~group
        if rest.mean() > 0.01: lines.append("other parts change too (%d%% of the box): compare the pictures" % (100 * rest.mean()))
    k = max(1, min(4, 700 // max(area[2:])))
    pics = [Image.fromarray(a_.astype(np.uint8)).resize((area[2] * k, area[3] * k), Image.NEAREST) for a_ in (before, held)]
    sheet = Image.new("RGB", (pics[0].width * 2 + 24, pics[0].height + 34), "white")
    dr = ImageDraw.Draw(sheet)
    for n, (label, im) in enumerate(zip(("normal", "pressed"), pics)):
        dr.text((n * (im.width + 24) + 4, 4), label, fill="black", font=ImageFont.load_default(20))
        sheet.paste(im, (n * (im.width + 24), 30))
    lines.append("normal and pressed, %d times enlarged: %s" % (k, dev.save(sheet, "press.png")))
    return "\n".join(lines), [sheet]


def tok_roles():
    """Role colours in force, by colour: {#RRGGBB: role}."""
    return {"#" + c: r for c, r in tok.by_colour().items()}


def find(query, limit=60):
    """The saved screen specifications (kit/screens) searched for lines holding every word: works with the guest off."""
    words = query.lower().split()
    out = []
    for f in sorted(glob.glob(os.path.join(dev.KIT, "screens", "*", "*.txt"))):
        theme, screen_ = f.split(os.sep)[-2], os.path.basename(f)[:-4]
        for line in open(f, encoding="utf8"):
            if all(w in line.lower() for w in words): out.append("%s/%s: %s" % (theme, screen_, line.strip()))
    if not out: return "no line of the saved screens holds all of: %s" % query, []
    return "\n".join(out[:limit]) + ("\n… %d more; add a word, or 'night' or 'day'" % (len(out) - limit) if len(out) > limit else ""), []


def motion(action, slow=5, area=None):
    dev.ready()
    if not 1 <= float(slow) <= 20: raise dev.PixelError("slow is 1 to 20")
    box = None
    if area:
        p = parse_box(area)
        if not p: raise dev.PixelError("an area is x,y,w,h in dp")
        x, y = max(0, int(p[0])), max(0, int(p[1]))
        box = (x, y, min(1080, int(p[0] + p[2])) - x, min(2424, int(p[1] + p[3])) - y)
        if min(box[2:]) < 8: raise dev.PixelError("that area is off the screen or too small")
    return film.study(action, float(slow), box)


def theme(dark=None, seed=None, style=None, reset=False):
    dev.ready()
    if dark is not None or seed or style or reset: tok.set_theme(dark, seed, style, reset)
    t, r = tok.theme(), tok.roles()
    return "%s theme, style %s, seed %s, %s\n%s" % ("dark" if t["dark"] else "light", t["style"], t["seed"], t["spec"], "\n".join("  %-24s %s" % (n, r[n]) for n in sorted(r))), []


def tokens(query): return tok.search(query), []


def resource(package, kind, names):
    dev.ready()
    d = tok.resource(package, kind, names)
    if kind in ("style", "theme"):
        lines = []
        day, night = d["day"], d["night"]
        groups = {names if isinstance(names, str) else names[0]: (day, night)} if kind == "theme" else {k: (day[k], night[k]) for k in day}
        for g, (a, b) in groups.items():
            lines.append(g)
            if isinstance(a, str): lines.append("  " + a); continue
            for k in a: lines.append("  %s = %s" % (k, a[k] if a[k] == b.get(k) else "day %s  night %s" % (a[k], b.get(k))))
        note = "\n(colours taken from the wallpaper show their factory value here: the real ones are under the theme's roles)"
        return "\n".join(lines) + note, []
    return "\n".join("%s\n%s" % (k, v if isinstance(v, str) else "\n".join(v)) for k, v in d.items()), []


def compare(image, screen_box=None, image_box=None):
    """Puts a picture of one's own work next to the phone's screen. Boxes x,y,w,h: the screen's in dp, the image's in its pixels."""
    dev.ready()
    try: theirs = Image.open(image).convert("RGB")
    except OSError as e: raise dev.PixelError("cannot read %s: %s" % (image, e))
    ours = dev.screenshot()
    names = tok.by_colour()
    def cut(im, b, k):
        if not b: return im
        r = parse_box(b)
        if r is None: raise dev.PixelError("a box is x,y,w,h")
        x, y, w, h = (v / dev.DENSITY * k for v in r)
        c = im.crop((max(0, int(x)), max(0, int(y)), min(im.width, int(x + w)), min(im.height, int(y + h))))
        if c.width < 1 or c.height < 1: raise dev.PixelError("the box %s is outside the picture" % b)
        return c
    ours, theirs = cut(ours, screen_box, dev.DENSITY), cut(theirs, image_box, 1)
    text = ["Pixel %.0f×%.0f dp:" % (ours.width / dev.DENSITY, ours.height / dev.DENSITY)] + colours(np.asarray(ours), names) + ["image %d×%d px:" % theirs.size] + colours(np.asarray(theirs), names)
    panels = [("Pixel", ours), ("image", theirs)]
    if abs(ours.width / ours.height - theirs.width / theirs.height) < 0.03 * ours.width / ours.height:
        mine = np.asarray(theirs.resize(ours.size, Image.LANCZOS)).astype(int)
        px = np.asarray(ours).astype(int)
        d = np.abs(mine - px).max(2)
        grey = (px.mean(2, keepdims=True) * 0.35 + 150).repeat(3, 2)
        heat = np.where(d[..., None] > 24, [230, 30, 60], grey).astype(np.uint8)
        heat[(d > 8) & (d <= 24)] = [245, 170, 40]
        panels.append(("difference", Image.fromarray(heat)))
        text.append("laid over each other (the image scaled to the Pixel's): %d%% of the area differs clearly (red), %d%% a little (orange)" % (100 * (d > 24).mean(), 100 * ((d > 8) & (d <= 24)).mean()))
        rows, cols = 12, 6
        H, W = d.shape
        cells = sorted(((d[r * H // rows:(r + 1) * H // rows, c * W // cols:(c + 1) * W // cols] > 24).mean(), r, c) for r in range(rows) for c in range(cols))[::-1]
        ox, oy = (parse_box(screen_box)[:2] if screen_box else (0, 0))
        worst = ["@%d,%d %dx%d (%d%%)" % ((ox + c * W // cols) / dev.DENSITY, (oy + r * H // rows) / dev.DENSITY, W // cols / dev.DENSITY, H // rows / dev.DENSITY, 100 * share) for share, r, c in cells[:5] if share > 0.05]
        if worst: text.append("where they differ most, in dp on the Pixel's screen: " + ", ".join(worst))
    h = 1000
    parts = [(label, p.resize((max(1, round(p.width * h / p.height)), h), Image.LANCZOS) if p.width < 2.2 * p.height else p.resize((1100, max(1, round(p.height * 1100 / p.width))), Image.LANCZOS)) for label, p in panels]
    wide = any(p.width > 1.6 * p.height for _, p in parts)
    size = (max(p.width for _, p in parts), sum(p.height + 34 for _, p in parts)) if wide else (sum(p.width + 16 for _, p in parts), max(p.height for _, p in parts) + 34)
    sheet = Image.new("RGB", size, "white")
    draw, x, y = ImageDraw.Draw(sheet), 0, 0
    for label, p in parts:
        draw.text((x + 6, y + 4), label, fill="black", font=ImageFont.load_default(20))
        sheet.paste(p, (x, y + 30))
        if wide: y += p.height + 34
        else: x += p.width + 16
    text.append("side by side: " + dev.save(sheet, "compare.png"))
    return "\n".join(text), [sheet]
