"""Colors, sizes, icons and the stylesheet of the desktop app. Every size follows the text size (see u())."""
from __future__ import annotations
import re
import tempfile
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontInfo, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QStyleFactory

DARK = dict(bg="#1c1c1e", side="#262628", top="#232325", card="#242426", btn="#333336", btnh="#3d3d41", sel="#3a3a3e", segbg="#18181a", segsel="#4a4a4f",
            line="#303033", border="#3a3a3e", field="#18181a", log="#161618", text="#ececee", muted="#a6a6ac", faint="#6e6e75",
            accent="#d19a66", accenth="#dda877", on="#1c140b", ok="#79c08a", warn="#e2b34d", err="#f0716b", knob="#ffffff", off="#4a4a4f", hl="#4a3a2b")
LIGHT = dict(bg="#fbfbfc", side="#f1f1f3", top="#f6f6f8", card="#ffffff", btn="#e9e9ec", btnh="#dfdfe4", sel="#e0e0e5", segbg="#e7e7eb", segsel="#ffffff",
             line="#e3e3e7", border="#d2d2d8", field="#ffffff", log="#f4f4f6", text="#1d1d1f", muted="#66666e", faint="#a0a0a8",
             accent="#cf9359", accenth="#c5864a", on="#20160b", ok="#2c8a4b", warn="#9a6400", err="#c23b34", knob="#ffffff", off="#c9c9cf", hl="#f3dfc9")
C = dict(DARK)          # the colors in use
S = dict(DARK)          # the colors of the left panel
PICK = dict(accent="amber", window="gray", side="gray")      # what the person chose (see palette.py)
_DARK = [True]


class Bus(QObject):
    changed = Signal()      # the colors or the text size changed: painted widgets redraw, fixed sizes are set again


BUS = Bus()


def col(name, alpha=None):
    c = QColor(C[name])
    if alpha is not None: c.setAlphaF(alpha)
    return c


def scol(name, alpha=None):
    """Colors of the left panel: dark in both themes, unless another color is chosen."""
    c = QColor(S[name])
    if alpha is not None: c.setAlphaF(alpha)
    return c


def is_dark(): return _DARK[0]


def u(n):
    """n pixels of the design (drawn with 16 px text) at the text size in use."""
    return max(1, int(round(n * QFontInfo(QApplication.font()).pixelSize() / 16)))


def font(k=1.0, weight=None):
    f = QFont(QApplication.font()); f.setPointSizeF(f.pointSizeF() * k)
    if weight is not None: f.setWeight(weight)
    return f


def _palette():
    p = QPalette(); R = QPalette
    for role, k in ((R.Window, "bg"), (R.WindowText, "text"), (R.Base, "field"), (R.AlternateBase, "card"), (R.ToolTipBase, "side"), (R.ToolTipText, "text"),
                    (R.Text, "text"), (R.Button, "btn"), (R.ButtonText, "text"), (R.BrightText, "text"), (R.Highlight, "hl"), (R.HighlightedText, "text"),
                    (R.Link, "accent"), (R.PlaceholderText, "muted"), (R.Mid, "border"), (R.Dark, "line"), (R.Light, "btnh"), (R.Midlight, "btn"), (R.Shadow, "line")):
        p.setColor(role, QColor(C[k]))
    for role in (R.WindowText, R.Text, R.ButtonText): p.setColor(R.Disabled, role, QColor(C["faint"]))
    return p


def even_fonts():
    """One text size for every kind of widget. macOS gives buttons, labels and others their own smaller fonts again whenever the colors change."""
    f = QApplication.font()
    if any(QApplication.font(k) != f for k in ("QPushButton", "QLabel", "QToolButton", "QMenu", "QListView", "QHeaderView", "QCheckBox")): QApplication.setFont(f)


