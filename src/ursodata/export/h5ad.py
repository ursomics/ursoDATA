from __future__ import annotations
from pathlib import Path
import numpy as np, pandas as pd
import anndata as ad


def _clean(adata: ad.AnnData) -> ad.AnnData:
    a = adata
    a.obs.index = a.obs.index.astype(str); a.var.index = a.var.index.astype(str)
    a.obs.index.name = None; a.var.index.name = None
    for df in (a.obs, a.var):
        for c in list(df.columns):
            if df[c].dtype == object:
                df[c] = df[c].astype(str)
    a.uns.pop("extra_assays", None)
    # uns['source'] may be nested dict with non-str: stringify leaf values
    src = a.uns.get("source")
    if isinstance(src, dict):
        a.uns["source"] = {k: (v if isinstance(v, (str, int, float, bool)) else str(v)) for k, v in src.items()}
    return a


def write_h5ad(adata: ad.AnnData, path, compression="gzip") -> Path:
    a = _clean(adata.copy())
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    a.write_h5ad(p, compression=compression)
    return p
