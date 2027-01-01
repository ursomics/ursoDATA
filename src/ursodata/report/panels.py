"""Multi-panel figures (Figure 1 with panels A, B, C ...) from saved Plot studio figures, as in a paper.

A layout holds the size of the figure and the place and size of every panel, all in millimetres. Panels are drawn again at
their final size, so the text keeps one size (7 pt) and the plot areas can be lined up; tables, and figures that can't be
drawn again, are placed as pictures. Saved as figures/Figure_<n>.png and .pdf and added to the report list."""
from __future__ import annotations
import io, math, time
from pathlib import Path

from .style import on_white, one_at_a_time

MM = 1 / 25.4
WIDTHS = [(89, "Single column (89 mm)"), (120, "1.5 columns (120 mm)"), (183, "Double column (183 mm)")]
ARRANGE = [("grid", "Grid"), ("custom", "Custom"), ("left", "Big left"), ("top", "Big top"), ("row", "One row")]
LETTERS = [("upper", "A"), ("lower", "a"), ("paren", "(a)"), ("none", "None")]
MIN_MM = 12.0      # a panel is never smaller than this
DEFAULTS = dict(width=183.0, height=130.0, arrange="grid", gap_x=5.0, gap_y=5.0, edge=3.0, line_up=True, same_height=True, look="", ncols=0,
                letters="upper", letter_size=9.0, letter_bold=True, letter_pos="corner", font_size=7.0)


def letter(i, how="upper"):
    s = ""
    i += 1
    while i: i, r = divmod(i - 1, 26); s = chr(65 + r) + s
    return {"upper": s, "lower": s.lower(), "paren": f"({s.lower()})", "none": ""}.get(how, s)


def _trim(im, pad=6):
    """Cut the white margin around a picture."""
    from PIL import ImageChops, Image
    bg = Image.new(im.mode, im.size, (255, 255, 255))
    box = ImageChops.difference(im, bg).getbbox()
    if not box: return im
    l, t, r, b = box
    return im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, b + pad)))


# ---------------------------------------------------------------- where the panels go
def rows_of(n, arrange="grid", ncols=0):
    if arrange == "row": return [list(range(n))]
    c = int(ncols) if ncols else (1 if n == 1 else 2 if n in (2, 4) else 3)
    c = max(1, min(c, n))
    return [list(range(i, min(i + c, n))) for i in range(0, n, c)]


def arrange(n, lay):
    """Places [(x, y, w, h), ...] in mm for n panels, from the size, spacing and arrangement of the layout."""
    o = dict(DEFAULTS, **lay); e, gx, gy = o["edge"], o["gap_x"], o["gap_y"]
    W, H = max(MIN_MM, o["width"] - 2 * e), max(MIN_MM, o["height"] - 2 * e); how = o["arrange"]
    if n < 1: return []
    split = lambda size, k, gap: (size - gap * (k - 1)) / k
    if n > 1 and how == "left":      # panel A over the full height on the left, the others stacked on the right
        w = (W - gx) * (.5 if n == 2 else .58); h = split(H, n - 1, gy)
        return [(e, e, w, H)] + [(e + w + gx, e + i * (h + gy), W - w - gx, h) for i in range(n - 1)]
    if n > 1 and how == "top":       # panel A over the full width on top, the others next to each other below
        h = (H - gy) * (.5 if n == 2 else .55); w = split(W, n - 1, gx)
        return [(e, e, W, h)] + [(e + i * (w + gx), e + h + gy, w, H - h - gy) for i in range(n - 1)]
    rows = rows_of(n, how, o["ncols"]); c = max(len(r) for r in rows); h = split(H, len(rows), gy); out = []
    for k, r in enumerate(rows):     # a short last row keeps the column width, so the columns still line up
        w = split(W, c if how != "custom" else len(r), gx)
        out += [(e + i * (w + gx), e + k * (h + gy), w, h) for i in range(len(r))]
    return out


def auto_height(n, lay):
    """A comfortable figure height in mm for n panels in this arrangement (panels about 4 : 3, at most a page)."""
    o = dict(DEFAULTS, **lay); how = o["arrange"]; W = o["width"] - 2 * o["edge"]
    if how in ("left", "top") and n > 2: h = W * .72
    else:
        rows = rows_of(n, how, o["ncols"]); c = max(len(r) for r in rows); w = (W - o["gap_x"] * (c - 1)) / c
        h = len(rows) * max(38.0, min(w * .72, 90)) + (len(rows) - 1) * o["gap_y"]
    return float(round(min(230, h + 2 * o["edge"])))


