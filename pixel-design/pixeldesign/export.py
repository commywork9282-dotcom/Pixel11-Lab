"""Builds kit/: the design reference that stays when the guest is off."""
import json, os, re
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont
from . import device as dev, icons, motion, tokens as tok, views

TOKENS, SCREENS, MOTION, ICONS = (os.path.join(dev.KIT, d) for d in ("tokens", "screens", "motion", "icons"))

ICON_SETS = {
    "settings": r"ic_homepage_(?!.*_desktop$)\w+",
    "systemui": r"qs_\w+_icon_(on|off)|ic_qs_\w+|stat_sys_\w+|ic_(wifi|mobile)_\w+|ic_battery_\w+",
    "android": r"ic_wifi_signal_\d|ic_qs_\w+|ic_signal_cellular_\w+",
    "launcher": r"ic_(?!.*shortcut)\w+",
}

PLACES = [
    ("home", ["open home"]), ("apps", ["open apps"]), ("notifications", ["open home", "open notifications"]), ("quick-settings", ["open home", "open quick_settings"]),
    ("power-menu", ["open home", "open quick_settings", "tap Power menu"]), ("recents", ["open calculator", "open settings", "open recents"]),
    ("icon-menu", ["open home", "hold Gmail"]), ("home-menu", ["open home", "hold 205,420"]), ("lock", None), ("volume", ["open home", "open volume"]),
    *[("settings-" + p, ["open settings:" + p]) for p in ("root", "network", "bluetooth", "apps", "notifications", "battery", "storage", "sound", "display", "accessibility", "security", "location", "date", "language", "about")],
    ("settings-radio-list", ["open settings:display", "tap Screen timeout"]),
    ("calculator", ["open calculator"]), ("clock", ["open clock"]), ("dialer", ["open dialer"]), ("contacts", ["open contacts"]), ("wallpaper", ["open wallpaper"])]

MOVES = [("notifications-open", ["open home"], "open notifications"), ("quick-settings-open", ["open home"], "open quick_settings"), ("shade-close", ["open home", "open quick_settings"], "key back"),
         ("apps-open", ["open home"], "swipe 205,724 205,190 500"), ("app-open", ["open home"], "tap Phone"), ("app-close", ["open calculator"], "key home"), ("recents-open", ["open calculator"], "key recents"),
         ("settings-page-open", ["open settings"], "tap Display"), ("settings-page-back", ["open settings", "tap Display"], "key back"), ("switch", ["open settings:display"], "tap switchWidget"), ("volume", ["open home"], "open volume")]


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f: f.write(text)
    print("  " + os.path.relpath(path, dev.KIT), flush=True)


def js(o): return json.dumps(o, indent=1, ensure_ascii=False) + "\n"



TYPE = ["%s%s" % (a, b) for a in ("Display", "Headline", "Title", "Body", "Label") for b in ("Large", "Medium", "Small")]


def fonts():
    """Axes of every named family of the firmware: {family: {weight: {axis: value}}}."""
    x = dev.sh("cat /product/etc/fonts_customization.xml")
    out = {}
    for f in ET.fromstring(x[x.index("<fonts-modification"):].encode()).iter("family"):
        if not f.get("name", "").startswith("variable-"): continue
        out[f.get("name")] = {n.get("weight"): {a.get("tag"): float(a.get("stylevalue")) for a in n.iter("axis")} for n in f.iter("font")}
    return out


def type_scale():
    names = ["TextAppearance.SettingsLib.%s%s" % (n, e) for n in TYPE for e in ("", ".Emphasized")]
    styles, axes, out = tok.resource("settings", "style", names)["day"], fonts(), {}
    for n in names:
        s = styles[n]
        if isinstance(s, str): continue
        sp = lambda k: float(re.match(r"[\d.]+", s[k]).group()) if k in s else None
        family = s.get("android:fontFamily", "")
        weights = axes.get(family, {})
        key = n.split("SettingsLib.")[1].replace(".Emphasized", "Emphasized")
        out[key[0].lower() + key[1:]] = {"size": sp("android:textSize"), "lineHeight": sp("android:lineHeight") or sp("lineHeight"), "letterSpacingEm": float(s.get("android:letterSpacing", 0)),
                                        "family": family, "axes": weights.get(min(weights, key=int)) if weights else None}
    return out


