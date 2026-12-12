"""A redline: the screen with every element's box, its size, and the gaps between neighbours drawn on it, as in a designer's handoff."""
import re
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import device as dev, tokens as tok, views

KINDS = {"text": (30, 120, 255), "surface": (230, 0, 120), "image": (0, 170, 80), "other": (255, 140, 0)}
GAP = (255, 40, 40)


def kind(e):
    if e["text"] and ("sp" in e or e["class"].startswith("compose:")): return "text"
    if "fill" in e: return "surface"
    if "Image" in e["class"] or "ink" in e: return "image"
    return "other"


def parents(els):
    """Index of each element's parent in the flat, drawn-order list (-1 for a window's root)."""
    out, stack, window = [], [], None
    for i, e in enumerate(els):
        if e["window"] != window: window, stack = e["window"], []
        while stack and els[stack[-1]]["depth"] >= e["depth"]: stack.pop()
        out.append(stack[-1] if stack else -1)
        stack.append(i)
    return out


def inside(r, box, slack=1):
    return r[0] >= box[0] - slack and r[1] >= box[1] - slack and r[0] + r[2] <= box[0] + box[2] + slack and r[1] + r[3] <= box[1] + box[3] + slack


def gaps(els, par, chosen):
    """Gaps between neighbouring children of one parent: [(a, b, axis, gap px)], a before b."""
    kids = {}
    for i in chosen: kids.setdefault(par[i], []).append(i)
    out = []
    for p, ids in kids.items():
        for axis in (1, 0):
            o = 1 - axis
            ids_ = sorted(ids, key=lambda i: els[i]["rect"][axis])
            for n, a in enumerate(ids_):
                ra = els[a]["rect"]
                for b in ids_[n + 1:]:
                    rb = els[b]["rect"]
                    lap = min(ra[o] + ra[o + 2], rb[o] + rb[o + 2]) - max(ra[o], rb[o])
                    if lap < 0.3 * min(ra[o + 2], rb[o + 2]): continue
                    g = rb[axis] - (ra[axis] + ra[axis + 2])
                    if g >= -0.5: out.append((a, b, axis, max(g, 0.0)))
                    break
    return out


def draw_label(draw, xy, text, colour, font, taken, limit):
    w, h = draw.textbbox((0, 0), text, font=font)[2:]
    x, y = xy
    for dy in (0, -h - 2, h + 2, 2 * (h + 2)):
        box = (x, y + dy, x + w + 4, y + dy + h + 2)
        if box[2] > limit[0]: box = (limit[0] - w - 4, box[1], limit[0], box[3])
        if not any(box[0] < t[2] and t[0] < box[2] and box[1] < t[3] and t[1] < box[3] for t in taken):
            draw.rectangle(box, fill=colour)
            draw.text((box[0] + 2, box[1]), text, fill="white", font=font)
            taken.append(box)
            return True
    return False


def name_of(e):
    n = e["class"] + ("#" + e["id"] if e["id"] else "")
    return n + (' "%s"' % e["text"][:30] if e["text"] else " (%s)" % e["desc"][:30] if e["desc"] else "")


