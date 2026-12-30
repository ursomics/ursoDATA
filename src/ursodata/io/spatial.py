"""Space Ranger output (Visium, Visium HD in bins or as segmented cells) -> AnnData with positions, tissue images and cell outlines."""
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


BIN_MATRIX = ("filtered_feature_bc_matrix.h5", "filtered_feature_bc_matrix")
CELL_MATRIX = ("filtered_feature_cell_matrix.h5", "filtered_feature_cell_matrix")


def _outs(path) -> Path:
    p = Path(path).expanduser()
    return p / "outs" if (p / "outs").exists() else p


def hd_choices(path) -> list:
    """What a Visium HD folder holds: "cells" (Space Ranger 4 cell segmentation) and every bin size in µm. Empty for standard Visium. Stereo-seq files give the same choices."""
    from .stereoseq import choices, is_stereoseq
    if is_stereoseq(path): return choices(path)
    b = _outs(path); out = []
    if _find(b / "segmented_outputs", CELL_MATRIX): out.append("cells")
    for d in sorted((b / "binned_outputs" if (b / "binned_outputs").exists() else b).glob("square_*um")):
        if _find(d, BIN_MATRIX): out.append(str(int(d.name[7:-2])))
    return out


def _hd(value) -> str:
    """The choice of a sample as text: "" (automatic), "cells" or a bin size."""
    v = str(value if value is not None else "").strip().lower()
    return "" if v in ("", "0", "nan", "none", "auto") else "cells" if v.startswith("cell") else str(int(float(v)))


def locate_spatial(path, hd_bin=None):
    """Return (matrix_path, spatial_dir, choice). Visium HD: hd_bin = "cells" or a bin size; without one, 8 µm (what 10x recommends)."""
    base = _outs(path); have = hd_choices(path); want = _hd(hd_bin)
    if have and not want: want = "8" if "8" in have else have[0]
    if want and not have and not base.name.startswith("square_"):
        if want == "cells" or not (base / "spatial").exists(): raise FileNotFoundError(f"No Visium HD data (binned_outputs or segmented_outputs) in {base}")
        want = ""                                  # standard Visium: there are no bins to choose from
    if have and want not in have:
        t = ", ".join("cells" if x == "cells" else f"{x} µm" for x in have)
        raise FileNotFoundError(f"{'Segmented cells are' if want == 'cells' else f'{want} µm bins are'} not in {base}. This folder has: {t}."
                                + (" Cells need Space Ranger 4.0 or newer with an H&E image." if want == "cells" else ""))
    if want == "cells": base = base / "segmented_outputs"
    elif want and have: base = (base / "binned_outputs" if (base / "binned_outputs").exists() else base) / f"square_{int(want):03d}um"
    m = _find(base, CELL_MATRIX if want == "cells" else BIN_MATRIX)
    if m is None:
        raise FileNotFoundError(f"No filtered_feature_bc_matrix in {base}")
    sd = base / "spatial" if (base / "spatial" / "scalefactors_json.json").exists() or want != "cells" else _outs(path) / "spatial"
    if not sd.exists():
        raise FileNotFoundError(f"No spatial/ folder in {base}")
    return m, sd, want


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


def read_outlines(geojson: Path) -> pd.DataFrame:
    """Space Ranger cell_segmentations.geojson -> one row per corner: cell, x, y (full-resolution pixels)."""
    with open(geojson) as f: feats = json.load(f)["features"]
    ids, n, xy = [], [], []
    for f in feats:
        g = f.get("geometry") or {}; c = g.get("coordinates") or []
        if g.get("type") == "MultiPolygon": c = max(c, key=lambda p: len(p[0])) if c else []      # the largest part
        if not c or len(c[0]) < 4: continue
        v = f["properties"].get("cell_id"); ids.append(v if isinstance(v, str) and v.startswith("cellid_") else f"cellid_{int(v):09d}-1"); n.append(len(c[0])); xy.append(np.asarray(c[0], dtype=np.float32)[:, :2])
    if not ids: return pd.DataFrame({"cell": [], "x": [], "y": []})
    xy = np.concatenate(xy); return pd.DataFrame({"cell": np.repeat(np.array(ids, dtype=object), n), "x": xy[:, 0], "y": xy[:, 1]})


