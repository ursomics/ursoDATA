"""BCR / TCR (VDJ) results, from Cell Ranger or TRUST4: per-cell clone annotation for a matching gene-expression sample."""
from __future__ import annotations
import re
from pathlib import Path
import numpy as np
import pandas as pd

CONTIGS = "filtered_contig_annotations.csv"
TRUST4 = "_barcode_report.tsv"          # what TRUST4 calls its table with one row per cell
CHAINS = {"bcr": ("IGH", "IGK", "IGL"), "tcr": ("TRA", "TRB", "TRG", "TRD")}
CELL_UMIS = 6                           # without gene expression, one chain alone makes a cell only from this many UMIs
MIN_UMIS = 2                            # a TRUST4 chain seen with a single UMI is mostly background


def find_contigs(path) -> Path | None:
    """Accepts the VDJ run folder, its outs/ folder, or the table itself (Cell Ranger CSV or TRUST4 barcode report)."""
    p = Path(path).expanduser()
    if p.is_file():
        return p if p.suffix.lower() in (".csv", ".tsv") else None
    if not p.is_dir():
        return None
    for base in (p, p / "outs"):
        if (base / CONTIGS).exists():
            return base / CONTIGS
    hits = sorted(p.glob(f"**/{CONTIGS}")) or sorted(p.glob(f"*{TRUST4}"))
    return hits[0] if hits else None


def has_gex_matrix(p: Path) -> bool:
    for base in (p, p / "outs"):
        for n in ("filtered_feature_bc_matrix", "filtered_feature_bc_matrix.h5", "raw_feature_bc_matrix", "raw_feature_bc_matrix.h5",
                  "sample_filtered_feature_bc_matrix", "filtered_gene_bc_matrices"):
            if (base / n).exists():
                return True
    return False


def chain_type(contigs: Path, name: str = "") -> str:
    """'BCR' or 'TCR', from the chains in the table (IGH/IGK/IGL vs TRA/TRB/TRG/TRD), else from the folder name."""
    try:
        ch = _contigs(Path(contigs), 500)["chain"]
        ig, tr = int(ch.str.startswith("IG").sum()), int(ch.str.startswith("TR").sum())
        if ig or tr:
            return "BCR" if ig >= tr else "TCR"
    except Exception:
        pass
    n = name.upper()
    return "TCR" if "TCR" in n or "_T" in n else "BCR"


def is_vdj_folder(p: Path) -> bool:
    """A Cell Ranger vdj or TRUST4 output (contigs per cell, no gene-expression matrix)."""
    p = Path(p)
    if has_gex_matrix(p):
        return False
    for base in (p, p / "outs"):
        if (base / CONTIGS).exists() or (base / "clonotypes.csv").exists() or (base / "vdj_reference").exists():
            return True
    return p.is_dir() and any(p.glob(f"*{TRUST4}"))


