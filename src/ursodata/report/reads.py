"""Figures about the reads: the FastQC plots (one file as FastQC draws it, several files as MultiQC does), STAR's
alignment, the reads in genes, and the tables with bars. Read from qc/ and quant/ of a results folder."""
from __future__ import annotations
import re
from pathlib import Path

from matplotlib.colors import LinearSegmentedColormap
import numpy as np
import pandas as pd

from . import looks as L

# key: (name in the menu, FastQC's name of the section, short name in the table)
PLOTS = {
    "quality": ("Quality per base", "Per base sequence quality", "Base\nquality"),
    "read_quality": ("Quality per read", "Per sequence quality scores", "Read\nquality"),
    "content": ("Base content", "Per base sequence content", "Base\ncontent"),
    "gc": ("GC content", "Per sequence GC content", "GC\ncontent"),
    "n": ("N content", "Per base N content", "N\ncontent"),
    "length": ("Read length", "Sequence Length Distribution", "Read\nlength"),
    "dup": ("Duplication", "Sequence Duplication Levels", "Dupli-\ncation"),
    "over": ("Overrepresented", "Overrepresented sequences", "Over-\nrepres."),
    "adapter": ("Adapters", "Adapter Content", "Adapters"),
    "tile": ("Quality per tile", "Per tile sequence quality", "Tile\nquality"),
    "counts": ("Unique and duplicate", "", ""),
}
ALIGN = {"counts": "Alignment scores", "percent": "Alignment scores (%)", "genes": "Reads in genes", "genes_percent": "Reads in genes (%)", "table": "STAR statistics"}
STATUS = {"pass": ("#5cae52", "Good"), "warn": ("#e0a63f", "Warning"), "fail": ("#c8504a", "Fail")}
BANDS = ((0, 20, "#e6c3c3", "#e6afaf"), (20, 28, "#e6dcc3", "#e6d7af"), (28, 100, "#c3e6c3", "#afe6af"))      # FastQC's red, orange and green
LINES = ["#882255", "#332288", "#117733", "#ddcc77", "#44aa99", "#aa4499", "#88ccee", "#999933"]             # FastQC 0.12
PALE = ((0, 20, "#ede1de"), (20, 28, "#f0ebe0"), (28, 100, "#e5f0e0")); UNIQUE, DUPLICATE = "#82a2e6", "#3c3b40"      # MultiQC's


# ---------------------------------------------------------------- FastQC files
def sections(txt):
    """fastqc_data.txt as {section: (status, header, lines)}."""
    out = {}
    for m in re.finditer(r"^>>(?!END_MODULE)(.+?)\t(pass|warn|fail)\n(.*?)^>>END_MODULE", txt, re.M | re.S):
        ls = m.group(3).splitlines(); head = [x for x in ls if x.startswith("#")]
        out[m.group(1)] = (m.group(2), head[-1][1:].split("\t") if head else [], [x for x in ls if x and not x.startswith("#")])
    return out


def table(res, file, key):
    """One section of one file as a table (None when FastQC left it out)."""
    s = res.fastqc_sections().get(file, {}).get(PLOTS[key][1])
    if not s or not s[2]: return None
    return pd.DataFrame([x.split("\t") for x in s[2]], columns=s[1])


def status(res, file, key): return (res.fastqc_sections().get(file, {}).get(PLOTS[key][1]) or ("",))[0]


def names(res):
    """{file: short name}: sample and read when that is enough to tell the files apart."""
    d = res.fastqc()
    if d.empty: return {}
    short = [f"{s} {r}".strip() for s, r in zip(d["Sample"], d["Read"])]
    return dict(zip(d["File"], short if len(set(short)) == len(short) else d["File"]))


def file_choices(res):
    """[(name, value)] for the File menu."""
    n = names(res); d = res.fastqc(); reads = [r for r in ("R1", "R2") if (d["Read"] == r).any()] if len(d) else []
    return ([("All files", "all")] if len(n) > 1 else []) + ([(f"All {r} files", r) for r in reads] if len(reads) > 1 and len(n) > 2 else []) + [(b, a) for a, b in n.items()]


def _files(res, a):
    f = a.get("file") or "all"; n = names(res); d = res.fastqc()
    if f in ("R1", "R2"): return list(d.loc[d["Read"] == f, "File"]), True
    if f == "all" or f not in n: return list(n), len(n) > 1
    return [f], False


