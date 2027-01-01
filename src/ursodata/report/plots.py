"""Plot studio: QC figures of a finished run, with journal-style settings, saved as PNG / PDF / SVG."""
from __future__ import annotations
import copy, io, json, logging, os, re, time
from pathlib import Path

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker, matplotlib.transforms  # noqa: E401
from matplotlib import colors as mcolors
import numpy as np
import pandas as pd

from .results import Results, QC_LABEL

from . import looks as L, clones, reads, tissue  # noqa: E402
from .colors import palette  # noqa: E402
from .style import F, FONTS, STYLE_FIELDS, STYLE_DEFAULTS, one_at_a_time, upgrade  # noqa: E402,F401


def coerce_style(st):
    out = copy.deepcopy(STYLE_DEFAULTS); st = upgrade(st, counts="show_n" not in (st or {}))
    for f in STYLE_FIELDS:
        k = f["key"]
        if k not in st: continue
        v = st[k]
        try:
            if f["type"] == "int": v = int(v)
            elif f["type"] == "float": v = float(v)
            elif f["type"] == "bool": v = bool(v)
            elif f["type"] == "multi": v = [x for x in v if x in {c for c, _ in f["choices"]}] or out[k]
            else: v = str(v)
        except (TypeError, ValueError):
            continue
        out[k] = v
    return out


def cmap(name):
    if name == "reds":
        return mcolors.LinearSegmentedColormap.from_list("grey_red", ["#d9d9d9", "#fcbba1", "#fb6a4a", "#cb181d", "#67000d"])
    return plt.get_cmap(name)


def _fig(st, w=None, h=None):
    fs = max(4.0, float(st["font_size"])); scr, pan = L.CTX.screen, L.CTX.panel
    # 0 = follow the base size; anything from 0 to 4 pt (e.g. "1" while typing 12) is raised to 4 pt: matplotlib
    # can't draw text that small ("failed to load glyph")
    sz = lambda k, d: max(4.0, float(st.get(k) or 0) or d)
    fg = scr["fg"] if scr else "black"; mut = scr["muted"] if scr else "black"
    wide = float(st.get("axis_width") or 0) or (0.6 if pan else 0.8)
    plt.rcParams.update({"font.size": fs, "axes.titlesize": sz("title_size", fs * 1.15), "axes.labelsize": sz("label_size", fs),
                         "xtick.labelsize": sz("tick_size", fs * 0.9), "ytick.labelsize": sz("tick_size", fs * 0.9),
                         "axes.titleweight": "bold" if st.get("bold_title") else "normal", "axes.labelweight": "bold" if st.get("bold_label") else "normal", "legend.fontsize": max(4.0, float(st["legend_size"])),
                         "font.family": [f for f in dict.fromkeys([st["font"], "Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"]) if f in _fonts()] or ["DejaVu Sans"],
                         "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": bool(st["grid"]), "grid.alpha": 1.0 if scr else 0.3,
                         "text.color": fg, "axes.labelcolor": fg, "axes.titlecolor": fg, "legend.labelcolor": fg, "xtick.color": mut, "ytick.color": mut,
                         "axes.edgecolor": scr["grid"] if scr else "black", "axes.facecolor": "none" if scr else "white",
                         "figure.facecolor": "none" if scr else "white", "grid.color": scr["grid"] if scr else "#b0b0b0",
                         "axes.linewidth": wide, "axes.axisbelow": True,
                         **{f"{a}tick.major.{k}": v for a in "xy" for k, v in (("width", wide), ("size", 2.5 if pan else 3.5), ("pad", 2 if pan else 3.5))},
                         **{f"{a}tick.minor.{k}": v for a in "xy" for k, v in (("width", wide * (2 / 3 if pan else .75)), ("size", 1.5 if pan else 2))},
                         "axes.titlepad": 4 if pan else 6, "axes.labelpad": 2 if pan else 4})
    if pan: return pan["fig"], pan["fig"].add_axes(pan["rect"])
    fig, ax = plt.subplots(figsize=(w or st["width"], h or st["height"]))
    return fig, ax


def _fonts(_have=[]):
    if not _have:
        from matplotlib import font_manager as fm
        _have.append({f.name for f in fm.fontManager.ttflist})
    return _have[0]


