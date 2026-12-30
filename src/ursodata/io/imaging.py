"""Imaging-based spatial platforms: 10x Xenium and NanoString/Bruker CosMx (flat files).
Both return cells x genes AnnData with obsm['spatial'] (centroids). Control probes go to obsm['assay_*'] (extra Seurat assays)."""
from __future__ import annotations
import gzip, json, re
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp
import anndata as ad
from .cellranger import _read_h5, split_feature_types, attach_extra_assays
from .spatial import read_clusters
from .common import read_table_dir, build_adata, make_unique


def _read_tbl(p: Path) -> pd.DataFrame:
    if p.suffix == ".parquet":
        return pd.read_parquet(p)
    return pd.read_csv(p)


def read_xenium(path) -> ad.AnnData:
    """path = Xenium output bundle (contains cell_feature_matrix.h5|/ and cells.parquet|cells.csv.gz)."""
    d = Path(path).expanduser()
    if d.is_file():
        d = d.parent
    if not (d / "cell_feature_matrix.h5").exists() and not (d / "cell_feature_matrix").exists() and (d / "outs").is_dir():
        d = d / "outs"
    h5 = d / "cell_feature_matrix.h5"
    mdir = d / "cell_feature_matrix"
    if h5.exists():
        a = _read_h5(h5)
    elif mdir.exists():
        a = read_table_dir(mdir)
    else:
        raise FileNotFoundError(f"No cell_feature_matrix.h5 or cell_feature_matrix/ in {d} (is this a Xenium output bundle?)")
    a, others = split_feature_types(a)  # control probes/codewords -> obsm assays (kept for QC)
    attach_extra_assays(a, others)
    cells = next((d / n for n in ("cells.parquet", "cells.csv.gz", "cells.csv") if (d / n).exists()), None)
    if cells is None:
        raise FileNotFoundError(f"No cells.parquet / cells.csv(.gz) in {d}")
    t = _read_tbl(cells)
    t["cell_id"] = t["cell_id"].astype(str)
    t = t.drop_duplicates("cell_id").set_index("cell_id")
    keep = a.obs_names.intersection(t.index)
    if len(keep) == 0:
        raise ValueError("cell ids in the matrix and cells table do not match")
    a = a[keep].copy()
    t = t.loc[a.obs_names]
    a.obsm["spatial"] = t[["x_centroid", "y_centroid"]].to_numpy(dtype=float)
    for c in ("transcript_counts", "control_probe_counts", "control_codeword_counts", "genomic_control_counts", "unassigned_codeword_counts", "deprecated_codeword_counts", "total_counts", "cell_area", "nucleus_area", "nucleus_count", "segmentation_method"):
        if c in t:
            a.obs[c] = t[c].values
    cl = read_clusters(d, a.obs_names)
    if cl is not None: a.obs["cluster"] = cl
    b = next((d / n for n in ("cell_boundaries.parquet", "cell_boundaries.csv.gz", "cell_boundaries.csv") if (d / n).exists()), None)
    if b is not None:
        t = _read_tbl(b); t["cell_id"] = t["cell_id"].astype(str); t = t[t["cell_id"].isin(set(a.obs_names))]
        a.uns["outlines"] = pd.DataFrame({"cell": t["cell_id"].to_numpy(object), "x": t["vertex_x"].to_numpy(np.float32), "y": t["vertex_y"].to_numpy(np.float32)})
    meta = {}
    ex = d / "experiment.xenium"
    if ex.exists():
        try:
            meta = json.load(open(ex))
        except Exception:
            pass
    a.uns["source"] = {"type": "xenium", "path": str(d), "pixel_size_um": float(meta.get("pixel_size", 0) or 0), "coord_unit": "um"}
    return a


def _find(d: Path, pattern: str):
    hits = sorted(d.glob(pattern))
    return hits[0] if hits else None