def _num(x):
    try: return float(x)
    except ValueError: return np.nan


def _mid(s):
    v = [_num(x) for x in str(s).split("-")]; return float(np.mean(v))


def _positions(ax, labels, every=None):
    """Names under evenly spaced places, as many as fit."""
    n = len(labels); size = ax.get_window_extent().width / ax.figure.dpi * 72; fs = ax.xaxis.get_ticklabels()[0].get_fontsize() if ax.xaxis.get_ticklabels() else 9
    wide = max(len(str(x)) for x in labels) * fs * .62 + fs * .7; step = every or max(1, int(np.ceil(n * wide / size))); at = np.arange(0, n, step); ax.set_xticks(at); ax.set_xticklabels([str(labels[i]) for i in at])


def _stripes(ax, n):
    for i in range(1, n, 2): ax.axvspan(i - .5, i + .5, color="#e6e6e6", lw=0, zorder=0)


def _bell(y):
    """FastQC's theoretical GC distribution: a normal curve around the peak of the data."""
    x = np.arange(len(y)); top = int(np.argmax(y)); near = y[top] - y[top] / 10; i = j = top
    while i > 0 and y[i - 1] > near: i -= 1
    while j < len(y) - 1 and y[j + 1] > near: j += 1
    m = top if i == 0 or j == len(y) - 1 else (i + j) / 2; tot = y.sum(); sd = np.sqrt((((x - m) ** 2) * y).sum() / max(tot - 1, 1)) or 1
    return np.exp(-(x - m) ** 2 / (2 * sd ** 2)) / (sd * np.sqrt(2 * np.pi)) * tot


# ---------------------------------------------------------------- FastQC plots
def title(a, res=None):
    k = a.get("plot") or "quality"; f = a.get("file") or "all"; one = f not in ("all", "R1", "R2")
    t = {"quality": "Quality scores across all bases" if one else "Mean quality scores", "read_quality": "Quality score distribution over all reads" if one else "Quality scores per read", "content": "Sequence content across all bases", "gc": "GC distribution over all reads" if one else "GC content per read",
         "n": "N content across all bases", "length": "Distribution of read lengths", "dup": "Sequence duplication levels", "over": "Overrepresented sequences", "adapter": "Adapter content", "tile": "Quality per tile", "counts": "Unique and duplicate reads"}[k]
    short = names(res).get(f, f) if res is not None else re.sub(r"(_S\d+)?(_L\d{3})?_(R[12]|I[12])(_\d+)?$", r" \3", f)
    return t + (f", {short}" if one else f", {f}" if f != "all" else "")