def _finish(ax, st, title, xlabel, ylabel, legend=False, native=None):
    """Title, axis names and legend. native = the (title, x name, y name) the original Scanpy or Seurat plot shows."""
    if native and st["look"] in native: title, xlabel, ylabel = native[st["look"]]
    if st["show_title"] and not L.CTX.screen: ax.set_title(st["title"] or title)
    ax.set_xlabel((st["xlabel"] or xlabel) if st.get("show_xlabel", True) else "")
    ax.set_ylabel((st["ylabel"] or ylabel) if st.get("show_ylabel", True) else "")
    r = int(st["rotate_x"])
    if r: plt.setp(ax.get_xticklabels(), rotation=r, ha="right" if r < 90 else "center", rotation_mode="anchor")
    if L.CTX.screen is not None and legend: L.CTX.screen["key"] = _key(ax)      # the Results page writes it above the figure
    key = st["legend"]      # Automatic: only where the names are not on the axis already; a chosen place always shows it
    if key != "none" and (legend if key == "auto" else ax.get_legend_handles_labels()[0]) and not L.CTX.screen:
        kw = dict(handlelength=1.1, handleheight=1.0, labelspacing=0.35, borderaxespad=0.3) if L.CTX.panel or st["look"] == "seurat" else {}
        if key in ("auto", "right"): ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1), **kw)
        elif key == "top":
            ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=4, borderaxespad=0.3, **{k: v for k, v in kw.items() if k != "borderaxespad"})
            rows = -(-len(ax.get_legend_handles_labels()[0]) // 4); ax.set_title(ax.get_title(), pad=plt.rcParams["axes.titlepad"] + max(4.0, float(st["legend_size"])) * (1.6 * rows + .4))      # the title goes above the key
        else: ax.legend(frameon=False, loc="best", **kw)
    elif ax.get_legend(): ax.get_legend().remove()
    _bold(ax, st); L.dress(ax, st["look"], bool(st.get("axis_width"))); L.frame(ax, st["frame"])


def _bold(ax, st):
    """Bold numbers and names along the axes, and bold color key. Tick labels that matplotlib adds later copy the first one."""
    if st.get("bold_tick"): plt.setp([t for a in (ax.xaxis, ax.yaxis) for which in ("major", "minor") for t in a.get_ticklabels(which=which)], fontweight="bold")
    if st.get("bold_legend") and ax.get_legend(): plt.setp(ax.get_legend().get_texts(), fontweight="bold")


def _key(ax):
    """[(name, color), ...] of what the axes would put in the color key."""
    from matplotlib.colors import to_hex
    out = []
    for h, name in zip(*ax.get_legend_handles_labels()):
        h = h.patches[0] if getattr(h, "patches", None) else h.lines[0] if getattr(h, "lines", None) else h; c = h.get_facecolor() if hasattr(h, "get_facecolor") else h.get_color()
        out.append((name, to_hex(c[0] if getattr(c, "ndim", 1) == 2 else c)))
    return out


def _ps(st, n):
    s = st["point_size"] or float(np.clip(30000 / max(n, 1), 0.5, 12))
    return s if st["point_size"] or not L.CTX.panel else max(0.4, s * 0.3)   # a panel is about a third of a full figure


def _lw(st, w):
    return w * (0.7 if L.CTX.panel else 1.0)


def _colors_for(res, st, groupby, order, violin=False):
    order = list(order)
    if st["palette"] == "look" and st["look"] == "ursodata" and groupby == "sample_id" and "condition" in res.obs:
        o = res.obs; cond = o.groupby(o["sample_id"].astype(str), observed=True)["condition"].first().astype(str)
        if cond.nunique() < len(cond) and all(x in cond.index for x in order): return dict(zip(order, L.shades([cond[x] for x in order])))
    return dict(zip(order, palette(st["palette"], len(order), st["look"], violin)))


def _order(series):
    s = series.astype(str)
    return [str(c) for c in series.cat.categories if (s == str(c)).any()] if str(series.dtype) == "category" else list(dict.fromkeys(s))


def _color_by(res, a, st, groupby):
    """The column that sets the colors. Automatic: the condition for ursoDATA's look, each group its own color in the others."""
    c = a.get("color_by") or ""
    if c in ("", "auto"): c = "condition" if st["look"] == "ursodata" and "condition" in res.obs else groupby
    return c if c in res.obs else groupby


def _levels(res, groupby, order, color_by):
    """The color level of every group (its most common value, since a group can hold cells of several levels)."""
    if color_by == groupby: return dict(zip(order, order))
    o = res.obs; t = pd.crosstab(o[groupby].astype(str), o[color_by].astype(str))
    return {g: str(t.loc[g].idxmax()) if g in t.index else "none" for g in order}


def _num(v):
    return f"{v:,.0f}" if abs(v) >= 100 or float(v).is_integer() else f"{v:.1f}"


def _thousands(axis):
    axis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}" if abs(v) >= 1000 or float(v).is_integer() else f"{v:g}"))


# ---------------------------------------------------------------- figure makers: (res, args, style) -> fig
def cells_per_sample(res, a, st):
    o = res.obs; color_by = a.get("color_by") or ("condition" if "condition" in o else "sample_id")
    if color_by == "auto": color_by = "condition" if "condition" in o else "sample_id"
    samples = _order(o["sample_id"]); n = o["sample_id"].astype(str).value_counts().reindex(samples)
    grp = o.groupby(o["sample_id"].astype(str), observed=True)[color_by].first().astype(str).reindex(samples) if color_by in o else pd.Series(samples, index=samples)
    levels = list(dict.fromkeys(grp)); col = _colors_for(res, st, color_by, levels)
    fig, ax = _fig(st)
    for lv in levels:
        m = (grp == lv).values
        ax.bar(np.arange(len(samples))[m], n.values[m], color=col[lv], label=lv, edgecolor="none")
    if st["show_n"]:
        for i, v in enumerate(n.values): ax.text(i, v, f"{v:,}", ha="center", va="bottom", fontsize=max(4, float(st["font_size"]) * 0.8))
    ax.set_xticks(range(len(samples))); ax.set_xticklabels(samples)
    if st["log_y"]: ax.set_yscale("log")
    else: _thousands(ax.yaxis); ax.margins(y=.1 if st["show_n"] else .05)
    _finish(ax, st, "Cells per sample", "Sample", "Cells", legend=len(levels) > 1 and color_by != "sample_id")   # sample names are already on the x axis
    return fig


def _cutoffs(ax, a, across):
    for k in ("lo", "hi"):
        try: v = float(a.get(k))
        except (TypeError, ValueError): continue
        (ax.axhline if across else ax.axvline)(v, color="#c0504d", ls="--", lw=1)


