"""Icons and other drawables: drawn by Android itself, and vectors written out as SVG."""
import json, os, re
from PIL import Image, ImageDraw, ImageFont
from . import device as dev, tokens as tok

TMP = "/data/local/tmp/pd-draw"


def names(pkg):
    """Every drawable name of a package. Kept in out/, as asking takes a few seconds and the firmware does not change."""
    pkg = tok.package(pkg)
    cache = os.path.join(dev.OUT, ".cache", "drawables-%s.json" % pkg)
    if os.path.exists(cache): return json.load(open(cache))
    got = tok.resource(pkg, "names", ["drawable"])["drawable"]
    if pkg != "android": got += ["mipmap/" + n for n in tok.resource(pkg, "names", ["mipmap"]).get("mipmap", [])]
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    json.dump(got, open(cache, "w"))
    return got


def search(pkg, word, limit=150):
    w = word.lower()
    hit = [n for n in names(pkg) if w in n.lower() and not n.startswith("$")]
    if not hit: return "no drawable of %s has %r in its name" % (tok.package(pkg), word)
    return "%d drawables of %s:\n%s%s" % (len(hit), tok.package(pkg), "  ".join(hit[:limit]), "\n… and %d more; use a longer word" % (len(hit) - limit) if len(hit) > limit else "")



def tree(text):
    """The probe's XML listing (one element a line, two spaces of indent a level; a value may run over lines) as nested [tag, attrs, children]."""
    root, stack = [None, {}, []], []
    for m in re.finditer(r'^( *)<([\w:.-]+)((?:\s+[\w:^-]+="[^"]*")*)\s*>', text, re.M):
        depth = len(m.group(1)) // 2
        node = [m.group(2), {k: " ".join(v.split()) for k, v in re.findall(r'([\w:^-]+)="([^"]*)"', m.group(3))}, []]
        del stack[depth:]
        (stack[-1][2] if stack else root[2]).append(node)
        stack.append(node)
    return root[2][0] if root[2] else None


def number(v, default=0.0):
    if v is None: return default
    m = re.match(r"-?[\d.]+(?:[eE]-?\d+)?", v.split(" = ")[-1])
    return float(m.group()) if m else default


NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|[A-Za-z]")


def path(d):
    """Android path data as strict SVG: Android takes arc flags written as 1.0, SVG readers want 0 or 1."""
    d = d.split(" = ")[-1].strip()
    if not re.search(r"[Aa]", d): return d
    out, cmd, k = [], None, 0
    for t in NUM.findall(d):
        if t.isalpha(): cmd, k = t, 0; out.append(t); continue
        if cmd in ("A", "a"):
            if k % 7 in (3, 4): t = "1" if float(t) else "0"
            k += 1
        out.append(t)
    return " ".join(out)