def same_height(places):
    """Panels next to each other (their tops within 3 mm) get the height of the tallest one."""
    out = [list(p) for p in places]
    for i, p in enumerate(out):
        row = [q for q in out if abs(q[1] - p[1]) <= 3]
        if len(row) > 1: p[3] = max(q[3] for q in row)
    return [tuple(p) for p in out]


def clamp(p, W, H):
    x, y, w, h = p; w = min(max(MIN_MM, w), W); h = min(max(MIN_MM, h), H)
    return (min(max(0, x), W - w), min(max(0, y), H - h), w, h)


def align(places, i, how, W, H, edge=0.0):
    """Line panel i up with the others: its edge (or middle) moves to the closest matching edge of another panel,
    or to the edge of the figure when there is no other panel."""
    x, y, w, h = places[i]; at = {"left": x, "hcenter": x + w / 2, "right": x + w, "top": y, "vcenter": y + h / 2, "bottom": y + h}[how]
    get = {"left": lambda p: p[0], "hcenter": lambda p: p[0] + p[2] / 2, "right": lambda p: p[0] + p[2],
           "top": lambda p: p[1], "vcenter": lambda p: p[1] + p[3] / 2, "bottom": lambda p: p[1] + p[3]}[how]
    others = [get(p) for k, p in enumerate(places) if k != i]
    page = {"left": edge, "hcenter": W / 2, "right": W - edge, "top": edge, "vcenter": H / 2, "bottom": H - edge}[how]
    away = [v for v in others + [page] if abs(v - at) > .05]
    if any(abs(v - at) <= .05 for v in others): return places[i]      # lined up already
    d = (min(away, key=lambda v: abs(v - at)) - at) if away else 0
    return clamp((x + d, y, w, h) if how in ("left", "hcenter", "right") else (x, y + d, w, h), W, H)


def match(places, i, how, W, H):
    """Every panel gets the width or the height of panel i."""
    k = 2 if how == "w" else 3; out = []
    for p in places: q = list(p); q[k] = places[i][k]; out.append(clamp(q, W, H))
    return out


def spread(places, i, how):
    """Equal gaps between the panels of one row (how = "h") or one column ("v"): the outer two stay where they are."""
    a, b, x, w = (1, 3, 0, 2) if how == "h" else (0, 2, 1, 3); p = places[i]; mid = p[a] + p[b] / 2
    ks = sorted((k for k, q in enumerate(places) if q[a] <= mid <= q[a] + q[b]), key=lambda k: places[k][x] + places[k][w] / 2)
    if len(ks) < 3: return list(places)
    first, last = places[ks[0]], places[ks[-1]]; gap = (last[x] + last[w] - first[x] - sum(places[k][w] for k in ks)) / (len(ks) - 1); out = [list(q) for q in places]; at = first[x]
    for k in ks: out[k][x] = at; at += places[k][w] + gap
    return [tuple(q) for q in out]


def snap(places, i, p, W, H, edge=0.0, tol=1.5, sides=("left", "right", "top", "bottom"), move=True):
    """Place p for panel i, pulled to the edges and middles of the other panels and of the figure within tol mm.
    Returns (place, guides), guides = [("v", x) or ("h", y), ...] to show what it lines up with."""
    x, y, w, h = p; vs, hs = {0.0, W, edge, W - edge, W / 2}, {0.0, H, edge, H - edge, H / 2}
    for k, q in enumerate(places):
        if k != i: vs |= {q[0], q[0] + q[2] / 2, q[0] + q[2]}; hs |= {q[1], q[1] + q[3] / 2, q[1] + q[3]}
    g = []

    def best(vals, points):
        c = [(abs(v - pt), v - pt, v) for v in vals for pt in points if abs(v - pt) <= tol]
        return min(c) if c else None
    if move:
        bx, by = best(vs, (x, x + w / 2, x + w)), best(hs, (y, y + h / 2, y + h))
        if bx: x += bx[1]
        if by: y += by[1]
    else:
        l, r, t, b = x, x + w, y, y + h
        bl, br = best(vs, (l,)) if "left" in sides else None, best(vs, (r,)) if "right" in sides else None
        bt, bb = best(hs, (t,)) if "top" in sides else None, best(hs, (b,)) if "bottom" in sides else None
        if bl: l = bl[2]
        if br: r = br[2]
        if bt: t = bt[2]
        if bb: b = bb[2]
        x, y, w, h = l, t, max(MIN_MM, r - l), max(MIN_MM, b - t)
    for v in vs:
        if any(abs(v - q) < .02 for q in (x, x + w)): g.append(("v", v))
    for v in hs:
        if any(abs(v - q) < .02 for q in (y, y + h)): g.append(("h", v))
    return (x, y, w, h), g