def apply(app, mode):
    """mode: system | light | dark. The same drawing style on macOS, Windows and Linux, so the app looks alike everywhere."""
    h = app.styleHints()
    if hasattr(h, "setColorScheme"): h.setColorScheme({"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}.get(mode, Qt.ColorScheme.Unknown))
    dark = mode == "dark" or (mode != "light" and hasattr(h, "colorScheme") and h.colorScheme() == Qt.ColorScheme.Dark)
    from .palette import colors; c, s = colors(DARK, LIGHT, dark, **PICK); C.clear(); C.update(c); S.clear(); S.update(s); _DARK[0] = dark
    if app.style().objectName().lower() != "fusion": app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(_palette()); even_fonts()


# ---------------------------------------------------------------- icons (24 x 24 line drawings)
ICONS = {
    "pencil": '<path d="M4.5 19.5l1-4.2L15.8 5a1.9 1.9 0 0 1 2.7 0l.5.5a1.9 1.9 0 0 1 0 2.7L8.7 18.5z"/><path d="M13.8 7l3.2 3.2"/>', "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>', "play": '<path d="M8 5.5v13l10.5-6.5z" fill="{c}"/>', "chevron": '<path d="M9.5 6l6 6-6 6"/>', "down": '<path d="M6 9.5l6 6 6-6"/>',
    "up": '<path d="M6 14.5l6-6 6 6"/>', "updown": '<path d="M8 10l4-4 4 4M8 14l4 4 4-4"/>', "folder": '<path d="M3.5 6.5h6l2 2.5h9v9.5h-17z"/>', "file": '<path d="M6.5 3.5h7l4 4v13h-11zM13.5 3.5v4h4"/>',
    "box": '<path d="M12 3.2l7.6 4.4v8.8L12 20.8l-7.6-4.4V7.600zM4.400 7.600L12 12l7.600-4.400M12 12v8.800"/>', "plus": '<path d="M12 5.500v13M5.500 12h13"/>', "minus": '<path d="M5.500 12h13"/>',
    "dna": '<path d="M7 3c0 6 10 6 10 12v6M17 3c0 6-10 6-10 12v6M8 5.500h8M8 18.500h8M9.500 12h5"/>', "bars": '<path d="M5 19v-6M10 19V6M15 19v-9M20 19v-4"/>',
    "receptor": '<path d="M12 21v-7.500L5.500 5.500M12 13.500l6.500-8M3 8.500l3.500 4.300M21 8.500l-3.500 4.300"/>',
    "read": '<path d="M12 4v11M7.500 10.500L12 15l4.500-4.500M5 19.500h14"/>', "sun": '<circle cx="12" cy="12" r="3.600"/><path d="M12 3v2.500M12 18.500V21M3 12h2.500M18.500 12H21M5.600 5.600l1.800 1.800M16.600 16.600l1.800 1.800M18.400 5.600l-1.800 1.800M7.400 16.600l-1.800 1.800"/>',
    "moon": '<path d="M19.500 14.200A8 8 0 0 1 9.800 4.500a8 8 0 1 0 9.700 9.700z"/>', "grip": '<g fill="{c}" stroke="none"><circle cx="9.500" cy="6.500" r="1.300"/><circle cx="14.500" cy="6.500" r="1.300"/><circle cx="9.500" cy="12" r="1.300"/><circle cx="14.500" cy="12" r="1.300"/><circle cx="9.500" cy="17.500" r="1.300"/><circle cx="14.500" cy="17.500" r="1.300"/></g>',
    "ticks": '<path d="M4 7.200l1.800 1.800L9 5.500M4 16.700l1.800 1.800L9 15M12.500 7.500H20M12.500 17H20"/>', "noticks": '<path d="M4.200 5.200h4.300v4.300H4.200zM4.200 14.700h4.300V19H4.200zM12.500 7.500H20M12.500 17H20"/>', "reset": '<path d="M5 12a7 7 0 1 0 2.200-5.100M5 4.500v4h4"/>', "bin_col": '<path d="M4 5h10v14H4zM9 5v14M16.500 12h5"/>', "share": '<path d="M12 4.500v10.500M8 11.500l4 4 4-4M5 14v5.500h14V14"/>',
    "undo": '<path d="M8.500 5L4.500 9l4 4M4.500 9h9.500a5 5 0 0 1 0 10h-4"/>', "redo": '<path d="M15.500 5l4 4-4 4M19.500 9H10a5 5 0 0 0 0 10h4"/>',
    "folder_add": '<path d="M12 18.500H3.500v-12h6l2 2.500h9v3.500M17.500 15v6M14.500 18h6"/>', "column": '<path d="M4 5h10v14H4zM9 5v14M18.500 9.500v5M16 12h5"/>', "table": '<path d="M4 5h16v14H4zM4 10h16M10 10v9"/>',
    "row_add": '<path d="M4 5h16v5H4zM4 10v5h8M17.500 13.500v6M14.500 16.500h6"/>', "row_del": '<path d="M4 5h16v5H4zM4 10v5h8M14.500 16.500h6"/>', "fill": '<path d="M5 4.500h14v4H5zM12 12v7.500M8.500 16l3.500 3.500 3.500-3.500"/>',
    "open": '<path d="M12 15.500V4.500M8 8l4-4 4 4M5 14v5.500h14V14"/>', "save": '<path d="M5 5h11.500L19 7.500V19H5zM8.500 5v4.500h6V5M8 19v-5.500h8V19"/>', "copy": '<path d="M9 9h10.500v10.500H9zM15 9V4.500H4.500V15H9"/>',
    "image": '<path d="M4 5h16v14H4zM4.500 16.500L9.500 11l4 4.500 2.500-2.500 3.500 3.500"/><circle cx="15.500" cy="9" r="1.200"/>', "code": '<path d="M8.500 7.500L4 12l4.500 4.500M15.500 7.500L20 12l-4.500 4.500"/>', "bold": '<path d="M7.500 5h5.500a3.400 3.400 0 0 1 0 6.900H7.500zM7.500 11.900h6.300a3.550 3.550 0 0 1 0 7.100H7.500z" stroke-width="2.200"/>',
    "title": '<path d="M5.500 7V5h13v2M12 5v14M9.500 19h5"/>', "legend": '<circle cx="6" cy="8" r="1.800"/><circle cx="6" cy="16" r="1.800"/><path d="M11 8h9M11 16h9"/>', "grid": '<path d="M4.500 4.500h15v15h-15zM4.500 9.500h15M4.500 14.500h15M9.500 4.500v15M14.500 4.500v15"/>',
    "axes": '<path d="M5 4.500V19h14.500"/><path d="M9 4.500h10.500V15" stroke-dasharray="1.600 2.600"/>',
    "median": '<path d="M3.500 18.500c4 0 4.500-12.500 8.500-12.500s4.500 12.500 8.500 12.500M12 4v14.500"/>', "count": '<path d="M9.500 4.500L8 19.500M16 4.500l-1.500 15M5 9.500h14.500M4.500 14.500H19"/>', "smaller": '<path d="M4 18l5-12 5 12M5.700 14h6.600M17 12h4.500"/>', "bigger": '<path d="M4 18l5-12 5 12M5.700 14h6.600M19 9.500v5M16.500 12h5"/>',
    "setup": '<path d="M4 7h7M15.500 7H20M4 17h4.500M13 17h7"/><circle cx="13.300" cy="7" r="2.200"/><circle cx="10.700" cy="17" r="2.200"/>', "results": '<path d="M4.500 4.500V19.500h15"/><path d="M8.500 15.500v-3.500M12.500 15.500v-8M16.500 15.500V10"/>',
    "palette": '<path d="M12 4a8 8 0 1 0 0 16c1.500 0 2-1 1.600-2.100-.5-1.500.4-2.700 2-2.700H17.500A2.700 2.700 0 0 0 20 12.500C20 7.500 16.500 4 12 4z"/><g fill="{c}" stroke="none"><circle cx="8" cy="12.500" r="1.200"/><circle cx="9.800" cy="8.500" r="1.200"/><circle cx="14.300" cy="8.300" r="1.200"/></g>', "window": '<path d="M4 5h16v14H4zM9.500 5v14"/>',
    "same_w": '<path d="M4 5v14M20 5v14M7 12h10M9.500 9.500L7 12l2.500 2.500M14.500 9.500L17 12l-2.500 2.500"/>', "same_h": '<path d="M5 4h14M5 20h14M12 7v10M9.500 9.500L12 7l2.500 2.500M9.500 14.500L12 17l2.500-2.500"/>',
    "spread_h": '<path d="M4 5v14M20 5v14M9.500 8h5v8h-5z"/>', "spread_v": '<path d="M5 4h14M5 20h14M8 9.500h8v5H8z"/>', "report": '<path d="M5.500 3.500h13v17h-13zM9 8h6M9 12h6M9 16h3.500"/>', "all": '<path d="M4.500 4.500h6v6h-6zM13.500 4.500h6v6h-6zM4.500 13.500h6v6h-6zM13.500 13.500h6v6h-6z"/>',
    "book": '<path d="M12 6.500C10 5 7 4.500 4 5v13c3-.5 6 0 8 1.500 2-1.500 5-2 8-1.500V5c-3-.5-6 0-8 1.500zM12 6.500v13"/>', "left": '<path d="M14.500 6l-6 6 6 6"/>', "tools": '<path d="M5 7h14M5 12h14M5 17h14"/>',
    "cross": '<path d="M6.500 6.500l11 11M17.500 6.500l-11 11"/>', "al_left": '<path d="M5 4.500v15M9 9h10M9 15h6"/>', "al_right": '<path d="M19 4.500v15M15 9H5M15 15H9"/>',
    "al_hcenter": '<path d="M12 4.500v15M6 9h12M8.500 15h7"/>', "al_top": '<path d="M4.500 5h15M9 9v10M15 9v6"/>', "al_bottom": '<path d="M4.500 19h15M9 15V5M15 15V9"/>', "al_vcenter": '<path d="M4.500 12h15M9 6v12M15 8.500v7"/>',
}


# Color for the large tools: (shapes under the lines, lines on top). {a} amber, {t} teal, {b} blue, {r} red
TONES = {
    "undo": ("", '<path d="M8.500 5L4.500 9l4 4" stroke="{a}"/>'), "redo": ("", '<path d="M15.500 5l4 4-4 4" stroke="{a}"/>'),
    "folder_add": ('<path d="M3.500 9h17v3.500h-4v2.500h-4v3.500h-9z" fill="{a}" stroke="none" opacity=".45"/>', '<path d="M17.500 15v6M14.500 18h6" stroke="{t}" stroke-width="2"/>'),
    "folder": ('<path d="M3.500 9h17v9h-17z" fill="{a}" stroke="none" opacity=".45"/>', ""), "open": ('<path d="M5 14v5.500h14V14z" fill="{a}" stroke="none" opacity=".35"/>', '<path d="M12 15.500V4.500M8 8l4-4 4 4" stroke="{t}"/>'),
    "save": ('<path d="M8 13.500h8V19H8zM8.500 5h6v4.500h-6z" fill="{b}" stroke="none" opacity=".55"/>', ""), "share": ('<path d="M5 14v5.500h14V14z" fill="{b}" stroke="none" opacity=".35"/>', '<path d="M12 4.500v10.500M8 11.500l4 4 4-4" stroke="{b}"/>'),
    "table": ('<path d="M4 5h16v5H4z" fill="{t}" stroke="none" opacity=".5"/>', ""), "column": ('<path d="M9 5h5v14H9z" fill="{t}" stroke="none" opacity=".5"/>', '<path d="M18.500 9.500v5M16 12h5" stroke="{t}" stroke-width="2"/>'),
    "row_add": ('<path d="M4 5h16v5H4z" fill="{t}" stroke="none" opacity=".5"/>', '<path d="M17.500 13.500v6M14.500 16.500h6" stroke="{t}" stroke-width="2"/>'), "row_del": ('<path d="M4 5h16v5H4z" fill="{r}" stroke="none" opacity=".35"/>', '<path d="M14.500 16.500h6" stroke="{r}" stroke-width="2"/>'),
    "bin_col": ('<path d="M9 5h5v14H9z" fill="{r}" stroke="none" opacity=".35"/>', '<path d="M16.500 12h5" stroke="{r}" stroke-width="2"/>'), "fill": ('<path d="M5 4.500h14v4H5z" fill="{a}" stroke="none" opacity=".55"/>', '<path d="M12 12v7.500M8.500 16l3.500 3.500 3.500-3.500" stroke="{a}"/>'),
    "copy": ('<path d="M9 9h10.500v10.500H9z" fill="{b}" stroke="none" opacity=".45"/>', ""), "reset": ("", '<path d="M5 4.500v4h4" stroke="{a}"/>'), "report": ('<path d="M5.500 3.500h13v17h-13z" fill="{b}" stroke="none" opacity=".28"/>', '<path d="M9 8h6M9 12h6M9 16h3.500" stroke="{b}"/>'),
    "smaller": ("", '<path d="M17 12h4.500" stroke="{t}" stroke-width="2"/>'), "bigger": ("", '<path d="M19 9.500v5M16.500 12h5" stroke="{t}" stroke-width="2"/>'), "title": ("", '<path d="M5.500 7V5h13v2" stroke="{a}"/>'),
    "legend": ("", '<circle cx="6" cy="8" r="2" fill="{a}" stroke="{a}"/><circle cx="6" cy="16" r="2" fill="{t}" stroke="{t}"/>'), "grid": ('<path d="M4.500 4.500h5v5h-5zM9.500 9.500h5v5h-5zM14.500 14.500h5v5h-5z" fill="{b}" stroke="none" opacity=".5"/>', ""),
    "axes": ("", '<path d="M5 4.500V19h14.500" stroke="{b}" stroke-width="2"/>'),
    "median": ('<path d="M3.500 18.500c4 0 4.500-12.500 8.500-12.500s4.500 12.500 8.500 12.500z" fill="{t}" stroke="none" opacity=".4"/>', '<path d="M12 4v14.500" stroke="{a}" stroke-width="2"/>'), "count": ("", '<path d="M5 9.500h14.500M4.500 14.500H19" stroke="{b}"/>'),
    "same_w": ("", '<path d="M7 12h10M9.500 9.500L7 12l2.500 2.500M14.500 9.500L17 12l-2.500 2.500" stroke="{t}"/>'), "same_h": ("", '<path d="M12 7v10M9.500 9.500L12 7l2.500 2.500M9.500 14.500L12 17l2.500-2.500" stroke="{t}"/>'),
    "spread_h": ('<path d="M9.500 8h5v8h-5z" fill="{t}" stroke="none" opacity=".5"/>', ""), "spread_v": ('<path d="M8 9.500h8v5H8z" fill="{t}" stroke="none" opacity=".5"/>', ""),
    "al_left": ("", '<path d="M5 4.500v15" stroke="{a}"/>'), "al_right": ("", '<path d="M19 4.500v15" stroke="{a}"/>'), "al_hcenter": ("", '<path d="M12 4.500v15" stroke="{a}"/>'), "al_top": ("", '<path d="M4.500 5h15" stroke="{a}"/>'), "al_bottom": ("", '<path d="M4.500 19h15" stroke="{a}"/>'), "al_vcenter": ("", '<path d="M4.500 12h15" stroke="{a}"/>'),
    "cross": ("", '<path d="M6.500 6.500l11 11M17.500 6.500l-11 11" stroke="{r}"/>'), "ticks": ("", '<path d="M4 7.200l1.800 1.800L9 5.500M4 16.700l1.800 1.800L9 15" stroke="{t}" stroke-width="2"/>'),
    "book": ('<path d="M12 6.500c2-1.500 5-2 8-1.500v13c-3-.5-6 0-8 1.500z" fill="{a}" stroke="none" opacity=".45"/>', ""),
}


def color_icon(name, size=64):
    """The large, colored version of an icon."""
    dark = QColor(C["bg"]).lightness() < 128; tone = dict(a=C["accent"], t="#4fb8ad" if dark else "#1f9488", b="#6fa8dc" if dark else "#3f7fbd", r=C["err"]); under, over = TONES.get(name, ("", "")); fmt = lambda s: re.sub(r"\{(\w)\}", lambda m: tone[m[1]], s)
    x = svg(name, C["text"], 1.4); x = x.replace(ICONS[name].replace("{c}", C["text"]), fmt(under) + ICONS[name].replace("{c}", C["text"]) + fmt(over)); from PySide6.QtSvg import QSvgRenderer
    pm = QPixmap(size, size); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); QSvgRenderer(QByteArray(x.encode())).render(p, QRectF(0, 0, size, size)); p.end()
    off = pixmap(name, C["faint"], size, 1.4, 1.0); ic = QIcon(pm); ic.addPixmap(off, QIcon.Disabled); return ic


def svg(name, color, stroke=1.6):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{stroke}" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name].replace("{c}", color)}</svg>')


def draw_icon(p, name, rect, color, stroke=1.6):
    from PySide6.QtSvg import QSvgRenderer
    QSvgRenderer(QByteArray(svg(name, QColor(color).name(), stroke).encode())).render(p, QRectF(rect))


def pixmap(name, color, size, stroke=1.6, dpr=None):
    dpr = dpr or (QApplication.instance().devicePixelRatio() or 1.0); pm = QPixmap(int(size * dpr), int(size * dpr)); pm.setDevicePixelRatio(dpr); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); draw_icon(p, name, QRectF(0, 0, size, size), color, stroke); p.end(); return pm