def _flat(res, a, st, metric, groupby, order, data):
    """Curves (one smoothed distribution per row) or Dots (one dot per cell, stacked), groups from top to bottom."""
    look, dots = st["look"], st["shape"] == "dots"; scr = L.CTX.screen; pan = L.CTX.panel
    by = _color_by(res, a, st, groupby); lev = _levels(res, groupby, order, by); levels = list(dict.fromkeys(lev[g] for g in order))
    col = _colors_for(res, st, by, levels); fig, ax = _fig(st); allv = np.concatenate([d for d in data if len(d)] or [np.zeros(1)])
    log = bool(st["log_y"]) and metric in ("nCount_RNA", "nFeature_RNA", "nCount_ATAC", "nFeature_ATAC", "atac_fragments"); f = (lambda v: np.log10(np.maximum(v, 1))) if log else (lambda v: v)
    lo = float(f(allv).min()) - .02 * float(np.ptp(f(allv))) if log else 0.0; hi = max(float(f(allv).max()) * 1.01, lo + 1e-6); g = np.linspace(lo, hi, 500)
    n = len(order); ink = scr["fg"] if scr else "#222222"; back = (lambda v: 10 ** v) if log else (lambda v: v)
    if dots:
        W, H = fig.get_size_inches(); box = ax.get_position(); wide, high = W * box.width * 72, H * box.height * 72 / n * .92; per = 1
        for step in (4.4, 3.8, 3.2, 2.7, 2.2, 1.8, 1.5):   # the largest dot that still fits one dot per cell
            bins = max(30, int(wide / step)); cap = max(5, int(high / step)); sets = [L.swarm(f(d), lo, hi, bins, 10 ** 9) for d in data]
            most = max([2 * np.abs(y).max() + 1 for _, y, _ in sets if len(y)] or [1])
            if most <= cap: break
        if most > cap:   # too many cells: one dot stands for several, the same number in every row
            per = int(np.ceil(most / cap)); sets = []
            for d in data:
                x, _, _ = L.swarm(f(d), lo, hi, bins, 10 ** 9); xs, ys = [], []
                for v, m in zip(*np.unique(x, return_counts=True)):
                    m = int(np.ceil(m / per)); xs += [v] * m; ys += list(np.arange(m) - (m - 1) / 2)
                sets.append((np.array(xs), np.array(ys), per))
        dy = .92 / max(cap, 1)
        for i, (lbl, d, (x, y, _)) in enumerate(zip(order, data, sets)):
            y0 = n - 1 - i
            if len(x): ax.scatter(back(x), y0 + y * dy, s=(step * .8) ** 2, color=col[lev[lbl]], lw=0, rasterized=len(x) > 4000)
            if len(d) and st["show_median"]: ax.vlines(np.median(d), y0 - .46, y0 + .46, color=ink, lw=_lw(st, 1.6), zorder=4)
        ax.set_ylim(-.55, n - .45); mid = 0.0
        if per > 1: ax.text(1, 1.0, f"1 dot = {per} cells", transform=ax.transAxes, ha="right", va="bottom", fontsize=max(4, float(st["font_size"]) * .8), color=scr["muted"] if scr else "#555555")
    else:
        ks = [L.density(f(d), g, look) if len(d) else np.zeros(len(g)) for d in data]; top = max([k.max() for k in ks] + [1e-12]) / .86
        for i, (lbl, d, k) in enumerate(zip(order, data, ks)):
            y0 = n - 1 - i; c = col[lev[lbl]]; x = back(g)
            ax.fill_between(x, y0, y0 + k / top, color=c, alpha=.24 if scr else .28, lw=0, zorder=2 + i * .01); ax.plot(x, y0 + k / top, color=c, lw=_lw(st, 1.5), zorder=2.005 + i * .01)
            if len(d) and st["show_median"]: q = float(np.median(d)); ax.vlines(q, y0, y0 + np.interp(f(np.array(q)), g, k) / top, color=ink, lw=_lw(st, 1.2), zorder=3.5)
        ax.set_ylim(-.04, n - .06); mid = .14
    ax.set_yticks([n - 1 - i + mid for i in range(n)])
    if scr:   # on the Results page the median is written under each name
        ax.set_yticklabels([""] * n); tr = matplotlib.transforms.blended_transform_factory(ax.transAxes, ax.transData); fs = float(st["font_size"])
        for i, (lbl, d) in enumerate(zip(order, data)):
            for txt, sz, c, va, off in ((lbl, fs, scr["fg"], "bottom", 0), (f"median {_num(np.median(d))}" if len(d) else "no cells", fs * .86, scr["muted"], "top", -1)):
                ax.annotate(txt, (0, n - 1 - i + (mid or 0) + (.06 if not dots else 0)), xycoords=tr, xytext=(-(scr["label"]), off), textcoords="offset points", ha="left", va=va, fontsize=sz, fontweight="bold" if st["bold_tick"] and va == "bottom" else "normal", color=c, annotation_clip=False)
        ax.grid(True, axis="x"); ax.grid(axis="y", visible=False); [s.set_visible(False) for s in ax.spines.values()]; ax.tick_params(length=0)
    else:
        ax.set_yticklabels([f"{x}\n(n={len(d):,})" if st["show_n"] else x for x, d in zip(order, data)]); ax.tick_params(axis="y", length=0)
        ax.grid(axis="y", visible=False)
    if log: ax.set_xscale("log"); ax.set_xlim(back(lo), back(hi))
    else: ax.set_xlim(lo, hi); _thousands(ax.xaxis); ax.locator_params(axis="x", nbins=7 if not pan else 5)
    _cutoffs(ax, a, False)
    if not scr:
        for lv in levels: ax.plot([], [], color=col[lv], lw=_lw(st, 5), label=lv)
    lab = QC_LABEL.get(metric, metric)
    _finish(ax, dict(st, rotate_x=0), lab, lab, "", legend=by != groupby and len(levels) > 1, native={"seurat": (metric, metric, ""), "scanpy": ("", metric, "")})
    if look != "scanpy" and not scr: ax.spines["left"].set_visible(False)
    L.frame(ax, st["frame"]); return fig


