"""Animations: played slowly, filmed from the host's side of the display, and put on one sheet."""
import os, re, subprocess, time
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import curves, device as dev

SCALES = ["animator_duration_scale", "transition_animation_scale", "window_animation_scale"]
STEP = 4


def film(action, slow=5, area=None):
    """The picture before an action, and the frames of it as [(seconds since the first change, image array)]. area: x, y, w, h in pixels."""
    step = 1 if area else STEP
    frames = dev.Frames()
    cmd = dev.command(action)
    old = dev.sh("; ".join("settings get global " + s for s in SCALES)).split()
    old = [o if re.fullmatch(r"[\d.]+", o) else "1" for o in old] if len(old) == 3 else ["1"] * 3
    got = []
    try:
        dev.sh("; ".join("settings put global %s %g" % (s, slow) for s in SCALES))
        dev.settle(0.5, 4)
        before = frames.take(step, area)
        last, prev, t0, quiet = frames.seq(), before, time.time(), time.time()
        p = subprocess.Popen(["adb", "-s", dev.SERIAL, "shell", cmd], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = t0 + 8 + 1.2 * slow
        while time.time() < end and len(got) < 500:
            s = frames.seq()
            now = time.time()
            if s == last or s & 1:
                if got and p.poll() is not None and now - quiet > 2 + 0.12 * slow: break
                time.sleep(0.003)
                continue
            last = s
            f = frames.take(step, area)
            if np.abs(f[::2, ::2].astype(np.int16) - prev[::2, ::2]).max() < 8: continue
            got.append((now, f))
            prev, quiet = f, now
        if p.poll() is None: p.kill()
    finally: dev.sh("; ".join("settings put global %s %s" % z for z in zip(SCALES, old)))
    if not got: raise dev.PixelError("nothing moved on %r" % action)
    t0 = got[0][0]
    return before, [(t - t0, f) for t, f in got]


def box(a, b, area):
    d = np.abs(a.astype(np.int16) - b).max(2) > 12
    ys, xs = np.where(d.any(1))[0], np.where(d.any(0))[0]
    if not len(ys): return None
    k, x, y = (1, *area[:2]) if area else (STEP, 0, 0)
    return tuple(round(v / dev.DENSITY) for v in (x + xs[0] * k, y + ys[0] * k, (xs[-1] - xs[0] + 1) * k, (ys[-1] - ys[0] + 1) * k))


def study(action, slow=5, area=None, count=10):
    before, got = film(action, slow, area)
    end = got[-1][1].astype(np.float32)
    rest = [np.abs(f - end).mean() for _, f in got]
    whole = max(rest) or 1
    done = next((got[i][0] for i in range(len(got)) if max(rest[i:]) < 0.02 * whole), got[-1][0])
    total = got[-1][0]
    pick = sorted({int(np.argmin([abs(t - total * k / (count - 1)) for t, _ in got])) for k in range(count)})
    h, w = before.shape[:2]
    k = max(1, min(4, 300 // max(w, h)))
    w, h = w * k, h * k
    font = ImageFont.load_default(18)
    cols = max(1, min(len(pick) + 1, 1700 // (max(w, 76) + 8)))
    rows, w_ = -(-(len(pick) + 1) // cols), max(w, 76)
    sheet = Image.new("RGB", (cols * (w_ + 8) + 8, rows * (h + 34) + 8), "white")
    draw = ImageDraw.Draw(sheet)
    cells = [("before", before)] + [("%d ms" % (got[i][0] / slow * 1000), got[i][1]) for i in pick]
    for n, (label, f) in enumerate(cells):
        x, y = 8 + n % cols * (w_ + 8), 8 + n // cols * (h + 34)
        draw.text((x, y), label, fill="black", font=font)
        sheet.paste(Image.fromarray(f).resize((w, h), Image.NEAREST), (x, y + 26))
    lines = ["%s: %d ms at normal speed, looks finished by %d ms (filmed %g times slower, %d frames)" % (action, total / slow * 1000, done / slow * 1000, slow, len(got)),
             "moment, and the box in which the picture changed since the moment before (x,y wxh in dp):"]
    for n, i in enumerate(pick):
        b = box(before if n == 0 else got[pick[n - 1]][1], got[i][1], area)
        lines.append("  %4d ms  %s" % (got[i][0] / slow * 1000, "%d,%d %dx%d" % b if b else "-"))
    name = "motion-" + re.sub(r"\W+", "-", action.lower()).strip("-")
    path = dev.save(sheet, name + ".png")
    film_ = os.path.join(dev.OUT, name + ".webp")
    gaps = [max(20, int((got[i + 1][0] - got[i][0]) * 1000)) for i in range(len(got) - 1)] + [900]
    ims = [Image.fromarray(f) for _, f in got]
    ims[0].save(film_, save_all=True, append_images=ims[1:], duration=gaps, loop=0, quality=70, method=0)
    lines += ["sheet: " + path, "film, %g times slower: %s" % (slow, film_)]
    more, chart = curves.study(before, got, slow, 1 if area else STEP)
    lines += more
    if chart: lines.append("curve plot: " + dev.save(chart, name + "-curve.png"))
    lines.append("The times start with the first frame that changed. A gesture's own part is not slowed, and an app still loading shows up as waiting.")
    return "\n".join(lines), [sheet] + ([chart] if chart else [])
