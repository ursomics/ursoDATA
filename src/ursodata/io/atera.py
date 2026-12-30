"""10x Atera (Atera Onboard Analysis 1.0 and later).

The output folder holds zipped Zarr files:
  experiment.spatial            facts about the run (JSON)
  cell_feature_matrix.zarr.zip  cells x features as an AnnData Zarr: counts, centers in µm, clusters, cell types (Azimuth)
  cells.zarr.zip                outlines of cells and nuclei in µm
Whole slides have hundreds of thousands of cells and over a billion counts, so the matrix is read piece by piece.
"""
from __future__ import annotations
import json, warnings
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp
import anndata as ad
from .common import make_unique

MATRIX, CELLS, INFO = "cell_feature_matrix.zarr.zip", "cells.zarr.zip", "experiment.spatial"
KEEP = {"Negative Control Probe": "Negative_Control_Probe", "Genomic Control": "Genomic_Control"}      # extra assays; of the thousands of empty codewords only the sum is kept
STEP = 20_000_000


def find_atera_dir(path) -> Path | None:
    """The folder with the files of an Atera run. Xenium folders hold a file with the same name, but also experiment.xenium."""
    p = Path(str(path)).expanduser(); p = p.parent if p.is_file() else p
    for d in (p, p / "outs"):
        if (d / MATRIX).is_file() and not (d / "experiment.xenium").exists() and ((d / INFO).is_file() or not (d / "cell_feature_matrix.h5").exists()): return d
    return None


def is_atera(path) -> bool: return find_atera_dir(path) is not None


def info(path) -> dict:
    try: return json.loads((find_atera_dir(path) / INFO).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError): return {}


class _Zip:
    """An open .zarr.zip file."""
    def __init__(self, f): self.f = f
    def __enter__(self):
        import zarr
        from zarr.storage import ZipStore
        self.s = ZipStore(str(self.f), mode="r"); return zarr.open_group(self.s, mode="r")
    def __exit__(self, *a): self.s.close()


def _words(v): return np.array([str(x) for x in np.asarray(v).tolist()], dtype=object)


def _column(g, name):
    """One column of an obs or var table: numbers, words, or categories."""
    x = g[name]
    if hasattr(x, "shape"):
        v = np.asarray(x[:]); return v if v.dtype.kind in "biuf" else _words(v)
    return pd.Categorical.from_codes(np.asarray(x["codes"][:]), pd.Index(_words(x["categories"][:]), dtype=object))


def _ids(a):
    """Cell IDs of cells.zarr (two numbers) in the form the matrix has (one number)."""
    a = np.asarray(a); return a if a.ndim == 1 else a[:, 0].astype(np.int64) + (a[:, 1].astype(np.int64) << 32)


def head(path, want=60):
    """The genes and the first cells, for the preview: (cells, genes, names, gene index, cell index, counts, cells read)."""
    with _Zip(find_atera_dir(path) / MATRIX) as g:
        ptr = g["X"]["indptr"]; nc = int(ptr.shape[0]) - 1; k = min(nc, want); ptr = np.asarray(ptr[:k + 1]); gene = np.flatnonzero(np.asarray(_column(g["var"], "feature_type")).astype(str) == "Gene Expression")
        at = np.full(int(g["var"]["feature_name"].shape[0]), -1); at[gene] = np.arange(len(gene)); gi = at[np.asarray(g["X"]["indices"][:int(ptr[-1])])]; ci = np.repeat(np.arange(k), np.diff(ptr)); x = np.asarray(g["X"]["data"][:int(ptr[-1])], float); ok = gi >= 0
        return nc, len(gene), list(_column(g["var"], "feature_name")[gene]), gi[ok], ci[ok], x[ok], k


def _matrix(X, kind, n):
    """Counts of the genes (sparse), of the control probes in KEEP, and the sum of every kind per cell."""
    ptr = np.asarray(X["indptr"][:]).astype(np.int64); data, ix = X["data"], X["indices"]; nc, nnz = len(ptr) - 1, int(ptr[-1])
    kinds = list(dict.fromkeys(kind)); gene = kind == "Gene Expression"; ng = int(gene.sum()); code = np.array([kinds.index(k) for k in kind], np.int16); at = np.zeros(n, np.int32)
    for k in kinds: at[kind == k] = np.arange((kind == k).sum())
    counts = np.empty(nnz, np.float32); cols = np.empty(nnz, np.int32); per = np.zeros(nc, np.int64); used = 0; rest = {k: [] for k in kinds if k in KEEP}; sums = {k: np.zeros(nc) for k in kinds if k != "Gene Expression"}
    for a in range(0, nnz, STEP):
        b = min(nnz, a + STEP); x = np.asarray(data[a:b]).astype(np.float32); j = np.asarray(ix[a:b]); r0, r1 = np.searchsorted(ptr, a, "right") - 1, np.searchsorted(ptr, b, "left")
        r = np.repeat(np.arange(r0, r1), np.diff(np.clip(ptr[r0:r1 + 1], a, b))); ok = gene[j]; m = int(ok.sum())
        counts[used:used + m] = x[ok]; cols[used:used + m] = at[j[ok]]; used += m; per += np.bincount(r[ok], minlength=nc)
        if m < len(j):
            j, r, x = j[~ok], r[~ok], x[~ok]
            for c in np.unique(code[j]):
                k = kinds[c]; q = code[j] == c; sums[k] += np.bincount(r[q], x[q], nc)
                if k in rest: rest[k].append((x[q], r[q], at[j[q]]))
    G = sp.csr_matrix((counts[:used], cols[:used], np.r_[0, np.cumsum(per)]), shape=(nc, ng)); G.sort_indices()
    other = {}
    for k, v in rest.items():
        M = np.zeros((nc, int((kind == k).sum())), np.float32)
        for x, r, c in v: M[r, c] = x
        other[k] = M
    return G, other, sums