def _true(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower().isin(("true", "1", "t", "yes"))


def _text(s: pd.Series) -> pd.Series:
    s = s.fillna("").astype(str)
    return s.where(~s.isin(("None", "nan", "NA", "*")), "")


def _trust4(f: Path, nrows=None) -> pd.DataFrame:
    """The main heavy (beta, delta) and light (alpha, gamma) chain of every cell in a TRUST4 barcode report. Its
    secondary chains are left out: against Cell Ranger only about half of them are found again."""
    t = pd.read_csv(f, sep="\t", dtype=str, keep_default_na=False, nrows=nrows)
    bc = t.columns[0]; rows = []
    for b, *two in zip(t[bc], t["chain1"], t["chain2"]):
        for x in two:
            k = x.split(",")
            if len(k) < 7: continue
            v, _d, j, c, nt, aa, n = k[:7]; g = lambda q: "" if q == "*" else q.split("*")[0]
            if not re.fullmatch(r"[A-Z]+", aa): continue           # out of frame, a stop codon or an unread base
            rows.append((b, (g(v) or g(j) or g(c))[:3], g(v), g(j), g(c), aa, nt, float(n or 0)))
    d = pd.DataFrame(rows, columns=["barcode", "chain", "v_gene", "j_gene", "c_gene", "cdr3", "cdr3_nt", "umis"])
    return d[d["umis"] >= MIN_UMIS]


def _contigs(f: Path, nrows=None) -> pd.DataFrame:
    """Productive chains of cells, one row each: barcode, chain, v_gene, j_gene, c_gene, cdr3, cdr3_nt, umis (and clone)."""
    if str(f).endswith(".tsv"):
        return _trust4(f, nrows)
    df = pd.read_csv(f, nrows=nrows)
    for col in ("is_cell", "high_confidence", "productive"):
        if col in df:
            df = df[_true(df[col])]
    df = df.copy(); df["barcode"] = df["barcode"].astype(str)
    df["chain"] = _text(df["chain"]) if "chain" in df else ""
    for c in ("v_gene", "j_gene", "c_gene", "cdr3", "cdr3_nt"):
        if c in df: df[c] = _text(df[c])
    df["umis"] = pd.to_numeric(df["umis"], errors="coerce").fillna(0) if "umis" in df else 0
    clo = next((c for c in ("raw_clonotype_id", "clonotype_id") if c in df), None)
    if clo: df["clone"] = _text(df[clo])
    return df


def _clones(df: pd.DataFrame) -> dict:
    """{barcode: clonotypeN} for tables without clones (TRUST4): cells with the same CDR3 DNA in all their chains, numbered
    from the largest. A cell with only one chain joins the clone that has this chain, if there is just one."""
    k = df["chain"] + ":" + df["cdr3_nt"]
    cells = k.groupby(df["barcode"]).agg(lambda s: tuple(sorted(set(s))))
    full = {}
    for key in set(cells):
        for part in key if len(key) > 1 else (): full.setdefault(part, set()).add(key)
    key = cells.map(lambda q: next(iter(full[q[0]])) if len(q) == 1 and len(full.get(q[0], ())) == 1 else q)
    n = key.value_counts(); order = sorted(n.index, key=lambda q: (-n[q], q))
    num = {q: f"clonotype{i}" for i, q in enumerate(order, 1)}
    return {b: num[q] for b, q in key.items()}


def read_vdj(path, prefix: str, sample: str = "", barcodes=None) -> pd.DataFrame:
    """One row per cell barcode with a receptor: <prefix>_clonotype, _chains, _cdr3_aa, _cdr3_nt, _v_genes, _j_genes,
    _n_contigs, and bcr_isotype. Within a cell the values stand in the order of _chains (heavy chain first).
    `sample` goes in front of the clone names, because every sample starts again at clonotype1.
    `barcodes`: keep only these cells (before clones are made, for results without clones)."""
    f = find_contigs(path)
    if f is None:
        raise FileNotFoundError(f"No {CONTIGS} (Cell Ranger) or *{TRUST4} (TRUST4) under {path}")
    df = _contigs(f)
    other = CHAINS["tcr" if prefix == "bcr" else "bcr"]
    df = df[~df["chain"].isin(other)]                  # a few chains of the other receptor leak into every library
    if barcodes is not None:
        df = df[df["barcode"].isin(barcodes)]
    if df.empty:
        return pd.DataFrame()
    df = df.sort_values(["barcode", "chain", "umis"], ascending=[True, True, False], kind="stable")
    if "clone" not in df:
        df["clone"] = df["barcode"].map(_clones(df)) if "cdr3_nt" in df else ""
    g = df.groupby("barcode", sort=False)
    out = pd.DataFrame(index=pd.Index(g.size().index.astype(str), name=None))
    out[f"{prefix}_n_contigs"] = g.size().astype(int).values
    for col, name in (("chain", "chains"), ("cdr3", "cdr3_aa"), ("cdr3_nt", "cdr3_nt"), ("v_gene", "v_genes"), ("j_gene", "j_genes")):
        if col in df:
            out[f"{prefix}_{name}"] = g[col].agg(";".join).values
    clone = g["clone"].first()
    out[f"{prefix}_clonotype"] = [f"{sample}_{c}" if c and sample else c for c in clone]
    if prefix == "bcr" and "c_gene" in df:             # the constant gene of the heavy chain with the most UMIs
        iso = df[(df["chain"] == "IGH") & (df["c_gene"] != "")].drop_duplicates("barcode").set_index("barcode")["c_gene"]
        out["bcr_isotype"] = iso.reindex(out.index).fillna("").values
    return out


def real_cells(path, prefix: str) -> pd.Index:
    """The barcodes that are cells when there is no gene expression to tell. Cell Ranger has decided that itself. For
    TRUST4: a pair of chains, or one chain with at least CELL_UMIS UMIs. On 10x's sc5p_v2_hs_PBMC_1k data, 474 of 482
    (TCR) and 81 of 83 (BCR) barcodes picked this way are cells for Cell Ranger too."""
    f = find_contigs(path)
    if f is None:
        raise FileNotFoundError(f"No {CONTIGS} (Cell Ranger) or *{TRUST4} (TRUST4) under {path}")
    d = _contigs(f); d = d[d["chain"].isin(CHAINS[prefix])]
    if f.name.endswith(TRUST4):
        g = d.groupby("barcode")["umis"].agg(["size", "max"]); return pd.Index(g.index[(g["size"] > 1) | (g["max"] >= CELL_UMIS)].astype(str))
    return pd.Index(d["barcode"].astype(str).unique())


def read_alone(paths: dict, log=print, sample: str = ""):
    """BCR and / or TCR of one sample without gene expression ({'bcr': path, 'tcr': path}): an AnnData with one row per
    cell, the receptors in .obs and no genes."""
    import anndata as ad
    from scipy import sparse
    names = {c: real_cells(p, c) for c, p in paths.items()}
    if len({bool(len(x)) and bool(x.str.contains(r"-\d+$").all()) for x in names.values()}) > 1: names = {c: _plain(x) for c, x in names.items()}     # ACGT-1 and ACGT are one cell
    cells = sorted(set().union(*names.values()))
    if not cells: raise ValueError(f"No cells with a receptor were found in {sample or 'this sample'}.")
    a = ad.AnnData(sparse.csr_matrix((len(cells), 0), dtype="float32"), obs=pd.DataFrame(index=pd.Index(cells, name=None)))
    for c, p in paths.items(): attach_vdj(a, p, c, log=log, sample=sample)
    return a


def clone_table(obs: pd.DataFrame) -> pd.DataFrame:
    """One line per clone and sample, the largest first."""
    out = []
    for p in ("bcr", "tcr"):
        k = f"{p}_clonotype"
        if k not in obs: continue
        d = obs[obs[k].astype(str) != ""].copy(); d["_n"] = d[f"{p}_chains"].astype(str).str.count(";") if f"{p}_chains" in d else 0
        tot = d.groupby(d["sample_id"].astype(str)).size(); g = d.sort_values("_n", ascending=False, kind="stable").groupby(d[k].astype(str), sort=False)
        first = g.first(); t = pd.DataFrame({"clone": first.index, "sample_id": first["sample_id"].astype(str).values, "receptor": p.upper(), "cells": g.size().reindex(first.index).values})
        t["percent"] = [round(100 * n / tot[s], 3) for n, s in zip(t["cells"], t["sample_id"])]
        for c in ("chains", "cdr3_aa", "cdr3_nt", "v_genes", "j_genes"):
            if f"{p}_{c}" in first: t[c] = first[f"{p}_{c}"].astype(str).values
        if p == "bcr" and "bcr_isotype" in d: t["isotypes"] = g["bcr_isotype"].agg(lambda x: ";".join(sorted({str(v) for v in x} - {""}))).reindex(first.index).values
        out.append(t)
    return pd.concat(out, ignore_index=True).sort_values(["cells", "clone"], ascending=[False, True], kind="stable") if out else pd.DataFrame()


def _plain(names) -> pd.Index:
    return pd.Index(names).astype(str).str.replace(r"-\d+$", "", regex=True)


def attach_vdj(adata, path, prefix: str, log=print, sample: str = "") -> int:
    """Left-join the receptors onto adata.obs by barcode (before sample prefixes are added). Returns matched cells.
    <prefix>_clone_size counts the cells of this sample in the object that share the clone."""
    cells = pd.Index(adata.obs_names.astype(str)); f = find_contigs(path)
    keep = None
    if f is not None:                                  # Cell Ranger writes ACGT…-1, other tools ACGT…
        bc = pd.Index(_contigs(f)["barcode"].unique())
        if len(bc) and not cells.isin(bc).any():
            cells = _plain(cells)
            if not cells.is_unique: cells = pd.Index(adata.obs_names.astype(str))
        plain = bool(len(bc)) and not cells.isin(bc).any()
        keep = bc[(_plain(bc) if plain else bc).isin(cells)]
        n_all = len(bc)
    t = read_vdj(path, prefix, sample, barcodes=keep)
    if t.empty:
        log(f"  {prefix.upper()}: no cell of this sample has a complete {prefix.upper()} in {path}")
        return 0
    if plain: t.index = _plain(t.index); t = t[~t.index.duplicated()]
    for c in t.columns:
        vals = t[c].reindex(cells)
        adata.obs[c] = vals.fillna(0).astype(int).values if c.endswith("_n_contigs") else vals.fillna("").astype(str).values
    adata.obs[f"has_{prefix}"] = np.asarray(cells.isin(t.index))
    clo = adata.obs[f"{prefix}_clonotype"]; size = clo[clo != ""].value_counts()
    adata.obs[f"{prefix}_clone_size"] = clo.map(size).fillna(0).astype(int).values
    n = int(adata.obs[f"has_{prefix}"].sum()); big = int((size > 1).sum())
    log(f"  {prefix.upper()}: {n:,} of {adata.n_obs:,} cells have a {prefix.upper()} ({n_all:,} barcodes in {Path(path).name}); "
        f"{len(size):,} clones, {big:,} with more than one cell")
    return n


def fill_missing(adata) -> None:
    """After samples are joined: cells of samples without VDJ data get the same empty values as cells without a receptor."""
    o = adata.obs
    for p in CHAINS:
        for c in [c for c in o.columns if c.startswith(p + "_") or c == f"has_{p}"]:
            v = o[c].astype(object).where(o[c].notna(), None)
            if c.startswith("has_"): o[c] = [x is not None and bool(x) for x in v]
            elif c.endswith(("_n_contigs", "_clone_size")): o[c] = [int(x or 0) for x in v]
            else: o[c] = [str(x or "") for x in v]
