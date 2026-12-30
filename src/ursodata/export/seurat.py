"""AnnData -> Seurat v5 .rds. Python stages MTX/CSV files, then Rscript (bundled to_seurat.R) builds the object.
Seurat v5 layered structure: RNA assay with layers counts[.sample], data[.sample], spliced[.sample], unspliced[.sample] ..."""
from __future__ import annotations
import json, shutil
from importlib import resources
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp, scipy.io as sio
import anndata as ad
from ..tools import run


def _mtx(path: Path, M):
    sio.mmwrite(str(path), sp.coo_matrix(M), field="integer" if np.allclose(M.data[:1000] if sp.issparse(M) else 0, np.round(M.data[:1000] if sp.issparse(M) else 0)) else "real")


def _r_bool(df):
    """TRUE and FALSE, the way R reads them: from True and False it makes text, and obj$has_tcr would not select cells."""
    for c in df.columns:
        if df[c].dtype == bool: df[c] = np.where(df[c], "TRUE", "FALSE")
    return df


def stage_for_seurat(adata: ad.AnnData, stage: Path, opts: dict) -> Path:
    stage.mkdir(parents=True, exist_ok=True)
    counts = adata.layers["counts"] if "counts" in adata.layers else adata.X
    counts = sp.csr_matrix(counts)
    # genes x cells for Seurat
    sio.mmwrite(str(stage / "counts.mtx"), sp.coo_matrix(counts.T), field="real")
    layers = []
    for k in ("spliced", "unspliced", "ambiguous"):
        if k in adata.layers:
            sio.mmwrite(str(stage / f"layer_{k}.mtx"), sp.coo_matrix(sp.csr_matrix(adata.layers[k]).T), field="real")
            layers.append(k)
    pd.Series(adata.obs_names).to_csv(stage / "barcodes.tsv", index=False, header=False)
    feats = pd.DataFrame({"id": adata.var["gene_ids"].astype(str).values if "gene_ids" in adata.var else adata.var_names,
                          "name": adata.var_names.astype(str)})
    feats.to_csv(stage / "features.tsv", sep="\t", index=False, header=False)
    obs = adata.obs.copy()
    for c in list(obs.columns):  # keep Seurat-friendly columns
        if obs[c].dtype.name == "category":
            obs[c] = obs[c].astype(str)
    obs.pipe(_r_bool).to_csv(stage / "meta.csv")
    var = _r_bool(adata.var.copy())
    var.to_csv(stage / "var_meta.csv")
    emb = []
    for key in list(adata.obsm.keys()):
        if key.startswith("X_") and isinstance(adata.obsm[key], np.ndarray):
            name = key[2:]
            pd.DataFrame(adata.obsm[key], index=adata.obs_names).to_csv(stage / f"emb_{name}.csv")
            emb.append(name)
        elif key.startswith("assay_"):
            pd.DataFrame(adata.obsm[key]).to_csv(stage / f"{key}.csv")
    peaks = "atac" in adata.obsm
    if peaks:                                  # Cell Ranger ARC: the peaks become the ATAC assay
        sio.mmwrite(str(stage / "atac.mtx"), sp.coo_matrix(sp.csr_matrix(adata.obsm["atac"]).T), field="integer"); adata.uns["atac_peaks"].to_csv(stage / "atac_peaks.csv")
        json.dump({str(k): str(v) for k, v in adata.uns.get("atac_fragments", {}).items()}, open(stage / "atac_fragments.json", "w"))
    extra = [k[len("assay_"):] for k in list(adata.obsm.keys()) if k.startswith("assay_")]
    src = adata.uns.get("source", {}) if isinstance(adata.uns.get("source", {}), dict) else {}
    coords = False; sp_s = (opts.get("spatial") or {}).get("samples") or []; own = any(str(s.get("hd_bin", "0")) != "0" for s in sp_s)      # Visium HD: the object is built from the staged files
    if own:
        for s in sp_s:
            d = Path(s["outs"]) / "spatial"; up = [d, *(q / "spatial" for q in Path(s["outs"]).parents[:2])]
            s["image"] = next((str(q / "tissue_lowres_image.png") for q in up if (q / "tissue_lowres_image.png").exists()), ""); s["scales"] = str(d / "scalefactors_json.json")
    if "spatial" in adata.obsm and str(src_t := (adata.uns.get("source", {}) or {}).get("type", "")) in ("xenium", "atera", "cosmx", "stereoseq") or own:
        xy = np.asarray(adata.obsm["spatial"])
        sid = adata.obs["sample_id"].astype(str).values if "sample_id" in adata.obs else np.array(["sample"] * adata.n_obs)
        pd.DataFrame({"cell": adata.obs_names, "x": xy[:, 0], "y": xy[:, 1], "sample": sid}).to_csv(stage / "coords.csv", index=False)
        coords = True
        if "outlines" in adata.uns: adata.uns["outlines"].to_csv(stage / "outlines.csv", index=False, float_format="%.2f")
    manifest = dict(opts, coords=coords, spatial_own=own, atac=peaks, layers=layers, embeddings=emb, extra_assays=extra, n_cells=int(adata.n_obs), n_genes=int(adata.n_vars),
                    source_type=str(src.get("type", "")))
    json.dump(manifest, open(stage / "manifest.json", "w"), indent=2)
    return stage


def assay_name(spatial) -> str:
    """The names Seurat's own loader gives: Spatial, Spatial.008um, Spatial.Polygons."""
    k = {str(s.get("hd_bin", "0")) for s in (spatial or {}).get("samples") or []}
    if not k: return "RNA"
    k = k.pop() if len(k) == 1 else "0"
    return "Spatial" if k == "0" else "Spatial.Polygons" if k == "cells" else f"Spatial.{int(k):03d}um"


def r_script_path() -> Path:
    return Path(str(resources.files("ursodata").joinpath("R/to_seurat.R")))


def write_seurat(adata: ad.AnnData, out_rds, split_by: str | None = "sample_id", normalize: bool = True,
                 project: str = "ursoDATA", rscript: str = "Rscript", spatial: dict | None = None,
                 log=print, dry_run: bool = False, keep_stage: bool = False, stage_dir=None) -> Path:
    """spatial: {'samples': [{'sample_id':..., 'outs': path, 'hd_bin': "0" | "cells" | bin size}]}. Standard Visium is loaded by Seurat's
    Load10X_Spatial; Visium HD is built here, so the arrow and sf packages are not needed."""
    out = Path(out_rds); out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(stage_dir) if stage_dir else out.parent / f".stage_{out.stem}"
    n_samples = adata.obs[split_by].nunique() if split_by and split_by in adata.obs else 1
    opts = dict(split_by=split_by if (split_by and n_samples > 1) else "", normalize=bool(normalize), project=project,
                spatial=spatial or {}, assay=assay_name(spatial))
    stage_for_seurat(adata, stage, opts)
    run([rscript, str(r_script_path()), str(stage), str(out)], log=log, dry_run=dry_run)
    if not keep_stage and not dry_run:
        shutil.rmtree(stage, ignore_errors=True)
    return out
