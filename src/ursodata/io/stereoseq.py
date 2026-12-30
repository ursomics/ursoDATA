"""STOmics Stereo-seq (SAW output): cells or square bins -> AnnData with positions in µm.

Files, for a chip SN, in the run folder, outs/ or feature_expression/ (or loose in one folder):
  SN.adjusted.cellbin.gef, SN.cellbin.gef   one row per cell, with its outline (HDF5)
  SN.tissue.gef                             square bins under the tissue, in several sizes (HDF5)
  SN.cellbin.gem.gz, SN.tissue.gem.gz       the same as text: one line per gene and spot
Coordinates count spots of 0.5 µm: bin 50 is 25 µm. ursoDATA names bins by their size in µm.
"""
from __future__ import annotations
import re
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp
import anndata as ad
from .common import make_unique

SIZES = (10, 25, 50, 100)          # µm = bin 20, 50, 100 and 200, the sizes SAW makes that hold enough counts
SUB = ("", "outs", "feature_expression", "outs/feature_expression", "04.tissuecut", "041.cellcut", "05.cellcut", "outs/04.tissuecut", "outs/041.cellcut")
OTHER = (".protein.", "microorganism", ".rmbg.")      # Stereo-CITE proteins and microbes are other tables
STEP = 20_000_000


def _kind(name: str) -> str:
    n = name.lower()
    if not re.search(r"\.(gef|gem|gem\.gz)$", n) or any(k in n for k in OTHER): return ""
    return ("cells" if "cellbin" in n else "raw" if ".raw." in n else "bins") + ("_gef" if n.endswith(".gef") else "_gem")


def chips(path) -> dict:
    """{chip or sample name: {"cells": file, "bins": file}} of a folder. For one file: the files with the same name next to it."""
    p = Path(str(path)).expanduser(); only = p.name.split(".")[0] if p.is_file() and _kind(p.name) else None; out = {}
    if p.is_file() and not only: return {}
    base = p.parent if only else p
    for s in ("",) if only else SUB:
        d = base / s
        if not d.is_dir(): continue
        for f in sorted(d.iterdir()):
            k = _kind(f.name)
            if not k or f.name.startswith("."): continue
            what, how = k.split("_"); sn = f.name.split(".")[0]
            if only and sn != only: continue
            # best first: the chosen file, GEF before text; for cells the adjusted outlines, for bins the tissue area before the whole chip
            rank = (bool(only) and f != p, what == "raw", how != "gef", "adjusted" not in f.name.lower() if what == "cells" else ".tissue." not in f.name.lower()); key = "cells" if what == "cells" else "bins"
            if key not in out.setdefault(sn, {}) or rank < out[sn][key][0]: out[sn][key] = (rank, f)
    return {sn: {k: v[1] for k, v in g.items()} for sn, g in out.items()}


def files(path) -> dict:
    """The files of one sample. A folder with several chips is several samples."""
    c = chips(path)
    if len(c) > 1: raise ValueError(f"{path} holds {len(c)} Stereo-seq samples ({', '.join(list(c)[:4])}). Choose the .gef or .gem.gz file of one.")
    return next(iter(c.values()), {})


def is_stereoseq(path) -> bool: return bool(chips(path)) if str(path or "").strip() else False


def choices(path) -> list:
    """What can be read: "cells" and the bin sizes in µm."""
    c = list(chips(path).values()); return ["cells"] * any("cells" in x for x in c) + [str(x) for x in SIZES] * any("bins" in x for x in c)


def default(have) -> str: return "cells" if "cells" in have else "25"


def _text(v): return np.array([x.decode("utf-8", "replace") if isinstance(x, bytes) else str(x) for x in np.asarray(v).tolist()], dtype=object)


def _genes(t):
    """(IDs, names) of a gene table. Older files have only one of the two."""
    n = t.dtype.names; ids = _text(t[next(x for x in ("geneID", "gene", "geneName") if x in n)]); names = _text(t["geneName"]) if "geneName" in n else ids
    return np.where(ids == "", names, ids), np.where(names == "", ids, names)


