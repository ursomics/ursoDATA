"""Figure style fields and defaults (no matplotlib, so the app can build its style form at startup quickly)."""
from __future__ import annotations
import copy


def F(key, label, type, default, group, **kw):
    return dict(key=key, label=label, type=type, default=default, group=group, **kw)


FONTS = ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans", "Times New Roman", "Calibri"]
STYLE_FIELDS = [
    F("fmt", "Format", "multi", ["png", "pdf"], "Output", choices=[("png", "PNG"), ("pdf", "PDF"), ("svg", "SVG")]),
    F("dpi", "Resolution (DPI)", "int", 600, "Output", min=72, max=1200, step=50, help="600 = print quality, sharp when zoomed. Journals ask for at least 300 (600 for line art)."),
    F("width", "Width (inches)", "float", 5.5, "Output", min=1, max=30, step=0.5, help="One journal column is about 3.5 in, a full page about 7 in."),
    F("height", "Height (inches)", "float", 4.0, "Output", min=1, max=30, step=0.5),
    F("transparent", "Transparent background", "bool", False, "Output"),
    F("font_size", "Font size", "float", 10, "Output", min=4, max=40, step=1),
    F("font", "Font", "choice", "Arial", "Output", choices=[(f, f) for f in FONTS]),
    F("palette", "Palette", "choice", "ursus", "Colors", choices=[("ursus", "ursus (warm)"), ("okabe", "Okabe-Ito (colorblind-safe)"),
      ("scanpy", "Scanpy default"), ("tab10", "tab10"), ("set2", "Set2"), ("dark2", "Dark2"), ("paired", "Paired")]),
    F("cmap", "Color map", "choice", "viridis", "Colors", choices=[("viridis", "viridis"), ("magma", "magma"), ("plasma", "plasma"),
      ("reds", "Grey → red"), ("Blues", "Blues"), ("RdBu_r", "Blue-white-red")], help="For values shown as color, e.g. % mt on the scatter."),
    F("point_size", "Point size", "float", 0, "Points", min=0, max=100, step=0.5, help="0 = automatic (smaller with more cells)."),
    F("alpha", "Opacity", "float", 0.7, "Points", min=0.05, max=1, step=0.05),
    F("show_points", "Show cells on violins", "bool", True, "Points"),
    F("show_title", "Show title", "bool", True, "Axes"),
    F("title", "Title text", "text", "", "Axes", placeholder="automatic"),
    F("xlabel", "X-axis label", "text", "", "Axes", placeholder="automatic"),
    F("ylabel", "Y-axis label", "text", "", "Axes", placeholder="automatic"),
    F("log_y", "Log scale (counts)", "bool", False, "Axes", help="Log axis for UMI / gene / read counts."),
    F("rotate_x", "Rotate X labels", "int", 45, "Axes", min=0, max=90, step=15),
    F("grid", "Grid lines", "bool", False, "Axes"),
    F("legend", "Legend", "choice", "right", "Labels", choices=[("right", "Right"), ("top", "Top"), ("best", "Inside"), ("none", "None")]),
    F("legend_size", "Legend font size", "float", 9, "Labels", min=4, max=30, step=1),
    F("show_n", "Show cell counts", "bool", True, "Labels", help="Numbers on the bars / under the violins."),
    F("show_median", "Show median line", "bool", True, "Labels"),
]
STYLE_DEFAULTS = {f["key"]: copy.deepcopy(f["default"]) for f in STYLE_FIELDS}
