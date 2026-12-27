"""The colors a person can choose: accent, window and left panel. Each choice is a name from the lists below or a color such as "#5a3fd0"."""
from __future__ import annotations
from PySide6.QtGui import QColor

NEUTRAL = ("bg", "side", "top", "card", "btn", "btnh", "sel", "segbg", "segsel", "line", "border", "field", "log", "off")      # what a window color changes
# name: (label, on dark, on light)
ACCENTS = {"amber": ("Amber", "#d19a66", "#cf9359"), "red": ("Red", "#e5736c", "#c9463f"), "pink": ("Pink", "#df7fa8", "#c44f83"), "purple": ("Purple", "#a78be0", "#7a57c6"),
           "blue": ("Blue", "#6fa3e8", "#3271c8"), "teal": ("Teal", "#4fb8ad", "#1b877d"), "green": ("Green", "#7fbf7a", "#3c8747"), "gray": ("Gray", "#b9b9c0", "#5d5d66")}
# name: (label, hue, saturation)
TONES = {"gray": ("Gray", None, 0), "blue": ("Blue", 216, .24), "teal": ("Teal", 184, .24), "green": ("Green", 145, .17), "purple": ("Purple", 262, .19), "red": ("Red", 350, .17), "warm": ("Brown", 28, .17)}
WINDOWS = {**TONES, "black": ("Black or white", None, 0)}
SIDES = {**TONES, "black": ("Black", None, 0), "same": ("Same as the window", None, 0)}
DEFAULT = dict(accent="amber", window="gray", side="gray")


def label(kind, name):
    d = {"accent": ACCENTS, "window": WINDOWS, "side": SIDES}[kind]
    return d[name][0] if name in d else "Your own"


def clean(kind, name):
    """A choice that can be used: an unknown one (from a later version) becomes the usual color."""
    d = {"accent": ACCENTS, "window": WINDOWS, "side": SIDES}[kind]; name = str(name or "")
    return name if name in d or (name.startswith("#") and QColor(name).isValid()) else DEFAULT[kind]


def _lum(c):
    f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    c = QColor(c); return .2126 * f(c.redF()) + .7152 * f(c.greenF()) + .0722 * f(c.blueF())


def contrast(a, b):
    a, b = sorted((_lum(a), _lum(b))); return (b + .05) / (a + .05)


def mix(a, b, k):
    a, b = QColor(a), QColor(b); return QColor(*(round(x * (1 - k) + y * k) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))).name()


def _hsl(h, s, l): return QColor.fromHslF((h % 360) / 360, min(1, max(0, s)), min(1, max(0, l))).name()


def _tint(base, hue, sat, dark):
    """The same grays, in the same order from dark to light, with a little color in them."""
    out = dict(base)
    for k in NEUTRAL:
        l = QColor(base[k]).lightnessF()
        out[k] = _hsl(hue, sat if dark else min(1, sat * 2.1), l if dark or l < .999 else .995)
    return out


def _window(base, name, dark):
    if name == "black":
        out = dict(base); want = dict(bg="#000000", side="#161618", top="#0a0a0b", card="#111113", segbg="#0c0c0d", field="#0c0c0d", log="#0c0c0d", line="#232326") if dark else dict(bg="#ffffff", side="#f4f4f6", top="#ffffff")
        out.update(want); return out
    if name in WINDOWS: _, h, s = WINDOWS[name]; return dict(base) if h is None else _tint(base, h, s, dark)
    c = QColor(name); h, s = c.hslHueF(), c.hslSaturationF(); return dict(base) if h < 0 or s < .03 else _tint(base, h * 360, min(.30, s * .45), dark)


def _accent(c, name, dark):
    a = ACCENTS[name][1 if dark else 2] if name in ACCENTS else name; bg = c["bg"]
    if name not in ACCENTS:                        # a color of your own: lighter or darker until it can be read on the window
        q = QColor(a); h, s, l = max(0, q.hslHueF()) * 360, q.hslSaturationF(), q.lightnessF()
        for _ in range(60):
            if contrast(a, bg) >= 3.2: break
            l += .015 if dark else -.015; a = _hsl(h, s, l)
    c.update(accent=a, accenth=mix(a, "#ffffff", .16) if dark else mix(a, "#000000", .08), on=max(("#16110c", "#ffffff"), key=lambda x: contrast(x, a) * (1.35 if x == "#ffffff" else 1)), hl=mix(bg, a, .26 if dark else .28)); return c


def _own_side(DARK, LIGHT, color):
    """A left panel in exactly this color, with text and lines that fit it."""
    dark = contrast("#ffffff", color) >= contrast("#1d1d1f", color); s = dict(DARK if dark else LIGHT); up, down = ("#ffffff", "#000000") if dark else ("#000000", "#ffffff")
    s.update(side=QColor(color).name(), sel=mix(color, up, .13), segbg=mix(color, "#000000", .3 if dark else .05), segsel=mix(color, up if dark else "#ffffff", .2 if dark else .75), border=mix(color, up, .16), line=mix(color, up, .08), text=mix(color, up, .94), muted=mix(color, up, .70), faint=mix(color, up, .50)); return s


def colors(DARK, LIGHT, dark, accent="amber", window="gray", side="gray"):
    """(colors of the window, colors of the left panel)."""
    accent, window, side = clean("accent", accent), clean("window", window), clean("side", side); base = DARK if dark else LIGHT; c = _window(base, window, dark)
    if accent != "amber" or window != "gray": c = _accent(c, accent, dark)
    if side == "same": s = dict(c)
    elif side.startswith("#"): s = _own_side(DARK, LIGHT, side); s = _side_accent(s, accent)
    else:                                          # dark in both themes
        s = _window(DARK, side, True)
        if side == "black": s["side"] = "#0c0c0d"
        s = _side_accent(s, accent)
    return c, s


def _side_accent(s, accent):
    if accent == "amber" and contrast(s["accent"], s["side"]) >= 3: return s
    dark = _lum(s["side"]) < .18; k = dict(s, bg=s["side"]); a = accent if accent in ACCENTS and contrast(ACCENTS[accent][1 if dark else 2], s["side"]) >= 2.6 else ACCENTS[accent][1 if dark else 2] if accent in ACCENTS else accent
    _accent(k, a, dark); s.update({x: k[x] for x in ("accent", "accenth", "on", "hl")}); return s