def fastqc_plot(res, a, st):
    from .plots import _fig, _finish, _lw, _thousands, palette
    k = a.get("plot") or "quality"; files, many = _files(res, a); n = names(res)
    if k == "tile": files, many, a = files[:1], False, dict(a, file=files[0])      # one file only: tiles can't be put on top of each other
    if k == "counts": return _counts(res, a, st, files, n)
    data = {f: t for f in files if (t := table(res, f, k)) is not None}; lab = PLOTS[k][0]
    if k == "over": return _over(res, a, st, files, data, n, many)
    if not data: raise ValueError(f"FastQC has no {PLOTS[k][1].lower()} for {'these files' if many else n.get(files[0], files[0])}.")
    fig, ax = _fig(st); st = dict(st, rotate_x=0); ttl = title(a, res); lw = _lw(st, 1.4); one = data[next(iter(data))]; pos = "Position in read (bp)"
    if not many:
        x = np.arange(len(one)); c = lambda name: one[name].map(_num).values; key = False
        if k == "quality":
            top = float(np.nanmax(c("90th Percentile"))); hi = max(38.0, top + 1)
            for lo, up, light, dark in BANDS:
                ax.axhspan(lo, min(up, hi), color=light, lw=0, zorder=0)
                for i in x[::2]: ax.fill_between([i - .5, i + .5], lo, min(up, hi), color=dark, lw=0, zorder=.1)
            q1, q3 = c("Lower Quartile"), c("Upper Quartile"); thin = _lw(st, .7); ax.vlines(x, c("10th Percentile"), c("90th Percentile"), color="black", lw=thin, zorder=2)
            for w in ("10th Percentile", "90th Percentile"): ax.hlines(c(w), x - .3, x + .3, color="black", lw=thin, zorder=2)
            ax.bar(x, q3 - q1, bottom=q1, width=.8, color="#f0f000", edgecolor="black", lw=thin, zorder=3); ax.hlines(c("Median"), x - .4, x + .4, color="#c80000", lw=_lw(st, 1.1), zorder=4); ax.plot(x, c("Mean"), color="#0000c8", lw=_lw(st, 1), zorder=5)
            ax.set_ylim(0, hi); _positions(ax, list(one["Base"])); xl, yl = pos, "Phred score"
        elif k == "tile":
            t = pd.DataFrame(dict(t=one["Tile"].map(int), b=one["Base"], v=c("Mean"))); m = t.pivot_table(index="t", columns="b", values="v", sort=False).sort_index(); m = m[list(dict.fromkeys(one["Base"]))]
            ax.imshow(np.nan_to_num(m.values), aspect="auto", origin="lower", cmap=LinearSegmentedColormap.from_list("tiles", ["#ff0000", "#ffff00", "#00ff00", "#00c8ff", "#0000c8"]), vmin=-5, vmax=0, interpolation="nearest"); _positions(ax, list(m.columns)); at = np.linspace(0, len(m) - 1, min(12, len(m))).astype(int); ax.set_yticks(at); ax.set_yticklabels(m.index[at]); xl, yl = pos, "Tile"
        else:
            cols = {"read_quality": [("Count", "Reads")], "content": [(b, f"% {b}") for b in "TCAG"], "gc": [("Count", "GC per read")], "n": [("N-Count", "% N")], "length": [("Count", "Reads")], "dup": [(q, {"Percentage of total": "% of all reads", "Percentage of deduplicated": "% after deduplication"}[q]) for q in one.columns if q.startswith("Percentage")], "adapter": [(q, q) for q in one.columns[1:]]}[k]
            first = one.columns[0]; ticks = [str(v).rstrip("+") for v in one[first]]; ys = {name: c(col) for col, name in cols}
            if k == "length" and len(one) == 1: v = int(_mid(ticks[0])); ticks = [str(v - 1), str(v), str(v + 1)]; ys = {q: np.array([0, w[0], 0]) for q, w in ys.items()}
            if k == "read_quality": ticks = [str(int(float(q))) for q in ticks]
            if k == "gc": ys["Theoretical"] = _bell(ys["GC per read"])
            x = np.arange(len(ticks)); _stripes(ax, len(ticks)); cs = palette(st["palette"], len(ys), st["look"]) if st["palette"] != "look" else LINES; key = len(ys) > 1
            for (q, y), col in zip(ys.items(), cs): ax.plot(x, y, color=col, lw=lw, label=q, zorder=3)
            top = max(float(np.nanmax(y)) for y in ys.values()); ax.set_ylim(0, 100 if k in ("content", "n", "dup", "adapter") else top * 1.05 or 1); _positions(ax, ticks)
            if k in ("read_quality", "gc", "length"): _thousands(ax.yaxis)
            xl = {"read_quality": "Mean quality of the read (Phred score)", "gc": "Mean GC content (%)", "length": "Read length (bp)", "dup": "Times a sequence is found"}.get(k, pos); yl = {"read_quality": "Reads", "gc": "Reads", "length": "Reads", "adapter": "% of reads with the adapter", "dup": "% of reads", "n": "% N", "content": "% of bases"}[k]
        ax.set_xlim(-.5, (len(ax.images[0].get_array()[0]) if k == "tile" else len(x)) - .5); _finish(ax, st, ttl, xl, yl, legend=key); return fig
    # several files together
    if k == "content":      # one row per file, the color mixes the four bases (red T, green A, blue C, dark G), as in MultiQC
        end = max(int(str(t["Base"].iloc[-1]).split("-")[-1]) for t in data.values()); im = np.ones((len(data), end, 3))
        for i, t in enumerate(data.values()):
            v = np.array([[_num(q) for q in t[b]] for b in "TAC"]).T / 100
            for (b, rgb) in zip(t["Base"], v): p = [int(q) for q in str(b).split("-")]; im[i, p[0] - 1:p[-1]] = np.clip(np.nan_to_num(rgb), 0, 1)
        ax.imshow(im, aspect="auto", interpolation="nearest", extent=(.5, end + .5, len(data) - .5, -.5)); ax.set_yticks(range(len(data))); ax.set_yticklabels([n[f] for f in data]); ax.tick_params(axis="y", length=0); ax.grid(False)
        for col, q in (("#d62728", "T"), ("#2ca02c", "A"), ("#1f3fd6", "C"), ("#222222", "G")): ax.scatter([], [], color=col, marker="s", label=q)
        _finish(ax, st, ttl, pos, "", legend=True); return fig
    if k == "adapter":
        got = [q for q in dict.fromkeys(q for t in data.values() for q in t.columns[1:]) if any(t[q].map(_num).max() >= .1 for t in data.values() if q in t)]; col = dict(zip(got, LINES if st["palette"] == "look" else palette(st["palette"], len(got), st["look"]))); top = 0
        for t in data.values():
            for q in got:
                if q in t: y = t[q].map(_num).values; ax.plot(t[t.columns[0]].map(_mid), y, color=col[q], lw=lw, alpha=.85); top = max(top, np.nanmax(y))
        for q in got: ax.plot([], [], color=col[q], lw=lw, label=q)
        if not got: ax.text(.5, .5, "No adapter in more than 0.1% of the reads", transform=ax.transAxes, ha="center", va="center"); ax.set_xlim(1, max(t[t.columns[0]].map(_mid).max() for t in data.values()))
        ax.set_ylim(0, max(5, top * 1.08)); _finish(ax, st, ttl, pos, "% of reads with the adapter", legend=bool(got)); return fig
    own = st["palette"] != "look"; col = dict(zip(data, palette(st["palette"], len(data), st["look"]))) if own else {f: STATUS.get(status(res, f, k), ("#888888",))[0] for f in data}; top = 0
    for f, t in data.items():
        y = t[{"quality": "Mean", "n": "N-Count", "dup": "Percentage of total"}.get(k, "Count")].map(_num).values; x = np.arange(len(t)) if k == "dup" else t[t.columns[0]].map(_mid).values
        if k == "gc": y = 100 * y / max(y.sum(), 1)
        if k == "length" and len(x) == 1: x, y = np.array([x[0] - 1, x[0], x[0] + 1]), np.array([0, y[0], 0])
        ax.plot(x, y, color=col[f], lw=lw, alpha=.85, zorder=3, label=n[f] if own else None); top = max(top, float(np.nanmax(y)))
    if not own:
        for s, (c, q) in STATUS.items():
            if any(status(res, f, k) == s for f in data): ax.plot([], [], color=c, lw=lw, label=q)
    if k == "quality":
        hi = max(40.0, top + 1); ax.set_ylim(0, hi); [ax.axhspan(lo, min(up, hi), color=c, lw=0, zorder=0) for lo, up, c in PALE]; ax.margins(x=0)
    elif k == "read_quality": lo_, hi_ = ax.get_xlim(); hi_ = max(hi_, 30); lo_ = min(lo_, 0); [ax.axvspan(max(lo, lo_), min(up, hi_), color=c, lw=0, zorder=0) for lo, up, c in PALE]; ax.set_xlim(lo_, hi_); ax.set_ylim(0, top * 1.05)
    else: ax.set_ylim(0, {"n": max(5, top * 1.1), "dup": 100}.get(k, top * 1.05 or 1))
    if k == "dup": q = max(data.values(), key=len); _positions(ax, [str(v).rstrip("+") for v in q[q.columns[0]]])
    if k in ("read_quality", "length"): _thousands(ax.yaxis)
    xl = {"read_quality": "Mean quality of the read (Phred score)", "gc": "GC content (%)", "length": "Read length (bp)", "dup": "Times a sequence is found"}.get(k, pos); yl = {"quality": "Mean Phred score", "read_quality": "Reads", "gc": "% of reads", "n": "% N", "length": "Reads", "dup": "% of reads"}[k]
    _finish(ax, st, ttl, xl, yl, legend=True); return fig