def easings():
    out = {}
    for pkg, names in (("android", ["standard", "standard_accelerate", "standard_decelerate", "emphasized", "emphasized_accelerate", "emphasized_decelerate", "fast_out_slow_in", "linear_out_slow_in", "fast_out_linear_in", "fast_out_extra_slow_in"]),
                       ("launcher", ["app_open_x", "emphasized_interpolator", "disco_bounce", "standard_decelerate"])):
        for n, x in tok.resource(pkg, "xml", ["interpolator/" + n for n in names]).items():
            c = dict(re.findall(r'(control[XY][12])="([\d.+-]+)"', x))
            path = re.search(r'pathData="([^"]+)"', x)
            if len(c) == 4: v = {"cubicBezier": [float(c[k]) for k in ("controlX1", "controlY1", "controlX2", "controlY2")]}
            elif path: v = {"path": re.sub(r"\s+", " ", path.group(1))}
            else: continue
            out["%s:%s" % (pkg, n.split("/")[1])] = v
    return out


def qml_ease(v):
    """Qt's bezierCurve wants the control points and the end of every piece."""
    if "cubicBezier" in v: return v["cubicBezier"] + [1, 1]
    n = [float(x) for x in re.findall(r"-?\d*\.?\d+", v["path"])]
    return n[2:]


def make_tokens():
    t0, dark = tok.theme(), dev.night()
    names = ["materialColor" + r for r in tok.ROLES] + tok.TONES
    palettes = {}
    for mode in ("day", "night"):
        tok.set_theme(dark=mode == "night")
        palettes[mode] = tok.lookup(names)
    tok.set_theme(dark=dark)
    roles = {m: {n[13].lower() + n[14:]: c for n, c in sorted(p.items()) if n.startswith("materialColor")} for m, p in palettes.items()}
    if any(len(r) < len(tok.ROLES) for r in roles.values()) or roles["day"]["surface"] == roles["night"]["surface"]: raise dev.PixelError("the colours came out incomplete: %r" % {m: len(r) for m, r in roles.items()})
    put(TOKENS + "/colours.json", js({"theme": {k: t0[k] for k in ("style", "seed", "spec")}, "roles": roles, "tones": {n: palettes["day"][n] for n in tok.TONES if n in palettes["day"]}}))
    values = tok.all_values(palettes)
    short = {v: k for k, v in tok.PACKAGES.items()}
    for pkg, v in values.items(): put(TOKENS + "/values-%s.json" % short[pkg], js(v))
    scale, ease = type_scale(), easings()
    put(TOKENS + "/type.json", js(scale))
    a = values["android"]
    springs = {}
    for scheme in ("Standard", "Expressive"):
        for speed in ("Fast", "Default", "Slow"):
            for kind in ("Spatial", "Effect"):
                m = "m3_sys_motion_%s_spring_%s_%s_" % (scheme.lower(), speed.lower(), "effects" if kind == "Effect" else "spatial")
                app = next((values[p]["dimen"] for p in ("com.android.systemui", "com.android.settings") if m + "damping" in values[p]["dimen"]), None)
                if app:
                    springs[scheme.lower() + speed + kind] = {"stiffness": float(app[m + "stiffness"]), "damping": float(app[m + "damping"])}
                else:
                    k = "config_motion%s%s%s" % (scheme, speed, kind)
                    springs[scheme.lower() + speed + kind] = {"stiffness": float(a["integer"][k + "Stiffness"]), "damping": float(a["dimen"][k + "Damping"])}
    durations = {n[len("m3_sys_motion_duration_"):]: int(v) for n, v in values["com.android.systemui"]["integer"].items() if n.startswith("m3_sys_motion_duration_")}
    shape = {n[len("config_shapeCornerRadius"):].lower(): v for n, v in a["dimen"].items() if n.startswith("config_shapeCornerRadius")}
    put(TOKENS + "/motion.json", js({"springs": springs, "durationsMs": durations, "easings": ease}))
    put(TOKENS + "/shape.json", js(shape))
    camel = lambda n: re.sub(r"_(\w)", lambda m: m.group(1).upper(), n)
    q = ["pragma Singleton", "import QtQuick", "", "QtObject {", "    property bool dark: true", ""]
    q += ["    readonly property color %s: dark ? \"%s\" : \"%s\"" % (n, roles["night"][n], roles["day"][n]) for n in sorted(roles["day"])]
    q += [""]
    q += ["    readonly property var %s: ({ size: %g, lineHeight: %g, spacing: %g, axes: %s })" % (n, s["size"], s["lineHeight"] or 0, s["letterSpacingEm"], json.dumps(s["axes"] or {})) for n, s in scale.items()]
    q += [""] + ["    readonly property int corner%s: %g" % (n.capitalize(), float(v[:-2])) for n, v in shape.items()]
    q += [""]
    q += ["    readonly property var %s: ({ stiffness: %g, damping: %g })" % (n, s["stiffness"], s["damping"]) for n, s in springs.items()]
    q += [""] + ["    readonly property int duration%s: %d" % (camel("_" + n), v) for n, v in durations.items()]
    q += [""]
    q += ["    readonly property var easing%s: %s" % (camel("_" + n.split(":")[1]) if n.startswith("android") else "Launcher" + camel("_" + n.split(":")[1]), json.dumps(qml_ease(v))) for n, v in ease.items()]
    put(TOKENS + "/PixelTokens.qml", "\n".join(q + ["}", ""]))