# ---------------------------------------------------------------- drawing
def _records(res):
    from .plots import figures
    return {f["id"]: f for f in figures(res) if f.get("kind") != "composite"}


def _drawable(rec):
    return rec.get("kind") in ("cells_per_sample", "qc_violin", "qc_scatter", "umi_rank", "top_genes", "reads", "vdj_cells", "clone_size", "isotype", "v_genes", "cdr3_length", "shared_clones", "fastqc", "alignment") and (rec.get("args") or {}).get("plot") != "table" and not ((rec.get("args") or {}).get("plot") == "over" and (rec.get("args") or {}).get("file") not in ("all", "R1", "R2"))


def _style(rec, p, lay):
    from . import plots as P
    st = P.record_style(rec); fs = float(lay["font_size"])
    if p.get("text7", True): st.update(font_size=fs, title_size=0, label_size=0, tick_size=0, legend_size=max(4.0, fs - .5))
    look = p.get("look") or lay.get("look") or ""
    if look and look != st["look"]:      # another look brings its own colors, and the shape that package draws
        if "seurat" in (look, st["look"]): st["bold_title"] = look == "seurat"
        st.update(look=look, palette="look")
        own = look == "ursodata"; st["show_median"] = own
        if rec["kind"] == "qc_violin": st["show_n"] = own
        if not own: st["shape"] = "violin"
    if not p.get("legend", True): st["legend"] = "none"
    return st


def _draw(res, rec, st, fig, place, W, H, m, bar=2.0):
    """Draw one figure into its place (mm) of the big figure, m = left, right, top, bottom margins around the plot area."""
    from . import plots as P, looks as L
    x, y, w, h = place; l, r, t, b = m; n0 = len(fig.axes)
    aw, ah = max(4.0, w - l - r), max(4.0, h - t - b)
    L.CTX.panel = dict(fig=fig, rect=((x + l) / W, 1 - (y + t + ah) / H, aw / W, ah / H), gap=1.2 / W, bar=bar / W)
    try: P.KINDS[rec["kind"]]["make"](res, dict(P.ARG_DEFAULTS.get(rec["kind"], {}), **{k: v for k, v in (rec.get("args") or {}).items() if v is not None}), st)
    finally: L.CTX.panel = None
    return fig.axes[n0:]


