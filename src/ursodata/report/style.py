"""Figure style fields and defaults (no matplotlib, so the app can build its style form at startup quickly)."""
from __future__ import annotations
import functools, threading
import copy


def F(key, label, type, default, group, **kw):
    return dict(key=key, label=label, type=type, default=default, group=group, **kw)


FONTS = ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans", "Times New Roman", "Calibri"]
STYLE_FIELDS = [
    F("look", "Look", "choice", "ursodata", "Look", choices=[("ursodata", "ursoDATA"), ("scanpy", "Scanpy"), ("seurat", "Seurat")],
      help="ursoDATA's own style, or the original Scanpy or Seurat style."),
    F("shape", "Shape", "choice", "curves", "Look", choices=[("violin", "Violin"), ("curves", "Curves"), ("dots", "Dots")],
      help="How the QC violins are drawn. Dots shows one dot per cell."),
    F("fmt", "Format", "multi", ["png", "pdf"], "Output", choices=[("png", "PNG"), ("pdf", "PDF"), ("svg", "SVG")]),
    F("dpi", "Resolution (DPI)", "int", 600, "Output", min=72, max=1200, step=50, help="600 = print quality, sharp when zoomed. Journals ask for at least 300 (600 for line art)."),
    F("width", "Width (inches)", "float", 5.5, "Output", min=1, max=30, step=0.5, help="One journal column is about 3.5 in, a full page about 7 in."),
    F("height", "Height (inches)", "float", 4.0, "Output", min=1, max=30, step=0.5, help="A typical figure is about 4 in tall."),
    F("transparent", "Transparent background", "bool", False, "Output"),
    F("font", "Font", "choice", "Arial", "Text", choices=[(f, f) for f in FONTS], help="Font for every text in the figure. Arial / Helvetica is what most journals use."),
    F("font_size", "Base font size", "float", 10, "Text", min=4, max=40, step=1, help="In points. The sizes below follow it when they are 0. Journals usually want 6–12 pt at the final size."),
    F("title_size", "Title size", "float", 0, "Text", min=0, max=60, step=1, help="0 = automatic (a little larger than the base size)."),
    F("label_size", "Axis label size", "float", 0, "Text", min=0, max=60, step=1, help="Size of the X / Y axis titles. 0 = the base size."),
    F("tick_size", "Tick label size", "float", 0, "Text", min=0, max=60, step=1, help="Size of the numbers and sample names on the axes. 0 = automatic (a little smaller than the base size)."),
    F("bold_title", "Bold title", "bool", False, "Text"),
    F("bold_label", "Bold axis names", "bool", False, "Text", help="The names of the X and Y axes, and of the color bar."),
    F("bold_tick", "Bold numbers", "bool", False, "Text", help="The numbers and sample names along the axes."),
    F("bold_legend", "Bold color key", "bool", False, "Text"),
    F("palette", "Palette", "choice", "look", "Colors", choices=[("look", "Automatic"), ("ursus", "ursus (warm)"), ("okabe", "Okabe-Ito (colorblind-safe)"),
      ("scanpy", "Scanpy default"), ("tab10", "tab10"), ("set2", "Set2"), ("dark2", "Dark2"), ("paired", "Paired")], help="Colours for groups (sample, condition, …)."),
    F("cmap", "Color map", "choice", "viridis", "Colors", choices=[("viridis", "viridis"), ("magma", "magma"), ("plasma", "plasma"),
      ("reds", "Grey → red"), ("Blues", "Blues"), ("RdBu_r", "Blue-white-red")], help="Colours cells by a number. Only the QC scatter uses it, when coloured by % mt, UMIs or genes (greyed out otherwise)."),
    F("point_size", "Point size", "float", 0, "Points", min=0, max=100, step=0.5, help="0 = automatic (smaller with more cells)."),
    F("alpha", "Opacity", "float", 0.7, "Points", min=0.05, max=1, step=0.05, help="How solid each dot is: 1 = fully solid, 0.1 = almost see-through. Lower it when many cells overlap, so dense areas show up darker."),
    F("show_points", "Show cells on violins", "bool", True, "Points", help="One small dot per cell on top of each violin."),
    F("show_title", "Show title", "bool", True, "Axes"),
    F("title", "Title text", "text", "", "Axes", placeholder="automatic"),
    F("show_xlabel", "Show X-axis label", "bool", True, "Axes"),
    F("xlabel", "X-axis label", "text", "", "Axes", placeholder="automatic"),
    F("show_ylabel", "Show Y-axis label", "bool", True, "Axes"),
    F("ylabel", "Y-axis label", "text", "", "Axes", placeholder="automatic"),
    F("log_y", "Log scale (counts)", "bool", False, "Axes", help="Log axis for UMI / gene / read counts."),
    F("rotate_x", "Rotate X labels", "int", 45, "Axes", min=0, max=90, step=15, help="Angle in degrees: 0 = flat, 90 = upright. Tilt long sample names so they don't overlap."),
    F("grid", "Grid lines", "bool", False, "Axes"),
    F("frame", "Axis lines", "choice", "xy", "Axes", choices=[("xy", "X and Y"), ("box", "Box"), ("x", "X only"), ("y", "Y only"), ("none", "None"), ("look", "As the original")],
      help="The lines around the plot. As the original: a box in most Scanpy plots, X and Y in Seurat."),
    F("axis_width", "Axis thickness (pt)", "float", 0, "Axes", min=0, max=6, step=0.25, help="Thickness of the axis lines and their tick marks, in points. 0 = automatic (0.8, or 1.1 in the Seurat look)."),
    F("legend", "Legend", "choice", "auto", "Labels", choices=[("auto", "Automatic"), ("right", "Right"), ("top", "Top"), ("best", "Inside"), ("none", "None")]),
    F("legend_size", "Legend font size", "float", 9, "Labels", min=4, max=30, step=1, help="In points."),
    F("show_n", "Show cell counts", "bool", True, "Labels", help="Numbers on the bars / under the violins."),
    F("show_median", "Show median line", "bool", True, "Labels"),
]
STYLE_DEFAULTS = {f["key"]: copy.deepcopy(f["default"]) for f in STYLE_FIELDS}