def read_atera(path) -> ad.AnnData:
    """path = Atera output folder. Cells are named by their barcode; the cell number that Seurat uses is in obs['cell_id']."""
    d = find_atera_dir(path)
    if d is None: raise FileNotFoundError(f"No {MATRIX} in {path} (is this an Atera output folder?)")
    with warnings.catch_warnings(), _Zip(d / MATRIX) as g:
        warnings.simplefilter("ignore"); o, v = g["obs"], g["var"]
        kind = np.asarray(_column(v, "feature_type")).astype(str); names, ids = _column(v, "feature_name"), _column(v, "feature_id"); gene = kind == "Gene Expression"
        G, other, sums = _matrix(g["X"], kind, len(kind)); cell = np.asarray(o["cell_id"][:]); cell = _ids(cell)
        obs = pd.DataFrame(index=pd.Index(_column(o, "barcode") if "barcode" in o else cell.astype(str).astype(object))); obs["cell_id"] = cell.astype(str).astype(object)
        for c in ("transcript_counts", "control_probe_counts", "control_codeword_counts", "total_counts", "cell_area", "nucleus_area"):
            if c in o: obs[c] = _column(o, c)
        for k, c in (("Genomic Control", "genomic_control_counts"), ("Unassigned Codeword", "unassigned_codeword_counts"), ("Deprecated Codeword", "deprecated_codeword_counts")):
            if k in sums and c not in obs: obs[c] = sums[k].astype(np.int64)
        lei = sorted(k for k in o.keys() if k.startswith("leiden"))
        if lei:
            c = _column(o, lei[0]); s = c.categories; num = sorted((x for x in s if x.isdigit()), key=int); obs["cluster"] = c.reorder_categories(num + [x for x in s if x not in num])
        for c in sorted(k for k in o.keys() if k.startswith("azimuth_")): obs[c] = _column(o, c)
        xy = np.c_[np.asarray(o["centroid_column"][:]), np.asarray(o["centroid_row"][:])].astype(float)
    for c in obs.columns:        # cells without a cluster or type stay marked as such, and types no cell has are dropped
        if isinstance(obs[c].dtype, pd.CategoricalDtype): obs[c] = (obs[c].cat.add_categories("none").fillna("none") if obs[c].isna().any() else obs[c]).cat.remove_unused_categories()
    a = ad.AnnData(X=G, obs=obs, var=pd.DataFrame({"gene_ids": ids[gene]}, index=make_unique(names[gene])))
    a.obsm["spatial"] = xy
    for k, M in other.items(): a.obsm["assay_" + KEEP[k]] = pd.DataFrame(M, index=a.obs_names, columns=make_unique(names[kind == k]))
    if (d / CELLS).is_file(): _cells(a, d / CELLS, cell)
    x = info(d); a.uns["source"] = {"type": "atera", "path": str(d), "pixel_size_um": float(x.get("pixel_size", 0) or 0), "coord_unit": "um"}
    return a


def _cells(a, f, cell):
    """Outlines (µm), nuclei per cell and how each cell was found."""
    with warnings.catch_warnings(), _Zip(f) as g:
        warnings.simplefilter("ignore"); row = pd.Series(np.arange(len(cell)), index=cell); at = row.reindex(_ids(g["cell_id"][:])).to_numpy()      # row of the matrix for every cell of this file
        cs = g["cell_summary"]; cn = list(cs.attrs.get("column_names", [])); ok = ~np.isnan(at)
        if "nucleus_count" in cn: n = np.zeros(a.n_obs, np.int64); n[at[ok].astype(int)] = np.asarray(cs[:, cn.index("nucleus_count")])[ok]; a.obs["nucleus_count"] = n
        if "polygon_sets" not in g: return
        sets = list(g.attrs.get("polygon_set_names", [])) or ["nucleus", "cell"]; k = str(sets.index("cell") if "cell" in sets else 1)
        if k not in g["polygon_sets"]: return
        p = g["polygon_sets"][k]; i = at[np.asarray(p["cell_index"][:]).astype(np.int64)]; n = np.asarray(p["num_vertices"][:]).astype(np.int64); how = list(g.attrs.get("segmentation_methods", [])); has = ~np.isnan(i)
        if how and "method" in p:
            m = np.full(a.n_obs, -1); m[i[has].astype(int)] = np.asarray(p["method"][:]).astype(int)[has]; a.obs["segmentation_method"] = pd.Categorical([how[x] if 0 <= x < len(how) else "none" for x in m])
        r = np.flatnonzero(has & (n > 2)); V = np.asarray(p["vertices"][:], np.float32)[r]; n = n[r]; V = V.reshape(len(r), -1, 2); q = np.arange(V.shape[1])[None, :] < n[:, None]
        if len(r): a.uns["outlines"] = pd.DataFrame({"cell": np.repeat(a.obs_names.to_numpy(object)[i[r].astype(int)], n), "x": V[..., 0][q], "y": V[..., 1][q]})
