"""Plot studio: QC figures of a finished run, with journal-style settings, saved as PNG / PDF / SVG."""
from __future__ import annotations
import copy, io, json, logging, re, time
from pathlib import Path

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import colors as mcolors
import numpy as np
import pandas as pd

from .results import Results, QC_LABEL

OKABE = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#000000", "#999999"]
URSUS = ["#d19a66", "#8a5a2b", "#4f7cac", "#6aa84f", "#c0504d", "#8e7cc3", "#e2c08d", "#3d85c6", "#a64d79", "#76a5af", "#b45f06", "#93c47d"]
SCANPY = ["#1f77b4", "#ff7f0e", "#279e68", "#d62728", "#aa40fc", "#8c564b", "#e377c2", "#b5bd61", "#17becf", "#aec7e8",
          "#ffbb78", "#98df8a", "#ff9896", "#c5b0d5", "#c49c94", "#f7b6d2", "#dbdb8d", "#9edae5", "#ad494a", "#8c6d31"]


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


def coerce_style(st):
    out = copy.deepcopy(STYLE_DEFAULTS)
    for f in STYLE_FIELDS:
        k = f["key"]
        if k not in (st or {}): continue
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


def palette(name, n):
    base = {"okabe": OKABE, "ursus": URSUS, "scanpy": SCANPY}.get(name)
    if base is None:
        cm = plt.get_cmap({"tab10": "tab10", "set2": "Set2", "dark2": "Dark2", "paired": "Paired"}.get(name, "tab10"))
        base = [mcolors.to_hex(cm(i)) for i in range(cm.N)]
    if n > len(base): base = base + SCANPY
    return [base[i % len(base)] for i in range(n)]


def cmap(name):
    if name == "reds":
        return mcolors.LinearSegmentedColormap.from_list("grey_red", ["#d9d9d9", "#fcbba1", "#fb6a4a", "#cb181d", "#67000d"])
    return plt.get_cmap(name)


def _fig(st, w=None, h=None):
    fs = float(st["font_size"])
    plt.rcParams.update({"font.size": fs, "axes.titlesize": fs * 1.15, "axes.labelsize": fs, "xtick.labelsize": fs * 0.9,
                         "ytick.labelsize": fs * 0.9, "legend.fontsize": float(st["legend_size"]),
                         "font.family": [st["font"], "Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
                         "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": bool(st["grid"]), "grid.alpha": 0.3})
    fig, ax = plt.subplots(figsize=(w or st["width"], h or st["height"]))
    return fig, ax


def _finish(ax, st, title, xlabel, ylabel, legend=False):
    if st["show_title"]: ax.set_title(st["title"] or title)
    ax.set_xlabel(st["xlabel"] if st["xlabel"] else xlabel)
    ax.set_ylabel(st["ylabel"] if st["ylabel"] else ylabel)
    r = int(st["rotate_x"])
    if r: plt.setp(ax.get_xticklabels(), rotation=r, ha="right" if r < 90 else "center", rotation_mode="anchor")
    if legend and st["legend"] != "none":
        if st["legend"] == "right": ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1))
        elif st["legend"] == "top": ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=4)
        else: ax.legend(frameon=False, loc="best")
    elif ax.get_legend(): ax.get_legend().remove()


def _ps(st, n):
    return st["point_size"] or float(np.clip(30000 / max(n, 1), 0.5, 12))


def _colors_for(res, st, groupby, order):
    return dict(zip(order, palette(st["palette"], len(order))))


def _order(series):
    s = series.astype(str)
    return list(series.cat.categories.astype(str)) if str(series.dtype) == "category" else list(dict.fromkeys(s))


# ---------------------------------------------------------------- figure makers: (res, args, style) -> fig
def cells_per_sample(res, a, st):
    o = res.obs; color_by = a.get("color_by") or ("condition" if "condition" in o else "sample_id")
    samples = _order(o["sample_id"]); n = o["sample_id"].astype(str).value_counts().reindex(samples)
    grp = o.groupby(o["sample_id"].astype(str), observed=True)[color_by].first().astype(str).reindex(samples) if color_by in o else pd.Series(samples, index=samples)
    levels = list(dict.fromkeys(grp)); col = _colors_for(res, st, color_by, levels)
    fig, ax = _fig(st)
    for lv in levels:
        m = (grp == lv).values
        ax.bar(np.arange(len(samples))[m], n.values[m], color=col[lv], label=lv, edgecolor="none")
    if st["show_n"]:
        for i, v in enumerate(n.values): ax.text(i, v, f"{v:,}", ha="center", va="bottom", fontsize=float(st["font_size"]) * 0.8)
    ax.set_xticks(range(len(samples))); ax.set_xticklabels(samples)
    if st["log_y"]: ax.set_yscale("log")
    _finish(ax, st, "Cells per sample", "Sample", "Cells", legend=len(levels) > 1 and color_by != "sample_id")   # sample names are already on the x axis
    return fig


