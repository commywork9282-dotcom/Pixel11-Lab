"""Which curve an animation follows: its progress measured frame by frame, then fitted to Google's named easings and to springs."""
import json, os, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from . import device as dev

LINEAR = {"linear": {"cubicBezier": [0, 0, 1, 1]}}



def bezier_table(x1, y1, x2, y2, n=2001):
    """y at evenly spaced x for a cubic Bézier from 0,0 to 1,1, as Android's PathInterpolator samples it."""
    s = np.linspace(0, 1, 20001)
    bx = 3 * (1 - s) ** 2 * s * x1 + 3 * (1 - s) * s ** 2 * x2 + s ** 3
    by = 3 * (1 - s) ** 2 * s * y1 + 3 * (1 - s) * s ** 2 * y2 + s ** 3
    return np.interp(np.linspace(0, 1, n), bx, by)


def path_table(d, n=2001):
    """y at evenly spaced x for an SVG path of cubic segments, as in a PathInterpolator's pathData."""
    nums = [float(v) for v in re.findall(r"-?[\d.]+(?:e-?\d+)?", d)]
    p0, xs, ys = nums[:2], [], []
    rest = nums[2:]
    for i in range(0, len(rest) - 5, 6):
        c1, c2, p1 = rest[i:i + 2], rest[i + 2:i + 4], rest[i + 4:i + 6]
        s = np.linspace(0, 1, 6001)
        xs.append((1 - s) ** 3 * p0[0] + 3 * (1 - s) ** 2 * s * c1[0] + 3 * (1 - s) * s ** 2 * c2[0] + s ** 3 * p1[0])
        ys.append((1 - s) ** 3 * p0[1] + 3 * (1 - s) ** 2 * s * c1[1] + 3 * (1 - s) * s ** 2 * c2[1] + s ** 3 * p1[1])
        p0 = p1
    x, y = np.concatenate(xs), np.concatenate(ys)
    x = np.maximum.accumulate(x)
    return np.interp(np.linspace(0, 1, n), x, y)


_EASINGS = None


def easings():
    """name: table, for the firmware's own easings (kit/tokens/motion.json) and linear; names of identical curves joined by =."""
    global _EASINGS
    if _EASINGS is not None: return _EASINGS
    try: e = json.load(open(os.path.join(dev.KIT, "tokens", "motion.json")))["easings"]
    except (OSError, KeyError, ValueError): e = {}
    groups = {}
    for n, v in {**LINEAR, **e}.items():
        t = bezier_table(*v["cubicBezier"]) if "cubicBezier" in v else path_table(v["path"]) if "path" in v else None
        if t is None: continue
        key = tuple(np.round(t[::50], 3))
        if key in groups: groups[key][0].append(n)
        else: groups[key] = ([n], t)
    _EASINGS = {" = ".join(ns): t for ns, t in groups.values()}
    return _EASINGS


def spring(t, stiffness, zeta):
    """Position of a spring released at rest from 0 towards 1, for mass 1, as Android's SpringForce moves it."""
    w = np.sqrt(stiffness)
    t = np.maximum(t, 0)
    if zeta < 1:
        wd = w * np.sqrt(1 - zeta * zeta)
        return 1 - np.exp(-zeta * w * t) * (np.cos(wd * t) + zeta * w / wd * np.sin(wd * t))
    if zeta == 1: return 1 - np.exp(-w * t) * (1 + w * t)
    r1, r2 = -w * (zeta - np.sqrt(zeta * zeta - 1)), -w * (zeta + np.sqrt(zeta * zeta - 1))
    return 1 - (r2 * np.exp(r1 * t) - r1 * np.exp(r2 * t)) / (r2 - r1)



