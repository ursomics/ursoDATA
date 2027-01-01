"""Figure looks: ursoDATA's own, and the original Scanpy and Seurat styles, drawn with matplotlib and numpy only
(no scanpy, seaborn or R needed). A look sets the colors, the axes frame and the names of the axes."""
from __future__ import annotations
import colorsys, threading

import numpy as np

LOOKS = [("ursodata", "ursoDATA"), ("scanpy", "Scanpy"), ("seurat", "Seurat")]
LOOK_NAME = dict(LOOKS)
SHAPES = [("violin", "Violin"), ("curves", "Curves"), ("dots", "Dots")]
URSO = ["#d39a55", "#3fada5", "#8b7cc4", "#c8654a", "#5a8fc7", "#9aa04a", "#c07aa5", "#8a6a4c", "#6fb58a", "#b5a68f"]
TAB = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf"]
# seaborn draws its violins a little less saturated than the dots of the same palette; scanpy's violins are seaborn's
SCANPY_CELLS = ["#1f77b4", "#ff7f0e", "#279e68", "#d62728", "#aa40fc", "#8c564b", "#e377c2", "#b5bd61", "#17becf", "#aec7e8",
                "#ffbb78", "#98df8a", "#ff9896", "#c5b0d5", "#c49c94", "#f7b6d2", "#dbdb8d", "#9edae5", "#ad494a", "#8c6d31"]


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(255 * float(min(1, max(0, v))))) for v in rgb)


def _rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def hue_pal(n):
    """ggplot2's default colors, which Seurat uses: hues spread evenly in HCL (chroma 100, luminance 65)."""
    out = []
    for i in range(n):
        h = np.deg2rad(15 + 360 * i / n); L, u, v = 65, 100 * np.cos(h), 100 * np.sin(h)
        up, vp = .19783 + u / (13 * L), .46834 + v / (13 * L); Y = ((L + 16) / 116) ** 3
        X, Z = Y * 9 * up / (4 * vp), Y * (12 - 3 * up - 20 * vp) / (4 * vp)
        c = np.clip(np.array([[3.2406, -1.5372, -.4986], [-.9689, 1.8758, .0415], [.0557, -.2040, 1.0570]]) @ [X, Y, Z], 0, 1)
        out.append(_hex(np.where(c <= .0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - .055)))
    return out


def desaturate(color, k=0.75):
    h, l, s = colorsys.rgb_to_hls(*_rgb(color)); return _hex(colorsys.hls_to_rgb(h, l, s * k))


def lighter(color, k):
    """Mixed with white: k = 0 is the color itself, 1 is white."""
    return _hex([c + (1 - c) * k for c in _rgb(color)])


def _cycle(base, n):
    """The base colors in order; past the end, lighter steps of them, so every group keeps its own color."""
    return [base[i % len(base)] if i < len(base) else lighter(base[i % len(base)], min(.7, .35 * (i // len(base)))) for i in range(n)]


def colors(look, n, violin=False):
    if look == "seurat": return hue_pal(n) if n else []
    if look == "scanpy": return [desaturate(c) for c in _cycle(TAB, n)] if violin else _cycle(SCANPY_CELLS, n)
    return _cycle(URSO, n)


def shades(levels):
    """Colors for samples so that samples of one condition share its hue: levels = the condition of each sample."""
    order = list(dict.fromkeys(levels)); base = dict(zip(order, colors("ursodata", len(order)))); seen, out = {}, []
    tot = {x: levels.count(x) for x in order}
    for x in levels:
        k = seen[x] = seen.get(x, -1) + 1
        out.append(lighter(base[x], 0.6 * k / max(1, tot[x] - 1) * (0.6 if tot[x] == 2 else 1)))
    return out


# ---------------------------------------------------------------- densities
def _spread(d):
    q = np.subtract(*np.percentile(d, [75, 25])) / 1.34; s = d.std(ddof=1) if len(d) > 1 else 0
    return min(s, q) if q > 0 else s


def density(d, grid, look="ursodata"):
    """Smoothed distribution of d on the grid, with the bandwidth rule each package uses. Many cells are binned first."""
    d = np.asarray(d, float); n = len(d)
    if n < 2 or d.std() == 0:
        y = np.zeros(len(grid)); y[np.abs(grid - (d[0] if n else 0)).argmin()] = 1; return y
    h = {"scanpy": d.std(ddof=1) * n ** -.2, "seurat": .9 * _spread(d) * n ** -.2}.get(look, 1.06 * _spread(d) * n ** -.2)
    h = max(h, (d.max() - d.min()) / 400)
    if n > 3000:
        w, e = np.histogram(d, bins=1500); x = (e[1:] + e[:-1]) / 2; x, w = x[w > 0], w[w > 0]
    else: x, w = d, np.ones(n)
    return (np.exp(-.5 * ((grid[:, None] - x) / h) ** 2) * w).sum(1) / (n * h * 2.5066)


def swarm(d, lo, hi, bins, cap):
    """Stacked dots: value (bin centre) and place in the stack (…, -1, 0, 1, …). With very many cells one dot stands
    for `per` cells, so the stacks still fit."""
    k = np.clip(((np.asarray(d, float) - lo) / max(hi - lo, 1e-12) * bins).astype(int), 0, bins - 1)
    c = np.bincount(k, minlength=bins); per = max(1, int(np.ceil(c.max() / cap))) if len(d) else 1
    xs, ys = [], []
    for i, m in enumerate(c):
        m = int(np.ceil(m / per))
        if m: xs += [lo + (i + .5) * (hi - lo) / bins] * m; ys += list(np.arange(m) - (m - 1) / 2)
    return np.array(xs), np.array(ys), per


# ---------------------------------------------------------------- where the figure is drawn
class Ctx(threading.local):
    """Set while a figure is drawn for the screen (dark text colors) or into one panel of a multi-panel figure."""
    screen = None      # dict(bg, fg, muted, grid)
    panel = None       # dict(fig, rect=(left, bottom, width, height) as fractions, gap, bar)


CTX = Ctx()


def dress(ax, look, own_width=False):
    """The frame of the axes as each package draws them. own_width: the person chose the thickness of the lines."""
    if look == "scanpy":
        for s in ax.spines.values(): s.set_visible(True)
    elif look == "seurat":
        for k in ("top", "right"): ax.spines[k].set_visible(False)
        if CTX.panel is None and not own_width:
            for k in ("left", "bottom"): ax.spines[k].set_linewidth(1.1)
            ax.tick_params(width=1.1)


FRAMES = {"box": ("left", "bottom", "top", "right"), "xy": ("left", "bottom"), "x": ("bottom",), "y": ("left",), "none": ()}


def frame(ax, which):
    """The axis lines the person chose (X and Y at first) instead of those of the look; an axis without its line has no tick marks."""
    if which not in FRAMES: return
    for k, s in ax.spines.items():
        s.set_visible(k in FRAMES[which])
        if CTX.screen: s.set_edgecolor(CTX.screen["muted"])
    for axis, side in (("x", "bottom"), ("y", "left")):
        if side not in FRAMES[which]: ax.tick_params(axis=axis, which="both", length=0)
