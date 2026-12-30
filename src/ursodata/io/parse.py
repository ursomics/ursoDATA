"""Parse Biosciences (Evercode WT, split-pipe) output.

split-pipe writes, per sample and for all samples together:
  <out>/<sample>/DGE_filtered/   count_matrix.mtx (cells x genes), all_genes.csv, cell_metadata.csv
  <out>/<sample>/DGE_unfiltered/ the same for every barcode
  <out>/all-sample/DGE_filtered/ all samples in one matrix (cell_metadata.csv has a 'sample' column)
Cells are named by their barcode combination 'bc_wells' (round 1 _ round 2 _ round 3 well, e.g. 01_37_80), and
cell_metadata.csv keeps the wells of each round (bc1_well, bc2_well, bc3_well), the species and the counts. All of it
goes into the cell metadata, so each cell keeps its full Parse barcode.
"""
from __future__ import annotations
from pathlib import Path
import pandas as pd
from .common import read_mtx, build_adata, pick

DGE = ("DGE_filtered", "DGE_unfiltered")
MTX, GENES = ("count_matrix.mtx", "DGE.mtx"), ("all_genes.csv", "genes.csv")      # the second name: older split-pipe versions


def find_parse_dir(path, which: str = "filtered") -> Path | None:
    p = Path(path).expanduser()
    order = ["DGE_unfiltered", "DGE_filtered"] if which == "raw" else ["DGE_filtered", "DGE_unfiltered"]
    for d in [p / o for o in order] + [p]:
        if pick(d, *MTX) and pick(d, *GENES):
            return d
    return None


def is_parse(path) -> bool:
    return find_parse_dir(path) is not None


def read_parse(path, which: str = "filtered", sample: str | None = None):
    """AnnData from a split-pipe sample folder (or its DGE_filtered folder). `sample` keeps only those cells of an all-sample folder."""
    d = find_parse_dir(path, which)
    if d is None:
        raise FileNotFoundError(f"No Parse split-pipe output in {path} (looked for DGE_filtered with count_matrix.mtx or DGE.mtx, and all_genes.csv)")
    X = read_mtx(pick(d, *MTX))
    genes = pd.read_csv(pick(d, *GENES), dtype=str)
    meta_f = pick(d, "cell_metadata.csv")
    meta = pd.read_csv(meta_f, dtype={c: str for c in ("bc_wells", "bc1_well", "bc2_well", "bc3_well", "sample", "species")}) if meta_f else pd.DataFrame(index=range(X.shape[0]))
    if X.shape[0] != len(meta) and X.shape[1] == len(meta):   # some versions write genes x cells
        X = X.T.tocsr()
    if X.shape[1] != len(genes):
        raise ValueError(f"{d}: count_matrix has {X.shape[1]} genes but all_genes.csv lists {len(genes)}")
    gid = genes["gene_id"] if "gene_id" in genes else genes.iloc[:, 0]
    gname = genes["gene_name"] if "gene_name" in genes else gid
    extra = {"genome": genes["genome"].tolist()} if "genome" in genes else None
    names = meta["bc_wells"].astype(str).tolist() if "bc_wells" in meta else [f"cell{i}" for i in range(X.shape[0])]
    if "sample" in meta and meta["sample"].nunique() > 1:   # all-sample: the same wells can repeat across sublibraries
        names = [f"{s}_{b}" for s, b in zip(meta["sample"].astype(str), names)]
    a = build_adata(X, names, gid.tolist(), gname.tolist(), extra)
    a.obs_names_make_unique()
    for c in meta.columns:
        if c == "bc_wells":
            a.obs["parse_bc_wells"] = meta[c].astype(str).values
        else:
            a.obs["parse_" + c] = meta[c].values
    if sample and "parse_sample" in a.obs and (a.obs["parse_sample"].astype(str) == sample).any():
        a = a[a.obs["parse_sample"].astype(str) == sample].copy()
    a.uns["source"] = {"type": "parse", "path": str(d)}
    return a


def scan_parse(folder) -> list:
    """Sample folders of a split-pipe output folder: one row per sample; 'all-sample' only if there is nothing else."""
    d = Path(folder).expanduser()
    if is_parse(d):
        return [dict(sample_id=d.name, path=str(d))]
    subs = [p for p in sorted(d.iterdir()) if p.is_dir() and is_parse(p)] if d.is_dir() else []
    per = [p for p in subs if p.name not in ("all-sample", "all_sample")]
    return [dict(sample_id=p.name, path=str(p)) for p in (per or subs)]
