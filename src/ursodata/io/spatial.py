"""Space Ranger output (Visium, Visium HD binned) -> AnnData with spatial coords + images."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np, pandas as pd
import anndata as ad
from .cellranger import _read_h5, split_feature_types
from .common import read_table_dir


def _find(d: Path, names):
    for n in names:
        if (d / n).exists():
            return d / n
    return None


def locate_spatial(path, hd_bin: int | None = None):
    """Return (matrix_path, spatial_dir). For Visium HD use binned_outputs/square_00XXum."""
    p = Path(path).expanduser()
    base = p
    if (p / "outs").exists():
        base = p / "outs"
    if hd_bin is not None or (base / "binned_outputs").exists():
        b = base / "binned_outputs"
        if not b.exists():
            b = base
        sizes = sorted(b.glob("square_*um"))
        if not sizes:
            raise FileNotFoundError(f"No square_*um bins under {b}")
        want = f"square_{int(hd_bin):03d}um" if hd_bin else sizes[0].name
        base = b / want
        if not base.exists():
            raise FileNotFoundError(f"{want} not found; available: {[s.name for s in sizes]}")
    m = _find(base, ["filtered_feature_bc_matrix.h5", "filtered_feature_bc_matrix"])
    if m is None:
        raise FileNotFoundError(f"No filtered_feature_bc_matrix in {base}")
    sd = base / "spatial"
    if not sd.exists():
        raise FileNotFoundError(f"No spatial/ folder in {base}")
    return m, sd


def read_tissue_positions(sd: Path) -> pd.DataFrame:
    cols = ["in_tissue", "array_row", "array_col", "pxl_row_in_fullres", "pxl_col_in_fullres"]
    pq = sd / "tissue_positions.parquet"
    if pq.exists():
        df = pd.read_parquet(pq)
        df = df.set_index("barcode")
    elif (sd / "tissue_positions.csv").exists():
        df = pd.read_csv(sd / "tissue_positions.csv", index_col=0)
    elif (sd / "tissue_positions_list.csv").exists():
        df = pd.read_csv(sd / "tissue_positions_list.csv", header=None, index_col=0)
        df.columns = cols
    else:
        raise FileNotFoundError(f"tissue_positions.* not found in {sd}")
    df.columns = cols[: len(df.columns)] if df.columns.dtype != object or "in_tissue" not in df.columns else df.columns
    df.index = df.index.astype(str)
    return df


def read_spatial(path, hd_bin: int | None = None, library_id: str | None = None) -> ad.AnnData:
    m, sd = locate_spatial(path, hd_bin)
    a = _read_h5(m) if m.is_file() else read_table_dir(m)
    a, _ = split_feature_types(a)
    pos = read_tissue_positions(sd)
    common = a.obs_names.intersection(pos.index)
    a = a[common].copy()
    pos = pos.loc[a.obs_names]
    for c in ("in_tissue", "array_row", "array_col"):
        a.obs[c] = pos[c].values
    a.obsm["spatial"] = pos[["pxl_col_in_fullres", "pxl_row_in_fullres"]].to_numpy(dtype=float)
    lib = library_id or Path(path).expanduser().name
    sf = {}
    if (sd / "scalefactors_json.json").exists():
        sf = json.load(open(sd / "scalefactors_json.json"))
    imgs = {}
    try:
        from PIL import Image
        for k, fn in (("hires", "tissue_hires_image.png"), ("lowres", "tissue_lowres_image.png")):
            if (sd / fn).exists():
                imgs[k] = np.asarray(Image.open(sd / fn).convert("RGB"))
    except Exception:
        pass
    a.uns["spatial"] = {lib: {"images": imgs, "scalefactors": sf,
                              "metadata": {"source_image_path": str(sd), "hd_bin_um": hd_bin or 0}}}
    a.uns["source"] = {"type": "visium_hd" if hd_bin else "visium", "path": str(Path(path)), "spatial_dir": str(sd),
                       "hd_bin": int(hd_bin or 0)}
    return a
