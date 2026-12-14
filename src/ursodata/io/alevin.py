"""Alevin-fry / simpleaf quant output (quants_mat.mtx, quants_mat_cols.txt, quants_mat_rows.txt)."""
from __future__ import annotations
from pathlib import Path
import numpy as np, scipy.sparse as sp
import anndata as ad
from .common import read_mtx, read_lines, build_adata


def _find_alevin_dir(p: Path) -> Path:
    for c in (p, p / "alevin", p / "af_quant" / "alevin", p / "quant" / "alevin"):
        if (c / "quants_mat.mtx").exists():
            return c
    hits = sorted(p.glob("**/quants_mat.mtx"))
    if hits:
        return hits[0].parent
    raise FileNotFoundError(f"quants_mat.mtx not found under {p}")


def read_alevin_fry(path, usa: str | bool = "auto") -> ad.AnnData:
    """usa='auto' detects USA mode (3 x genes columns: spliced, unspliced, ambiguous)."""
    d = _find_alevin_dir(Path(path).expanduser())
    X = read_mtx(d / "quants_mat.mtx")
    barcodes = read_lines(d / "quants_mat_rows.txt")
    cols = read_lines(d / "quants_mat_cols.txt")
    if X.shape != (len(barcodes), len(cols)):
        if X.shape == (len(cols), len(barcodes)):
            X = X.T.tocsr()
        else:
            raise ValueError(f"Matrix shape {X.shape} does not match rows/cols files ({len(barcodes)}, {len(cols)})")
    is_usa = usa is True
    if usa == "auto":
        # explicit suffixes, or exactly 3x gene list with the first third repeated / consecutive blocks
        if len(cols) % 3 == 0:
            n = len(cols) // 3
            base = [c.rsplit("-", 1)[0] if c.endswith(("-S", "-U", "-A")) else c for c in cols]
            is_usa = (len(set(base)) == n) or any(c.endswith(("-U", "-A")) for c in cols)
        for sub in ("", ".."):
            pass
    if is_usa:
        n = len(cols) // 3
        genes = cols[:n]
        if any(c.endswith("-S") for c in genes):
            genes = [c[:-2] for c in genes]
        S, U, A = X[:, :n], X[:, n:2 * n], X[:, 2 * n:]
        total = S + U + A  # spliced + unspliced + ambiguous = full gene counts
        a = build_adata(total, barcodes, genes)
        a.layers["spliced"] = S.tocsr().astype("float32")
        a.layers["unspliced"] = U.tocsr().astype("float32")
        a.layers["ambiguous"] = A.tocsr().astype("float32")
    else:
        a = build_adata(X, barcodes, cols)
    t2g = d / "gene_id_to_name.tsv"
    if t2g.exists():
        import pandas as pd
        m = pd.read_csv(t2g, sep="\t", header=None, dtype=str).drop_duplicates(0).set_index(0)[1]
        a.var["gene_name_from_af"] = a.var["gene_ids"].map(m).fillna(a.var["gene_ids"]).values
    a.uns["source"] = {"type": "alevin_fry", "path": str(d), "usa_mode": bool(is_usa)}
    return a
