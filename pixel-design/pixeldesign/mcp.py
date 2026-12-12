"""The MCP server: newline-delimited JSON-RPC on stdin and stdout. Nothing but answers may go to stdout."""
import base64, io, json, sys, traceback
from . import device as dev, icons, redline, tools

S, B, N = {"type": "string"}, {"type": "boolean"}, {"type": "number"}
ACTION = "open PLACE | tap WHAT | hold WHAT | swipe X1,Y1 X2,Y2 [MS] | scroll up/down | key NAME | type TEXT"
PLACE = "PLACE: home, apps, notifications, quick_settings, recents, volume, lock, settings, settings:display (or wifi network bluetooth apps notifications battery storage sound accessibility security privacy location date language about developer), calculator, clock, dialer, contacts, photos, wallpaper, or a package name. WHAT: text, description or id seen on screen, or X,Y in dp."


def spec(name, text, props, required=(), read=True):
    return {"name": name, "description": text, "inputSchema": {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}, "annotations": {"readOnlyHint": read, "openWorldHint": False}}


TOOLS = {
    "pixel_status": (spec("pixel_status", "Whether the virtual Pixel 11 (the original Android 17 firmware) is running, what it shows, its theme, and where the offline reference lies.", {}), tools.status),
    "pixel_screen": (spec("pixel_screen", "Screenshot of the Pixel.", {"name": {**S, "description": "file name to save it under"}}), tools.screen),
    "pixel_do": (spec("pixel_do", "Acts on the Pixel, then returns a screenshot. Each action: %s. %s" % (ACTION, PLACE), {"actions": {"type": "array", "items": S, "minItems": 1}, "look": {**B, "description": "false: no screenshot"}}, ["actions"], False), tools.do),
    "pixel_elements": (spec("pixel_elements", "Specification of everything on the Pixel's screen: each element's position and size in dp, padding, margin, text size and colour, fill with its Material role, corner radius, elevation. The main tool for rebuilding a screen. Takes about 8 s.",
                            {"find": {**S, "description": "only elements or windows whose line holds this text"}, "everything": {**B, "description": "also the plain wrappers"}}), tools.elements),
    "pixel_measure": (spec("pixel_measure", "Close look at one element or box: fill, the four corner radii, all colours with their Material roles, what it lies on, and an enlarged crop. Given a point x,y it lists every element under it and the colour there.", {"target": {**S, "description": "text, description or id on screen, x,y,w,h in dp, or x,y"}}, ["target"]), tools.measure),
    "pixel_redline": (spec("pixel_redline", "A designer's redline of the screen or of one element: each box with its size, radius and text size, the gaps between neighbours and the insets drawn in dp, and the rhythm of each container in words (gaps, insets, repeated sizes).", {"target": {**S, "description": "text, description or id of one row or card, or x,y,w,h in dp; leave out for the whole screen"}}), redline.redline),
    "pixel_press": (spec("pixel_press", "Holds a finger on an element without clicking it and reports its pressed state: which theme colour is laid over at what opacity, over what area and shape, how long it takes to build, and a before/after picture.", {"target": {**S, "description": "text, description or id on screen, or X,Y in dp"}}, ["target"], False), tools.press),
    "pixel_icon": (spec("pixel_icon", "Draws drawables (icons, shapes, backgrounds) as Android itself does, and writes vectors out as SVG with exact paths; the XML of any other kind. Names come from pixel_icon_find. app:PACKAGE draws an app's icon.",
                        {"package": {**S, "description": "android, systemui, launcher, settings, or a package name"}, "names": {"type": "array", "items": S, "minItems": 1}, "dark": {**B, "description": "theme to draw in; the phone's own if left out"}, "state": {**S, "description": "comma-separated: pressed, checked, selected, activated, focused, hovered, disabled"}}, ["package", "names"]), lambda package, names, dark=None, state="": icons.icon(package, list(names), dark, state)),
    "pixel_icon_find": (spec("pixel_icon_find", "Names of a package's drawables that hold a word, such as wifi, battery, ic_qs, switch.", {"package": S, "word": S}, ["package", "word"]), lambda package, word: (icons.search(package, word), [])),
    "pixel_find": (spec("pixel_find", "Searches the saved specifications of 32 screens in dark and light (kit/screens) for lines holding every word, e.g. 'Switch', 'radius 28', 'compose:Button'. Works with the Pixel off.", {"query": S}, ["query"]), tools.find),
    "pixel_motion": (spec("pixel_motion", "Films the animation an action causes, slowed down, and returns a contact sheet with times at normal speed, plus which named easing or spring it follows (fitted from the frames) and a plot. Action: %s. %s" % (ACTION, PLACE), {"action": S, "slow": {**N, "description": "how many times slower, 1 to 20; 5 if left out"}, "area": {**S, "description": "film only this part of the screen, in full detail: x,y,w,h in dp"}}, ["action"], False), tools.motion),
    "pixel_theme": (spec("pixel_theme", "Colours of all Material roles in force. Can first switch the Pixel to light or dark, or to another seed colour and style, which shows what Google's own generator makes of any colour. When done, put it back with dark, seed #485A8C, style TONAL_SPOT (the kit's); reset would hand the colours to the wallpaper instead.",
                         {"dark": B, "seed": {**S, "description": "#RRGGBB"}, "style": {**S, "description": "TONAL_SPOT, SPRITZ, VIBRANT, EXPRESSIVE, RAINBOW, FRUIT_SALAD, CONTENT, MONOCHROMATIC or CMF"}, "reset": B}, (), False), tools.theme),
    "pixel_tokens": (spec("pixel_tokens", "Searches the firmware's named design values (colours, sizes, durations, springs) of the framework, System UI, launcher and Settings. All words must occur in 'package type/name'. Works with the Pixel off. Examples: 'systemui tile', 'motion expressive', 'android dimen corner'.", {"query": S}, ["query"]), tools.tokens),
    "pixel_resource": (spec("pixel_resource", "A style, theme or XML file (layout, drawable, animation, interpolator) of an installed package, with its references resolved. kind names lists the names of one type, such as style or drawable.",
                            {"package": {**S, "description": "android, systemui, launcher, settings, or a package name"}, "kind": {**S, "enum": ["style", "theme", "xml", "names"]}, "names": {"type": "array", "items": S, "description": "style names; layout/x, drawable/x, anim/x, interpolator/x for xml; a type for names"}}, ["package", "kind", "names"]), tools.resource),
    "pixel_compare": (spec("pixel_compare", "Puts a picture of your own interface side by side with the Pixel's screen, with the colours of both.", {"image": {**S, "description": "path of the picture"}, "screen_box": {**S, "description": "part of the Pixel's screen, x,y,w,h in dp"}, "image_box": {**S, "description": "part of the picture, x,y,w,h in its pixels"}}, ["image"]), tools.compare),
}
ABOUT = "A virtual Pixel 11 with Google's original Android 17, for studying its design. Sizes are in dp; in QML 1 dp is 1 logical pixel. Start with pixel_do to reach a screen, then pixel_elements for its specification. Read %s/AGENTS.md once." % dev.HERE


