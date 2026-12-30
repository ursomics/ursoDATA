"""Tissue map: every spot, bin or cell in its place, on the tissue picture when there is one (Visium, Visium HD, Xenium, Atera, CosMx, Stereo-seq)."""
from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib
from matplotlib.collections import EllipseCollection, PolyCollection

from . import looks as L
from .results import QC_LABEL

ZOOM = [("Whole tissue", "1"), ("2x", "2"), ("4x", "4"), ("8x", "8"), ("16x", "16"), ("32x", "32")]
PICTURE = [("Show", "show"), ("Faint", "faint"), ("Hide", "hide")]
ARGS = [("sample", "Sample", "tsample"), ("color", "Color by", "tcolor"), ("gene", "Gene", "gene"), ("zoom", "Zoom", "tzoom"), ("picture", "Tissue", "tpicture"), ("at", "", "hidden")]
DEFAULTS = dict(sample="auto", color="auto", gene="", zoom="1", picture="show", at="")
MOST = 60_000                                    # more shapes than this are drawn as pixels: outlines would not be seen anyway
VIEW: dict = {}                                  # where the last map lies in its picture, so that a click can be turned into a place


def samples(res) -> list:
    return list(dict.fromkeys(res.obs["sample_id"].astype(str)))


def settings(res, a) -> dict:
    """The settings with every "auto" filled in."""
    a = dict(DEFAULTS, **{k: v for k, v in (a or {}).items() if v not in (None,)}); s = samples(res); o = res.obs
    if a["sample"] not in s: a["sample"] = s[0]
    if a["color"] not in o and a["color"] != "gene": a["color"] = "cluster" if "cluster" in o and o["cluster"][(o["sample_id"].astype(str) == a["sample"]).to_numpy()].nunique() > 1 else "nCount_RNA"
    if a["color"] == "gene" and not res.gene_name(a["gene"]): a["gene"] = a["gene"] or res.good_gene()
    if str(a["zoom"]) not in dict((v, k) for k, v in ZOOM): a["zoom"] = "1"
    return a


def color_items(res) -> list:
    """What the map can be colored by."""
    o = res.obs; g = [c for c in res.group_cols() if c not in ("sample_id", "barcode") and o[c].nunique() > 1]; first = [c for c in ("cluster", "cell_type", "azimuth_broad", "azimuth_coarse") if c in g]
    return [("A gene", "gene")] + [(c, c) for c in first] + [(QC_LABEL[c], c) for c in res.qc_cols()] + [(c, c) for c in g if c not in first] + [("Cell area", "cell_area")] * ("cell_area" in o)


def _box(xy, img, sf, a):
    """The part of the tissue to show: x0, x1, y0, y1."""
    lo, hi = np.nanmin(xy, 0), np.nanmax(xy, 0); q0, q1 = np.nanpercentile(xy, .2, axis=0), np.nanpercentile(xy, 99.8, axis=0); far = (q1 - q0) * .15
    lo, hi = np.where(lo < q0 - far, q0, lo), np.where(hi > q1 + far, q1, hi)                    # a few spots far from the tissue don't make it small
    c, r = (lo + hi) / 2, np.maximum((hi - lo) / 2, 1) * 1.04
    z = float(a["zoom"])
    if z > 1:
        try: c = np.array([float(v) for v in str(a["at"]).split(",")][:2]); assert len(c) == 2
        except (ValueError, AssertionError): c = np.median(xy, 0)
        r = np.maximum(r / z, 1); r = np.array([max(r), max(r) * .8]) if max(r) / min(r) > 1.6 else r
        c = np.minimum(np.maximum(c, lo), hi)
    return c[0] - r[0], c[0] + r[0], c[1] - r[1], c[1] + r[1]


def um_per_unit(info, kind, xy, sf):
    """Micrometres per coordinate unit, or None when it is not known."""
    if kind in ("xenium", "atera", "stereoseq"): return 1.0
    if kind == "cosmx": return .12028
    if sf.get("microns_per_pixel"): return float(sf["microns_per_pixel"])
    if kind == "visium" and len(xy) > 20:      # neighboring Visium spots are 100 µm apart
        from scipy.spatial import cKDTree
        d = np.median(cKDTree(xy).query(xy, k=2)[0][:, 1]); return 100 / d if d > 0 else None
    return None