def qc_violin(res, a, st):
    o = res.obs; metric = a.get("metric") or "nCount_RNA"; groupby = a.get("groupby") or "sample_id"
    if metric not in o: raise ValueError(f"{metric} is not in this dataset.")
    if groupby not in o: raise ValueError(f"{groupby} is not in this dataset.")
    order = _order(o[groupby]); gs = o[groupby].astype(str)
    data = [x[np.isfinite(x)] for x in (o.loc[gs == g, metric].astype(float).values for g in order)]
    if st["shape"] in ("curves", "dots"): return _flat(res, a, st, metric, groupby, order, data)
    look = st["look"]; by = _color_by(res, a, st, groupby); lev = _levels(res, groupby, order, by); levels = list(dict.fromkeys(lev[g] for g in order))
    col = _colors_for(res, st, by, levels, violin=look == "scanpy"); scr = L.CTX.screen; fig, ax = _fig(st); tot = sum(map(len, data)); rng = np.random.default_rng(0)
    log = bool(st["log_y"]) and metric in ("nCount_RNA", "nFeature_RNA", "nCount_ATAC", "nFeature_ATAC", "atac_fragments"); f = (lambda v: np.log10(np.maximum(v, 1))) if log else (lambda v: v)
    edge = {"scanpy": "#3b3b3b", "seurat": "#333333"}.get(look, "none"); width = {"scanpy": .4, "seurat": .45}.get(look, .4); jit = {"scanpy": .1, "seurat": .4}.get(look, .16)
    seen = set()
    for i, (g, d) in enumerate(zip(order, data), 1):
        if not len(d): continue
        v = f(d); y = np.linspace(v.min(), v.max(), 400); k = L.density(v, y, look); w = k / max(k.max(), 1e-12) * width; yy = 10 ** y if log else y; c = col[lev[g]]
        ax.fill_betweenx(yy, i - w, i + w, facecolor=c, edgecolor=c if edge == "none" else edge, lw=_lw(st, {"seurat": 1.1}.get(look, .9)), alpha=.92 if look == "ursodata" else 1, label=None if lev[g] in seen else lev[g]); seen.add(lev[g])
        if st["show_points"]:
            ax.scatter(i + rng.uniform(-jit, jit, len(d)), d, s=_ps(st, tot) * (.3 if look == "ursodata" else .25), c="black", alpha=st["alpha"] * .55 if look == "ursodata" else 1, lw=0, rasterized=True, zorder=3)
        if st["show_median"]: ax.hlines(np.median(d), i - .25, i + .25, color="white", lw=_lw(st, 2.4), zorder=4); ax.hlines(np.median(d), i - .25, i + .25, color="#222222", lw=_lw(st, 1), zorder=5)
    ax.set_xticks(range(1, len(order) + 1)); ax.set_xlim(.4, len(order) + .6)
    ax.set_xticklabels([f"{g}\n(n={len(d):,})" if st["show_n"] else g for g, d in zip(order, data)])
    if log: ax.set_yscale("log")
    else: _thousands(ax.yaxis)
    if look == "seurat" and not log: ax.locator_params(axis="y", nbins=5)
    _cutoffs(ax, a, True); lab = QC_LABEL.get(metric, metric)
    _finish(ax, dict(st, rotate_x=0 if scr else st["rotate_x"]), lab, "", lab, legend=look == "seurat" or (by != groupby and len(levels) > 1),
            native={"seurat": (metric, "Identity", ""), "scanpy": ("", groupby.replace("_", " "), metric)})
    return fig


def _bar(fig, ax, sc, label, st):
    """Color bar next to the plot. In a panel it gets its own place, so the plot area keeps its size."""
    pan = L.CTX.panel
    if pan:
        x, y, w, h = pan["rect"]; cb = fig.colorbar(sc, cax=fig.add_axes([x + w + pan["gap"], y + h * .15, pan["bar"], h * .7]))
    else: cb = fig.colorbar(sc, ax=ax, fraction=0.05, pad=0.02)
    cb.set_label(label); cb.outline.set_visible(False); _bold(cb.ax, st); return cb