def picture(img):
    k = min(1, 1500 / max(img.size))
    if img.size == (1080, 2424): k = 0.5
    if k < 1: img = img.resize((round(img.width * k), round(img.height * k)))
    b = io.BytesIO()
    img.save(b, "JPEG", quality=88)
    return {"type": "image", "data": base64.b64encode(b.getvalue()).decode(), "mimeType": "image/jpeg"}


def call(params):
    name, args = params.get("name"), params.get("arguments") or {}
    if name not in TOOLS: return {"content": [{"type": "text", "text": "no tool %r" % name}], "isError": True}
    try:
        text, images = TOOLS[name][1](**args)
        return {"content": [{"type": "text", "text": text}] + [picture(i) for i in images]}
    except dev.PixelError as e: why = str(e)
    except TypeError as e: why = "wrong arguments: %s" % e
    except Exception as e:
        traceback.print_exc()
        why = "%s: %s" % (type(e).__name__, e)
    return {"content": [{"type": "text", "text": why}], "isError": True}


def serve():
    out = sys.stdout
    sys.stdout = sys.stderr
    for line in sys.stdin:
        if not line.strip(): continue
        try: m = json.loads(line)
        except ValueError: m = None
        if not isinstance(m, dict):
            out.write('{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"not a JSON object"}}\n'); out.flush()
            continue
        if "id" not in m: continue
        method, r = m.get("method"), {"jsonrpc": "2.0", "id": m["id"]}
        if method == "initialize":
            r["result"] = {"protocolVersion": m.get("params", {}).get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "pixel-design", "version": "1.0"}, "instructions": ABOUT}
        elif method == "ping": r["result"] = {}
        elif method == "tools/list": r["result"] = {"tools": [t[0] for t in TOOLS.values()]}
        elif method == "tools/call": r["result"] = call(m.get("params") or {})
        else: r["error"] = {"code": -32601, "message": "no method %s" % method}
        out.write(json.dumps(r, ensure_ascii=False) + "\n"); out.flush()