def _um(attrs) -> float:
    """Size of one spot in µm."""
    r = float(np.ravel(attrs.get("resolution", 0))[0] or 0); return r / 1000 if r > 0 else .5


def head(path, want=60):
    """The genes and the first cells of a cellbin.gef, for the preview."""
    import h5py
    with h5py.File(path, "r") as f:
        g = f["cellBin"]; nc = int(g["cell"].shape[0]); k = min(nc, want); c = g["cell"][:k]; n = c["geneCount"].astype(np.int64); a = int(c["offset"][0]); x = g["cellExp"][a:a + int(n.sum())]; names = list(_genes(g["gene"][:])[1])
        return nc, len(names), names, x["geneID"].astype(np.int64), np.repeat(np.arange(k), n), x["count"].astype(float), k


def _object(X, names, ids, genes, xy, obs, uns):
    """Cells or bins with counts, without empty ones."""
    keep = np.asarray(X.sum(1)).ravel() > 0
    a = ad.AnnData(X=X[keep], obs=pd.DataFrame(obs, index=pd.Index(np.asarray(names, dtype=object)))[keep], var=pd.DataFrame({"gene_ids": ids}, index=make_unique(genes)))
    a.obsm["spatial"] = np.asarray(xy, float)[keep]; a.uns.update(uns); return a


def _cells_gef(f):
    import h5py
    with h5py.File(f, "r") as h:
        g = h["cellBin"]; um = _um(h.attrs); c = g["cell"][:]; ids, genes = _genes(g["gene"][:]); n = c["geneCount"].astype(np.int64); off = c["offset"].astype(np.int64); m = int(g["cellExp"].shape[0]); start = np.r_[0, np.cumsum(n)]
        if not (np.array_equal(off, start[:-1]) and start[-1] == m):      # rows of the cells in another order, or with gaps
            order = np.argsort(off, kind="stable"); ends = off[order] + n[order]
            if len(off) and (ends[-1] > m or (ends[:-1] > off[order][1:]).any()): raise ValueError(f"{f.name}: the cell table and the counts do not match")
        else: order = None
        j, x = np.empty(m, np.int32), np.empty(m, np.float32)
        for a in range(0, m, STEP): t = g["cellExp"][a:a + STEP]; j[a:a + STEP] = t["geneID"]; x[a:a + STEP] = t["count"]
        if order is not None: take = np.repeat(off - start[:-1], n) + np.arange(start[-1]); j, x = j[take], x[take]
        X = sp.csr_matrix((x, j, start), shape=(len(c), len(ids))); X.sum_duplicates()
        xy = np.c_[c["x"], c["y"]].astype(float); names = c["id"].astype(str) if "id" in c.dtype.names else np.arange(len(c)).astype(str); obs = {"cell_id": names.astype(object)}
        if "area" in c.dtype.names: obs["cell_area"] = c["area"] * um * um
        if "dnbCount" in c.dtype.names: obs["spots"] = c["dnbCount"].astype(np.int64)
        if "clusterID" in c.dtype.names and len(np.unique(c["clusterID"])) > 1: lv = np.unique(c["clusterID"]); obs["cluster"] = pd.Categorical(c["clusterID"].astype(str), [str(v) for v in lv])
        lines = None
        if "cellBorder" in g and len(c):
            b = g["cellBorder"][:].reshape(len(c), -1, 2).astype(np.int32); ok = (np.abs(b) < 32767).all(2); ok &= (ok.sum(1) > 2)[:, None] & (X.getnnz(1) > 0)[:, None]; who = np.repeat(np.arange(len(c)), ok.sum(1)); q = (b[ok] + np.c_[c["x"], c["y"]].astype(np.int64)[who]) * um
            lines = pd.DataFrame({"cell": names.astype(object)[who], "x": q[:, 0].astype(np.float32), "y": q[:, 1].astype(np.float32)})
        a = _object(X, names, ids, genes, xy * um, obs, {})
        if lines is not None and len(lines): a.uns["outlines"] = lines
        return a