def _hbars(st, groups, parts, colors, ttl, xlabel, percent=False):
    """Lying bars, one per file or sample, split into parts = {name: values}."""
    from .plots import _fig, _finish, _lw
    from matplotlib.ticker import FuncFormatter
    fig, ax = _fig(st, h=max(st["height"], .24 * len(groups) + 1.2)); y = np.arange(len(groups)); low = np.zeros(len(groups)); tot = np.sum(list(parts.values()), axis=0)
    for (name, v), c in zip(parts.items(), colors): v = 100 * v / np.maximum(tot, 1) if percent else v; ax.barh(y, v, left=low, color=c, label=name, height=.78, edgecolor="white", linewidth=_lw(st, .4)); low = low + v
    ax.set_ylim(len(groups) - .5, -.5); ax.set_yticks(y); ax.set_yticklabels(groups); ax.tick_params(axis="y", length=0); ax.grid(axis="y", visible=False); ax.set_xlim(0, 100 if percent else None)
    if not percent: ax.locator_params(axis="x", nbins=6); ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1e6:g}M" if abs(v) >= 1e6 else f"{v / 1e3:g}K" if abs(v) >= 1e3 else f"{v:g}"))
    _finish(ax, dict(st, rotate_x=0), ttl, "% of reads" if percent else xlabel, "", legend=len(parts) > 1); return fig


