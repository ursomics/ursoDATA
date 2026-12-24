from __future__ import annotations
import gzip, os
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp
import scipy.io as sio
import anndata as ad


def _open(p):
    p = str(p)
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p, "rt")


def pick(d: Path, *names):
    """Return first existing file among names (also trying .gz)."""
    for n in names:
        for cand in (d / n, d / (n + ".gz")):
            if cand.exists():
                return cand
    return None


def read_lines(p) -> list:
    with _open(p) as f:
        return [l.rstrip("\n").rstrip("\r") for l in f if l.strip() != ""]


def read_mtx(p) -> sp.csr_matrix:
    m = sio.mmread(str(p))
    return sp.csr_matrix(m)


def make_unique(names) -> list:
    """Unique names in the same order: repeats get -1, -2, ... (like Seurat / scanpy). A suffix is skipped
    when that name already exists, so SNORD116 x2 next to a real SNORD116-1 gives SNORD116, SNORD116-2,
    SNORD116-1 and never two SNORD116-1 (duplicates there made combining samples fail)."""
    names = [str(n) for n in names]
    used, count, out = set(names), {}, []
    taken = set()
    for n in names:
        if n not in taken:
            taken.add(n); out.append(n); continue
        k = count.get(n, 0)
        while True:
            k += 1; c = f"{n}-{k}"
            if c not in taken and c not in used: break
        count[n] = k; taken.add(c); out.append(c)
    return out


def build_adata(X, obs_names, var_ids, var_names=None, extra_var=None) -> ad.AnnData:
    """X is cells x genes (sparse). var_names default to ids; duplicates made unique."""
    var_ids = [str(v) for v in var_ids]
    names = [str(v) for v in (var_names if var_names is not None else var_ids)]
    var = pd.DataFrame({"gene_ids": var_ids}, index=make_unique(names))
    if extra_var is not None:
        for k, v in extra_var.items():
            var[k] = list(v)
    obs = pd.DataFrame(index=pd.Index([str(o) for o in obs_names], name=None))
    a = ad.AnnData(X=sp.csr_matrix(X).astype(np.float32), obs=obs, var=var)
    return a


def read_table_dir(path, transpose_to_cells_rows=True) -> ad.AnnData:
    """Generic matrix.mtx + barcodes + features/genes folder (genes x cells, 10x style)."""
    d = Path(path)
    mtx = pick(d, "matrix.mtx")
    bc = pick(d, "barcodes.tsv")
    ft = pick(d, "features.tsv", "genes.tsv")
    if not (mtx and bc and ft):
        raise FileNotFoundError(f"{d}: need matrix.mtx(.gz), barcodes.tsv(.gz) and features.tsv/genes.tsv(.gz)")
    X = read_mtx(mtx).T.tocsr()
    barcodes = [l.split("\t")[0] for l in read_lines(bc)]
    f = pd.read_csv(ft, sep="\t", header=None, dtype=str)
    ids = f[0].tolist()
    names = f[1].tolist() if f.shape[1] > 1 else ids
    ftype = f[2].tolist() if f.shape[1] > 2 else ["Gene Expression"] * len(ids)
    a = build_adata(X, barcodes, ids, names, {"feature_types": ftype})
    return a