def _need(res, rec, st, place, start=(9.0, 3.0, 5.0, 9.0)):
    """The margins (left, right, top, bottom in mm) this figure's names, numbers and legend need at this size."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    m = start
    for _ in range(2):
        _, _, w, h = place; fig = Figure(figsize=(w * MM, h * MM), dpi=100); FigureCanvasAgg(fig)
        axs = _draw(res, rec, st, fig, (0, 0, w, h), w, h, m); rd = fig.canvas.get_renderer(); boxes = [a.get_tightbbox(rd) for a in axs]
        a = axs[0].get_window_extent(rd); k = 25.4 / 100
        box = [min(q.x0 for q in boxes), min(q.y0 for q in boxes), max(q.x1 for q in boxes), max(q.y1 for q in boxes)]
        m = tuple(max(0.0, v) * k + .5 for v in (a.x0 - box[0], box[2] - a.x1, box[3] - a.y1, a.y0 - box[1]))
        m = (min(m[0], w * .6), min(m[1], w * .5), min(m[2], h * .4), min(m[3], h * .6))
    return m


def _line_up(places, need):
    """Shared margins for panels whose edges line up, so their plot areas do too."""
    out = [list(m) for m in need]; near = lambda a, b: abs(a - b) <= 1.0
    for i, p in enumerate(places):
        for k, q in enumerate(places):
            if need[k] is None or need[i] is None: continue
            if near(p[0], q[0]): out[i][0] = max(out[i][0], need[k][0])
            if near(p[0] + p[2], q[0] + q[2]): out[i][1] = max(out[i][1], need[k][1])
            if near(p[1], q[1]): out[i][2] = max(out[i][2], need[k][2])
            if near(p[1] + p[3], q[1] + q[3]): out[i][3] = max(out[i][3], need[k][3])
    return [tuple(m) for m in out]


def draw(res, panels, lay=None, letters=True):
    """The whole figure. panels = [dict(id=, x=, y=, w=, h= in mm, look=, legend=, text7=), ...]."""
    import matplotlib.pyplot as plt
    from PIL import Image
    from .looks import CTX
    o = dict(DEFAULTS, **(lay or {})); recs = _records(res); W, H = float(o["width"]), float(o["height"])
    ps = [p for p in panels if p["id"] in recs]
    if not ps: raise ValueError("Pick at least one saved figure for the panels (save figures in the Plot studio first).")
    CTX.screen = None; places = [(p["x"], p["y"], p["w"], p["h"]) for p in ps]; low = float(o["letter_size"]) * .3528 if o["letters"] != "none" else 0
    sts = [_style(recs[p["id"]], p, o) for p in ps]; need = []
    for p, st, q in zip(ps, sts, places):
        try: need.append(_need(res, recs[p["id"]], st, q) if _drawable(recs[p["id"]]) and p.get("text7", True) else None)
        except Exception: need.append(None)          # can't be drawn again (e.g. the data moved): its saved picture is used
    if any(m is not None for m in need): need = [m if m is None else (m[0], m[1], max(m[2], low * .9), m[3]) for m in need]
    if o["line_up"] and all(m is not None for m in need): need = _line_up(places, need)
    elif o["line_up"]:
        ix = [i for i, m in enumerate(need) if m is not None]
        for i, m in zip(ix, _line_up([places[i] for i in ix], [need[i] for i in ix])): need[i] = m
    fig = plt.figure(figsize=(W * MM, H * MM)); fig.patch.set_facecolor("white")
    for p, st, q, m in zip(ps, sts, places, need):
        rec = recs[p["id"]]
        if m is not None: _draw(res, rec, st, fig, q, W, H, m); continue
        with Image.open(rec["files"]["png"]) as im: im = _trim(on_white(im))
        x, y, w, h = q; top = low * 1.1; k = min(w / im.width, (h - top) / im.height); iw, ih = im.width * k, im.height * k
        ax = fig.add_axes([(x + (w - iw) / 2) / W, 1 - (y + top + ih) / H, iw / W, ih / H]); ax.imshow(im, aspect="auto", interpolation="lanczos"); ax.set_axis_off()
    if letters and o["letters"] != "none":
        for i, q in enumerate(places):
            fig.text(q[0] / W, 1 - q[1] / H, letter(i, o["letters"]), fontsize=float(o["letter_size"]), fontweight="bold" if o["letter_bold"] else "normal",
                     va="top", ha="left", color="black", family=["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"])
    return fig


@one_at_a_time
def preview_png(res, panels, lay=None, dpi=150):
    import matplotlib.pyplot as plt
    fig = draw(res, panels, lay); buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=dpi, facecolor="white"); plt.close(fig)
    return buf.getvalue()


# ---------------------------------------------------------------- words
def _number(rec):
    n = rec["id"].split("_")[-1]; return int(n) if n.isdigit() else 0


def next_number(res):
    from .plots import figures
    used = [_number(f) for f in figures(res) if f.get("kind") == "composite" and _number(f)]
    return (max(used) + 1) if used else 1


def from_record(rec):
    """The figure behind a saved record, to change it again: dict(number, title, legend, lay, panels). None: only its picture is known."""
    lay = dict(rec.get("layout") or {}); ps = lay.get("places")
    if not ps: return None
    return dict(number=int(lay.get("number") or 1), title=lay.get("title", ""), legend=lay.get("legend", ""), lay={k: lay.get(k, v) for k, v in DEFAULTS.items()}, panels=[dict(p) for p in ps])


def is_saved(fig, rec):
    """Is the saved record this figure as it is now?"""
    old = from_record(rec) if rec else None
    key = lambda f: (int(f["number"] or 0), f["title"].strip(), f["legend"].strip(), dict(DEFAULTS, **f["lay"]), f["panels"])
    return bool(old) and key(old) == key(fig)


def auto_title(res, ids):
    recs = _records(res); parts = list(dict.fromkeys(recs[i]["title"].split(" by ")[0].strip() for i in ids if i in recs))
    if not parts: return ""
    parts = [parts[0]] + [x[:1].lower() + x[1:] if x[:2] != x[:2].upper() else x for x in parts[1:]]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def auto_legend(res, ids, letters="upper", panels=None, lay=None):
    from . import plots as P
    recs = _records(res); out = []
    for i, fid in enumerate(ids):
        r = recs.get(fid)
        if not r: continue
        L = letter(i, letters).strip("()"); cap = r.get("caption") or r["title"]
        if _drawable(r) and res.has_cells:      # the look of the panel can differ from the saved figure (e.g. no median line)
            try: cap = P.caption(res, r["kind"], r.get("args") or {}, _style(r, (panels or [{}] * len(ids))[i], dict(DEFAULTS, **(lay or {}))))
            except Exception: pass
        out.append((f"({L}) " if L else "") + cap.strip())
    return " ".join(out)


# ---------------------------------------------------------------- saving
@one_at_a_time
def save(res, panels, lay=None, number=None, title="", legend="", log=print):
    """Make Figure <number> as PNG and PDF and add it to the saved figures. Returns its record."""
    import matplotlib.pyplot as plt
    from .plots import figures, _write
    o = dict(DEFAULTS, **(lay or {})); number = int(number or next_number(res)); recs = _records(res); panels = [p for p in panels if p["id"] in recs]
    fig = draw(res, panels, o); d = res.outdir / "figures"; d.mkdir(parents=True, exist_ok=True); base = f"Figure_{number}"; files = {}
    for ext in ("png", "pdf"):
        p = d / f"{base}.{ext}"; fig.savefig(p, dpi=600, facecolor="white"); files[ext] = str(p)
    plt.close(fig); ids = [p["id"] for p in panels]
    rec = dict(id=base, kind="composite", title=f"Figure {number}. {(title or '').strip() or auto_title(res, ids)}",
               caption=(legend or "").strip() or auto_legend(res, ids, o["letters"], panels, o), files=files, panels=ids,
               layout=dict(o, places=[{k: v for k, v in p.items()} for p in panels], number=number, title=(title or "").strip(), legend=(legend or "").strip()),
               size_mm=[round(o["width"]), round(o["height"])], args={}, style={}, at=time.strftime("%Y-%m-%d %H:%M"))
    recs = figures(res); at = next((i for i, r in enumerate(recs) if r["id"] == base), None)
    if at is not None: recs[at] = rec          # made again: it keeps its place
    else: recs.insert(next((i for i, r in enumerate(recs) if r.get("kind") == "composite" and _number(r) > number), len(recs)), rec)
    _write(res, recs)
    log(f"Made {base} ({rec['size_mm'][0]} × {rec['size_mm'][1]} mm): " + ", ".join(f"{letter(i)} = {x}" for i, x in enumerate(ids)))
    return rec


def compose(res, fig_ids, number=None, title="", ncols=None, width_mm=183, label_size=9, gap_mm=5.0, legend="", lowercase=False, log=print, **lay):
    """Put saved figures together in a simple layout (rows of ncols panels). Returns the new figure record."""
    recs = _records(res); ids = [i for i in fig_ids if i in recs]
    if not ids: raise ValueError("Pick at least one saved figure for the panels (save figures in the Plot studio first).")
    o = dict(DEFAULTS, width=max(40.0, float(width_mm)), ncols=int(ncols or 0), gap_x=float(gap_mm), gap_y=float(gap_mm), letter_size=float(label_size),
             letters="lower" if lowercase else "upper"); o.update(lay)
    if "height" not in lay: o["height"] = auto_height(len(ids), o)
    panels = [dict(id=i, x=p[0], y=p[1], w=p[2], h=p[3]) for i, p in zip(ids, arrange(len(ids), o))]
    return save(res, panels, o, number, title, legend, log)
