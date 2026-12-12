"""Design values of the firmware: the colours in force now, and every named colour, size, duration and style."""
import glob, json, os, re, tempfile
from . import device as dev

PROBE = os.path.join(dev.HERE, "probe", "probe.dex")
PACKAGES = {"android": "android", "systemui": "com.android.systemui", "launcher": "com.google.android.apps.nexuslauncher", "settings": "com.android.settings"}
STYLES = ["TONAL_SPOT", "SPRITZ", "VIBRANT", "EXPRESSIVE", "RAINBOW", "FRUIT_SALAD", "CONTENT", "MONOCHROMATIC", "CMF"]
ROLES = """Background Error ErrorContainer ErrorDim InverseOnSurface InversePrimary InverseSurface OnBackground OnError OnErrorContainer OnPrimary OnPrimaryContainer
OnPrimaryFixed OnPrimaryFixedVariant OnSecondary OnSecondaryContainer OnSecondaryFixed OnSecondaryFixedVariant OnSurface OnSurfaceVariant OnTertiary OnTertiaryContainer
OnTertiaryFixed OnTertiaryFixedVariant Outline OutlineVariant Primary PrimaryContainer PrimaryDim PrimaryFixed PrimaryFixedDim Scrim Secondary SecondaryContainer
SecondaryDim SecondaryFixed SecondaryFixedDim Shadow Surface SurfaceBright SurfaceContainer SurfaceContainerHigh SurfaceContainerHighest SurfaceContainerLow
SurfaceContainerLowest SurfaceDim SurfaceTint SurfaceVariant Tertiary TertiaryContainer TertiaryDim""".split()
TONES = ["system_%s_%d" % (p, t) for p in ("accent1", "accent2", "accent3", "neutral1", "neutral2") for t in (0, 10, 50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000)]


def lookup(names):
    """Framework colours as the window manager resolves them now: the wallpaper's colours are visible only there, not to the probe."""
    out = {}
    for i in range(0, len(names), 60):
        part = " ".join(names[i:i + 60])
        got = dev.sh("echo %s | tr ' ' '\\n' | xargs -n1 -P6 sh -c 'echo $0 $(cmd overlay lookup android android:color/$0 2>&1)'" % part, timeout=90)
        for n, c in re.findall(r"^(\w+) .*#([0-9a-f]{8})\s*$", got, re.M): out[n] = "#" + c[2:].upper() if c[:2] == "ff" else "#" + c.upper()
    return out


def roles():
    """Material roles in force now, by the names Material uses: primary, onSurface..."""
    return {n[13].lower() + n[14:]: c for n, c in lookup(["materialColor" + r for r in ROLES]).items()}


ORDER = ["surface", "background", "surfaceContainer", "surfaceContainerHigh", "surfaceContainerHighest", "surfaceContainerLow", "surfaceContainerLowest", "surfaceBright", "onSurface", "onSurfaceVariant",
         "primary", "onPrimary", "primaryContainer", "onPrimaryContainer", "secondary", "secondaryContainer", "onSecondaryContainer", "tertiary", "tertiaryContainer", "outline", "outlineVariant"]


def by_colour(r=None):
    """RRGGBB -> role, the most likely first where several share a colour."""
    r = r or roles()
    out = {}
    for n in ORDER + sorted(r):
        if n in r: out.setdefault(r[n][-6:], n)
    return out


def theme():
    info = dev.sh("cmd theme get-info; cmd theme get-settings")
    def one(k):
        m = re.search(k + r":\s+(.+)", info)
        return m.group(1).strip() if m else "?"
    return {"style": one("Style"), "seed": one("Seeds").strip("[]"), "spec": one("Spec"), "own": "Not set" in info, "dark": dev.night()}


def set_theme(dark=None, seed=None, style=None, reset=False):
    if reset: dev.sh("cmd theme reset-settings")
    elif seed or style:
        style = (style or "TONAL_SPOT").upper()
        if style not in STYLES: raise dev.PixelError("no style %r; there are: %s" % (style, ", ".join(STYLES)))
        seed = seed or theme()["seed"].split(",")[0]
        if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", seed): raise dev.PixelError("seed is a colour like #4C8C4A")
        out = dev.sh("cmd theme update-settings --style %s --source preset --seeds '#%s'" % (style, seed.lstrip("#")))
        if "Success" not in out: raise dev.PixelError(out.strip()[:300])
    if dark is not None and dark != dev.night(): dev.sh("cmd uimode night " + ("yes" if dark else "no"))
    dev.settle(1.5, 15)


