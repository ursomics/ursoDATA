"""Bulk RNA-seq quantification -> AnnData (samples x genes). Counts in X, TPM/other in layers."""
from __future__ import annotations
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp
import anndata as ad


def _assemble(series: dict, layers: dict | None = None) -> ad.AnnData:
    df = pd.DataFrame(series).fillna(0.0)
    a = ad.AnnData(X=sp.csr_matrix(df.T.values.astype(np.float32)),
                   obs=pd.DataFrame(index=list(df.columns)), var=pd.DataFrame(index=list(df.index)))
    a.var["gene_ids"] = a.var_names.astype(str)
    for k, d in (layers or {}).items():
        d = pd.DataFrame(d).reindex(df.index).fillna(0.0)
        a.layers[k] = d.T.values.astype(np.float32)
    return a


def read_star_counts(files: dict, strand: str = "unstranded") -> ad.AnnData:
    """files: sample -> ReadsPerGene.out.tab. strand: unstranded | forward | reverse."""
    col = {"unstranded": 1, "forward": 2, "reverse": 3}[strand]
    s = {}
    for k, f in files.items():
        df = pd.read_csv(f, sep="\t", header=None, index_col=0)
        df = df[~df.index.str.startswith("N_")]
        s[k] = df[col]
    return _assemble(s)


def read_featurecounts(files: dict) -> ad.AnnData:
    """files: sample -> featureCounts table (one sample each), or a single merged table under key '*'."""
    s = {}
    for k, f in files.items():
        df = pd.read_csv(f, sep="\t", comment="#", index_col=0)
        meta = {"Chr", "Start", "End", "Strand", "Length"}
        cnt = df[[c for c in df.columns if c not in meta]]
        if k == "*":
            for c in cnt.columns:
                s[Path(str(c)).name.replace(".bam", "")] = cnt[c]
        else:
            s[k] = cnt.iloc[:, 0]
    return _assemble(s)


def read_salmon(files: dict, tx2gene: pd.DataFrame | None = None) -> ad.AnnData:
    """files: sample -> quant.sf. tx2gene: DataFrame with columns transcript_id, gene_id (versions ignored)."""
    cnt, tpm = {}, {}
    for k, f in files.items():
        q = pd.read_csv(f, sep="\t", index_col=0)
        q.index = q.index.astype(str)
        if tx2gene is not None:
            m = tx2gene.assign(transcript_id=lambda d: d.transcript_id.astype(str)).drop_duplicates("transcript_id").set_index("transcript_id")["gene_id"]
            q["gene"] = [m.get(i, m.get(i.split(".")[0], i)) for i in q.index]
        else:
            q["gene"] = q.index
        g = q.groupby("gene")[["NumReads", "TPM"]].sum()
        cnt[k], tpm[k] = g["NumReads"], g["TPM"]
    return _assemble(cnt, {"tpm": tpm})


def read_kallisto_bulk(files: dict, tx2gene: pd.DataFrame | None = None) -> ad.AnnData:
    """files: sample -> abundance.tsv"""
    cnt, tpm = {}, {}
    for k, f in files.items():
        q = pd.read_csv(f, sep="\t", index_col=0)
        q.index = q.index.astype(str)
        if tx2gene is not None:
            m = tx2gene.drop_duplicates("transcript_id").set_index("transcript_id")["gene_id"]
            q["gene"] = [m.get(i, m.get(i.split(".")[0], i)) for i in q.index]
        else:
            q["gene"] = q.index
        g = q.groupby("gene")[["est_counts", "tpm"]].sum()
        cnt[k], tpm[k] = g["est_counts"], g["tpm"]
    return _assemble(cnt, {"tpm": tpm})


def read_counts_table(path, sep=None) -> ad.AnnData:
    """Plain genes x samples table (csv/tsv) from any pipeline."""
    df = pd.read_csv(path, sep=sep, engine="python", index_col=0)
    return _assemble({c: df[c] for c in df.columns})


def read_bulk(kind: str, files: dict, **kw) -> ad.AnnData:
    kind = kind.lower()
    if kind in ("star", "star_counts"):
        a = read_star_counts(files, kw.get("strand", "unstranded"))
    elif kind in ("featurecounts", "hisat2"):
        a = read_featurecounts(files)
    elif kind == "salmon":
        a = read_salmon(files, kw.get("tx2gene"))
    elif kind == "kallisto":
        a = read_kallisto_bulk(files, kw.get("tx2gene"))
    elif kind in ("table", "counts"):
        a = read_counts_table(next(iter(files.values())))
    else:
        raise ValueError(f"Unknown bulk kind: {kind}")
    a.uns["source"] = {"type": "bulk_" + kind}
    return a