def read_cosmx(path, chunk: int = 20000) -> ad.AnnData:
    """path = folder with the CosMx flat files (*exprMat_file.csv[.gz], *metadata_file.csv[.gz]) or the exprMat file itself.
    Cell name = '<fov>_<cell_ID>'. NegPrb*/SystemControl* columns go to obsm['assay_NegProbes'] / ['assay_SystemControl'].
    AtoMx exports call the negative probes Negative1, Negative2 ... and add a *polygons.csv file with the outline of every cell."""
    p = Path(path).expanduser()
    d = p.parent if p.is_file() else p
    expr = p if p.is_file() else (_find(d, "*exprMat_file.csv*") or _find(d, "*exprMat*.csv*"))
    meta = _find(d, "*metadata_file.csv*") or _find(d, "*metadata*.csv*")
    if expr is None or meta is None:
        raise FileNotFoundError(f"CosMx flat files not found in {d}: need *_exprMat_file.csv(.gz) and *_metadata_file.csv(.gz)")
    blocks, ids, ctrl_cols = [], [], None
    for df in pd.read_csv(expr, chunksize=chunk):
        df = df.rename(columns={"cell_ID": "cell_ID"})
        if ctrl_cols is None:
            genes = [c for c in df.columns if c not in ("fov", "cell_ID", "cell")]
            neg = [c for c in genes if re.match(r"NegPrb|Negative\d+$", c)]
            sysc = [c for c in genes if re.match(r"SystemControl|FalseCode", c)]
            real = [c for c in genes if c not in neg and c not in sysc]
            ctrl_cols = (real, neg, sysc)
        real, neg, sysc = ctrl_cols
        ids += [f"{f}_{c}" for f, c in zip(df["fov"].astype(str), df["cell_ID"].astype(str))]
        blocks.append((sp.csr_matrix(df[real].to_numpy(dtype=np.float32)), df[neg].to_numpy(dtype=np.float32) if neg else None,
                       df[sysc].to_numpy(dtype=np.float32) if sysc else None))
    real, neg, sysc = ctrl_cols
    X = sp.vstack([b[0] for b in blocks]).tocsr()
    a = build_adata(X, ids, real, real)
    a = a[~a.obs_names.duplicated()].copy()
    # drop exact duplicates consistently for control matrices
    first = ~pd.Index(ids).duplicated()
    if neg:
        a.obsm["assay_NegProbes"] = pd.DataFrame(np.vstack([b[1] for b in blocks])[first], index=a.obs_names, columns=neg)
    if sysc:
        a.obsm["assay_SystemControl"] = pd.DataFrame(np.vstack([b[2] for b in blocks])[first], index=a.obs_names, columns=sysc)
    m = pd.read_csv(meta)
    m["_id"] = m["fov"].astype(str) + "_" + m["cell_ID"].astype(str)
    m = m.drop_duplicates("_id").set_index("_id")
    keep = a.obs_names.intersection(m.index)
    a = a[keep].copy(); m = m.loc[a.obs_names]
    cx = "CenterX_global_px" if "CenterX_global_px" in m else "CenterX_local_px"
    cy = "CenterY_global_px" if "CenterY_global_px" in m else "CenterY_local_px"
    a.obsm["spatial"] = m[[cx, cy]].to_numpy(dtype=float)
    a.obs["fov"] = m["fov"].astype(str).values
    for c in m.columns:
        if c in ("Area", "AspectRatio", "Width", "Height", "Area.um2", "NucArea", "Perimeter", "Circularity") or c.startswith("Mean.") or c.startswith("Max.") or c in ("cell_type", "Run_Tissue_name"):
            a.obs[c.replace(".", "_")] = m[c].values
    poly = _find(d, "*polygons*.csv*")
    if poly is not None and cx == "CenterX_global_px":
        t = pd.read_csv(poly, usecols=lambda c: c in ("fov", "cell_ID", "cellID", "x_global_px", "y_global_px")).rename(columns={"cellID": "cell_ID"})
        if {"fov", "cell_ID", "x_global_px", "y_global_px"} <= set(t):
            t["cell"] = t["fov"].astype(str) + "_" + t["cell_ID"].astype(str); t = t[t["cell"].isin(set(a.obs_names))]
            a.uns["outlines"] = pd.DataFrame({"cell": t["cell"].to_numpy(object), "x": t["x_global_px"].to_numpy(np.float32), "y": t["y_global_px"].to_numpy(np.float32)})
    a.uns["source"] = {"type": "cosmx", "path": str(d), "coord_unit": "px", "pixel_size_um": 0.12028}
    return a