def _colors(st, own):
    from .plots import palette
    return own if st["palette"] == "look" else palette(st["palette"], len(own), st["look"])


def _counts(res, a, st, files, n):
    d = res.fastqc().set_index("File").loc[files]; dup = d["Reads"].values * (d["% duplicate"].fillna(0).values if "% duplicate" in d else 0) / 100
    return _hbars(st, [n[f] for f in files], {"Unique": d["Reads"].values - dup, "Duplicate": dup}, _colors(st, [UNIQUE, DUPLICATE]), title(a, res), "Reads")


def _over(res, a, st, files, data, n, many):
    if not many:
        if not data: raise ValueError(f"FastQC found no overrepresented sequences in {n.get(files[0], files[0])}.")
        t = next(iter(data.values())); t = pd.DataFrame({"Sequence": t["Sequence"], "Reads": t["Count"].map(_num), "% of reads": t["Percentage"].map(_num), "Possible source": t["Possible Source"].str.replace(r" \(\d+% over .*", "", regex=True)}).head(20)
        return table_fig(t, st, title(a, res), bars={"% of reads": ("#f4d0b5", None)}, left=("Sequence", "Possible source"), digits={"% of reads": 2}, mono=("Sequence",))
    p = {f: data[f]["Percentage"].map(_num).values if f in data else np.zeros(1) for f in files}; top = np.array([v.max() for v in p.values()]); rest = np.array([v.sum() for v in p.values()]) - top
    fig = _hbars(st, [n[f] for f in files], {"Top sequence": top, "Other overrepresented": np.maximum(rest, 0)}, _colors(st, [UNIQUE, DUPLICATE]), title(a, res), "% of reads"); return fig


