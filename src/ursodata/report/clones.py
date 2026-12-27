"""BCR and TCR figures: cells with a receptor, clone sizes, antibody class, V genes, CDR3 length and shared clones."""
from __future__ import annotations
import re

import numpy as np
import pandas as pd

from . import looks as L

NAMES = {"tcr": "TCR", "bcr": "BCR"}
LOCI = [("IGH", "Heavy chain (IGH)"), ("IGK", "Kappa chain (IGK)"), ("IGL", "Lambda chain (IGL)"), ("TRB", "Beta chain (TRB)"), ("TRA", "Alpha chain (TRA)"), ("TRG", "Gamma chain (TRG)"), ("TRD", "Delta chain (TRD)")]
SIZES = [(1, 1, "1 cell"), (2, 2, "2 cells"), (3, 5, "3 to 5"), (6, 20, "6 to 20"), (21, None, "Over 20")]
EMPTY = "not found"


def receptors(o) -> list:
    """The receptors this object holds, the one in more cells first."""
    n = {p: int(o[f"has_{p}"].astype(bool).sum()) for p in NAMES if f"has_{p}" in o and f"{p}_clone_size" in o}
    return sorted((p for p in n if n[p]), key=lambda p: -n[p])


def loci(o) -> list:
    """[(label, locus)] of the chains found."""
    have = set()
    for p in receptors(o):
        for x in o[f"{p}_chains"].astype(str).unique(): have.update(x.split(";"))
    return [(t, k) for k, t in LOCI if k in have]


def chain_rows(o, locus) -> pd.DataFrame:
    """One row per chain of this locus: sample, V gene, CDR3 length (the first chain of the locus in every cell)."""
    p = "bcr" if locus.startswith("IG") else "tcr"; rows = []
    d = o[o[f"has_{p}"].astype(bool)]
    for i, (c, v, aa) in enumerate(zip(*(d[f"{p}_{k}"].astype(str) for k in ("chains", "v_genes", "cdr3_aa")))):
        cs = c.split(";")
        if locus in cs: k = cs.index(locus); rows.append((d.index[i], (v.split(";") + [""] * 9)[k], len((aa.split(";") + [""] * 9)[k])))
    t = pd.DataFrame(rows, columns=["cell", "v", "len"]).set_index("cell"); return t


def _receptor(res, a):
    have = receptors(res.obs); c = a.get("chain") or "auto"
    if not have: raise ValueError("This dataset has no BCR or TCR.")
    if c in ("auto", ""): return have[0]
    if c not in have: raise ValueError(f"This dataset has no {NAMES.get(c, c)}.")
    return c


def _locus(res, a):
    have = [k for _, k in loci(res.obs)]; c = a.get("locus") or "auto"
    if c in have: return c
    if c != "auto": raise ValueError(f"This dataset has no {c} chains.")
    p = _receptor(res, {}); return next((k for k in (("IGH", "IGK", "IGL") if p == "bcr" else ("TRB", "TRA", "TRG", "TRD")) if k in have), have[0])


def _mix(c, other, k):
    a, b = L._rgb(c), L._rgb(other); return L._hex([x + (y - x) * k for x, y in zip(a, b)])


def size_colors(st):
    """Light to strong: single cells are quiet, big clones stand out."""
    from .plots import palette
    scr = L.CTX.screen; c = palette(st["palette"], 1, st["look"])[0]; back = scr["bg"] if scr else "#ffffff"; ink = "#ffffff" if scr and sum(L._rgb(back)) < 1.5 else "#000000"
    return dict(zip([s[2] for s in SIZES], [_mix(c, back, .76), _mix(c, back, .5), _mix(c, back, .22), _mix(c, ink, .12), _mix(c, ink, .5)]))


def isotypes(o):
    """The antibody classes found, in the order M, D, G, A, E."""
    x = [str(v) for v in o.loc[o["has_bcr"].astype(bool), "bcr_isotype"].astype(str).unique()]
    key = lambda v: ("MDGAE".find(v[3:4]) if v.startswith("IGH") and v[3:4] in "MDGAE" else 9, v)
    return sorted((v for v in x if v and v != EMPTY and not v.startswith("no ")), key=key) + ([EMPTY] if any(not v or v == EMPTY for v in x) else [])


