from __future__ import annotations
from pathlib import Path
import anndata as ad
from .common import read_table_dir, pick, read_mtx


def read_starsolo(path, feature: str = "Gene", which: str = "filtered", velocyto: bool = True) -> ad.AnnData:
    """path = Solo.out (or its parent). Adds spliced/unspliced/ambiguous layers from Solo.out/Velocyto if present."""
    p = Path(path).expanduser()
    if (p / "Solo.out").exists():
        p = p / "Solo.out"
    d = p / feature / which
    if not d.exists():
        raise FileNotFoundError(f"{d} not found (expected STARsolo Solo.out/{feature}/{which})")
    a = read_table_dir(d)
    vd = p / "Velocyto" / which
    if velocyto and vd.exists():
        bc_idx = {b: i for i, b in enumerate(ad.AnnData(obs=a.obs).obs_names)}
        for nm in ("spliced", "unspliced", "ambiguous"):
            f = pick(vd, nm + ".mtx")
            if f is None:
                continue
            M = read_mtx(f).T.tocsr()
            vb = read_table_dir_barcodes(vd)
            fv = read_table_dir_features(vd)
            if M.shape[0] == a.n_obs and M.shape[1] == a.n_vars and vb == list(a.obs_names) and fv == list(a.var["gene_ids"]):
                a.layers[nm] = M.astype("float32")
            else:  # align by barcode/gene id
                import numpy as np, scipy.sparse as sp
                ri = {b: i for i, b in enumerate(vb)}; ci = {g: i for i, g in enumerate(fv)}
                rows = [ri.get(b, -1) for b in a.obs_names]; cols = [ci.get(g, -1) for g in a.var["gene_ids"]]
                dense_idx = (np.array(rows) >= 0)
                out = sp.lil_matrix((a.n_obs, a.n_vars), dtype="float32")
                sub = M[[r for r in rows if r >= 0]][:, [c for c in cols if c >= 0]]
                ok_c = [i for i, c in enumerate(cols) if c >= 0]
                tmp = sub.tocoo()
                rr = np.array([i for i, r in enumerate(rows) if r >= 0])[tmp.row]; cc = np.array(ok_c)[tmp.col]
                a.layers[nm] = sp.csr_matrix((tmp.data, (rr, cc)), shape=(a.n_obs, a.n_vars), dtype="float32")
    a.uns["source"] = {"type": "starsolo", "path": str(d)}
    return a


def read_table_dir_barcodes(d):
    from .common import read_lines
    return [l.split("\t")[0] for l in read_lines(pick(d, "barcodes.tsv"))]


def read_table_dir_features(d):
    from .common import read_lines
    return [l.split("\t")[0] for l in read_lines(pick(d, "features.tsv", "genes.tsv"))]
