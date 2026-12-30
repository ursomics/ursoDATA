"""A quick look at count matrices before a run: how many cells and genes, and a few cells to draw (the Options page).
Reads only the start of each file, so it is fast on big samples; anything it can't read is simply left out."""
from __future__ import annotations
import gzip
from pathlib import Path

import numpy as np

# well-known blood genes, used when the data holds them; otherwise the genes that differ most between the cells
SETS = [("T cells", ["CD3D", "CD3E", "CD3G", "IL7R", "LTB", "TRAC", "CD2", "CD27"]), ("NK cells", ["NKG7", "GNLY", "KLRD1", "PRF1", "GZMB"]),
        ("B cells", ["CD79A", "CD79B", "MS4A1", "CD74", "HLA-DRA"]), ("Monocytes", ["LYZ", "S100A9", "S100A8", "FCN1", "VCAN", "CD14", "CTSS", "CST3", "FCGR3A", "MS4A7"])]


def find(path, source="", hd=None):
    """The matrix file (.h5 or matrix.mtx) of one sample, or None."""
    p = Path(str(path)).expanduser()
    if source == "stereoseq":      # only the cells can be read quickly
        from .io.stereoseq import files
        f = files(p).get("cells"); return f if f and f.name.endswith(".gef") and hd in (None, "", "cells") else None
    if p.is_file(): return p if p.name.endswith((".h5", ".mtx", ".mtx.gz")) else None
    if source == "spaceranger" and hd:
        from .io.spatial import locate_spatial
        try: f = locate_spatial(p, hd)[0]
        except (FileNotFoundError, ValueError): return None
        return f if f.is_file() else None
    if source in ("cellranger", "spaceranger"):
        from .io.cellranger import find_cellranger_matrix
        try: f = find_cellranger_matrix(p)
        except FileNotFoundError: return None
        return f if f.is_file() else next((f / n for n in ("matrix.mtx.gz", "matrix.mtx") if (f / n).exists()), None)
    if source == "xenium":
        return next((f for f in (p / "cell_feature_matrix.h5", p / "outs" / "cell_feature_matrix.h5", *(d / "cell_feature_matrix" / n for d in (p, p / "outs") for n in ("matrix.mtx.gz", "matrix.mtx"))) if f.is_file()), None)
    if source == "atera":
        from .io.atera import MATRIX, find_atera_dir
        d = find_atera_dir(p); return d / MATRIX if d else None
    if source == "starsolo":
        for n in ("matrix.mtx", "matrix.mtx.gz"):
            f = next(iter(sorted(p.glob(f"**/Gene*/filtered/{n}"))), None)
            if f: return f
    return None


def _atera(f, want):
    from .io.atera import head
    return head(f, want)


def _gef(f, want):
    from .io.stereoseq import head
    return head(f, want)


def _h5(f, want):
    import h5py
    with h5py.File(f, "r") as h:
        g = h["matrix"]; ng, nc = map(int, g["shape"][:]); names = [x.decode() for x in g["features/name"][:]]
        kinds = [x.decode() for x in g["features/feature_type"][:]] if "feature_type" in g["features"] else []
        k = min(nc, want); ptr = g["indptr"][:k + 1].astype(np.int64); return _genes(kinds, nc, ng, names, g["indices"][:ptr[-1]], np.repeat(np.arange(k), np.diff(ptr)), g["data"][:ptr[-1]], k)


def _genes(kinds, nc, ng, names, gi, ci, xs, k):
    """Without the ATAC peaks and antibodies, which come after the genes in 10x files."""
    n = kinds.index(next((x for x in kinds if x != "Gene Expression"), None)) if set(kinds) - {"Gene Expression"} else ng
    if not n or n == ng: return nc, ng, names, gi, ci, xs, k
    ok = gi < n; return nc, n, names[:n], gi[ok], ci[ok], xs[ok], k


def _mtx(f, want, max_lines=600_000):
    op = gzip.open if f.name.endswith(".gz") else open; gi, ci, xs = [], [], []
    with op(f, "rt") as h:
        ln = h.readline()
        while ln.startswith("%"): ln = h.readline()
        ng, nc, _ = map(int, ln.split()[:3])
        for i, ln in enumerate(h):
            a, b, x = ln.split()[:3]; b = int(b)
            if b > want or i > max_lines: break
            gi.append(int(a) - 1); ci.append(b - 1); xs.append(float(x))
    names, kinds = [], []
    for n in ("features.tsv.gz", "features.tsv", "genes.tsv", "genes.tsv.gz"):
        t = f.parent / n
        if t.exists():
            with (gzip.open if n.endswith(".gz") else open)(t, "rt") as h: t = [x.rstrip("\n").split("\t") for x in h]
            names = [(x + [""])[1] or x[0] for x in t]; kinds = [x[2] if len(x) > 2 else "Gene Expression" for x in t]
            break
    return _genes(kinds, nc, ng, names or [str(i) for i in range(ng)], np.array(gi, int), np.array(ci, int), np.array(xs), min(nc, want))


def peek(rows, source="cellranger", cells=12, genes=28, read=60):
    """{sample_id: dict(cells=, genes=, image=cells × genes in 0..1)}, "sets": [(name, first, last)] of the genes drawn."""
    raw, out = {}, {}
    for r in rows:
        f = find(r.get("path") or "", source, r.get("hd_bin_um"))
        if not f: continue
        try: raw[str(r.get("sample_id"))] = (_h5 if f.name.endswith(".h5") else _gef if f.name.endswith(".gef") else _atera if f.name.endswith(".zarr.zip") else _mtx)(f, read)
        except Exception: continue
    if not raw: return dict(samples={}, sets=[])
    common = None
    for v in raw.values(): common = set(v[2]) if common is None else common & set(v[2])
    pick, sets = [], []
    for name, gs in SETS:
        k = [next((x for x in (g, g.capitalize()) if x in common), None) for g in gs]; k = [x for x in k if x]
        if k: sets.append((name, len(pick), len(pick) + len(k))); pick += k
    if len(pick) < 12:      # another tissue or species: the genes that vary most between the first cells
        sets, score = [], {}
        for nc, ng, names, gi, ci, x, k in raw.values():
            s = np.zeros(ng); q = np.zeros(ng); np.add.at(s, gi, np.log1p(x)); np.add.at(q, gi, np.log1p(x) ** 2); v = q / k - (s / k) ** 2
            for j in np.argsort(-v)[:200]: score[names[j]] = score.get(names[j], 0) + v[j]
        pick = [g for g in sorted(score, key=score.get, reverse=True) if g in common][:genes]
    for sid, (nc, ng, names, gi, ci, x, k) in raw.items():
        ix = {}
        for j, n in enumerate(names): ix.setdefault(n, j)
        M = np.zeros((k, len(pick))); col = {ix[g]: c for c, g in enumerate(pick)}; tot = np.bincount(ci, x, k)
        for a, b, v in zip(gi, ci, x):
            if a in col: M[b, col[a]] = v
        M = np.log1p(M / np.maximum(tot, 1)[:, None] * 1e4); keep = np.argsort(-(M > 0).sum(1), kind="stable")[:max(cells, k // 2)]; keep = np.sort(keep)[:cells]
        out[sid] = dict(cells=nc, genes=ng, image=np.clip(M[keep] / 5.5, 0, 1))
    return dict(samples=out, sets=sets, genes=pick)