def isotype_colors(names, st):
    """One hue per class; its subclasses (IgG1, IgG2 …) are lighter steps of it."""
    from .plots import palette
    base = dict(zip("MDGAE", palette(st["palette"], 5, st["look"]))); out = {}
    for k in "MDGAE":
        q = [n for n in names if n[3:4] == k and n.startswith("IGH")]
        for i, n in enumerate(q): out[n] = L.lighter(base[k], .62 * i / max(1, len(q) - 1) if len(q) > 1 else 0)
    return {n: out.get(n, "#9a9a9a") for n in names}


def class_name(v):
    """IGHG1 -> IgG1"""
    return f"Ig{v[3:]}" if re.match(r"IGH[MDGAE]", v) else v


def _stack(ax, st, groups, parts, col, totals):
    """Bars of 100 %: parts = {name: percent per group}."""
    from .plots import _lw
    x = np.arange(len(groups)); low = np.zeros(len(groups)); scr = L.CTX.screen; edge = scr["bg"] if scr else "white"
    for name, v in parts.items(): ax.bar(x, v, bottom=low, color=col[name], label=name, width=.72 * min(1, len(groups) / 3), edgecolor=edge, linewidth=_lw(st, .8)); low += v
    names = list(groups)
    if scr:      # flat names in the window, shortened to the width of a bar (the table below has them in full)
        room = max(4, int(ax.get_position().width * ax.figure.get_figwidth() * 72 / len(groups) / (float(st["font_size"]) * .56)) - 1); names = [g if len(g) <= room else g[:max(room // 2, 1)] + "…" + g[-max(room - room // 2 - 1, 1):] for g in groups]
    ax.set_xticks(x); ax.set_xticklabels([f"{g}\n(n={n:,})" if st["show_n"] else g for g, n in zip(names, totals)]); ax.set_ylim(0, 100); ax.set_xlim(-.6, max(len(groups) - .4, .6))


def _groups(res, a, d, by="sample_id"):
    from .plots import _order
    g = a.get("groupby") or by
    if g not in d: raise ValueError(f"{g} is not in this dataset.")
    return g, [x for x in _order(res.obs[g]) if (d[g].astype(str) == x).any()]


def receptor_cells(res, a, st):
    from .plots import _fig, _finish, palette
    o = res.obs; have = [p for p in ("tcr", "bcr") if p in receptors(o)]; g, order = _groups(res, a, o); gs = o[g].astype(str); col = palette(st["palette"], len(have), st["look"]); fig, ax = _fig(st); w = .8 / len(have)
    for i, p in enumerate(have):
        v = o[f"has_{p}"].astype(bool); y = np.array([100 * v[gs == s].mean() for s in order]); x = np.arange(len(order)) + (i - (len(have) - 1) / 2) * w; ax.bar(x, y, width=w * .92, color=col[i], label=NAMES[p])
        if st["show_n"]:
            for a_, b in zip(x, y): ax.text(a_, b, f"{b:.0f}%" if b >= 9.95 or b == 0 else f"{b:.1f}%", ha="center", va="bottom", fontsize=max(4, float(st["font_size"]) * .8))
    ax.set_xticks(range(len(order))); ax.set_xticklabels(order); ax.margins(y=.12)
    _finish(ax, st, "Cells with a BCR or TCR" if len(have) > 1 else f"Cells with a {NAMES[have[0]]}", "", "% of cells", legend=len(have) > 1); return fig


def clone_size(res, a, st):
    from .plots import _fig, _finish
    p = _receptor(res, a); o = res.obs; d = o[o[f"has_{p}"].astype(bool) & (o[f"{p}_clone_size"] > 0)]; g, order = _groups(res, a, d); gs = d[g].astype(str); n = d[f"{p}_clone_size"].astype(int); tot = [int((gs == s).sum()) for s in order]; parts = {}
    for lo, hi, name in SIZES:
        m = (n >= lo) & (n <= (hi or 10 ** 9))
        if m.any(): parts[name] = np.array([100 * (m & (gs == s)).sum() / t for s, t in zip(order, tot)])
    scr = L.CTX.screen; fig, ax = _fig(st); _stack(ax, st, order, parts, size_colors(st), tot)
    _finish(ax, dict(st, rotate_x=0) if scr else st, f"{NAMES[p]} clone size", "", f"% of {NAMES[p]} cells, by clone size" if scr else f"% of cells with a {NAMES[p]}", legend=True); return fig


def isotype(res, a, st):
    from .plots import _fig, _finish
    o = res.obs; d = o[o["has_bcr"].astype(bool)]; g, order = _groups(res, a, d); gs = d[g].astype(str); iso = d["bcr_isotype"].astype(str).replace("", EMPTY); names = isotypes(o); c = isotype_colors(names, st); tot = [int((gs == s).sum()) for s in order]
    parts = {class_name(k): np.array([100 * ((iso == k) & (gs == s)).sum() / t for s, t in zip(order, tot)]) for k in names}
    fig, ax = _fig(st); _stack(ax, st, order, parts, {class_name(k): v for k, v in c.items()}, tot); _finish(ax, st, "Antibody class", "", "% of cells with a BCR", legend=True); return fig


def v_genes(res, a, st):
    from .plots import _colors_for, _fig, _finish, _lw
    k = _locus(res, a); n = int(a.get("n") or 20); t = chain_rows(res.obs, k); t = t[t["v"] != ""]; o = res.obs.loc[t.index]; g, order = _groups(res, a, o); gs = o[g].astype(str).values; top = t["v"].value_counts().index[:n]
    y = {s: t["v"][gs == s].value_counts(normalize=True).reindex(top).fillna(0).values * 100 for s in order}; col = _colors_for(res, st, g, order); fig, ax = _fig(st, h=max(st["height"], .22 * len(top) + 1)); at = np.arange(len(top))[::-1]; scr = L.CTX.screen; line = scr["grid"] if scr else "#cfcfcf"
    if len(order) == 1: ax.barh(at, y[order[0]], color=col[order[0]], height=.7, label=order[0])
    else:
        m = np.array([y[s] for s in order]); ax.hlines(at, m.min(0), m.max(0), color=line, lw=_lw(st, 2.5), zorder=1); size = (22 if L.CTX.panel is None else 8) * (st["point_size"] / 5 if st["point_size"] else 1)
        for s in order: ax.scatter(y[s], at, s=size, color=col[s], label=s, zorder=2, lw=0)
    ax.set_yticks(at); ax.set_yticklabels(top); ax.set_xlim(0, max(float(v.max()) for v in y.values()) * 1.06 or 1); ax.set_ylim(-.7, len(top) - .3)
    _finish(ax, dict(st, rotate_x=0), f"{k} V genes", f"% of {k} chains", "", legend=len(order) > 1); return fig


def cdr3_length(res, a, st):
    from .plots import _colors_for, _fig, _finish, _lw
    k = _locus(res, a); t = chain_rows(res.obs, k); t = t[t["len"] > 0]; o = res.obs.loc[t.index]; g, order = _groups(res, a, o); gs = o[g].astype(str).values; col = _colors_for(res, st, g, order); fig, ax = _fig(st); lo, hi = int(t["len"].min()), int(t["len"].max()); x = np.arange(lo - 1, hi + 2)
    for s in order:
        v = t["len"].values[gs == s]; y = np.array([100 * (v == i).mean() for i in x]); ax.plot(x, y, color=col[s], lw=_lw(st, 1.6), label=f"{s} (n={len(v):,})" if st["show_n"] else s, marker="o", ms=_lw(st, 3))
        if len(order) == 1: ax.fill_between(x, y, color=col[s], alpha=.2, lw=0)
    ax.set_ylim(0); ax.xaxis.get_major_locator().set_params(integer=True); _finish(ax, dict(st, rotate_x=0), f"{k} CDR3 length", "CDR3 length (amino acids)", f"% of {k} chains", legend=len(order) > 1 or st["show_n"]); return fig


def shared(res, a):
    """(samples, matrix): how many clones two samples have in common, found by the same CDR3 DNA in all chains of a cell."""
    from .plots import _order
    p = _receptor(res, a); o = res.obs; d = o[o[f"has_{p}"].astype(bool)]; order = [s for s in _order(o["sample_id"]) if (d["sample_id"].astype(str) == s).any()]
    key = d[f"{p}_chains"].astype(str) + ":" + d[f"{p}_cdr3_nt"].astype(str); key = key[d[f"{p}_chains"].astype(str).str.contains(";")]      # one chain alone is too little to call two cells one clone
    sets = [set(key[d.loc[key.index, "sample_id"].astype(str) == s]) for s in order]; return p, order, np.array([[len(x & y) for y in sets] for x in sets])


def shared_clones(res, a, st):
    from matplotlib.colors import LinearSegmentedColormap
    from .plots import _fig, _finish, palette
    p, order, m = shared(res, a)
    if len(order) < 2: raise ValueError(f"Shared clones need at least two samples with a {NAMES[p]}.")
    fig, ax = _fig(st); scr = L.CTX.screen; back = scr["bg"] if scr else "#ffffff"; c = palette(st["palette"], 1, st["look"])[0]; off = m.astype(float); np.fill_diagonal(off, np.nan); top = max(float(np.nanmax(off)), 1); n = len(order)
    cm = LinearSegmentedColormap.from_list("one", [_mix(c, back, .92), c], N=256).with_extremes(bad=_mix(scr["fg"] if scr else "#000000", back, .9)); ax.imshow(off, cmap=cm, vmin=0, vmax=top, aspect="auto"); fs = max(4, float(st["font_size"]) * (.9 if n <= 8 else .7))
    for i in range(n):
        for j in range(n): ax.text(j, i, f"{m[i, j]:,}", ha="center", va="center", fontsize=fs, color=scr["fg"] if scr else "black")
    ax.set_xticks(range(n)); ax.set_xticklabels(order); ax.set_yticks(range(n)); ax.set_yticklabels(order); ax.grid(False); ax.tick_params(length=0)
    _finish(ax, st, f"Shared {NAMES[p]} clones", "", ""); [s.set_visible(False) for s in ax.spines.values()]; L.frame(ax, st["frame"]); return fig


KINDS = {
    "vdj_cells": dict(label="Cells with BCR or TCR", make=receptor_cells, args=[("groupby", "Group by", "group")], needs="vdj"),
    "clone_size": dict(label="Clone size", make=clone_size, args=[("chain", "Receptor", "receptor"), ("groupby", "Group by", "group")], needs="vdj"),
    "isotype": dict(label="Antibody class", make=isotype, args=[("groupby", "Group by", "group")], needs="bcr"),
    "v_genes": dict(label="V genes", make=v_genes, args=[("locus", "Chain", "locus"), ("groupby", "Group by", "group"), ("n", "Number of genes", "int")], needs="vdj"),
    "cdr3_length": dict(label="CDR3 length", make=cdr3_length, args=[("locus", "Chain", "locus"), ("groupby", "Group by", "group")], needs="vdj"),
    "shared_clones": dict(label="Shared clones", make=shared_clones, args=[("chain", "Receptor", "receptor")], needs="shared"),
}


def title(res_or_none, kind, a):
    c = NAMES.get(a.get("chain") or "", ""); k = a.get("locus") or ""; k = "" if k == "auto" else k
    return {"vdj_cells": "Cells with a BCR or TCR", "clone_size": f"{c} clone size".strip(), "isotype": "Antibody class", "v_genes": f"{k} V genes".strip(), "cdr3_length": f"{k} CDR3 length".strip(), "shared_clones": f"Shared {c} clones".replace("  ", " ")}[kind].replace("clone size", "clone size" if c else "Clone size")


def caption(res, kind, a):
    if not res.has_cells or not receptors(res.obs): return ""
    o = res.obs; by = str(a.get("groupby") or "sample_id").replace("_id", ""); cells = lambda p: f"{int(o[f'has_{p}'].astype(bool).sum()):,} cells with a {NAMES[p]}"
    if kind == "vdj_cells": return f"Share of cells with a BCR or TCR per {by} ({', '.join(cells(p) for p in receptors(o))})."
    if kind == "isotype": return f"Antibody class per {by}, from the constant gene of the heavy chain ({cells('bcr')})."
    if kind in ("v_genes", "cdr3_length"): k = _locus(res, a); return (f"The most used V genes of the {k} chains" if kind == "v_genes" else f"Length of the CDR3 of the {k} chains in amino acids") + f" per {by} ({len(chain_rows(o, k)):,} cells)."
    p = _receptor(res, a)
    if kind == "clone_size": return f"Cells with a {NAMES[p]} per {by}, by the size of their clone in the sample ({cells(p)})."
    return f"Number of {NAMES[p]} clones found in both samples (same CDR3 DNA sequence in all chains of a cell); the diagonal shows all clones with at least two chains."
