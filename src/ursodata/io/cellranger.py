"""Cell Ranger (count / multi / aggr) output reader: filtered|raw matrix as folder or .h5."""
from __future__ import annotations
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp, h5py
import anndata as ad
from .common import build_adata, read_table_dir, make_unique


def find_cellranger_matrix(path, which: str = "filtered") -> Path:
    """Accepts: run dir, 'outs' dir, matrix folder, or .h5 file. Returns folder or .h5 path."""
    p = Path(path).expanduser()
    if p.is_file():
        return p
    pref = ["filtered_feature_bc_matrix", "sample_filtered_feature_bc_matrix", "filtered_gene_bc_matrices"] \
        if which == "filtered" else ["raw_feature_bc_matrix", "sample_raw_feature_bc_matrix", "raw_gene_bc_matrices"]
    if (p / "matrix.mtx").exists() or (p / "matrix.mtx.gz").exists():
        return p
    for base in (p, p / "outs", p / "count", p / "outs" / "count"):
        for name in pref:
            for ext in ("", ".h5"):
                c = base / (name + ext)
                if c.exists():
                    # prefer folder over h5; legacy v2 has a genome subfolder
                    if c.is_dir() and not ((c / "matrix.mtx").exists() or (c / "matrix.mtx.gz").exists()):
                        subs = [s for s in c.iterdir() if s.is_dir()]
                        if subs:
                            return subs[0]
                    return c
    # Cell Ranger multi: per_sample_outs/<sample>/count/...
    hits = sorted(p.glob(f"**/{pref[0]}")) + sorted(p.glob(f"**/{pref[1]}")) + sorted(p.glob(f"**/{pref[0]}.h5"))
    if hits:
        return hits[0]
    raise FileNotFoundError(f"No {which} matrix found under {p}")


def _read_h5(path) -> ad.AnnData:
    with h5py.File(path, "r") as f:
        if "matrix" in f:  # v3
            g = f["matrix"]
            data, indices, indptr = g["data"][:], g["indices"][:], g["indptr"][:]
            shape = tuple(g["shape"][:])  # genes x cells (CSC over cells)
            X = sp.csc_matrix((data, indices, indptr), shape=shape).T.tocsr()
            bcs = [b.decode() for b in g["barcodes"][:]]
            ft = g["features"]
            ids = [x.decode() for x in ft["id"][:]]
            names = [x.decode() for x in ft["name"][:]]
            types = [x.decode() for x in ft["feature_type"][:]] if "feature_type" in ft else ["Gene Expression"] * len(ids)
            genome = [x.decode() for x in ft["genome"][:]] if "genome" in ft else [""] * len(ids)
            return build_adata(X, bcs, ids, names, {"feature_types": types, "genome": genome})
        key = [k for k in f.keys()][0]  # v2: one group per genome
        g = f[key]
        X = sp.csc_matrix((g["data"][:], g["indices"][:], g["indptr"][:]), shape=tuple(g["shape"][:])).T.tocsr()
        bcs = [b.decode() for b in g["barcodes"][:]]
        ids = [x.decode() for x in g["genes"][:]]
        names = [x.decode() for x in g["gene_names"][:]]
        return build_adata(X, bcs, ids, names, {"feature_types": ["Gene Expression"] * len(ids)})


def split_feature_types(a: ad.AnnData):
    """Keep Gene Expression in X; return (adata_gex, {type: adata_other})."""
    if "feature_types" not in a.var:
        return a, {}
    ft = a.var["feature_types"].astype(str)
    gex = ft == "Gene Expression"
    if gex.all():
        return a, {}
    main = a[:, gex.values].copy()
    others = {t: a[:, (ft == t).values].copy() for t in ft.unique() if t != "Gene Expression"}
    return main, others


def attach_extra_assays(main: ad.AnnData, others: dict) -> ad.AnnData:
    """Non-gene features (ADT, CRISPR, control probes) -> dense obsm DataFrames named 'assay_<type>' (exported as extra Seurat assays)."""
    for t, o in others.items():
        X = o.X.todense() if sp.issparse(o.X) else o.X
        main.obsm["assay_" + t.replace(" ", "_")] = pd.DataFrame(np.asarray(X), index=o.obs_names, columns=list(o.var_names))
    return main


def read_cellranger(path, which: str = "filtered", log=print) -> ad.AnnData:
    m = find_cellranger_matrix(path, which)
    a = _read_h5(m) if m.is_file() else read_table_dir(m)
    main, others = split_feature_types(a)
    if not main.n_vars and "Peaks" in others: raise ValueError(f"{m} holds ATAC peaks and no genes. ursoDATA reads ATAC together with RNA (Cell Ranger ARC).")
    peaks = others.pop("Peaks", None); attach_extra_assays(main, others)
    if peaks is not None:                      # RNA and ATAC from the same nuclei (Cell Ranger ARC)
        from .arc import add_atac
        add_atac(main, peaks, m, log)
    main.uns["source"] = {"type": "cellranger", "path": str(m), "matrix": which}
    return main