class _Sum:
    """Adds up counts that come in pieces: (row key, gene, count)."""
    def __init__(self): self.keys, self.parts = [], []
    def add(self, key, gene, n):
        k, i = np.unique(key, return_inverse=True); m = sp.coo_matrix((np.asarray(n, np.float32), (i.ravel(), gene))).tocsr(); m.sum_duplicates(); self.keys.append(k); self.parts.append(m)
    def done(self, ng):
        keys = np.unique(np.concatenate(self.keys)) if self.keys else np.zeros(0, np.int64); X = sp.csr_matrix((len(keys), ng), dtype=np.float32)
        for k, m in zip(self.keys, self.parts):
            m = m.tocoo(); X = X + sp.csr_matrix((m.data, (np.searchsorted(keys, k)[m.row], m.col)), shape=X.shape)
        return keys, X


def _pack(x, y): return (np.asarray(x, np.int64) << 32) | np.asarray(y, np.int64)


def _bins(keys, X, ids, genes, size, um):
    """Bins from their packed positions (in bins)."""
    i, j = keys >> 32, keys & 0xFFFFFFFF; w = size * um; return _object(X, [f"{a}_{b}" for a, b in zip((i * size).tolist(), (j * size).tolist())], ids, genes, np.c_[(i + .5) * w, (j + .5) * w], {}, {})