def qc_scatter(res, a, st):
    o = res.obs; x = a.get("x") or "nCount_RNA"; y = a.get("y") or "nFeature_RNA"; c = a.get("color") or "percent.mt"; look = st["look"]
    if c == "auto": c = "condition" if "condition" in o else "sample_id"
    fig, ax = _fig(st); size = _ps(st, len(o)) * (1.4 if look == "seurat" else 1)
    if c in o and pd.api.types.is_numeric_dtype(o[c]):
        sc = ax.scatter(o[x], o[y], c=o[c], s=size, alpha=st["alpha"], cmap=cmap(st["cmap"]), lw=0, rasterized=True,
                        vmax=float(np.nanpercentile(o[c], 99)) if len(o) else None)
        if not L.CTX.screen and st["legend"] != "none": _bar(fig, ax, sc, QC_LABEL.get(c, c) if look == "ursodata" else c, st)
        leg = False
    else:
        order = _order(o[c]) if c in o else ["cells"]; col = _colors_for(res, st, c, order); rng = np.random.default_rng(0)
        idx = rng.permutation(len(o))
        cc = [col[str(v)] for v in (o[c].astype(str).values[idx] if c in o else ["cells"] * len(o))]
        ax.scatter(o[x].values[idx], o[y].values[idx], c=cc, s=size, alpha=st["alpha"] if look == "ursodata" else 1, lw=0, rasterized=True)
        for g in order: ax.scatter([], [], c=col[g], label=g, s=8 if L.CTX.panel else 20)
        leg = len(order) > 1
    if st["log_y"]: ax.set_xscale("log"); ax.set_yscale("log")
    else: _thousands(ax.xaxis); _thousands(ax.yaxis); ax.locator_params(nbins=5)
    r = np.corrcoef(o[x].astype(float), o[y].astype(float))[0, 1] if len(o) > 2 else 0
    _finish(ax, dict(st, rotate_x=0), f"{QC_LABEL.get(y, y).replace(' per cell', '')} vs {QC_LABEL.get(x, x)}", QC_LABEL.get(x, x), QC_LABEL.get(y, y), legend=leg,
            native={"seurat": (f"{r:.2g}", x, y), "scanpy": (c, x, y)})
    return fig


def umi_rank(res, a, st):
    o = res.obs; order = _order(o["sample_id"]); col = _colors_for(res, st, "sample_id", order)
    fig, ax = _fig(st)
    for g in order:
        v = np.sort(o.loc[o["sample_id"].astype(str) == g, "nCount_RNA"].astype(float).values)[::-1]
        ax.plot(np.arange(1, len(v) + 1), v, color=col[g], lw=_lw(st, 1.5), label=g)
    ax.set_xscale("log"); ax.set_yscale("log")
    _finish(ax, dict(st, rotate_x=0), "UMIs per cell, ranked (cells kept)", "Cell rank", "UMIs", legend=True)
    return fig


def top_genes(res, a, st):
    n = int(a.get("n") or 20); names, frac = res.top_genes(n); n = len(names)
    fig, ax = _fig(st, h=max(st["height"], 0.22 * n + 1)); lw = _lw(st, 1.0); ink = L.CTX.screen["muted"] if L.CTX.screen else "black"
    bp = ax.boxplot([frac[:, i] for i in range(n)][::-1], widths=0.6, patch_artist=True, showfliers=False, **_HORIZONTAL,
                    medianprops=dict(color="black", lw=lw), boxprops=dict(lw=lw * .8), whiskerprops=dict(lw=lw * .8, color=ink), capprops=dict(lw=lw * .8, color=ink))
    # Scanpy's highest expressed genes plot gives every gene its own color; the others use one color
    cs = palette(st["palette"], n, st["look"]) if st["look"] == "scanpy" else palette(st["palette"], 1, st["look"]) * n
    for b, c in zip(bp["boxes"], cs[::-1]): b.set_facecolor(c); b.set_alpha(0.85)
    ax.set_yticks(range(1, n + 1)); ax.set_yticklabels(names[::-1])
    _finish(ax, dict(st, rotate_x=0), f"Top {n} genes by share of counts", "% of counts in each cell", "")
    return fig


_HORIZONTAL = dict(orientation="horizontal") if tuple(int(x) for x in matplotlib.__version__.split(".")[:2]) >= (3, 10) else dict(vert=False)


def reads_per_file(res, a, st):
    df = res.fastqc()
    if df.empty or "Reads" not in df: raise ValueError("No FastQC results in qc/ (turn on FastQC in Options and run again).")
    if a.get("per") == "sample":   # read pairs: the R1 file (or the largest file) of each sample, summed over lanes
        r1 = df[df["Read"].isin(["R1", ""])] if (df["Read"] == "R1").any() else df
        d = r1.groupby("Sample", sort=False)["Reads"].sum()
    else:
        d = df.set_index("File")["Reads"]
    div, unit = (1e6, "millions") if d.max() >= 1e6 else (1e3, "thousands")
    fig, ax = _fig(st)
    ax.bar(range(len(d)), d.values / div, color=palette(st["palette"], 1, st["look"])[0])
    ax.set_xticks(range(len(d))); ax.set_xticklabels(d.index)
    if st["log_y"]: ax.set_yscale("log")
    if st["show_n"]:
        for i, v in enumerate(d.values): ax.text(i, v / div, f"{v / div:,.1f}", ha="center", va="bottom", fontsize=max(4, float(st["font_size"]) * 0.75))
    _finish(ax, st, "Reads per sample (FastQC)" if a.get("per") == "sample" else "Reads per FASTQ file (FastQC)", "", f"Reads ({unit})")
    return fig


def qc_table(res, a, st):
    t = res.per_sample().reset_index(); bar = {"Cells": ("#bcc4e0", None), "Median UMIs": ("#dcbcc4", None), "Median genes": ("#c2d1c3", None), "Median % mt": ("#f7dcc8", 100), "Median ATAC cut sites": ("#d3dff0", None), "Median % in peaks": ("#dff0cf", 100), "% with TCR": ("#d3dff0", 100), "% with BCR": ("#edd0e6", 100)}
    return reads.table_fig(t, st, "Per-sample summary", bars={c: b for c, b in bar.items() if c in t})