_OVERLAYS = None


def overlays():
    """Paths of the overlays on the framework that are in force, lowest priority first, as the probe needs them."""
    global _OVERLAYS
    if _OVERLAYS is None:
        got = dev.sh("for n in $(cmd overlay list android | sed -n 's/^\\[x\\] //p'); do cmd overlay dump $n | grep -m1 mBaseCodePath | sed 's/.*: //'; done", timeout=60)
        _OVERLAYS = [p.strip() for p in got.splitlines() if p.strip().startswith("/")]
    return _OVERLAYS


def probe(*args, timeout=180):
    want = str(os.path.getsize(PROBE))
    if dev.sh("stat -c %s /data/local/tmp/pd-probe.dex 2>/dev/null").strip() != want: dev.adb("push", PROBE, "/data/local/tmp/pd-probe.dex")
    out = dev.sh("PD_FW_OVERLAYS=%s CLASSPATH=/data/local/tmp/pd-probe.dex app_process / Probe %s /data/local/tmp/pd.json %s 2>&1 && echo done" % (dev.quote(":".join(overlays())), args[0], " ".join(dev.quote(a) for a in args[1:])), timeout=timeout)
    if "ok" not in out: raise dev.PixelError("the probe failed: " + out.strip()[-600:])
    return json.loads(dev.adb("exec-out", "cat /data/local/tmp/pd.json; rm /data/local/tmp/pd.json", raw=True))


def package(p): return PACKAGES.get(p.lower(), p)


def resource(pkg, kind, names):
    """kind: style, theme, xml or names. See probe/Probe.java."""
    pkg = package(pkg)
    names = [names] if isinstance(names, str) else names
    if kind == "style": return probe("style", pkg, "-", *names)
    if kind == "theme": return probe("theme", pkg, names[0])
    if kind == "xml": return probe("xml", pkg, *names)
    if kind == "names": return probe("names", pkg, names[0])
    raise dev.PixelError("kind is style, theme, xml or names")


def resolve(source, palette):
    """A probe's 'system_accent1_100*0.5' as a colour, given the palette. Lightness changes (~) are beyond this: None."""
    m = re.fullmatch(r"(\w+?)(?:\*([\d.]+))?(~.*)?", source)
    if not m or m.group(3) or m.group(1) not in palette: return None
    c = palette[m.group(1)].lstrip("#")[-6:]
    return "#" + ("" if not m.group(2) else "%02X" % round(float(m.group(2)) * 255)) + c


def all_values(palettes):
    """Every named value, with wallpaper colours put right. palettes: {'day': {name: colour}, 'night': ...} of the framework's."""
    v = probe("values", *PACKAGES.values(), timeout=240)
    for pkg, types in v.items():
        for n, c in types.get("color", {}).items():
            d = c if isinstance(c, dict) else {"day": c, "night": c}
            for mode in ("day", "night"):
                if pkg == "android" and n in palettes[mode]: d[mode] = palettes[mode][n]
                elif d.get(mode + "_from"): d[mode] = resolve(d[mode + "_from"], palettes[mode]) or d[mode]
                if len(d[mode]) == 9 and d[mode].startswith("#FF"): d[mode] = "#" + d[mode][3:]
            types["color"][n] = d["day"] if d["day"] == d["night"] and len(d) == 2 else d
    return v


def search(query, limit=80):
    """Saved values whose 'package type/name' holds every word of the query."""
    words = query.lower().split()
    out, alone = [], dict.fromkeys(words, 0)
    for f in sorted(glob.glob(os.path.join(dev.KIT, "tokens", "values-*.json"))):
        pkg = os.path.basename(f)[7:-5]
        for t, names in json.load(open(f)).items():
            for n, v in names.items():
                line = "%s %s/%s" % (pkg, t, n)
                for w in alone: alone[w] += w in line.lower()
                if all(w in line.lower() for w in words):
                    if isinstance(v, dict): v = "day %s  night %s%s" % (v["day"], v["night"], "".join("  (%s %s)" % (k[:-5], v[k]) for k in ("day_from", "night_from") if k in v))
                    out.append("%s = %s" % (line, v))
    if not out: return "no name holds all of those words; names that hold each: " + ", ".join("%s %d" % w for w in alone.items())
    return "\n".join(out[:limit]) + ("\n… %d more; add a word" % (len(out) - limit) if len(out) > limit else "")