def capture(name, how, mode, roles):
    if name == "lock":
        dev.do("open home")
        dev.sh("input keyevent 223; sleep 3; input keyevent 224", timeout=30)
        dev.settle(1.5, 12)
    else: dev.do(how)
    img = dev.screenshot()
    focus = dev.foreground()
    if name not in ("notifications", "quick-settings", "power-menu", "lock") and "NotificationShade" in focus: raise dev.PixelError("the shade is in the way")
    els = views.elements(img)
    img = dev.screenshot()
    base = os.path.join(SCREENS, mode, name)
    os.makedirs(os.path.dirname(base), exist_ok=True)
    img.save(base + ".png")
    put(base + ".txt", "%s, %s theme. Reached by: %s\nOn screen: %s. Sizes in dp.\n\n%s\n" % (name, "dark" if mode == "night" else "light", "; ".join(how or [name + " key"]), focus, views.listing(els, roles, img=img)))


def overview(mode):
    """All screens of one theme, small, on one picture."""
    known, found = [n for n, _ in PLACES], {f[:-4] for f in os.listdir(os.path.join(SCREENS, mode)) if f.endswith(".png")}
    names = [n for n in known if n in found] + sorted(found - set(known))
    w, h, cols = 216, 485, 8
    sheet = Image.new("RGB", (cols * (w + 10) + 10, -(-len(names) // cols) * (h + 34) + 10), "white")
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(17)
    for i, n in enumerate(names):
        x, y = 10 + i % cols * (w + 10), 8 + i // cols * (h + 34)
        draw.text((x, y), n, fill="black", font=font)
        with Image.open(os.path.join(SCREENS, mode, n + ".png")) as im: sheet.paste(im.convert("RGB").resize((w, h), Image.LANCZOS), (x, y + 24))
    sheet.save(os.path.join(SCREENS, "overview-%s.png" % mode))


def make_screens(only=None):
    dark = dev.night()
    was = dev.sh("locksettings get-disabled").strip()
    failed = []
    try:
        dev.sh("locksettings set-disabled false")
        for mode in ("night", "day"):
            tok.set_theme(dark=mode == "night")
            roles = tok.by_colour()
            for name, how in PLACES:
                if only and name not in only: continue
                for again in range(2):
                    try: capture(name, how, mode, roles); break
                    except dev.PixelError as e:
                        print("  %s %s: %s" % (mode, name, e), flush=True)
                        dev.sh("input keyevent 224; wm dismiss-keyguard; input keyevent 4; input keyevent 3")
                        dev.settle(1, 8)
                else: failed.append(mode + "/" + name)
                if name in ("lock", "power-menu", "icon-menu", "home-menu", "recents"): dev.sh("wm dismiss-keyguard; input keyevent 4; input keyevent 3")
    finally:
        if was == "true": dev.sh("locksettings set-disabled true")
        tok.set_theme(dark=dark)
        for mode in ("night", "day"): overview(mode)
    if failed: print("not captured: " + ", ".join(failed))


def make_motion(only=None):
    os.makedirs(MOTION, exist_ok=True)
    out, dev.OUT = dev.OUT, MOTION
    try:
        for name, before, action in MOVES:
            if only and name not in only: continue
            for again in range(2):
                try:
                    dev.do(before)
                    text, _ = motion.study(action)
                    made = os.path.join(MOTION, "motion-" + re.sub(r"\W+", "-", action.lower()).strip("-"))
                    for ext in (".png", ".webp"): os.replace(made + ext, os.path.join(MOTION, name + ext))
                    text = "\n".join(l for l in text.splitlines() if not l.startswith(("sheet:", "film,")))
                    put(os.path.join(MOTION, name + ".txt"), "%s, from: %s\n%s\n" % (name, "; ".join(before), text))
                    if name == "switch": dev.do("tap switchWidget")
                    break
                except dev.PixelError as e: print("  %s: %s" % (name, e), flush=True)
    finally: dev.OUT = out


def main(a):
    dev.ready()
    part, only = (a[0] if a else "all"), a[1:]
    if part not in ("all", "tokens", "screens", "motion", "icons"): raise dev.PixelError("export [tokens | screens [NAME...] | motion [NAME...] | icons]")
    if part in ("all", "tokens"): make_tokens()
    if part in ("all", "screens"): make_screens(only)
    if part in ("all", "motion"): make_motion(only)
    if part in ("all", "icons"): make_icons(only)
    return 0


def make_icons(only=()):
    """kit/icons/PACKAGE/: each icon drawn by Android (dark theme, 192 px) and, for vectors, as SVG; index.txt says what each is."""
    if not dev.night(): raise dev.PixelError("put the phone in the dark theme first: the icons are drawn in it")
    font = ImageFont.load_default(13)
    for pkg, pattern in ICON_SETS.items():
        if only and pkg not in only: continue
        want = [n for n in icons.names(pkg) if re.fullmatch(pattern, n)]
        into = os.path.join(ICONS, pkg)
        index, pics = [], []
        for i in range(0, len(want), 40):
            text, ims = icons.icon(pkg, want[i:i + 40], True, "", 192, into)
            index.append(text.replace(into + os.sep, ""))
            pics += ims
        put(os.path.join(into, "index.txt"), "Drawn by Android in the dark theme at 192 px on the longer side; vectors also as SVG, with theme colours as currentColor.\n\n" + "\n".join(index) + "\n")
        overview(into, pics)
        print("  icons/%s: %d" % (pkg, len(want)), flush=True)


def overview(into, pics):
    """overview.png: all icons of a folder on one sheet, with their names."""
    font, cell, cols = ImageFont.load_default(11), 96, 10
    sheet = Image.new("RGB", (cols * (cell + 12) + 12, -(-len(pics) // cols) * (cell + 22) + 8), "#8c8c8c")
    d = ImageDraw.Draw(sheet)
    for n, (name, im) in enumerate(pics):
        x, y = 12 + n % cols * (cell + 12), 8 + n // cols * (cell + 22)
        k = min(cell / im.width, cell / im.height)
        sm = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        sheet.paste(sm, (x + (cell - sm.width) // 2, y + (cell - sm.height) // 2), sm)
        label = re.sub(r"^(ic_homepage_|ic_qs_|ic_|stat_sys_|qs_)", "", name)
        while d.textlength(label, font=font) > cell + 8 and len(label) > 4: label = label[:-2] + "…"
        d.text((x, y + cell + 4), label, fill="black", font=font)
    sheet.save(os.path.join(into, "overview.png"))