KINDS = {
    "cells_per_sample": dict(label="Cells per sample", make=cells_per_sample, args=[("color_by", "Color by", "group")]),
    "qc_violin": dict(label="QC violins", make=qc_violin,
                      args=[("metric", "Metric", "qc"), ("groupby", "Group by", "group"), ("color_by", "Color by", "color"),
                            ("lo", "Lower cutoff line", "num"), ("hi", "Upper cutoff line", "num")], needs="genes"),
    "qc_scatter": dict(label="Genes vs UMIs", make=qc_scatter, args=[("x", "X", "qc"), ("y", "Y", "qc"), ("color", "Color by", "qc+group")], needs="genes"),
    "umi_rank": dict(label="UMIs per cell, ranked", make=umi_rank, args=[], needs="genes"),
    "top_genes": dict(label="Top expressed genes", make=top_genes, args=[("n", "Number of genes", "int")], needs="genes"),
    "qc_table": dict(label="Summary table", make=qc_table, args=[]),
    "reads": dict(label="Reads per sample (FastQC)", make=reads_per_file, args=[("per", "Per", "per")], needs="fastqc"),
}
KINDS.update(clones.KINDS); KINDS.update(reads.KINDS); KINDS.update(tissue.KINDS)
ARG_DEFAULTS = {"qc_violin": dict(metric="nCount_RNA", groupby="sample_id", color_by="auto"), "qc_scatter": dict(x="nCount_RNA", y="nFeature_RNA", color="percent.mt"),
                "top_genes": dict(n=20), "reads": dict(per="file"), "vdj_cells": dict(groupby="sample_id"), "clone_size": dict(chain="auto", groupby="sample_id"), "isotype": dict(groupby="sample_id"),
                "v_genes": dict(locus="auto", groupby="sample_id", n=20), "cdr3_length": dict(locus="auto", groupby="sample_id"), "shared_clones": dict(chain="auto"), "tissue": tissue.DEFAULTS, **reads.ARG_DEFAULTS}


def available(res):
    """Kinds this output folder can draw."""
    ok = {"cells"} if res.has_cells else set()
    if res.has_cells and "nCount_RNA" in res.obs or res.has_cells and not res.vdj_only: ok.add("genes")
    ok |= {k for k, f in reads.NEEDS.items() if f(res)}
    if res.has_cells and res.has_spatial: ok.add("tissue")
    r = clones.receptors(res.obs) if res.has_cells else []
    if r: ok.add("vdj")
    if "bcr" in r and "bcr_isotype" in res.obs: ok.add("bcr")
    if any(res.obs.loc[res.obs[f"has_{p}"].astype(bool), "sample_id"].astype(str).nunique() > 1 for p in r): ok.add("shared")
    if res.has_cells and res.vdj_only and len(r) < 2: ok.add("one")           # every cell has the only receptor there is
    return [k for k, v in KINDS.items() if v.get("needs", "cells") in ok and not (k == "vdj_cells" and "one" in ok)]


@one_at_a_time
def make(res, kind, args=None, style=None):
    st = coerce_style(style or {}); a = dict(ARG_DEFAULTS.get(kind, {})); a.update({k: v for k, v in (args or {}).items() if v not in (None,)})
    fig = KINDS[kind]["make"](res, a, st)
    return fig


def auto_title(kind, args):
    a = dict(ARG_DEFAULTS.get(kind, {})); a.update(args or {})
    if kind == "qc_violin": return f"{QC_LABEL.get(a['metric'], a['metric'])} by {a.get('groupby', 'sample_id').replace('_id', '')}"
    if kind == "qc_scatter": return f"{QC_LABEL.get(a['y'], a['y']).replace(' per cell', '')} vs {QC_LABEL.get(a['x'], a['x'])}"
    if kind in clones.KINDS: return clones.title(None, kind, a)
    if kind == "tissue": return tissue.title(None, a)
    if kind == "fastqc": return reads.title(a)
    if kind == "alignment": return reads.ALIGN.get(a.get("plot"), "Alignment scores").split(" (")[0]
    return KINDS[kind]["label"].split(" (")[0]


def _lc(s):
    return s if s[:3].isupper() else s[:1].lower() + s[1:]


def _median_note(st):
    if st.get("shape") == "dots": return "; each dot is a cell" + (", line = median" if st.get("show_median", True) else "")
    return "; line = median" if st.get("show_median", True) else ""


def record_style(rec):
    """The style of a saved figure. Figures saved before looks and shapes existed were ursoDATA violins with the warm palette."""
    st = dict(rec.get("style") or {})
    if st and "look" not in st: st.update(look="ursodata", shape="violin")
    return coerce_style(upgrade(st, counts=rec.get("kind") == "qc_violin"))


def caption(res, kind, args, style=None):
    st = coerce_style(style or {})
    o = res.obs if res.has_cells else None
    n = f"{len(o):,} cells from {o['sample_id'].nunique()} samples" if o is not None else ""
    a = dict(ARG_DEFAULTS.get(kind, {})); a.update(args or {})
    if kind in clones.KINDS: return clones.caption(res, kind, a)
    if kind == "tissue": return tissue.caption(res, a)
    if kind in ("fastqc", "alignment"): return reads.caption(res, kind, a)
    return {
        "cells_per_sample": f"Number of cells kept per sample ({n}).",
        "qc_violin": f"Distribution of {_lc(QC_LABEL.get(a.get('metric', ''), a.get('metric', '')))} per {a.get('groupby', 'sample_id').replace('_id', '')}{_median_note(st)} ({n}).",
        "qc_scatter": f"Each dot is a cell ({n}); color shows {_lc(QC_LABEL.get(a.get('color', ''), a.get('color', '')))}.",
        "umi_rank": f"UMIs per cell sorted from highest to lowest for each sample ({n}).",
        "top_genes": f"Share of each cell's counts taken by the most highly expressed genes ({n}).",
        "qc_table": "Cells and median QC values per sample.",
        "reads": "Total reads per FASTQ file reported by FastQC.",
        "fastqc_table": "FastQC's numbers and checks for every FASTQ file: green, good; orange, warning; red, fail.",
    }.get(kind, "")