def qc_violin(res, a, st):
    o = res.obs; metric = a.get("metric") or "nCount_RNA"; groupby = a.get("groupby") or "sample_id"
    if metric not in o: raise ValueError(f"{metric} is not in this dataset.")
    order = _order(o[groupby]); col = _colors_for(res, st, groupby, order)
    data = [o.loc[o[groupby].astype(str) == g, metric].astype(float).values for g in order]
    fig, ax = _fig(st)
    parts = ax.violinplot([d if len(d) else [np.nan] for d in data], showextrema=False, widths=0.8)
    for b, g in zip(parts["bodies"], order): b.set_facecolor(col[g]); b.set_edgecolor("black"); b.set_linewidth(0.6); b.set_alpha(0.85)
    rng = np.random.default_rng(0)
    for i, d in enumerate(data, 1):
        if st["show_points"] and len(d):
            ax.scatter(i + rng.uniform(-0.18, 0.18, len(d)), d, s=_ps(st, sum(map(len, data))) * 0.5, c="black", alpha=st["alpha"] * 0.5, lw=0, rasterized=True)
        if st["show_median"] and len(d): ax.hlines(np.median(d), i - 0.25, i + 0.25, color="white", lw=2, zorder=3); ax.hlines(np.median(d), i - 0.25, i + 0.25, color="black", lw=0.8, zorder=4)
    ax.set_xticks(range(1, len(order) + 1))
    ax.set_xticklabels([f"{g}\n(n={len(d):,})" if st["show_n"] else g for g, d in zip(order, data)])
    if st["log_y"] and metric in ("nCount_RNA", "nFeature_RNA"): ax.set_yscale("log")
    for k in ("lo", "hi"):
        if a.get(k) not in (None, ""): ax.axhline(float(a[k]), color="#c0504d", ls="--", lw=1)
    _finish(ax, st, QC_LABEL.get(metric, metric), "", QC_LABEL.get(metric, metric))
    return fig


def qc_scatter(res, a, st):
    o = res.obs; x = a.get("x") or "nCount_RNA"; y = a.get("y") or "nFeature_RNA"; c = a.get("color") or "percent.mt"
    fig, ax = _fig(st)
    if c in o and pd.api.types.is_numeric_dtype(o[c]):
        sc = ax.scatter(o[x], o[y], c=o[c], s=_ps(st, len(o)), alpha=st["alpha"], cmap=cmap(st["cmap"]), lw=0, rasterized=True,
                        vmax=float(np.nanpercentile(o[c], 99)) if len(o) else None)
        cb = fig.colorbar(sc, ax=ax, fraction=0.05, pad=0.02); cb.set_label(QC_LABEL.get(c, c)); cb.outline.set_visible(False)
        leg = False
    else:
        order = _order(o[c]) if c in o else ["cells"]; col = _colors_for(res, st, c, order); rng = np.random.default_rng(0)
        idx = rng.permutation(len(o))
        cc = [col[str(v)] for v in (o[c].astype(str).values[idx] if c in o else ["cells"] * len(o))]
        ax.scatter(o[x].values[idx], o[y].values[idx], c=cc, s=_ps(st, len(o)), alpha=st["alpha"], lw=0, rasterized=True)
        for g in order: ax.scatter([], [], c=col[g], label=g, s=20)
        leg = True
    if st["log_y"]: ax.set_xscale("log"); ax.set_yscale("log")
    st2 = dict(st, rotate_x=0)
    _finish(ax, st2, f"{QC_LABEL.get(y, y).replace(' per cell', '')} vs {QC_LABEL.get(x, x)}", QC_LABEL.get(x, x), QC_LABEL.get(y, y), legend=leg)
    return fig


def umi_rank(res, a, st):
    o = res.obs; order = _order(o["sample_id"]); col = _colors_for(res, st, "sample_id", order)
    fig, ax = _fig(st)
    for g in order:
        v = np.sort(o.loc[o["sample_id"].astype(str) == g, "nCount_RNA"].astype(float).values)[::-1]
        ax.plot(np.arange(1, len(v) + 1), v, color=col[g], lw=1.5, label=g)
    ax.set_xscale("log"); ax.set_yscale("log")
    _finish(ax, dict(st, rotate_x=0), "UMIs per cell, ranked (cells kept)", "Cell rank", "UMIs", legend=True)
    return fig