def redline(target=None):
    """target: None for the whole screen, text/description/id of one element, or x,y,w,h in dp."""
    dev.ready()
    img = dev.screenshot()
    roles = tok.by_colour()
    els = views.elements(img)
    par = parents(els)
    D = dev.DENSITY
    focus = None
    if target:
        m = re.fullmatch(r"\s*(-?[\d.]+)[,\s]+(-?[\d.]+)[,\s]+([\d.]+)[,\sx×]+([\d.]+)\s*", target)
        if m: region = tuple(float(v) * D for v in m.groups())
        else:
            w = dev.plain(target)
            hit = [i for i, e in enumerate(els) if any(w == dev.plain(str(e.get(k) or "")) for k in ("text", "desc", "id"))] or \
                  [i for i, e in enumerate(els) if any(w in dev.plain(str(e.get(k) or "")) for k in ("text", "desc", "id"))]
            if not hit: raise dev.PixelError("nothing on screen is called %r" % target)
            focus = hit[0]
            while par[focus] >= 0 and not (els[focus]["clickable"] or "fill" in els[focus]) and els[par[focus]]["rect"][3] < 600: focus = par[focus]
            region = els[focus]["rect"]
    else: region = (0, 0, img.width, img.height)
    chosen = [i for i, e in enumerate(els) if inside(e["rect"], region) and e["rect"][2] >= 4 and e["rect"][3] >= 4 and (focus is None or i != focus) and not views.plain(e)]
    keep = set(chosen)
    for i, e in enumerate(els):
        if i not in keep and inside(e["rect"], region) and e["rect"][2] >= 8 and e["rect"][3] >= 8 and i != focus and (e["clickable"] or any(p == i for p in (par[j] for j in chosen))):
            keep.add(i)
    chosen = sorted(keep)
    spot = {}
    for i in chosen: spot[tuple(round(v) for v in els[i]["rect"])] = i
    chosen = sorted(set(spot.values()))
    if focus is not None: chosen = sorted(set(chosen) | {focus})
    l, t = max(0, int(region[0]) - 40), max(0, int(region[1]) - 40)
    r, b = min(img.width, int(region[0] + region[2]) + 40), min(img.height, int(region[1] + region[3]) + 40)
    k = min(3.0, 1500 / max(r - l, b - t))
    k = max(k, 0.6)
    base = img.crop((l, t, r, b)).resize((round((r - l) * k), round((b - t) * k)), Image.LANCZOS)
    pic = Image.blend(base, Image.new("RGB", base.size, "white"), 0.35)
    draw = ImageDraw.Draw(pic)
    font = ImageFont.load_default(max(11, min(18, round(11 * k))))
    S = lambda x, y: ((x - l) * k, (y - t) * k)
    taken = []
    order = sorted(chosen, key=lambda i: -els[i]["rect"][2] * els[i]["rect"][3])
    for i in order:
        e = els[i]
        x, y, w, h = e["box"] if "fill" in e else e["rect"]
        c = KINDS[kind(e)]
        draw.rectangle((*S(x, y), *(v - 1 for v in S(x + w, y + h))), outline=c, width=2 if kind(e) != "other" else 1)
    for i in order[::-1]:
        e = els[i]
        x, y, w, h = e["box"] if "fill" in e else e["rect"]
        if focus is None and kind(e) == "other": continue
        label = "%sx%s" % (views.dp(w), views.dp(h))
        if "fill" in e and any(e["radii"]): label += " r" + views.corner(e["radii"])
        if "sp" in e and e["text"]: label += " %gsp" % round(e["sp"], 1)
        draw_label(draw, (S(x, y)[0], S(x, y)[1] - font.size - 3 if h * k < 3 * font.size else S(x, y)[1] + 1), label, KINDS[kind(e)], font, taken, pic.size)
    lines = []
    for a, b_, axis, g in gaps(els, par, chosen):
        ra, rb = els[a]["rect"], els[b_]["rect"]
        o = 1 - axis
        mid = (max(ra[o], rb[o]) + min(ra[o] + ra[o + 2], rb[o] + rb[o + 2])) / 2
        p0 = ra[axis] + ra[axis + 2]
        if axis == 1: seg = (S(mid, p0), S(mid, p0 + g))
        else: seg = (S(p0, mid), S(p0 + g, mid))
        if g > 0.4:
            draw.line(seg, fill=GAP, width=2)
            for end in seg: draw.ellipse((end[0] - 3, end[1] - 3, end[0] + 3, end[1] + 3), fill=GAP)
            draw_label(draw, (seg[1][0] + 4, (seg[0][1] + seg[1][1]) / 2 - font.size / 2) if axis == 1 else ((seg[0][0] + seg[1][0]) / 2 - 8, seg[0][1] + 4), views.dp(g), GAP, font, taken, pic.size)
    if focus is not None and len(chosen) > 1:
        fe = els[focus]
        fx, fy, fw, fh = fe["box"] if "fill" in fe else fe["rect"]
        inner = [els[i]["rect"] for i in chosen if i != focus]
        cx, cy = min(r_[0] for r_ in inner), min(r_[1] for r_ in inner)
        cr, cb = max(r_[0] + r_[2] for r_ in inner), max(r_[1] + r_[3] for r_ in inner)
        my, mx = (max(fy, cy) + min(fy + fh, cb)) / 2, (max(fx, cx) + min(fx + fw, cr)) / 2
        for (a_, b2), lab in (((S(fx, my), S(cx, my)), cx - fx), ((S(cr, my), S(fx + fw, my)), fx + fw - cr), ((S(mx, fy), S(mx, cy)), cy - fy), ((S(mx, cb), S(mx, fy + fh)), fy + fh - cb)):
            if lab <= 0.4: continue
            draw.line((a_, b2), fill=GAP, width=2)
            for end in (a_, b2): draw.ellipse((end[0] - 3, end[1] - 3, end[0] + 3, end[1] + 3), fill=GAP)
            draw_label(draw, ((a_[0] + b2[0]) / 2 - 8, (a_[1] + b2[1]) / 2 + 3), views.dp(lab), GAP, font, taken, pic.size)
        lines.append("%s: drawn @%s,%s %sx%s, content inset %s (left, top, right, bottom)" % (name_of(fe), views.dp(fx), views.dp(fy), views.dp(fw), views.dp(fh), ",".join(views.dp(v) for v in (cx - fx, cy - fy, fx + fw - cr, fy + fh - cb))))
    kids = {}
    for i in chosen: kids.setdefault(par[i], []).append(i)
    gl = {}
    for a, b_, axis, g in gaps(els, par, chosen): gl.setdefault(par[a], []).append((axis, g))
    def name(i): return name_of(els[i])
    for p, ids in sorted(kids.items(), key=lambda kv: min(els[i]["rect"][1] for i in kv[1])):
        if len(ids) < 2 and p not in gl: continue
        pr = els[p]["rect"] if p >= 0 else (0, 0, img.width, img.height)
        box = [els[i]["rect"] for i in ids]
        inset = (min(r_[0] for r_ in box) - pr[0], min(r_[1] for r_ in box) - pr[1], pr[0] + pr[2] - max(r_[0] + r_[2] for r_ in box), pr[1] + pr[3] - max(r_[1] + r_[3] for r_ in box))
        g = gl.get(p, [])
        v, h_ = [x for a_, x in g if a_ == 1], [x for a_, x in g if a_ == 0]
        lines.append("%s @%s,%s %s×%s: %d inside, content inset %s" % (name(p) if p >= 0 else "screen", *(views.dp(z) for z in pr), len(ids), ",".join(views.dp(max(z, 0)) for z in inset)))
        if v: lines.append("    gaps one under another: " + ", ".join(views.dp(x) for x in v))
        if h_: lines.append("    gaps side by side: " + ", ".join(views.dp(x) for x in h_))
        sizes = sorted({(views.dp(r_[2]), views.dp(r_[3])) for r_ in box})
        if len(ids) > 2 and len(sizes) <= 3: lines.append("    sizes: " + ", ".join("%s×%s" % s for s in sizes))
    lines.append("redline (%s): %s" % ("blue text, pink surfaces, green icons and pictures, orange other; red: gaps in dp", dev.save(pic, "redline.png")))
    return "\n".join(lines), [pic]