@one_at_a_time
def preview_png(res, kind, args=None, style=None, dpi=None, target_px=None):
    st = coerce_style(style or {}); fig = make(res, kind, args, st)
    w, h = fig.get_size_inches()
    # draw at the pixel size the preview pane really shows (Retina included), so it is as sharp as the screen allows
    d = dpi or (max(100, min(600, int(target_px / max(w, 1)))) if target_px else 220)
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=d, bbox_inches="tight", pad_inches=0.05, facecolor="white"); tissue.remember(fig) if kind == "tissue" else None; plt.close(fig)
    return buf.getvalue()


SCREEN = ("qc_violin", "qc_scatter", "cells_per_sample", "umi_rank", "top_genes", "reads", "vdj_cells", "clone_size", "isotype", "v_genes", "cdr3_length", "shared_clones")      # the others have colors of their own and need white paper


def screen_png(*args, **kw): return screen_figure(*args, **kw)[0]


@one_at_a_time
def screen_figure(res, kind, args, style, w, h, colors, font_px=15, label_px=90, dpr=2.0):
    """(picture, color key) for the Results page: w x h screen pixels, clear background, the window's own text colors.
    colors = dict(bg, fg, muted, grid); label_px = room for the group names on the left (Curves and Dots)."""
    st = dict(coerce_style(style or {}), width=w / 96, height=h / 96, font_size=font_px * .75, title_size=0, label_size=0, tick_size=0, grid=True, title="", xlabel="", ylabel="")
    a = dict(ARG_DEFAULTS.get(kind, {})); a.update({k: v for k, v in (args or {}).items() if v is not None}); flat = kind == "qc_violin" and st["shape"] in ("curves", "dots")
    fixed = kind in ("qc_violin", "qc_scatter", "clone_size"); left = label_px + 6 if flat else font_px * 5.4; box = {"left": left / w, "right": 1 - font_px * .9 / w, "bottom": font_px * 3.5 / h, "top": 1 - font_px * .7 / h}
    L.CTX.screen = dict(colors, label=(label_px + 6) * .75)
    try:
        with plt.rc_context({f"figure.subplot.{k}": v for k, v in box.items()}):
            fig = KINDS[kind]["make"](res, a, st)
            if not fixed: fig.set_size_inches(w / 96, h / 96); fig.tight_layout(pad=.4)
        key = color_key(res, kind, a, st, colors) if fixed else L.CTX.screen.get("key", [])
    finally: L.CTX.screen = None
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=96 * dpr, transparent=True); plt.close(fig); return buf.getvalue(), key


def color_key(res, kind, args, style, screen=None):
    """[(name, color), ...] of the groups a QC violin or scatter colors; empty when it colors by a number."""
    st = coerce_style(style or {}); a = dict(ARG_DEFAULTS.get(kind, {})); a.update(args or {})
    if kind == "clone_size":
        was, L.CTX.screen = L.CTX.screen, screen
        try: col = clones.size_colors(st)
        finally: L.CTX.screen = was
        p = clones._receptor(res, a); n = res.obs[f"{p}_clone_size"]; return [((str(lo) if lo == hi else f"{lo}-{hi}" if hi else f"{lo}+"), col[t]) for lo, hi, t in clones.SIZES if ((n >= lo) & (n <= (hi or 10 ** 9))).any()]
    if kind == "qc_scatter":
        c = a.get("color"); c = ("condition" if "condition" in res.obs else "sample_id") if c == "auto" else c
        if c not in res.obs or pd.api.types.is_numeric_dtype(res.obs[c]): return []
        return list(_colors_for(res, st, c, _order(res.obs[c])).items())
    g = a.get("groupby") or "sample_id"; order = _order(res.obs[g]); by = _color_by(res, a, st, g); lev = _levels(res, g, order, by)
    return list(_colors_for(res, st, by, list(dict.fromkeys(lev[x] for x in order)), violin=st["look"] == "scanpy" and st["shape"] == "violin").items())


def sample_colors(res, args, style):
    """The color of every sample, for the table under the figure."""
    st = coerce_style(style or {}); order = _order(res.obs["sample_id"]); by = _color_by(res, args or {}, st, "sample_id"); lev = _levels(res, "sample_id", order, by)
    col = _colors_for(res, st, by, list(dict.fromkeys(lev[x] for x in order)), violin=st["look"] == "scanpy"); return {x: col[lev[x]] for x in order}


def slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(s)).strip("_")[:80] or "figure"


# ---------------------------------------------------------------- saved figures (report/figures.json)
def _reg(res):
    return res.report_dir() / "figures.json"


def _all_figures(res):
    f = _reg(res)
    try: return json.loads(f.read_text()) if f.exists() else []
    except Exception: return []


def _of_this_run(res, r):
    """A folder can be used again for other samples: the figures of the run before stay on the disk, but not in the lists and reports."""
    if not res.run_key: return True
    if r.get("run") is not None: return r["run"] in ("", res.run_key)
    try: return os.path.getmtime(r["files"]["png"]) > os.path.getmtime(res.outdir / "run_summary.json") - 120      # saved before 0.2.8, which wrote no run
    except (OSError, KeyError): return True