# ---------------------------------------------------------------- tables
def table_fig(df, st, ttl, bars=None, marks=None, left=(), digits=None, mono=(), note=""):
    """A table whose columns are as wide as their text. bars = {column: (color, full value or None)} draws the number on a bar;
    marks = {column: ["pass" | "warn" | "fail" | ""]} draws FastQC's green, orange and red marks."""
    from matplotlib.path import Path as MP
    from .plots import _fig
    bars, marks, digits = bars or {}, marks or {}, digits or {}; fs = max(4.0, float(st["font_size"]) * .9); fig, ax = _fig(st); r = fig.canvas.get_renderer(); k = 1 / fig.dpi; cols = [str(c) for c in df.columns]; pad = fs / 72 * .7
    def words(c, v):
        if isinstance(v, (float, np.floating)):
            if np.isnan(v): return ""
            return f"{v:,.{digits[c]}f}" if c in digits else f"{v:,.0f}" if abs(v) >= 100 or c not in bars and float(v).is_integer() else f"{v:.1f}"
        return f"{v:,}" if isinstance(v, (int, np.integer)) else str(v)
    def width(s, **kw): t = ax.text(0, 0, s, fontsize=fs, **kw); w = t.get_window_extent(r).width * k; t.remove(); return w
    font = lambda c: dict(family="monospace") if c in mono else {}; cells = {c: [words(c, v) for v in df.iloc[:, j]] for j, c in enumerate(cols)}
    wide = {c: max([width(c, weight="bold")] + [width(s, **font(c)) for s in cells[c]]) + 2 * pad for c in cols}; wide.update({c: max(width(c, weight="bold") + pad, fs / 72 * 2.6) for c in marks})
    for c in bars: wide[c] = max(wide[c], fs / 72 * 6.5)
    grow = max(1.0, st["width"] / sum(wide.values())); wide = {c: w * grow for c, w in wide.items()}; W = sum(wide.values())
    head = fs / 72 * (2.9 if any("\n" in c for c in list(cols) + list(marks)) else 1.9); row = fs / 72 * 1.95; foot = row if marks or note else 0; H = head + row * len(df) + foot
    up = float(__import__("matplotlib").rcParams["axes.titlesize"]) / 72 * 1.9 if st["show_title"] else .02; fig.set_size_inches(W + .04, H + up + .02); ax.set_position([.02 / (W + .04), .01 / (H + up + .02), W / (W + .04), H / (H + up + .02)]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    x = 0.0; ys = [head + row * (i + .5) for i in range(len(df))]; tick = MP([(-.55, -.02), (-.15, -.42), (.55, .4)], [MP.MOVETO, MP.LINETO, MP.LINETO])
    number = lambda c: c not in marks and pd.api.types.is_numeric_dtype(df.iloc[:, cols.index(c)])
    for c in list(cols) + list(marks):
        w = wide[c]; mid = c in marks; first = c == cols[0] or c in left or c in bars or not number(c); at = x + w / 2 if mid else x + pad if first else x + w - pad; ha = "center" if mid else "left" if first else "right"
        for i, part in enumerate(reversed(c.split("\n"))): ax.text(at, head - fs / 72 * (.55 + 1.1 * i), part, fontsize=fs, weight="bold", ha=ha, va="baseline")
        if mid:
            for y, s in zip(ys, marks[c]):
                if s not in STATUS: continue
                size = (fs * 1.25) ** 2; ax.scatter([x + w / 2], [y], s=size, color=STATUS[s][0], lw=0, zorder=3)
                if s == "pass": ax.scatter([x + w / 2], [y], s=size * .3, marker=tick, facecolor="none", edgecolor="white", lw=fs * .14, zorder=4)
                elif s == "fail": ax.scatter([x + w / 2], [y], s=size * .22, marker="x", color="white", lw=fs * .14, zorder=4)
                else: ax.plot([x + w / 2] * 2, [y - fs / 72 * .33, y + fs / 72 * .08], color="white", lw=fs * .15, zorder=4, solid_capstyle="round"); ax.scatter([x + w / 2], [y + fs / 72 * .33], s=(fs * .17) ** 2, color="white", lw=0, zorder=4)
        else:
            if c in bars:
                v = pd.to_numeric(df.iloc[:, cols.index(c)], errors="coerce").fillna(0).values.astype(float); full = bars[c][1] or max(v.max(), 1e-12)
                for y, q in zip(ys, v): ax.fill_between([x, x + (w - pad * .4) * min(1.0, max(0.0, q / full))], y - row / 2, y + row / 2, color=bars[c][0], lw=0, zorder=1)
            for y, s in zip(ys, cells[c]): ax.text(at, y, s, fontsize=fs, ha=ha, va="center_baseline", zorder=5, weight="bold" if c == cols[0] and c not in mono else "normal", **font(c))
        x += w
    ax.axhline(head, color="#c4c4c8", lw=1.6, zorder=2); [ax.axhline(head + row * (i + 1), color="#dcdce0", lw=.7, zorder=2) for i in range(len(df))]
    if marks:
        x = W
        for s in ("fail", "warn", "pass"): t = STATUS[s][1]; x -= width(t); ax.text(x, H - row * .4, t, fontsize=fs, ha="left", va="center_baseline"); x -= fs / 72 * .8; ax.scatter([x], [H - row * .4], s=(fs * .8) ** 2, color=STATUS[s][0], lw=0); x -= fs / 72 * 1.3
    if note: ax.text(pad, H - row * .4, note, fontsize=fs * .9, color="#555555", ha="left", va="center_baseline")
    if st["show_title"]: ax.set_title(st["title"] or ttl)
    return fig


def fastqc_table(res, a, st):
    """The numbers of every file with bars, as in MultiQC's General Statistics, and FastQC's marks for each check."""
    d = res.fastqc()
    if d.empty: raise ValueError("No FastQC results in qc/ (turn on Quality reports in Options and run again).")
    t = pd.DataFrame({"File": [names(res)[f] for f in d["File"]]})
    for c, new in (("Reads", "Reads"), ("Length", "Length"), ("% GC", "% GC"), ("% duplicate", "% duplicate")):
        if c in d: t[new] = pd.to_numeric(d[c], errors="coerce").values if c != "Length" else d[c].values
    marks = {v[2]: [status(res, f, k) for f in d["File"]] for k, v in PLOTS.items() if v[2] and any(status(res, f, k) for f in d["File"])}
    return table_fig(t, st, "FastQC summary", bars={"Reads": ("#bcc4e0", None), "% GC": ("#edd0e6", 100), "% duplicate": ("#f7dcc8", 100)}, marks=marks)


# ---------------------------------------------------------------- STAR
def star_logs(res):
    """{sample: Log.final.out as a dict of numbers}."""
    out = {}; q = Path(res.outdir) / "quant"; ids = res.sample_ids
    if not res.from_fastq or not str(res.job.get("backend") or "star").startswith("star"): return {}      # left there by an earlier run
    for p in sorted(q.glob("*/Log.final.out")) if q.is_dir() else []:
        if ids and p.parent.name not in ids: continue
        d = {}
        for line in p.read_text(errors="replace").splitlines():
            if "|" in line: a, b = line.split("|", 1); v = _num(b.strip().rstrip("%")); d[a.strip()] = v
        if d.get("Number of input reads") == d.get("Number of input reads") and d.get("Number of input reads"): out[p.parent.name] = d
    order = [str(s.get("sample_id")) for s in res.job.get("samples") or []]; return dict(sorted(out.items(), key=lambda x: order.index(x[0]) if x[0] in order else len(order)))


ASSIGNED = ["In genes", "Ambiguous", "Multi-mapped", "Not in genes", "Unmapped"]


def in_genes(res):
    """{sample: {part: reads}}: STARsolo's Summary.csv, STAR's ReadsPerGene.out.tab (bulk) or featureCounts' summary."""
    q = Path(res.outdir) / "quant"; out = {}; logs = star_logs(res); job = res.job; strand = {str(s.get("sample_id")): s.get("strandedness") or job.get("bulk_strand") for s in job.get("samples") or []}
    for s, d in logs.items():
        p = q / s / "ReadsPerGene.out.tab"; n = d["Number of input reads"]
        if p.exists():
            t = pd.read_csv(p, sep="\t", header=None, index_col=0); c = {"forward": 2, "reverse": 3}.get(strand.get(s), 1); v = t[c]; g = float(v[~v.index.str.startswith("N_")].sum())
            out[s] = dict(zip(ASSIGNED, (g, float(v["N_ambiguous"]), float(v["N_multimapping"]), float(v["N_noFeature"]), float(v["N_unmapped"])))); continue
        for m in ("Gene", "GeneFull"):      # the first is what the counts are made from
            p = q / s / "Solo.out" / str(m) / "Summary.csv"
            if not p.exists(): continue
            v = dict(x.rsplit(",", 1) for x in p.read_text().splitlines() if "," in x); g = _num(v.get(f"Reads Mapped to {m}: Unique {m}", "nan"))
            if g != g: continue
            uniq = d["Uniquely mapped reads number"]; g = g * n; multi = d.get("Number of reads mapped to multiple loci", 0) + d.get("Number of reads mapped to too many loci", 0)
            out[s] = {"In genes": g, "Multi-mapped": multi, "Not in genes": max(uniq - g, 0), "Unmapped": max(n - uniq - multi, 0)}; break
    p = q / "featureCounts.txt.summary"
    if not out and p.exists() and res.from_fastq and str(res.job.get("backend") or "hisat2") in ("hisat2", "featurecounts"):
        t = pd.read_csv(p, sep="\t", index_col=0); g = lambda c, *ks: float(sum(t[c].get(k, 0) for k in ks))
        for c in t: out[re.sub(r"(\.sorted)?\.bam$", "", Path(c).name)] = dict(zip(ASSIGNED, (g(c, "Assigned"), g(c, "Unassigned_Ambiguity"), g(c, "Unassigned_MultiMapping"), g(c, "Unassigned_NoFeatures"), g(c, "Unassigned_Unmapped"))))
    return out


def align_choices(res):
    logs, g = star_logs(res), in_genes(res); return [(v, k) for k, v in ALIGN.items() if (g if k.startswith("genes") else logs)]


def alignment(res, a, st):
    k = a.get("plot") or "counts"; have = [x for _, x in align_choices(res)]
    if not have: raise ValueError("No STAR results in quant/.")
    k = k if k in have else have[0]; logs = star_logs(res); n = lambda key: np.array([d.get(key, 0) or 0 for d in logs.values()], float)
    if k.startswith("genes"):
        g = in_genes(res); parts = {p: np.array([v.get(p, 0) for v in g.values()]) for p in ASSIGNED}; own = dict(zip(ASSIGNED, ["#82a2e6", "#3c3b40", "#9fee78", "#e4a357", "#8f1f27"])); parts = {p: v for p, v in parts.items() if v.any()}
        return _hbars(st, list(g), parts, _colors(st, [own[p] for p in parts]), ALIGN["genes"], "Reads", k.endswith("percent"))
    if k == "table":
        t = pd.DataFrame({"Sample": list(logs), "Reads": n("Number of input reads"), "% aligned": n("Uniquely mapped reads %") + n("% of reads mapped to multiple loci"), "% unique": n("Uniquely mapped reads %"), "Mapped length": n("Average mapped length"), "Annotated splices": n("Number of splices: Annotated (sjdb)"),
                          "% mismatch": n("Mismatch rate per base, %"), "% deletion": n("Deletion rate per base"), "% insertion": n("Insertion rate per base")})
        g = in_genes(res)
        if g: t.insert(4, "% in genes", [100 * g[s]["In genes"] / max(logs[s]["Number of input reads"], 1) if s in g else np.nan for s in logs])
        return table_fig(t, st, ALIGN["table"], bars={"Reads": ("#bcc4e0", None), "% aligned": ("#dcbcc4", 100), "% unique": ("#c2d1c3", 100), "% in genes": ("#dff0cf", 100), "Mapped length": ("#bdbdd0", None), "Annotated splices": ("#d3dff0", None), "% mismatch": ("#c5cde8", None)}, digits={"% mismatch": 2, "% deletion": 2, "% insertion": 2, "Mapped length": 1})
    lines = [("Unique", "Uniquely mapped reads number", "#4b69a6"), ("Multiple places", "Number of reads mapped to multiple loci", "#82a2e6"), ("Too many places", "Number of reads mapped to too many loci", "#e4a357"), ("Unmapped: mismatches", "Number of reads unmapped: too many mismatches", "#5a5a5a"),
             ("Unmapped: too short", "Number of reads unmapped: too short", "#8f1f27"), ("Unmapped: other", "Number of reads unmapped: other", "#7d4f99")]; lines = [x for x in lines if n(x[1]).any()]
    return _hbars(st, list(logs), {a_: n(b) for a_, b, _ in lines}, _colors(st, [c for *_, c in lines]), ALIGN["counts"], "Reads", k == "percent")


def caption(res, kind, a):
    if kind == "alignment":
        k = a.get("plot") or "counts"
        return {"genes": "Reads in genes, for every sample. Multi-mapped reads fit several places in the genome.", "table": "STAR's alignment statistics of every sample."}.get(k.split("_")[0], "How STAR aligned the reads of every sample. Unmapped, too short: less than two thirds of the read matched the genome.")
    k = a.get("plot") or "quality"; one = (a.get("file") or "all") not in ("all", "R1", "R2") or k == "tile"
    if k == "quality" and one: return "Quality scores at every position of the read (FastQC). Boxes, middle half of the reads; whiskers, 10% to 90%; red line, median; blue line, mean."
    return f"{PLOTS[k][1] or 'Unique and duplicate reads'} (FastQC)" + (", bases mixed into one color per position" if k == "content" and not one else "") + "."


NEEDS = {"fastqc": lambda res: not res.fastqc().empty, "star": lambda res: bool(align_choices(res))}
KINDS = {
    "fastqc": dict(label="FastQC plots", make=fastqc_plot, args=[("plot", "Show", "fqplot"), ("file", "File", "fqfile")], needs="fastqc"),
    "fastqc_table": dict(label="FastQC summary table", make=fastqc_table, args=[], needs="fastqc"),
    "alignment": dict(label="Alignment (STAR)", make=alignment, args=[("plot", "Show", "align")], needs="star"),
}
ARG_DEFAULTS = {"fastqc": dict(plot="quality", file="all"), "alignment": dict(plot="counts")}