def _bins_gef(f, um_size):
    import h5py
    with h5py.File(f, "r") as h:
        g = h["geneExp"]; have = sorted(int(k[3:]) for k in g if re.match(r"bin\d+$", k)); one = _um(g[f"bin{have[0]}"]["expression"].attrs) if have else .5; size = int(round(um_size / one))
        use = max((b for b in have if size % b == 0), default=None)
        if use is None: raise ValueError(f"{f.name} cannot give {um_size} µm bins. It has bin {', '.join(map(str, have))}.")
        t = g[f"bin{use}"]; genes = t["gene"][:]; ids, names = _genes(genes); off, n = genes["offset"].astype(np.int64), genes["count"].astype(np.int64); E = t["expression"]; m = int(E.shape[0]); order = np.argsort(off, kind="stable"); s = _Sum()
        for a in range(0, m, STEP):
            e = E[a:a + STEP]; r = np.arange(a, a + len(e)); q = order[np.searchsorted(off[order], r, "right") - 1]; ok = r < off[q] + n[q]
            s.add(_pack(e["x"][ok] // size, e["y"][ok] // size), q[ok], e["count"][ok])
    return _bins(*s.done(len(ids)), ids, names, size, one)


def _gem(f):
    """The lines of a .gem file in pieces, with the same column names for every version."""
    import gzip
    with (gzip.open if f.name.endswith(".gz") else open)(f, "rt") as h:
        skip = 0; line = h.readline()
        while line.startswith("#"): skip += 1; line = h.readline()
    known = {"geneid": "id", "gene": "id", "genename": "name", "x": "x", "y": "y", "midcount": "n", "midcounts": "n", "umicount": "n", "cellid": "cell", "cell": "cell", "label": "cell"}
    cols = [known.get(c.strip().strip('"').lower(), "") for c in line.rstrip("\r\n").split("\t")]; at = {c: i for i, c in enumerate(cols) if c}
    if not {"x", "y", "n"} <= set(at) or not {"id", "name"} & set(at): raise ValueError(f"{f.name} is not a Stereo-seq GEM file: its columns are {line.strip()[:120]}")
    kinds = {i: "string" if c in ("id", "name") else "float64" if c == "cell" else "int64" for c, i in at.items()}
    for t in pd.read_csv(f, sep="\t", skiprows=skip + 1, header=None, usecols=list(kinds), dtype=kinds, chunksize=5_000_000, na_filter="cell" in at, keep_default_na=False, na_values={at["cell"]: ["", "NA", "nan"]} if "cell" in at else None): yield t.rename(columns={i: c for c, i in at.items()})


def _read_gem(f, um_size=None):
    """Cells (um_size None) or bins from the text format."""
    um = .5; size = None if um_size is None else int(round(um_size / um)); code, names = {}, []; s = _Sum(); spots = []
    for t in _gem(f):
        if um_size is None:
            if "cell" not in t: raise ValueError(f"{f.name} has no CellID column")
            t = t[t["cell"].fillna(0) > 0]
        i, u = pd.factorize(t["id"] if "id" in t else t["name"]); new = [k for k in u if k not in code]
        if new:
            nm = dict(zip(t["id"], t["name"])) if {"id", "name"} <= set(t) else {}
            for k in new: code[k] = len(names); names.append(str(nm.get(k) or k))
        gene = np.array([code[k] for k in u], np.int64)[i] if len(u) else np.zeros(0, np.int64); x, y = t["x"].to_numpy(), t["y"].to_numpy()
        if size: s.add(_pack(x // size, y // size), gene, t["n"].to_numpy())
        else:
            c = t["cell"].to_numpy(np.int64); s.add(c, gene, t["n"].to_numpy()); spots.append(pd.DataFrame({"c": c, "x": x, "y": y}).drop_duplicates())
    ids = [str(k) for k in code]
    if not ids: raise ValueError(f"{f.name} has no {'cells' if size is None else 'counts'}")
    keys, X = s.done(len(ids))
    if size: return _bins(keys, X, ids, names, size, um)
    q = pd.concat(spots, ignore_index=True).drop_duplicates().groupby("c"); xy = q[["x", "y"]].mean().loc[keys].to_numpy() * um      # no outlines in this format: the center of the spots of a cell
    return _object(X, keys.astype(str), ids, names, xy, {"cell_id": keys.astype(str).astype(object), "spots": q.size().loc[keys].to_numpy()}, {})


def read_stereoseq(path, what=None, library_id=None) -> ad.AnnData:
    """path = SAW output folder or a .gef / .gem.gz file. what = "cells" or a bin size in µm; without one, cells when there are any, else 25 µm."""
    from .spatial import _hd
    g = files(path); have = choices(path); w = _hd(what)
    if not g: raise FileNotFoundError(f"No Stereo-seq files (.cellbin.gef, .tissue.gef, .cellbin.gem.gz or .tissue.gem.gz) in {path}")
    w = w or default(have)
    if ("cells" if w == "cells" else "bins") not in g:
        raise FileNotFoundError(f"{'Cells' if w == 'cells' else f'{w} µm bins'} are not in {path}. This folder has: {', '.join('cells' if x == 'cells' else f'{x} µm' for x in have)}." + (" Cells need a .cellbin.gef file, which SAW makes from a microscope image." if w == "cells" else " Bins need a .tissue.gef file."))
    f = g["cells" if w == "cells" else "bins"]; gef = f.name.lower().endswith(".gef")
    a = (_cells_gef(f) if gef else _read_gem(f)) if w == "cells" else (_bins_gef(f, int(w)) if gef else _read_gem(f, int(w)))
    size = 0 if w == "cells" else int(w); lib = library_id or f.name.split(".")[0]
    a.uns["spatial"] = {lib: {"images": {}, "scalefactors": dict({"microns_per_pixel": 1.0}, **({"spot_diameter_fullres": float(size)} if size else {})), "metadata": {"hd_bin_um": size, "kind": "bins" if size else "cells"}}}
    a.uns["source"] = {"type": "stereoseq", "path": str(Path(str(path))), "file": f.name, "chip": f.name.split(".")[0], "hd_bin": w, "coord_unit": "um"}
    return a