def shift(p, q, lo, hi):
    """The s in [lo, hi] for which p[i] best matches q[i + s], to a tenth of a pixel, and how badly.
    What comes in from beyond the end counts as background, so that an empty overlap cannot match."""
    n = len(p)
    bg = np.median(np.concatenate([q[:max(1, n // 20)], q[-max(1, n // 20):]]))
    errs, ss = [], np.arange(int(np.floor(lo)), int(np.ceil(hi)) + 1)
    for s in ss:
        qs = np.full(n, bg, np.float32)
        a, b = max(0, -s), min(n, n - s)
        if b > a: qs[a:b] = q[a + s:b + s]
        errs.append(np.abs(p - qs).mean())
    errs = np.array(errs)
    i = int(errs.argmin())
    s = float(ss[i])
    if 0 < i < len(errs) - 1:
        den = errs[i - 1] - 2 * errs[i] + errs[i + 1]
        if den > 0: s += 0.5 * (errs[i - 1] - errs[i + 1]) / den
    return s, errs[i]


def progress(before, frames, step):
    """Ways of saying how far along each frame is, 0 before and 1 at the end: [(progress, how measured)].
    The colour blend from the first picture to the last always; movement along an axis too where the picture slides."""
    B, E = before.astype(np.float32), frames[-1].astype(np.float32)
    d = E - B
    m = np.abs(d).max(2) > 20
    if m.mean() < 0.0005: return []
    dd = (d[m] ** 2).sum()
    blend = np.array([((f.astype(np.float32)[m] - B[m]) * d[m]).sum() / dd for f in frames])
    ys, xs = np.where(m)
    def prof(img, axis):
        """Brightness along one axis, across only the part that changes."""
        g = img.astype(np.float32).mean(2)
        return g[:, xs.min():xs.max() + 1].mean(1) if axis == 0 else g[ys.min():ys.max() + 1, :].mean(0)
    best = None
    for axis in (0, 1):
        pb, pe = prof(before, axis), prof(frames[-1], axis)
        n = len(pb)
        if n < 24: continue
        s0, err0 = shift(pb, pe, -n * 0.9, n * 0.9)
        if abs(s0) < 3: continue
        spread = np.abs(pb - pe).mean() or 1
        if err0 > 0.35 * spread: continue
        si = int(round(s0))
        a, b = max(0, -si), min(n, n - si)
        dev_b, dev_e = np.abs(pb - np.median(pb)), np.abs(pe - np.median(pe))
        if b <= a or dev_e[a + si:b + si].sum() < 0.6 * dev_e.sum() or dev_b[a:b].sum() < 0.6 * dev_b.sum(): continue
        lo, hi = min(0, s0) - 0.4 * abs(s0), max(0, s0) + 0.4 * abs(s0)
        got = [shift(prof(f, axis), pe, lo, hi) for f in frames]
        bad = np.median([e for _, e in got]) / spread
        p = np.array([1 - s / s0 for s, _ in got])
        if best is None or bad < best[0]: best = (bad, p, axis, s0)
    out = [(blend, "by colour: how far each frame has blended from the first picture to the last")]
    if best and best[0] < 0.25:
        _, p, axis, s0 = best
        out.append((p, "by movement: %s dp along %s" % (round(abs(s0) * step / dev.DENSITY, 1), "y" if axis == 0 else "x")))
    return out



DURATIONS = np.concatenate([np.arange(0.03, 0.5, 0.005), np.arange(0.5, 1.2, 0.01), np.arange(1.2, 3.01, 0.025)])
STIFF = np.geomspace(40, 6000, 90)
ZETA = np.round(np.arange(0.3, 1.001, 0.025), 3)
def fit(t, y):
    """Best easing+duration and best spring for progress y at times t (seconds, at normal speed, the first changed frame at 0).
    The curve may begin up to 60 ms before the first frame that changed, or later than it, when something small (a ripple) comes first."""
    t, y = np.asarray(t, float), np.asarray(y, float)
    t, y = np.concatenate([t, t[-1] + np.arange(1, 13) * 0.025]), np.concatenate([y, np.ones(12)])
    DELAYS = np.arange(-0.06, min(0.5, 0.6 * t[-13]) + 0.0001, 0.004)
    out = []
    for name, table in easings().items():
        best = None
        for t0 in DELAYS:
            u = np.clip((t[None, :] - t0) / DURATIONS[:, None], 0, 1)
            pred = table[np.round(u * (len(table) - 1)).astype(int)]
            err = np.sqrt(((pred - y) ** 2).mean(1))
            i = int(err.argmin())
            if best is None or err[i] < best[0]: best = (err[i], DURATIONS[i], t0)
        out.append(("easing", best[0], name, best[1], best[2]))
    best = None
    for z in ZETA:
        for t0 in DELAYS:
            pred = spring(t[None, :] - t0, STIFF[:, None], z)
            err = np.sqrt(((pred - y) ** 2).mean(1))
            i = int(err.argmin())
            if best is None or err[i] < best[0]: best = (err[i], STIFF[i], z, t0)
    out.append(("spring", best[0], "spring", best[1], best[2], best[3]))
    out.sort(key=lambda r: r[1])
    return out


def named(kind, value, more=None):
    """The firmware's name for a duration or a spring, when one is close."""
    try: m = json.load(open(os.path.join(dev.KIT, "tokens", "motion.json")))
    except (OSError, ValueError): return ""
    if kind == "duration":
        hit = [n for n, ms in m.get("durationsMs", {}).items() if abs(ms - value * 1000) <= max(8, 0.04 * ms)]
        return " (%s)" % " or ".join(hit) if hit else ""
    hit = [n for n, s in m.get("springs", {}).items() if abs(s["stiffness"] - value) <= 0.15 * s["stiffness"] and abs(s["damping"] - more) <= 0.06]
    return " (%s)" % " or ".join(hit) if hit else ""


def describe(r):
    if r[0] == "easing":
        _, err, name, T, t0 = r
        when = ", starting %d ms before the first frame that changed" % round(-t0 * 1000) if t0 < -0.002 else ", starting %d ms after the first frame that changed" % round(t0 * 1000) if t0 > 0.002 else ""
        return "%s over %d ms%s%s, off by %.3f" % (name, round(T * 1000), named("duration", T), when, err)
    _, err, _, k, z, t0 = r
    settle = 4.6 / (z * np.sqrt(k)) if z < 1 else 6.6 / np.sqrt(k)
    when = ", starting %d ms %s the first frame that changed" % (round(abs(t0) * 1000), "before" if t0 < 0 else "after") if abs(t0) > 0.002 else ""
    return "spring stiffness %d, damping ratio %.2f%s (settles within 1%% in about %d ms)%s, off by %.3f" % (round(k, -1 if k > 200 else 0), z, named("spring", k, z), settle * 1000, when, err)


def plot(t, y, fits, how):
    W, H, L, T_, R, Bm = 760, 420, 60, 30, 20, 50
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(14)
    tmax = max(t.max(), 0.05) * 1.08
    lo, hi = min(-0.1, y.min() - 0.05), max(1.1, y.max() + 0.05)
    X = lambda v: L + (v / tmax) * (W - L - R)
    Y = lambda v: T_ + (hi - v) / (hi - lo) * (H - T_ - Bm)
    for v in (0, 1):
        d.line((L, Y(v), W - R, Y(v)), fill="#cccccc")
        d.text((8, Y(v) - 8), "%d" % v, fill="black", font=font)
    step = 0.05 if tmax < 0.4 else 0.1 if tmax < 1 else 0.25
    for k in np.arange(0, tmax, step):
        d.line((X(k), H - Bm, X(k), H - Bm + 5), fill="black")
        d.text((X(k) - 12, H - Bm + 8), "%d" % round(k * 1000), fill="black", font=font)
    d.text((W // 2 - 20, H - 22), "ms", fill="black", font=font)
    colours = ["#d81b60", "#1e88e5", "#43a047"]
    ts = np.linspace(0, tmax, 300)
    for c, r in zip(colours, fits[:3]):
        if r[0] == "easing":
            _, _, name, T, t0 = r
            table = easings()[name]
            ys = table[np.round(np.clip((ts - t0) / T, 0, 1) * (len(table) - 1)).astype(int)]
        else: ys = spring(ts - r[5], r[3], r[4])
        d.line(list(zip(X(ts), Y(ys))), fill=c, width=2)
    for a, b in zip(t, y): d.ellipse((X(a) - 3, Y(b) - 3, X(a) + 3, Y(b) + 3), fill="black")
    d.text((L, 6), "progress, measured %s" % how.split(":")[0], fill="black", font=font)
    for n, (c, r) in enumerate(zip(colours, fits[:3])):
        d.text((L + 10, T_ + 6 + 16 * n), (r[2] if r[0] == "easing" else "spring %d / %.2f" % (r[3], r[4]))[:60], fill=c, font=font)
    return img


def study(before, got, slow, step):
    """Lines of text and a plot, or ([], None) if the change is too small to measure."""
    frames = [f for _, f in got]
    ways = progress(before, frames, step)
    if not ways or len(got) < 4: return ["curve: too few frames or too small a change to fit one"], None
    t = np.array([s for s, _ in got]) / slow
    fits, y, how = min(((fit(t, y_), y_, h) for y_, h in ways), key=lambda r: r[0][0][1])
    best = fits[0][1]
    lines = ["curve, measured %s:" % how]
    for r in fits[:3]: lines.append("  " + describe(r))
    spring_ = next(r for r in fits if r[0] == "spring")
    if spring_ not in fits[:3]: lines.append("  best spring: " + describe(spring_))
    if best > 0.06: lines.append("  none fits closely (off by more than 0.06): several things move at once, or a gesture drives it; film an area holding one moving thing")
    else:
        two = fits[1]
        span = lambda r: r[3] if r[0] == "easing" else 4.6 / (r[4] * np.sqrt(r[3]))
        if two[1] <= 1.25 * best and (two[0] != fits[0][0] or abs(span(two) - span(fits[0])) > 0.25 * span(fits[0])):
            lines.append("  the first two fit about equally well, yet differ: the measurement cannot tell them apart. Film a smaller area that holds one moving thing")
    if best <= 0.06 and y.max() > 1.03: lines.append("  it overshoots by %d%%: a spring, or an easing that goes past the end" % round((y.max() - 1) * 100))
    lines.append("  'off by' is the root mean square distance from the measured progress, 0 to 1")
    return lines, plot(t, y, fits, how)
