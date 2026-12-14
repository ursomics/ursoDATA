"""Cell Ranger VDJ (BCR / TCR) output: per-cell clonotype annotation for a matching gene-expression sample."""
from __future__ import annotations
from pathlib import Path
import pandas as pd

CONTIGS = "filtered_contig_annotations.csv"


def find_contigs(path) -> Path | None:
    """Accepts the VDJ run folder, its outs/ folder, or the CSV itself."""
    p = Path(path).expanduser()
    if p.is_file():
        return p
    for base in (p, p / "outs"):
        if (base / CONTIGS).exists():
            return base / CONTIGS
    hits = sorted(p.glob(f"**/{CONTIGS}"))
    return hits[0] if hits else None


def has_gex_matrix(p: Path) -> bool:
    for base in (p, p / "outs"):
        for n in ("filtered_feature_bc_matrix", "filtered_feature_bc_matrix.h5", "raw_feature_bc_matrix", "raw_feature_bc_matrix.h5",
                  "sample_filtered_feature_bc_matrix", "filtered_gene_bc_matrices"):
            if (base / n).exists():
                return True
    return False


def chain_type(contigs: Path, name: str = "") -> str:
    """'BCR' or 'TCR', from the chain column (IGH/IGK/IGL vs TRA/TRB/TRG/TRD), else from the folder name."""
    try:
        df = pd.read_csv(contigs, nrows=500, usecols=lambda c: c == "chain")
        ch = df["chain"].astype(str).str.upper()
        ig, tr = int(ch.str.startswith("IG").sum()), int(ch.str.startswith("TR").sum())
        if ig or tr:
            return "BCR" if ig >= tr else "TCR"
    except Exception:
        pass
    n = name.upper()
    return "TCR" if "TCR" in n or "_T" in n else "BCR"


def is_vdj_folder(p: Path) -> bool:
    """A Cell Ranger vdj output (contig annotations, no gene-expression matrix)."""
    p = Path(p)
    if has_gex_matrix(p):
        return False
    for base in (p, p / "outs"):
        if (base / CONTIGS).exists() or (base / "clonotypes.csv").exists() or (base / "vdj_reference").exists():
            return True
    return False


def _true(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower().isin(("true", "1", "t", "yes"))


def read_vdj(path, prefix: str) -> pd.DataFrame:
    """One row per cell barcode: <prefix>_clonotype, _chains, _cdr3_aa, _v_genes, _n_contigs (cells with VDJ only)."""
    f = find_contigs(path)
    if f is None:
        raise FileNotFoundError(f"No {CONTIGS} under {path}")
    df = pd.read_csv(f)
    for col in ("is_cell", "high_confidence", "productive"):
        if col in df:
            df = df[_true(df[col])]
    if df.empty:
        return pd.DataFrame()
    clo = "raw_clonotype_id" if "raw_clonotype_id" in df else ("clonotype_id" if "clonotype_id" in df else None)
    df = df.sort_values(["barcode", "chain"] if "chain" in df else ["barcode"])
    g = df.groupby("barcode", sort=False)
    out = pd.DataFrame(index=pd.Index(g.size().index.astype(str), name=None))
    out[f"{prefix}_n_contigs"] = g.size().astype(int).values
    if "chain" in df:
        out[f"{prefix}_chains"] = g["chain"].agg(lambda s: ";".join(s.astype(str))).values
    if "cdr3" in df:
        out[f"{prefix}_cdr3_aa"] = g["cdr3"].agg(lambda s: ";".join(s.astype(str))).values
    if "v_gene" in df:
        out[f"{prefix}_v_genes"] = g["v_gene"].agg(lambda s: ";".join(s.astype(str))).values
    if clo:
        out[f"{prefix}_clonotype"] = g[clo].agg(lambda s: s.astype(str).iloc[0]).values
    return out


def attach_vdj(adata, path, prefix: str, log=print) -> int:
    """Left-join VDJ annotation onto adata.obs by barcode (before sample prefixes are added). Returns matched cells."""
    t = read_vdj(path, prefix)
    if t.empty:
        log(f"  {prefix.upper()}: no productive cell contigs in {path}")
        return 0
    obs_bc = adata.obs_names.astype(str)
    hit = obs_bc.isin(t.index)
    for c in t.columns:
        vals = t[c].reindex(obs_bc)
        if c.endswith("_n_contigs"):
            adata.obs[c] = vals.fillna(0).astype(int).values
        else:
            adata.obs[c] = vals.fillna("").astype(str).values
    adata.obs[f"has_{prefix}"] = hit
    n = int(hit.sum())
    log(f"  {prefix.upper()}: {n:,} of {adata.n_obs:,} cells have a {prefix.upper()} ({len(t):,} VDJ cells in {Path(path).name})")
    return n