def _scale_bar(ax, um, x0, x1, ink, size):
    span = (x1 - x0) * um; want = span / 5; p = 10 ** np.floor(np.log10(want)); n = max(k * p for k in (1, 2, 5) if k * p <= want); w = n / um / (x1 - x0)
    t = ax.transAxes; ax.plot([0, w], [-.035, -.035], transform=t, color=ink, lw=2 if not L.CTX.panel else 1.4, clip_on=False, solid_capstyle="butt")
    ax.text(w + .015, -.035, f"{n / 1000:g} mm" if n >= 1000 else f"{n:g} µm", transform=t, ha="left", va="center", fontsize=size, color=ink)


def _names(s):
    """The group of every cell as text; "none" where a sample has none (clusters of another sample, for example)."""
    return s.astype(object).where(s.notna(), "none").astype(str).to_numpy()


def tissue_map(res, a, st):
    from . import plots as P
    a = settings(res, a); s = res.spatial(); o = res.obs; mine = (o["sample_id"].astype(str) == a["sample"]).to_numpy() & np.isfinite(s["xy"]).all(1); xy = s["xy"][mine]
    if not len(xy): raise ValueError(f"No positions for {a['sample']}.")
    info = s["samples"].get(a["sample"]) or {}; kind = s["kind"]; sf = info.get("scalefactors") or {}; square = kind == "visium_hd" or (info.get("metadata") or {}).get("kind") == "bins"; c = a["color"]; numeric = c == "gene" or pd.api.types.is_numeric_dtype(o[c])
    if c == "gene":
        g = res.gene_name(a["gene"])
        if not g: raise ValueError(f"{a['gene']} is not in this dataset." if a["gene"] else "Type the name of a gene.")
        v = res.gene(g)[mine]; label = g
    else: v = o[c].to_numpy()[mine] if numeric else _names(o[c][mine]); label = QC_LABEL.get(c, {"cell_area": "Cell area (µm²)"}.get(c, c.replace("_", " ")))
    img = res.tissue_image(a["sample"], big=float(a["zoom"]) > 1) if a["picture"] != "hide" else None
    x0, x1, y0, y1 = _box(xy, img, sf, a); inside = (xy[:, 0] >= x0) & (xy[:, 0] <= x1) & (xy[:, 1] >= y0) & (xy[:, 1] <= y1); um = um_per_unit(info, kind, xy, sf)
    if not numeric: lv = P._order(o[c]); here = set(v[inside]); col = P._colors_for(res, st, c, lv); lv = [x for x in lv if x in here] + ["none"] * ("none" in here and "none" not in lv); col.setdefault("none", ""); col.update({x: "#c8c8c8" for x in ("none", "unassigned", "nan") if x in col}); fc = np.array([matplotlib.colors.to_rgba(col[x]) for x in v]) if len(v) else np.zeros((0, 4))
    else:
        cm = P.cmap("Spectral_r" if st["look"] == "seurat" and st["cmap"] == "viridis" else st["cmap"]); v = v.astype(float); top = float(np.nanpercentile(v, 99)) if c != "gene" else float(np.nanmax(v)) if len(v) else 1; low = 0.0 if c == "gene" else float(np.nanpercentile(v, 1))
        norm = matplotlib.colors.Normalize(low, max(top, low + 1e-9)); fc = cm(norm(v))
    # low values first, so that the highest are on top; groups in a mixed order
    order = np.argsort(v, kind="stable") if numeric else np.random.default_rng(0).permutation(len(v)); order = order[inside[order]]; n = len(order)
    fig, ax = P._fig(st); ink = plt_ink(); ax.set_aspect("equal", adjustable="box" if not L.CTX.panel else "datalim")
    ax.set_xlim(x0, x1); ax.set_ylim((y0, y1) if kind == "cosmx" else (y1, y0))                 # pictures count from the top; CosMx positions from the bottom
    if img is not None:
        pic, k = img; h, w = pic.shape[:2]; i0, i1, j0, j1 = [int(np.clip(q, 0, m)) for q, m in ((np.floor(y0 * k), h), (np.ceil(y1 * k), h), (np.floor(x0 * k), w), (np.ceil(x1 * k), w))]
        if i1 > i0 and j1 > j0: ax.imshow(pic[i0:i1, j0:j1], extent=(j0 / k, j1 / k, i1 / k, i0 / k), interpolation="antialiased", alpha=.45 if a["picture"] == "faint" else 1, zorder=0, aspect=ax.get_aspect())
        ax.set_xlim(x0, x1); ax.set_ylim(y1, y0)
    alpha = float(st["alpha"]) if img is not None else 1.0; fc = fc.copy(); fc[:, 3] *= alpha
    if c == "gene" and img is not None: fc[v <= 0, 3] = 0                                       # cells without the gene leave the tissue free
    shapes = "area"; polys, who = res.outlines(np.flatnonzero(mine)[order]) if s["outlines"] is not None and n <= MOST else ([], [])
    if len(polys):                                                                              # one sample can have outlines and another none
        q = order[who]; zoomed = n < 4000
        ax.add_collection(PolyCollection(polys, facecolors=fc[q], edgecolors=(1, 1, 1, .55) if zoomed and img is not None else fc[q] if not zoomed else "white", linewidths=.35 if zoomed else .1, rasterized=n > 3000, zorder=2)); shapes = "outlines"
    else:
        d = float(sf.get("spot_diameter_fullres") or 0) * (float(st["point_size"]) / 1 if 0 < float(st["point_size"]) <= 5 else 1); p = xy[order]
        if not d:                                                                               # centers only: about as large as the space per cell
            from scipy.spatial import cKDTree
            q = xy if len(xy) < 20_000 else xy[np.random.default_rng(0).choice(len(xy), 20_000, replace=False)]; d = float(np.median(cKDTree(xy).query(q, k=2)[0][:, 1])) * .95 if len(xy) > 2 else 1
        if square and n > MOST: shapes = "pixels"; _pixels(ax, p, fc[order], d, (x0, x1, y0, y1))
        elif square:
            e = d / 2; ax.add_collection(PolyCollection(p[:, None, :] + np.array([[-e, -e], [e, -e], [e, e], [-e, e]]), facecolors=fc[order], edgecolors="none", rasterized=n > 3000, zorder=2)); shapes = "bins"
        else: ax.add_collection(EllipseCollection(np.full(n, d), np.full(n, d), np.zeros(n), units="xy", offsets=p, offset_transform=ax.transData, facecolors=fc[order], edgecolors="none", rasterized=n > 3000, zorder=2)); shapes = "spots" if kind == "visium" else "dots"
    if numeric:
        if st["legend"] != "none":
            sm = matplotlib.cm.ScalarMappable(norm, cm); say = "log-normalized counts" if c == "gene" else label
            if L.CTX.panel: P._bar(fig, ax, sm, say)
            else: cb = fig.colorbar(sm, cax=ax.inset_axes([1.025, 0, .035, 1])); cb.set_label(say); cb.outline.set_visible(False)
    else:
        for x in lv: ax.scatter([], [], color=col[x], label=x, s=8 if L.CTX.panel else 20)
    ax.set_xticks([]); ax.set_yticks([]); title = f"{label}, {a['sample']}" if len(samples(res)) > 1 else label
    P._finish(ax, dict(st, rotate_x=0, grid=False, frame="box" if st["frame"] == "box" else "none"), title, "", "", legend=not numeric)
    ax.grid(False)
    if um: _scale_bar(ax, um, x0, x1, ink, max(4, float(st["font_size"]) * .85))
    leg = ax.get_legend()
    if leg is not None and len(lv) > 16 and st["legend"] in ("auto", "right"): ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1), ncol=-(-len(lv) // 16), columnspacing=.8, handletextpad=.3)
    VIEW.clear(); VIEW.update(ax=ax, fig=fig, x=ax.get_xlim(), y=ax.get_ylim(), n=n, shapes=shapes); return fig


def plt_ink():
    return L.CTX.screen["fg"] if L.CTX.screen else "black"


def _pixels(ax, p, fc, d, box):
    """Very many bins: one picture with a pixel per bin (or per few bins)."""
    x0, x1, y0, y1 = box; step = max(d, (x1 - x0) / 2400, (y1 - y0) / 2400); w, h = int(np.ceil((x1 - x0) / step)) + 1, int(np.ceil((y1 - y0) / step)) + 1
    i = np.clip(((p[:, 1] - y0) / step).astype(int), 0, h - 1); j = np.clip(((p[:, 0] - x0) / step).astype(int), 0, w - 1); im = np.zeros((h, w, 4)); im[i, j] = fc
    ax.imshow(im, extent=(x0, x0 + w * step, y0 + h * step, y0), interpolation="nearest", zorder=2, aspect=ax.get_aspect()); ax.set_xlim(x0, x1); ax.set_ylim(y1, y0)


def remember(fig, pad=.05):
    """Called when a map is made into a picture (tight edges): keeps where its axes lie in that picture, in parts of its width and height."""
    if VIEW.get("fig") is not fig: return
    r = fig.canvas.get_renderer(); t = fig.get_tightbbox(r); b = VIEW["ax"].get_window_extent(r).transformed(fig.dpi_scale_trans.inverted()); W, H = t.width + 2 * pad, t.height + 2 * pad
    VIEW["at"] = ((b.x0 - t.x0 + pad) / W, (b.x1 - t.x0 + pad) / W, 1 - (b.y1 - t.y0 + pad) / H, 1 - (b.y0 - t.y0 + pad) / H); VIEW["fig"] = VIEW["ax"] = None


def place(fx, fy):
    """The spot on the tissue under a point of the last picture (0..1 from its left and top), as "x,y"; None beside the map."""
    b = VIEW.get("at")
    if not b or not (b[0] <= fx <= b[1] and b[2] <= fy <= b[3]): return None
    q = (fx - b[0]) / (b[1] - b[0]); r = 1 - (fy - b[2]) / (b[3] - b[2]); x, y = VIEW["x"], VIEW["y"]; return f"{x[0] + q * (x[1] - x[0]):.1f},{y[0] + r * (y[1] - y[0]):.1f}"


def zoom_in(a, at):
    """The settings after a click on the map: twice as close, around that place."""
    z = [v for _, v in ZOOM]; i = z.index(str(a.get("zoom") or "1")) if str(a.get("zoom") or "1") in z else 0; return dict(a, zoom=z[min(i + 1, len(z) - 1)], at=at)


def title(res, a):
    a = dict(DEFAULTS, **a); c = a["color"]; what = (a["gene"] or "gene") if c == "gene" else "Tissue map" if c == "auto" else QC_LABEL.get(c, c.replace("_", " ").capitalize()); return what + (" on the tissue" if c != "auto" else "") + (f", {a['sample']}" if a["sample"] not in ("", "auto") else "")


def caption(res, a):
    a = settings(res, a); k = res.spatial()["kind"]; info = (res.spatial()["samples"].get(a["sample"]) or {}).get("metadata") or {}; bins = info.get("kind") == "bins"
    what = "spot" if k == "visium" else "cell" if not bins and k in ("visium_hd", "stereoseq") or k in ("xenium", "atera", "cosmx") else f"{int(info.get('hd_bin_um') or 0)} µm bin"; c = a["color"]
    say = f"log-normalized counts of {res.gene_name(a['gene']) or a['gene']}" if c == "gene" else QC_LABEL.get(c, c.replace("_", " ")); say = say if say[:3].isupper() else say[:1].lower() + say[1:]
    z = f", {a['zoom']}x zoom" if str(a["zoom"]) != "1" else ""; n = int((res.obs["sample_id"].astype(str) == a["sample"]).sum()); return f"Every {what} of {a['sample']} at its place in the tissue ({n:,} {what}s{z}); color shows {say}."


KINDS = {"tissue": dict(label="Tissue map", make=tissue_map, args=ARGS, needs="tissue")}