def upgrade(st, counts=True):
    """A style saved before "Axis lines" existed (0.2.0 test versions and older), so that its text and color key stay the same:
    "Right" was the automatic color key, and Scanpy and Seurat violins had no median line or cell counts.
    counts = False leaves the cell counts as they are."""
    st = dict(st or {})
    if st.get("look") == "seurat" and "bold_label" not in st: st["bold_title"] = True      # until 0.2.10 the Seurat look had a bold title whatever the switch said
    if "frame" in st: return dict(st, frame="xy") if st["frame"] == "auto" else st      # "Automatic" of the first test version
    st["frame"] = "xy"
    if st.get("legend") == "right": st["legend"] = "auto"
    if st.get("look", "ursodata") != "ursodata":
        st["show_median"] = False
        if counts: st["show_n"] = False
    return st


def on_white(im):
    """RGB on white paper. A figure saved with a clear background would turn black with convert("RGB") alone."""
    from PIL import Image
    if im.mode not in ("RGBA", "LA", "PA") and "transparency" not in im.info: return im.convert("RGB")
    im = im.convert("RGBA"); paper = Image.new("RGB", im.size, (255, 255, 255)); paper.paste(im, mask=im.getchannel("A")); return paper


LOCK = threading.RLock()


def one_at_a_time(fn):
    """Matplotlib can't draw in two threads at once: figures saved in the background wait for the ones on the screen, and the other way around."""
    @functools.wraps(fn)
    def f(*a, **k):
        with LOCK: return fn(*a, **k)
    return f