def figures(res): return [r for r in _all_figures(res) if _of_this_run(res, r)]


def _write(res, recs):
    ids = {r["id"] for r in recs}; recs = [dict(r, run=res.run_key) for r in recs] + [r for r in _all_figures(res) if r["id"] not in ids and not _of_this_run(res, r)]
    _reg(res).write_text(json.dumps(recs, indent=1))


def default_name(kind, args):
    where = "_at_" + "-".join(x.split(".")[0] for x in str(args["at"]).split(",")) if kind == "tissue" and (args or {}).get("at") and str(args.get("zoom")) != "1" else ""      # two places of a tissue are two files
    return slug(kind + "_" + "_".join(str(v) for k, v in sorted((args or {}).items()) if v not in ("", "auto", None) and k in ("metric", "groupby", "color", "color_by", "chain", "locus", "plot", "file", "sample", "gene", "zoom") and not (kind == "tissue" and (k == "zoom" and str(v) == "1" or k == "gene" and (args or {}).get("color") != "gene"))) + where)


@one_at_a_time
def set_order(res, ids):
    """The order of the saved figures (new ones go last)."""
    k = {x: i for i, x in enumerate(ids)}; _write(res, sorted(figures(res), key=lambda r: k.get(r["id"], len(k))))


@one_at_a_time
def save_figure(res, kind, args=None, style=None, name=None, title=None, auto=False):
    st = coerce_style(style or {}); a = dict(args or {})
    fig = make(res, kind, a, st)
    base = slug(name) if name else default_name(kind, a)
    d = res.outdir / "figures"; d.mkdir(parents=True, exist_ok=True)
    files = {}
    for fmt in st["fmt"]:
        p = d / f"{base}.{fmt}"
        fig.savefig(p, dpi=int(st["dpi"]), transparent=bool(st["transparent"]), bbox_inches="tight", pad_inches=0.05,
                    facecolor="none" if st["transparent"] else "white")
        files[fmt] = str(p)
    if "png" not in files:   # the report needs a PNG
        p = res.report_dir() / "_png" / f"{base}.png"; p.parent.mkdir(exist_ok=True)
        fig.savefig(p, dpi=max(300, int(st['dpi'])), bbox_inches="tight", pad_inches=0.05, facecolor="white"); files["png"] = str(p)
    plt.close(fig)
    rec = dict(id=base, kind=kind, title=title or (st["title"] or auto_title(kind, a)), caption=caption(res, kind, a, st), files=files,
               args=a, style=st, at=time.strftime("%Y-%m-%d %H:%M"), **({"auto": True} if auto else {}))
    recs = figures(res); at = next((i for i, r in enumerate(recs) if r["id"] == base), len(recs)); recs[at:at + 1] = [rec]; _write(res, recs)      # saved again: it keeps its place
    return rec


@one_at_a_time
def remove_figure(res, fid):
    _write(res, [r for r in figures(res) if r["id"] != fid])


STANDARD = [("qc_table", {}), ("tissue", {}), ("cells_per_sample", {}), ("qc_violin", dict(metric="nCount_RNA")), ("qc_violin", dict(metric="nFeature_RNA")),
            ("qc_violin", dict(metric="percent.mt")), ("qc_scatter", {}), ("qc_violin", dict(metric="nCount_ATAC")), ("qc_violin", dict(metric="percent.in_peaks")), ("qc_scatter", dict(x="nCount_RNA", y="nCount_ATAC", color="percent.mt")), ("umi_rank", {}), ("top_genes", {}), ("vdj_cells", {}), ("clone_size", dict(chain="tcr")), ("clone_size", dict(chain="bcr")), ("isotype", {}), ("v_genes", dict(locus="TRB")), ("v_genes", dict(locus="IGH")),
            ("cdr3_length", dict(locus="TRB")), ("cdr3_length", dict(locus="IGH")), ("fastqc_table", {}), ("fastqc", {}), ("alignment", {}), ("reads", dict(per="sample"))]


def standard_figures(res, style=None, log=print, auto=False):
    """Every standard figure of a run. auto = saved by the app after a run: a figure the person saved before keeps its own look and title."""
    av = set(available(res)); made = []; own = {r["id"]: r for r in figures(res) if not r.get("auto")} if auto else {}
    many = lambda kind, a: [dict(a, sample=s) for s in tissue.samples(res)] if kind == "tissue" and kind in av else [a]      # a map of every sample
    for kind, a in [(k, x) for k, a in STANDARD for x in many(k, a)]:
        if kind not in av: continue
        if kind == "qc_violin" and a["metric"] not in res.obs: continue
        if kind == "qc_scatter" and a.get("y", "nFeature_RNA") not in res.obs: continue
        if a.get("chain", "") and a["chain"] not in clones.receptors(res.obs) or a.get("locus", "") and a["locus"] not in [k for _, k in clones.loci(res.obs)]: continue
        old = own.get(default_name(kind, a))
        try:
            if old and old.get("kind") == kind: made.append(save_figure(res, kind, old.get("args") or a, record_style(old), old["id"], old["title"]))
            else: made.append(save_figure(res, kind, a, style, auto=auto))
            if auto: time.sleep(.05)      # let the window draw in between
            log(f"Saved {made[-1]['id']}")
        except Exception as e: log(f"Skipped {kind}: {e}")
    return made