def top_genes(res, a, st):
    n = int(a.get("n") or 20); names, frac = res.top_genes(n)
    fig, ax = _fig(st, h=max(st["height"], 0.22 * n + 1))
    bp = ax.boxplot([frac[:, i] for i in range(n)][::-1], vert=False, widths=0.6, patch_artist=True, showfliers=False,
                    medianprops=dict(color="black"))
    for b, c in zip(bp["boxes"], palette(st["palette"], 1) * n): b.set_facecolor(c); b.set_alpha(0.8)
    ax.set_yticks(range(1, n + 1)); ax.set_yticklabels(names[::-1])
    _finish(ax, dict(st, rotate_x=0), f"Top {n} genes by share of counts", "% of counts in each cell", "")
    return fig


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
    ax.bar(range(len(d)), d.values / div, color=palette(st["palette"], 1)[0])
    ax.set_xticks(range(len(d))); ax.set_xticklabels(d.index)
    if st["log_y"]: ax.set_yscale("log")
    if st["show_n"]:
        for i, v in enumerate(d.values): ax.text(i, v / div, f"{v / div:,.1f}", ha="center", va="bottom", fontsize=float(st["font_size"]) * 0.75)
    _finish(ax, st, "Reads per sample (FastQC)" if a.get("per") == "sample" else "Reads per FASTQ file (FastQC)", "", f"Reads ({unit})")
    return fig


def _table_fig(df, st, title):
    df = df.reset_index() if df.index.name else df
    fig, ax = _fig(st, w=max(st["width"], 0.11 * sum(max(len(str(c)) + 2, 6) for c in df.columns)), h=max(1.2, 0.32 * (len(df) + 1) + (0.4 if st["show_title"] else 0)))
    ax.axis("off")
    cells = [[(f"{v:,.0f}" if isinstance(v, (int, np.integer)) or (isinstance(v, float) and abs(v) >= 100) else f"{v:.1f}" if isinstance(v, float) else str(v)) for v in r] for r in df.values]
    heads = [str(c) for c in df.columns]
    lens = [max([len(h) + 2] + [len(r[j]) for r in cells]) for j, h in enumerate(heads)]
    t = ax.table(cellText=cells, colLabels=heads, loc="upper center", cellLoc="center", colWidths=[l / sum(lens) for l in lens])
    t.auto_set_font_size(False); t.set_fontsize(float(st["font_size"]) * 0.9); t.scale(1, 1.3)
    for (r, c), cell in t.get_celld().items():
        cell.set_edgecolor("#bbbbbb"); cell.set_linewidth(0.5)
        if r == 0: cell.set_facecolor("#e6e6e6"); cell.set_text_props(weight="bold")
        elif r % 2 == 0: cell.set_facecolor("#f5f5f5")
    if st["show_title"]: ax.set_title(st["title"] or title)
    return fig


def qc_table(res, a, st):
    return _table_fig(res.per_sample(), st, "Per-sample summary")


def fastqc_table(res, a, st):
    df = res.fastqc()
    if df.empty: raise ValueError("No FastQC results in qc/.")
    df = df.copy(); short = {"Sequence Duplication Levels": "duplication", "Per base sequence content": "base content", "Adapter Content": "adapters",
                             "Overrepresented sequences": "overrepresented", "Per sequence GC content": "GC", "Per base sequence quality": "base quality",
                             "Per tile sequence quality": "tile quality", "Sequence Length Distribution": "length", "Per base N content": "N content"}
    for k, v in short.items(): df["Flags"] = df["Flags"].str.replace(k, v, regex=False)
    cols = [c for c in ("Sample", "Read", "Reads", "Length", "% GC", "% duplicate", "Flags") if c in df]
    return _table_fig(df[cols], st, "FastQC summary")


KINDS = {
    "cells_per_sample": dict(label="Cells per sample", make=cells_per_sample, args=[("color_by", "Color by", "group")]),
    "qc_violin": dict(label="QC violin (UMIs, genes, % mt …)", make=qc_violin,
                      args=[("metric", "Metric", "qc"), ("groupby", "Group by", "group"), ("lo", "Lower line", "num"), ("hi", "Upper line", "num")]),
    "qc_scatter": dict(label="QC scatter (UMIs vs genes)", make=qc_scatter, args=[("x", "X", "qc"), ("y", "Y", "qc"), ("color", "Color by", "qc+group")]),
    "umi_rank": dict(label="UMIs per cell, ranked", make=umi_rank, args=[]),
    "top_genes": dict(label="Top expressed genes", make=top_genes, args=[("n", "Number of genes", "int")]),
    "qc_table": dict(label="Per-sample summary table", make=qc_table, args=[]),
    "reads": dict(label="Reads per sample (FastQC)", make=reads_per_file, args=[("per", "Per", "per")], needs="fastqc"),
    "fastqc_table": dict(label="FastQC summary table", make=fastqc_table, args=[], needs="fastqc"),
}
ARG_DEFAULTS = {"qc_violin": dict(metric="nCount_RNA", groupby="sample_id"), "qc_scatter": dict(x="nCount_RNA", y="nFeature_RNA", color="percent.mt"),
                "top_genes": dict(n=20), "reads": dict(per="file")}