def icon(name, color="text", size=20, stroke=1.6):
    return QIcon(pixmap(name, C.get(color, color), size, stroke, 2.0))


def _file(name, color, stroke=1.6):
    """Stylesheets can only use pictures from files."""
    d = Path(tempfile.gettempdir()) / "ursodata_ui2"; d.mkdir(exist_ok=True); f = d / f"{name}_{QColor(color).name()[1:]}_{int(stroke * 10)}.svg"
    if not f.exists(): f.write_text(svg(name, color, stroke))
    return f.as_posix()


# ---------------------------------------------------------------- stylesheet
def sheet():
    c = C; s = S; h = u(36); r = u(8); ind = u(20)
    return f"""
    QMainWindow, QDialog {{ background: {c['bg']}; }} QWidget {{ color: {c['text']}; }}
    QToolTip {{ background: {c['side']}; color: {c['text']}; border: 1px solid {c['border']}; padding: {u(5)}px {u(8)}px; }}
    #side {{ background: {s['side']}; border: none; border-right: 1px solid {s['line'] if is_dark() or QColor(s['side']).lightness() > 200 else s['side']}; }} #side QLabel {{ color: {s['text']}; }} #side QLabel#brand {{ color: {s['accent']}; }} #top {{ background: {c['top']}; border: none; border-bottom: 1px solid {c['line']}; }}
    #tools {{ background: {c['bg']}; border: none; border-bottom: 1px solid {c['line']}; }} #toolsin {{ background: {c['bg']}; }}
    QToolButton#tool {{ border: none; border-radius: {u(7)}px; background: transparent; min-height: {u(32)}px; min-width: {u(20)}px; padding: 0 {u(7)}px; color: {c['text']}; }}
    QToolButton#tool:hover {{ background: {c['btn']}; }} QToolButton#tool:checked {{ background: {c['hl']}; }} QToolButton#tool:pressed {{ background: {c['segsel']}; }} QToolButton#tool:disabled {{ color: {c['faint']}; }} QToolButton#tool:focus {{ background: {c['btn']}; }}
    QToolButton#tool[quiet="true"]:checked {{ background: transparent; }} QToolButton#tool[quiet="true"]:hover {{ background: {c['btn']}; }}
    #tools[big="true"], #tools[big="true"] #toolsin {{ background: {c['top']}; }} QToolButton#tool[big="true"] {{ min-height: {u(60)}px; min-width: {u(30)}px; padding: {u(3)}px {u(5)}px; }}
    QToolButton#tool::menu-indicator {{ image: none; }} #tools QComboBox {{ min-height: {u(30)}px; }} #tools QAbstractSpinBox {{ min-height: {u(30)}px; }}
    QPushButton#field {{ text-align: left; }}
    #foot {{ border: none; border-top: 1px solid {c['line']}; background: {c['bg']}; }} #page, #pagein {{ background: {c['bg']}; border: none; }}
    #hline {{ background: {c['line']}; border: none; }} #card {{ background: {c['card']}; border: 1px solid {c['line']}; border-radius: {u(10)}px; }}
    #soft {{ background: {c['side']}; border: none; border-radius: {u(10)}px; }} #popup {{ background: {c['side']}; border: 1px solid {c['border']}; border-radius: {u(10)}px; }}
    #updatebar {{ background: {c['side']}; border: none; border-bottom: 1px solid {c['line']}; }} #status {{ background: {c['bg']}; border: none; border-top: 1px solid {c['line']}; }}
    QScrollArea {{ background: transparent; border: none; }}
    QLabel {{ background: transparent; }} QLabel#muted, QLabel#hint {{ color: {c['muted']}; }} QLabel#warn {{ color: {c['warn']}; }} QLabel#ok {{ color: {c['ok']}; }} QLabel#err {{ color: {c['err']}; }}
    QPushButton, QToolButton#btn {{ min-height: {h}px; padding: 0 {u(16)}px; border: none; border-radius: {r}px; background: {c['btn']}; color: {c['text']}; }}
    QPushButton:hover, QToolButton#btn:hover {{ background: {c['btnh']}; }} QPushButton:pressed {{ background: {c['segsel']}; }} QPushButton:disabled {{ color: {c['faint']}; }}
    QPushButton:focus {{ outline: none; }} QPushButton::menu-indicator {{ image: url({_file('down', c['muted'])}); width: {u(14)}px; height: {u(14)}px; subcontrol-position: right center; right: {u(8)}px; }}
    QPushButton#menu {{ padding-right: {u(28)}px; }}
    QPushButton#primary {{ background: {c['accent']}; color: {c['on']}; font-weight: 600; }} QPushButton#primary:hover {{ background: {c['accenth']}; }}
    QPushButton#primary:disabled {{ background: {c['btn']}; color: {c['faint']}; }}
    QPushButton#big, QPushButton#bigmain {{ min-height: {u(46)}px; font-size: {u(15)}px; font-weight: 600; border-radius: {u(10)}px; }}
    QPushButton#bigmain {{ background: {c['accent']}; color: {c['on']}; }} QPushButton#bigmain:hover {{ background: {c['accenth']}; }} QPushButton#bigmain:disabled {{ background: {c['btn']}; color: {c['faint']}; }}
    QPushButton#link {{ min-height: {u(26)}px; padding: 0 {u(11)}px; border-radius: {u(6)}px; }}
    QPushButton#plain {{ background: transparent; min-height: {u(24)}px; padding: 0; text-align: left; }} QPushButton#plain:hover {{ color: {c['accent']}; }}
    QPushButton#small {{ min-height: {u(26)}px; padding: 0 {u(10)}px; border-radius: {u(6)}px; }}
    QPushButton#fold {{ background: transparent; border-radius: 0; padding: 0; text-align: left; }}
    QPushButton#tab {{ background: transparent; border-radius: 0; min-height: {u(28)}px; padding: 0 0 {u(6)}px 0; color: {c['muted']}; border-bottom: 2px solid transparent; }}
    QPushButton#tab:hover {{ color: {c['text']}; }} QPushButton#tab:checked {{ color: {c['text']}; border-bottom: 2px solid {c['accent']}; }}
    QPushButton#tab[strong="true"] {{ color: {c['text']}; }} QPushButton#tab[strong="true"]:checked {{ font-weight: 600; }}
    #seg {{ background: {c['segbg']}; border: 1px solid {c['border']}; border-radius: {u(9)}px; }}
    #seg QPushButton {{ background: transparent; min-height: {u(28)}px; padding: 0 {u(13)}px; border-radius: {u(6)}px; color: {c['muted']}; }} #seg QPushButton:hover {{ color: {c['text']}; }}
    #seg QPushButton:checked {{ background: {c['segsel']}; color: {c['text']}; }} #seg QPushButton:disabled {{ color: {c['faint']}; }} #seg[tight="true"] QPushButton {{ padding: 0 {u(4)}px; min-height: {u(28)}px; }}
    QPushButton#chip {{ background: transparent; border: 1px solid {c['border']}; border-radius: {u(8)}px; min-height: {u(30)}px; padding: 0 {u(12)}px; color: {c['muted']}; }} QPushButton#chip:hover {{ color: {c['text']}; }} QPushButton#chip:checked {{ border-color: {c['accent']}; color: {c['text']}; }}
    #seg[strong="true"] {{ border-color: {c['faint']}; }} #seg[strong="true"] QPushButton {{ color: {c['text']}; font-weight: 600; min-height: {u(32)}px; padding: 0 {u(2)}px; }} #seg[strong="true"] QPushButton:checked {{ background: {c['accent']}; color: {c['on']}; }}
    #side #seg {{ background: {s['segbg']}; border-color: {s['border']}; }} #side #seg QPushButton {{ color: {s['muted']}; }} #side #seg QPushButton:hover {{ color: {s['text']}; }} #side #seg QPushButton:checked {{ background: {s['segsel']}; color: {s['text']}; }}
    QLineEdit, QTextEdit, QPlainTextEdit {{ background: {c['field']}; border: 1px solid {c['border']}; border-radius: {r}px; padding: 0 {u(11)}px; selection-background-color: {c['accent']}; selection-color: {c['on']}; }}
    QLineEdit {{ min-height: {u(34)}px; }} QTextEdit, QPlainTextEdit {{ padding: {u(8)}px {u(8)}px; }} QLineEdit:focus, QTextEdit:focus {{ border-color: {c['accent']}; }} QLineEdit:disabled {{ color: {c['faint']}; }}
    #code {{ background: {c['log']}; border: none; border-radius: {u(10)}px; }}
    QPlainTextEdit#log {{ background: {c['log']}; border: none; border-radius: {u(10)}px; padding: {u(10)}px {u(12)}px; color: {c['muted']}; }}
    QComboBox {{ min-height: {h}px; padding: 0 0 0 {u(13)}px; border: none; border-radius: {r}px; background: {c['btn']}; }} QComboBox:hover {{ background: {c['btnh']}; }} QComboBox:disabled {{ color: {c['faint']}; }}
    QComboBox::drop-down {{ border: none; width: {u(28)}px; }} QComboBox::down-arrow {{ image: url({_file('updown', c['muted'])}); width: {u(16)}px; height: {u(16)}px; }}
    QComboBox QLineEdit {{ border: none; background: transparent; padding: 0; }}
    QComboBox QAbstractItemView {{ background: {c['side']}; border: 1px solid {c['border']}; outline: 0; padding: {u(4)}px; selection-background-color: {c['sel']}; selection-color: {c['text']}; }}
    QComboBox QAbstractItemView::item {{ min-height: {u(30)}px; padding: 0 {u(8)}px; border-radius: {u(5)}px; }}
    QAbstractSpinBox {{ min-height: {h}px; padding: 0 0 0 {u(13)}px; border: none; border-radius: {r}px; background: {c['btn']}; selection-background-color: {c['accent']}; selection-color: {c['on']}; }}
    QAbstractSpinBox:focus {{ background: {c['btnh']}; }} QAbstractSpinBox:disabled {{ color: {c['faint']}; }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }} QLineEdit#qt_spinbox_lineedit {{ border: none; background: transparent; padding: 0; min-height: 0; }}
    QPushButton#zoom {{ padding-left: 0; padding-right: 0; }}
    QToolButton#step {{ border: none; background: transparent; border-radius: {u(4)}px; }} QToolButton#step:hover {{ background: {c['segsel']}; }}
    QCheckBox, QRadioButton {{ spacing: {u(9)}px; }}
    QCheckBox::indicator, QAbstractItemView::indicator {{ width: {ind}px; height: {ind}px; border: 2px solid {c['faint']}; border-radius: {u(6)}px; background: transparent; }}
    QCheckBox::indicator:hover, QAbstractItemView::indicator:hover {{ border-color: {c['accent']}; }} QCheckBox::indicator:disabled {{ border-color: {c['border']}; }}
    QCheckBox::indicator:checked, QAbstractItemView::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: url({_file('check', c['on'], 3)}); }}
    QAbstractItemView::indicator:indeterminate {{ background: {c['off']}; border-color: {c['off']}; image: url({_file('minus', c['text'], 3)}); }}
    QTreeWidget, QListWidget, QTableView {{ background: transparent; border: none; outline: 0; gridline-color: {c['line']}; alternate-background-color: transparent; }}
    QTreeWidget::item {{ min-height: {u(38)}px; border-bottom: 1px solid {c['line']}; padding: 0 {u(4)}px; color: {c['text']}; }} QTreeWidget::item:selected {{ background: {c['card']}; color: {c['text']}; }}
    QListWidget::item {{ min-height: {u(34)}px; padding: {u(2)}px {u(4)}px; color: {c['text']}; }} QListWidget::item:selected {{ background: {c['sel']}; border-radius: {u(6)}px; color: {c['text']}; }}
    QTableView::item {{ border-bottom: 1px solid {c['line']}; padding: 0 {u(8)}px; }} QTableView::item:selected {{ background: {c['sel']}; color: {c['text']}; }}
    QTableView QLineEdit, QTableView QComboBox {{ border-radius: 0; min-height: 0; border: 1px solid {c['accent']}; background: {c['field']}; }}
    QHeaderView::up-arrow, QHeaderView::down-arrow {{ image: none; width: 0px; height: 0px; }}
    QHeaderView::section:hover {{ color: {c['text']}; }} QHeaderView {{ background: transparent; border: none; }} QHeaderView::section {{ background: transparent; color: {c['muted']}; border: none; border-bottom: 1px solid {c['line']}; padding: {u(6)}px {u(8)}px; font-weight: 400; text-align: left; }}
    QTableCornerButton::section {{ background: transparent; border: none; border-bottom: 1px solid {c['line']}; }}
    QScrollBar:vertical {{ background: transparent; width: {u(10)}px; margin: 0; }} QScrollBar:horizontal {{ background: transparent; height: {u(10)}px; margin: 0; }}
    QScrollBar::handle {{ background: {c['off']}; border-radius: {u(3)}px; margin: {u(2)}px; min-height: {u(30)}px; min-width: {u(30)}px; }} QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }} QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QMenu {{ background: {c['side']}; border: 1px solid {c['border']}; padding: {u(5)}px; }} QMenu::item {{ padding: {u(6)}px {u(22)}px; border-radius: {u(5)}px; }} QMenu::item:selected {{ background: {c['sel']}; }} QMenu::item:disabled {{ color: {c['faint']}; }}
    QMenu::separator {{ height: 1px; background: {c['line']}; margin: {u(5)}px {u(8)}px; }} QMenuBar {{ background: {c['side']}; }} QMenuBar::item {{ padding: {u(4)}px {u(10)}px; background: transparent; }} QMenuBar::item:selected {{ background: {c['sel']}; }}
    QProgressBar {{ border: none; border-radius: {u(3)}px; background: {c['segbg']}; min-height: {u(6)}px; max-height: {u(6)}px; }} QProgressBar::chunk {{ background: {c['accent']}; border-radius: {u(3)}px; }}
    QSplitter::handle {{ background: transparent; }}
    """