def outline_facts(t: pd.DataFrame) -> pd.DataFrame:
    """Center and area of every outline (shoelace formula); the index is the cell."""
    code, names = pd.factorize(t["cell"]); n = len(names); x, y = t["x"].to_numpy(float), t["y"].to_numpy(float)
    first = np.r_[True, code[1:] != code[:-1]] if len(code) else np.zeros(0, bool); start = np.flatnonzero(first); x0, y0 = x[start][code], y[start][code]; x, y = x - x0, y - y0      # near zero: no rounding of large numbers
    nx, ny = np.r_[x[1:], 0], np.r_[y[1:], 0]; last = np.r_[first[1:], True]; nx[last], ny[last] = 0, 0
    c = x * ny - nx * y; s = lambda v: np.bincount(code, v, n); a = s(c) / 2; ok = np.abs(a) > 1e-9; d = np.where(ok, 6 * a, 1); k = np.maximum(np.bincount(code, minlength=n), 1)
    cx, cy = np.where(ok, s((x + nx) * c) / d, s(x) / k), np.where(ok, s((y + ny) * c) / d, s(y) / k)
    return pd.DataFrame({"x": cx + t["x"].to_numpy(float)[start], "y": cy + t["y"].to_numpy(float)[start], "area": np.abs(a)}, index=pd.Index(names, dtype=object))


def read_clusters(folder: Path, names) -> pd.Series | None:
    """The graph-based clusters the vendor's software already made (analysis/clustering), for these cells."""
    f = _find(Path(folder) / "analysis" / "clustering", ("gene_expression_graphclust/clusters.csv", "graphclust/clusters.csv"))
    g = Path(folder) / "graphclust_annotated_cell_segmentations.geojson"
    if f is not None:
        t = pd.read_csv(f); s = t.set_index(t.columns[0]).iloc[:, 0]; s.index = s.index.astype(str)
    elif g.exists():                             # downloads from 10x can come without the analysis folder
        with open(g) as h: p = [x["properties"] for x in json.load(h)["features"]]
        s = pd.Series({f"cellid_{int(x['cell_id']):09d}-1": float(re.sub(r"\D", "", (x.get("classification") or {}).get("name", "")) or "nan") for x in p}, dtype=float)
    else: return None
    s = s.reindex(names)
    if not s.notna().any(): return None
    lv = [str(int(x)) for x in sorted(s.dropna().unique())]; v = s.map(lambda x: str(int(x)) if x == x else "none"); return pd.Series(pd.Categorical(v, lv + (["none"] if s.isna().any() else [])), index=names)


def read_spatial(path, hd_bin=None, library_id: str | None = None) -> ad.AnnData:
    m, sd, want = locate_spatial(path, hd_bin); cells = want == "cells"; outlines = None
    a = _read_h5(m) if m.is_file() else read_table_dir(m)
    a, _ = split_feature_types(a)
    sf = {}
    if (sd / "scalefactors_json.json").exists():
        with open(sd / "scalefactors_json.json") as f: sf = json.load(f)
    if cells:
        g = m.parent / "cell_segmentations.geojson"
        if not g.exists(): raise FileNotFoundError(f"No cell_segmentations.geojson in {m.parent}")
        outlines = read_outlines(g); pos = outline_facts(outlines); common = a.obs_names[a.obs_names.isin(pos.index)]
        if not len(common): raise ValueError(f"The cells of {m.name} and {g.name} do not match")
        a = a[common].copy(); pos = pos.loc[common]; um = float(sf.get("microns_per_pixel") or 0)
        a.obsm["spatial"] = pos[["x", "y"]].to_numpy(float)
        a.obs["cell_area"] = pos["area"].to_numpy() * (um * um if um else 1); outlines = outlines[outlines["cell"].isin(set(common))].reset_index(drop=True)
    else:
        pos = read_tissue_positions(sd)
        common = a.obs_names.intersection(pos.index)
        a = a[common].copy()
        pos = pos.loc[a.obs_names]
        for c in ("in_tissue", "array_row", "array_col"):
            a.obs[c] = pos[c].values
        a.obsm["spatial"] = pos[["pxl_col_in_fullres", "pxl_row_in_fullres"]].to_numpy(dtype=float)
    cl = read_clusters(m.parent, a.obs_names)
    if cl is not None: a.obs["cluster"] = cl
    lib = library_id or Path(path).expanduser().name
    imgs = {}
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        for k, fn in (("hires", "tissue_hires_image.png"), ("lowres", "tissue_lowres_image.png")):
            f = next((d / fn for d in (sd, _outs(path) / "spatial") if (d / fn).exists()), None)
            if f:
                imgs[k] = np.asarray(Image.open(f).convert("RGB"))
    except Exception:
        pass
    size = int(want) if want and not cells else 0
    a.uns["spatial"] = {lib: {"images": imgs, "scalefactors": sf,
                              "metadata": {"source_image_path": str(sd), "hd_bin_um": size, "kind": "cells" if cells else "bins" if want else "spots"}}}
    if outlines is not None: a.uns["outlines"] = outlines
    a.uns["source"] = {"type": "visium_hd" if want else "visium", "path": str(Path(path)), "spatial_dir": str(sd), "hd_bin": want or "0"}
    return a