def g(v):
    return ("%.4f" % v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


class Svg:
    def __init__(self, pkg):
        self.pkg, self.defs, self.notes, self.n, self.colours = pkg, [], [], 0, set()

    def paint(self, v, tinted):
        """fill or stroke: (svg colour, opacity, note)."""
        if v is None or v in ("@null", "#00000000"): return "none", 1.0
        val = v.split(" = ")[-1].strip()
        if re.fullmatch(r"#[0-9a-fA-F]{8}", val):
            a = int(val[1:3], 16) / 255
            self.colours.add(val.upper())
            return ("currentColor" if tinted else "#" + val[3:].upper()), a
        if re.fullmatch(r"#[0-9a-fA-F]{6}", val):
            self.colours.add(val.upper())
            return ("currentColor" if tinted else val.upper()), 1.0
        ref = v.split(" = ")[0]
        if ":drawable/" in ref:
            gid = self.gradient(ref)
            if gid: return "url(#%s)" % gid, 1.0
        self.notes.append("%s is drawn as currentColor" % ref.lstrip("?@"))
        return "currentColor", 1.0

    def gradient(self, ref):
        name = ref.lstrip("@")
        got = tok.resource(self.pkg, "xml", [name if ":" in name else "drawable/" + name]).get(name if ":" in name else "drawable/" + name, "")
        t = tree(got) if isinstance(got, str) else None
        if not t or t[0] != "gradient": return None
        a = t[1]
        self.n += 1
        gid = "g%d" % self.n
        stops = [(number(c[1].get("offset")), c[1].get("color", "#ff000000")) for c in t[2] if c[0] == "item"]
        if not stops: stops = [(0.0, a.get("startColor", "#ff000000"))] + ([(0.5, a["centerColor"])] if "centerColor" in a else []) + [(1.0, a.get("endColor", "#ff000000"))]
        def stop(o, c):
            c = c.split(" = ")[-1]
            return '<stop offset="%s" stop-color="#%s" stop-opacity="%s"/>' % (g(o), c[-6:].upper(), g(int(c[1:3], 16) / 255 if len(c) == 9 else 1.0))
        kind = number(a.get("type"), 0)
        if kind == 1 or a.get("type") == "radial":
            head = '<radialGradient id="%s" gradientUnits="userSpaceOnUse" cx="%s" cy="%s" r="%s">' % (gid, g(number(a.get("centerX"))), g(number(a.get("centerY"))), g(number(a.get("gradientRadius"))))
            tail = "</radialGradient>"
        else:
            head = '<linearGradient id="%s" gradientUnits="userSpaceOnUse" x1="%s" y1="%s" x2="%s" y2="%s">' % (gid, *(g(number(a.get(k))) for k in ("startX", "startY", "endX", "endY")))
            tail = "</linearGradient>"
        self.defs.append(head + "".join(stop(o, c) for o, c in stops) + tail)
        return gid

    def node(self, n, tinted, pad):
        tag, a, kids = n
        if tag == "path":
            d = path(a.get("pathData", ""))
            if not d or d.startswith("@"): return []
            fill, fa = self.paint(a.get("fillColor"), tinted)
            stroke, sa = self.paint(a.get("strokeColor"), tinted)
            s = ['d="%s"' % d, 'fill="%s"' % fill]
            if fill != "none" and fa * number(a.get("fillAlpha"), 1) < 1: s.append('fill-opacity="%s"' % g(fa * number(a.get("fillAlpha"), 1)))
            if a.get("fillType") in ("1", "evenOdd"): s.append('fill-rule="evenodd"')
            if stroke != "none":
                width = number(a.get("strokeWidth"))
                s += ['stroke="%s"' % stroke, 'stroke-width="%s"' % g(width) if width > 0 else 'stroke-width="1" vector-effect="non-scaling-stroke"']
                if sa * number(a.get("strokeAlpha"), 1) < 1: s.append('stroke-opacity="%s"' % g(sa * number(a.get("strokeAlpha"), 1)))
                cap = {"0": "butt", "1": "round", "2": "square"}.get(a.get("strokeLineCap"), a.get("strokeLineCap"))
                join = {"0": "miter", "1": "round", "2": "bevel"}.get(a.get("strokeLineJoin"), a.get("strokeLineJoin"))
                if cap and cap != "butt": s.append('stroke-linecap="%s"' % cap)
                if join and join != "miter": s.append('stroke-linejoin="%s"' % join)
                if "strokeMiterLimit" in a: s.append('stroke-miterlimit="%s"' % g(number(a["strokeMiterLimit"])))
            if any(k in a for k in ("trimPathStart", "trimPathEnd")) and (number(a.get("trimPathStart"), 0) > 0 or number(a.get("trimPathEnd"), 1) < 1):
                self.notes.append("a path is trimmed (%s to %s); SVG shows it whole" % (a.get("trimPathStart", "0"), a.get("trimPathEnd", "1")))
            return [pad + "<path %s/>" % " ".join(s)]
        if tag == "group":
            px, py = number(a.get("pivotX")), number(a.get("pivotY"))
            t = []
            tx, ty = number(a.get("translateX")) + px, number(a.get("translateY")) + py
            if tx or ty: t.append("translate(%s %s)" % (g(tx), g(ty)))
            if number(a.get("rotation")): t.append("rotate(%s)" % g(number(a.get("rotation"))))
            sx, sy = number(a.get("scaleX"), 1), number(a.get("scaleY"), 1)
            if sx != 1 or sy != 1: t.append("scale(%s %s)" % (g(sx), g(sy)))
            if px or py: t.append("translate(%s %s)" % (g(-px), g(-py)))
            out = [pad + "<g%s>" % (' transform="%s"' % " ".join(t) if t else "")]
            out += self.children(kids, tinted, pad + "  ")
            return out + [pad + "</g>"]
        return []

    def children(self, kids, tinted, pad):
        out, opened = [], 0
        for k in kids:
            if k[0] == "clip-path":
                self.n += 1
                self.defs.append('<clipPath id="c%d"><path d="%s"/></clipPath>' % (self.n, path(k[1].get("pathData", ""))))
                out.append(pad + '<g clip-path="url(#c%d)">' % self.n)
                opened += 1
                continue
            out += self.node(k, tinted, pad + "  " * opened)
        return out + [pad + "</g>"] * opened


def svg(pkg, xml):
    """(svg text, width dp, height dp, notes) of a vector drawable listed by the probe, or None if it is no vector."""
    t, outer = tree(xml), []
    while t and t[0] != "vector" and len(outer) < 4:
        if t[0] == "layer-list":
            glyph = [k for k in t[2] if k[0] == "item" and k[1].get("drawable", "").startswith("@")]
            if len(glyph) != 1: break
            under = [k[2][0] for k in t[2] if k[0] == "item" and k[2]]
            back = under[0][1].get("color", "").split(" = ")[-1] if under else ""
            if re.fullmatch(r"#FF[0-9A-Fa-f]{6}", back): back = "#" + back[3:]
            gl = glyph[0][1]
            outer.append("the glyph of a layer list: %s dp at %s,%s%s" % (g(number(gl.get("width"), 0)), g(number(gl.get("start", gl.get("left")), 0)), g(number(gl.get("top"), 0)), " on a shape (%s) of %s" % (under[0][0].split(".")[-1], back) if under else ""))
            t = ["wrapper", {"drawable": glyph[0][1]["drawable"]}, []]
        if "drawable" not in t[1] or not t[1]["drawable"].startswith("@"): break
        ref = t[1]["drawable"].split(" = ")[0].lstrip("@")
        if t[0] != "wrapper": outer.append("drawn from %s inside a %s%s" % (ref.split("/")[-1], t[0].split(".")[-1], " tinted %s" % t[1]["tint"].split(" = ")[-1].lstrip("?@") if "tint" in t[1] else ""))
        got = tok.resource(pkg, "xml", [ref]).get(ref)
        t = tree(got) if isinstance(got, str) else None
    if not t or t[0] != "vector": return None
    a = t[1]
    w, h = number(a.get("width"), 24), number(a.get("height"), 24)
    vw, vh = number(a.get("viewportWidth"), w), number(a.get("viewportHeight"), h)
    s = Svg(tok.package(pkg))
    tinted = bool(a.get("tint")) and a.get("tint") != "@null"
    body = s.children(t[2], tinted, "  ")
    if tinted: s.notes.insert(0, "the whole icon is tinted with %s: its colours are currentColor" % a["tint"].lstrip("?@"))
    s.notes[:0] = outer
    if a.get("autoMirrored") == "true": s.notes.append("autoMirrored: flipped in right-to-left languages")
    alpha = number(a.get("alpha"), 1)
    stretch = abs(w / h - vw / vh) > 1e-3
    head = '<svg xmlns="http://www.w3.org/2000/svg" width="%s" height="%s" viewBox="0 0 %s %s"%s%s>' % (g(w), g(h), g(vw), g(vh), ' preserveAspectRatio="none"' if stretch else "", ' opacity="%s"' % g(alpha) if alpha < 1 else "")
    text = "\n".join([head] + (["  <defs>"] + ["    " + d for d in s.defs] + ["  </defs>"] if s.defs else []) + body + ["</svg>", ""])
    return text, w, h, s.notes



def icon(pkg, wanted, dark=None, state="", px=384, into=None):
    """Draws drawables as the system does, and writes vectors out as SVG. wanted: names, mipmap/NAME, or app:PACKAGE for an app's icon."""
    dev.ready()
    pkg = tok.package(pkg)
    if dark is None: dark = dev.night()
    bad = [s for s in state.split(",") if s and s not in ("pressed", "checked", "selected", "activated", "focused", "hovered", "disabled")]
    if bad: raise dev.PixelError("no state %s; there are pressed, checked, selected, activated, focused, hovered, disabled" % ", ".join(bad))
    have = None
    for i, w in enumerate(wanted):
        if w.startswith("app:") or "/" in w or ":" in w: continue
        have = have or set(names(pkg))
        if w not in have and "mipmap/" + w in have: wanted[i] = "mipmap/" + w
        elif w not in have:
            near = next((search(pkg, p, 60) for p in [w] + sorted(re.split(r"[_.]", w), key=len, reverse=True) if len(p) >= 3 and any(p in n for n in have)), "Search with: icon %s find WORD" % pkg)
            raise dev.PixelError("%s has no drawable %r. %s" % (pkg, w, near))
    dev.sh("rm -rf %s; mkdir -p %s" % (TMP, TMP))
    drawn = tok.probe("draw", pkg, TMP, "night" if dark else "day", str(px), state or "-", *wanted)
    xml = tok.resource(pkg, "xml", [w if "/" in w else "drawable/" + w for w in wanted if not w.startswith("app:")])
    lines, pics = [], []
    for i, w in enumerate(wanted):
        d = drawn.get(w, {})
        if "error" in d: lines.append("%s: %s" % (w, d["error"])); continue
        os.makedirs(into or dev.OUT, exist_ok=True)
        local = os.path.join(into or dev.OUT, ("%s.png" if into else "icon-%s.png") % re.sub(r"\W+", "-", w).strip("-"))
        dev.adb("pull", d["file"], local)
        im = Image.open(local).convert("RGBA")
        pics.append((w, im))
        size = "%s×%s dp" % (g(round(d["width_dp"], 1)), g(round(d["height_dp"], 1))) if "width_dp" in d else "no size of its own"
        lines.append("%s: %s, %s, drawn %s%s: %s" % (w, d["class"].split(".")[-1], size, "dark" if dark else "light", " " + state if state else "", local))
        src = xml.get(w if "/" in w else "drawable/" + w)
        if not isinstance(src, str): continue
        made = svg(pkg, src)
        if made:
            text, sw, sh_, notes = made
            path = local[:-4] + ".svg"
            with open(path, "w") as f: f.write(text)
            lines.append("  vector %s×%s dp; SVG: %s" % (g(sw), g(sh_), path) + "".join("\n  note: " + n for n in notes))
        else:
            body = "\n".join("  | " + l for l in src.splitlines()[:40])
            lines.append("  its XML:\n" + body + ("\n  | …" if len(src.splitlines()) > 40 else ""))
    if not pics or into: return "\n".join(lines), pics if into else []
    cell, font = 200, ImageFont.load_default(16)
    cols = min(len(pics), 6)
    sheet = Image.new("RGB", (cols * (cell + 16) + 16, -(-len(pics) // cols) * (cell + 40) + 16), "#808080")
    draw = ImageDraw.Draw(sheet)
    for n, (w, im) in enumerate(pics):
        x, y = 16 + n % cols * (cell + 16), 16 + n // cols * (cell + 40)
        k = min(cell / im.width, cell / im.height)
        sm = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        for yy in range(0, cell, 20):
            for xx in range(0, cell, 20): draw.rectangle((x + xx, y + yy, x + xx + 19, y + yy + 19), fill="#9a9a9a" if (xx + yy) // 20 % 2 else "#b4b4b4")
        sheet.paste(sm, (x + (cell - sm.width) // 2, y + (cell - sm.height) // 2), sm)
        draw.text((x, y + cell + 4), w[-26:], fill="black", font=font)
    lines.append("sheet: " + dev.save(sheet, "icons.png"))
    lines.append("(drawn by Android at %d px on the longer side; colours from theme attributes are those of the %s theme)" % (px, "dark" if dark else "light"))
    return "\n".join(lines), [sheet]