def available(res):
    """Kinds this output folder can draw."""
    fq = not res.fastqc().empty
    return [k for k, v in KINDS.items() if (v.get("needs") != "fastqc" or fq) and (res.has_cells or v.get("needs") == "fastqc")]


def make(res, kind, args=None, style=None):
    st = coerce_style(style or {}); a = dict(ARG_DEFAULTS.get(kind, {})); a.update({k: v for k, v in (args or {}).items() if v not in (None,)})
    fig = KINDS[kind]["make"](res, a, st)
    return fig


def auto_title(kind, args):
    a = dict(ARG_DEFAULTS.get(kind, {})); a.update(args or {})
    if kind == "qc_violin": return f"{QC_LABEL.get(a['metric'], a['metric'])} by {a.get('groupby', 'sample_id').replace('_id', '')}"
    return KINDS[kind]["label"].split(" (")[0]


def _lc(s):
    return s if s[:3].isupper() else s[:1].lower() + s[1:]


def caption(res, kind, args):
    o = res.obs if res.has_cells else None
    n = f"{len(o):,} cells from {o['sample_id'].nunique()} samples" if o is not None else ""
    a = dict(ARG_DEFAULTS.get(kind, {})); a.update(args or {})
    return {
        "cells_per_sample": f"Number of cells kept per sample ({n}).",
        "qc_violin": f"Distribution of {_lc(QC_LABEL.get(a.get('metric', ''), a.get('metric', '')))} per {a.get('groupby', 'sample_id').replace('_id', '')}; line = median ({n}).",
        "qc_scatter": f"Each dot is a cell ({n}); color shows {_lc(QC_LABEL.get(a.get('color', ''), a.get('color', '')))}.",
        "umi_rank": f"UMIs per cell sorted from highest to lowest for each sample ({n}).",
        "top_genes": f"Share of each cell's counts taken by the most highly expressed genes ({n}).",
        "qc_table": "Cells and median QC values per sample.",
        "reads": "Total reads per FASTQ file reported by FastQC.",
        "fastqc_table": "FastQC basic statistics; Flags lists the modules with a warning or failure.",
    }.get(kind, "")


def preview_png(res, kind, args=None, style=None, dpi=None, target_px=None):
    st = coerce_style(style or {}); fig = make(res, kind, args, st)
    w, h = fig.get_size_inches()
    # draw at the pixel size the preview pane really shows (Retina included), so it is as sharp as the screen allows
    d = dpi or (max(100, min(600, int(target_px / max(w, 1)))) if target_px else 220)
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=d, bbox_inches="tight", pad_inches=0.05, facecolor="white"); plt.close(fig)
    return buf.getvalue()


def slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(s)).strip("_")[:80] or "figure"


# ---------------------------------------------------------------- saved figures (report/figures.json)
def _reg(res):
    return res.report_dir() / "figures.json"


def figures(res):
    f = _reg(res)
    try: return json.loads(f.read_text()) if f.exists() else []
    except Exception: return []


def _write(res, recs):
    _reg(res).write_text(json.dumps(recs, indent=1))


def save_figure(res, kind, args=None, style=None, name=None, title=None):
    st = coerce_style(style or {}); a = dict(args or {})
    fig = make(res, kind, a, st)
    base = slug(name or (kind + "_" + "_".join(str(v) for k, v in sorted(a.items()) if v not in ("", None) and k in ("metric", "groupby", "color", "color_by"))))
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
    rec = dict(id=base, kind=kind, title=title or (st["title"] or auto_title(kind, a)), caption=caption(res, kind, a), files=files,
               args=a, style=st, at=time.strftime("%Y-%m-%d %H:%M"))
    recs = [r for r in figures(res) if r["id"] != base] + [rec]; _write(res, recs)
    return rec


def remove_figure(res, fid):
    _write(res, [r for r in figures(res) if r["id"] != fid])


STANDARD = [("qc_table", {}), ("cells_per_sample", {}), ("qc_violin", dict(metric="nCount_RNA")), ("qc_violin", dict(metric="nFeature_RNA")),
            ("qc_violin", dict(metric="percent.mt")), ("qc_scatter", {}), ("umi_rank", {}), ("top_genes", {}), ("fastqc_table", {}), ("reads", dict(per="sample"))]


def standard_figures(res, style=None, log=print):
    av = set(available(res)); made = []
    for kind, a in STANDARD:
        if kind not in av: continue
        if kind == "qc_violin" and a["metric"] not in res.obs: continue
        try: made.append(save_figure(res, kind, a, style)); log(f"Saved {made[-1]['id']}")
        except Exception as e: log(f"Skipped {kind}: {e}")
    return made
