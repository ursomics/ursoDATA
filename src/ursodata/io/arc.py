"""RNA and ATAC from the same nuclei (10x Multiome, Cell Ranger ARC). The genes stay in .X as for any other run; the peaks go
to .obsm['atac'] (cells x peaks, sparse), and what is known of each peak to .uns['atac_peaks']."""
from __future__ import annotations
import re
from pathlib import Path

import anndata as ad
import numpy as np
import pandas as pd
import scipy.sparse as sp

KEY, PEAKS = "atac", "atac_peaks"
CELL_COLS = ("nCount_ATAC", "nFeature_ATAC", "atac_fragments", "percent.in_peaks", "percent.TSS")
CHUNK = 4_000_000


def is_arc(path) -> bool:
    """A Cell Ranger ARC output folder (or a file of one)?"""
    try: p = Path(path).expanduser(); p = p if p.is_dir() else p.parent
    except (TypeError, ValueError): return False
    return any(next(d.glob(f"*{x}"), None) for d in (p, p / "outs", p.parent) if d.is_dir() for x in ("atac_peaks.bed", "atac_fragments.tsv.gz"))


def beside(matrix, name: str) -> Path | None:
    """A file of the same run: next to the matrix. Files downloaded from 10x have the run's name in front."""
    d = Path(matrix).parent; f = d / name
    if f.exists(): return f
    hits = sorted(d.glob(f"*{name}")); return hits[0] if len(hits) == 1 else None


def peak_table(names) -> pd.DataFrame:
    """chr1:100-200 (or chr1-100-200) -> chrom, start, end; the index is chr1-100-200, the way Signac and Seurat name peaks."""
    m = pd.Series([str(n) for n in names]).str.extract(r"^(.*)[:\-_](\d+)[\-_](\d+)$"); bad = m[0].isna()
    if bad.any(): raise ValueError(f"'{list(names)[int(np.argmax(bad.values))]}' is not a peak (chromosome:start-end).")
    t = pd.DataFrame({"chrom": m[0].astype(str).values, "start": m[1].astype(np.int64).values, "end": m[2].astype(np.int64).values}); return _named(t)


def _named(t):
    t.index = pd.Index([f"{c}-{s}-{e}" for c, s, e in zip(t["chrom"], t["start"], t["end"])], dtype=object); return t


def genes_of(t: pd.DataFrame, f) -> pd.DataFrame:
    """Add the gene, distance and kind (promoter, distal, intergenic) that Cell Ranger ARC gives each peak."""
    if f is None: return t
    a = pd.read_csv(f, sep="\t", dtype=str, keep_default_na=False)
    if "peak" in a and "chrom" not in a: a[["chrom", "start", "end"]] = a["peak"].str.extract(r"^(.*)[:_](\d+)[\-_](\d+)$")     # ARC 1.0
    k = a["chrom"] + "-" + a["start"].astype(str) + "-" + a["end"].astype(str); g = a.groupby(k, sort=False)
    for c in ("gene", "distance", "peak_type"):
        if c in a: t[c] = g[c].agg(";".join).reindex(t.index).fillna("").astype(str).values
    return t


def add_atac(main: ad.AnnData, peaks: ad.AnnData, matrix, log=print) -> ad.AnnData:
    """Put the peaks of one Cell Ranger ARC sample, and what ARC says of its cells, into the gene expression object."""
    main.obsm[KEY] = sp.csr_matrix(peaks.X).astype(np.float32); t = peak_table(peaks.var["gene_ids"])
    main.uns[PEAKS] = genes_of(t, beside(matrix, "atac_peak_annotation.tsv")); f = beside(matrix, "atac_fragments.tsv.gz")
    main.uns["atac_source"] = {"fragments": str(f.resolve()) if f else ""}
    m = beside(matrix, "per_barcode_metrics.csv")
    if m is not None:
        d = pd.read_csv(m, index_col="barcode", usecols=lambda c: c in ("barcode", "atac_fragments", "atac_peak_region_fragments", "atac_TSS_fragments")).reindex(main.obs_names)
        if "atac_fragments" in d and d["atac_fragments"].notna().all():
            n = d["atac_fragments"].astype(float); main.obs["atac_fragments"] = n.astype(int).values
            for c, k in (("percent.in_peaks", "atac_peak_region_fragments"), ("percent.TSS", "atac_TSS_fragments")):
                if k in d: main.obs[c] = (100 * d[k].astype(float) / n.clip(lower=1)).values
    counts(main); log(f"  ATAC: {len(t):,} peaks, {main.obs['nCount_ATAC'].median():,.0f} cut sites in peaks per cell (median)"); return main


def counts(a):
    X = sp.csr_matrix(a.obsm[KEY]); a.obs["nCount_ATAC"] = np.asarray(X.sum(1)).ravel().astype(np.float64); a.obs["nFeature_ATAC"] = np.diff(X.indptr).astype(int)


# ---------------------------------------------------------------- several samples
def union(tables) -> pd.DataFrame:
    """One list of peaks for all samples: peaks that overlap become one, from the first start to the last end."""
    t = pd.concat([x[["chrom", "start", "end"]] for x in tables], ignore_index=True); order = {c: i for i, c in enumerate(dict.fromkeys(t["chrom"]))}
    t = t.assign(_c=t["chrom"].map(order)).sort_values(["_c", "start", "end"], kind="stable").reset_index(drop=True)
    top = t.groupby("_c")["end"].cummax().shift(1); new = (t["_c"] != t["_c"].shift(1)) | (t["start"] >= top); g = new.cumsum()
    return _named(t.groupby(g, sort=False).agg(chrom=("chrom", "first"), start=("start", "min"), end=("end", "max")).reset_index(drop=True))


def _finder(t: pd.DataFrame) -> dict:
    """chromosome -> (starts, ends, row numbers), sorted; the peaks of one list never overlap."""
    out = {}; pos = np.arange(len(t))
    for c, i in pd.Series(pos).groupby(t["chrom"].values, sort=False): i = i.values[np.argsort(t["start"].values[i.values], kind="stable")]; out[c] = (t["start"].values[i], t["end"].values[i], i)
    return out


def _peak_of(find, x):
    s, e, i = find; k = np.searchsorted(s, x, side="right") - 1; ok = k >= 0; ok[ok] = x[ok] < e[k[ok]]; return np.where(ok, i[np.maximum(k, 0)], -1)


def count_fragments(f, cells, t: pd.DataFrame, chunk: int = CHUNK) -> sp.csr_matrix:
    """Count the cut sites of each cell in each peak from atac_fragments.tsv.gz, the way Cell Ranger ARC does: both ends of a
    fragment count once, whatever the number of duplicate reads. On 10x's 3k PBMC data this gives ARC's own matrix, count for count."""
    idx = pd.Index([str(c) for c in cells]); find = _finder(t); n, m = len(cells), len(t); out = sp.csr_matrix((n, m), dtype=np.float32)
    for d in pd.read_csv(f, sep="\t", comment="#", header=None, usecols=[0, 1, 2, 3], names=["chrom", "start", "end", "cell"], dtype={"chrom": "category", "start": np.int64, "end": np.int64, "cell": "category"}, chunksize=chunk):
        c = d["cell"].cat; cell = np.append(idx.get_indexer(c.categories.astype(str)), -1)[c.codes.values]; keep = cell >= 0; d = d[keep]; cell = cell[keep].astype(np.int64); hits = []
        for c, i in pd.Series(np.arange(len(d))).groupby(d["chrom"].astype(str).values, sort=False):
            if c not in find: continue
            i = i.values
            for x in (d["start"].values[i], d["end"].values[i]):
                p = _peak_of(find[c], x); ok = p >= 0; hits.append(cell[i][ok] * m + p[ok])
        if hits:
            k, v = np.unique(np.concatenate(hits), return_counts=True); out = out + sp.csr_matrix((v.astype(np.float32), (k // m, k % m)), shape=(n, m))
    return sp.csr_matrix(out)


def combine(adatas: dict, warnings: list, log=print) -> bool:
    """Give all samples of a run the same peaks. Every Cell Ranger ARC run finds its own, so they are merged, and the cut
    sites are counted again from the fragments: a sample then has a count where only another one had a peak. True when they were counted again."""
    have = {s: a for s, a in adatas.items() if KEY in a.obsm}
    if not have: return False
    if len(have) < len(adatas):
        no = [s for s in adatas if s not in have]; warnings.append(f"{', '.join(no)}: no ATAC, so the peaks of the other samples were left out. Run samples with and without ATAC separately to keep them.")
        for a in have.values():
            del a.obsm[KEY]; a.uns.pop(PEAKS, None); a.obs = a.obs.drop(columns=[c for c in CELL_COLS if c in a.obs])
        return False
    tabs = [a.uns[PEAKS] for a in have.values()]
    if len(have) == 1 or all(t.index.equals(tabs[0].index) for t in tabs): return False
    u = union(tabs); frag = {s: a.uns.get("atac_source", {}).get("fragments", "") for s, a in have.items()}; again = all(frag.values())
    log(f"  ATAC: the samples have {', '.join(f'{len(t):,}' for t in tabs)} peaks of their own, merged into {len(u):,}")
    if not again: warnings.append(f"ATAC: atac_fragments.tsv.gz is missing for {', '.join(s for s, f in frag.items() if not f)}, so the counts of overlapping peaks were added up. A peak found in one sample only is 0 in the others, so don't compare samples peak by peak.")
    find = _finder(u)
    for (s, a), t in zip(have.items(), tabs):
        if again: log(f"  ATAC: counting the merged peaks of {s} from its fragments"); a.obsm[KEY] = count_fragments(frag[s], a.obs_names, u)
        else:
            to = np.empty(len(t), dtype=np.int64)
            for c, i in pd.Series(np.arange(len(t))).groupby(t["chrom"].values, sort=False): to[i.values] = _peak_of(find[c], t["start"].values[i.values])
            a.obsm[KEY] = sp.csr_matrix(a.obsm[KEY] @ sp.csr_matrix((np.ones(len(t), np.float32), (np.arange(len(t)), to)), shape=(len(t), len(u))))
        counts(a)
    if "gene" in tabs[0]:                                      # the genes of the peaks that went into each merged one
        x = pd.concat(tabs); hit = np.empty(len(x), dtype=np.int64)
        for c, i in pd.Series(np.arange(len(x))).groupby(x["chrom"].values, sort=False): hit[i.values] = _peak_of(find[c], x["start"].values[i.values])
        for c in ("gene", "peak_type"):
            if c in x: u[c] = pd.Series(x[c].fillna("").values).groupby(hit).agg(lambda v: ";".join(dict.fromkeys(y for z in v for y in z.split(";") if y))).reindex(range(len(u))).fillna("").values
    for a in have.values(): a.uns[PEAKS] = u
    return again


def take(adatas: dict):
    """Before the samples are put together: their peak list and fragment files (anndata would drop .uns)."""
    a = [x for x in adatas.values() if KEY in x.obsm]
    return (a[0].uns[PEAKS], {s: x.uns.get("atac_source", {}).get("fragments", "") for s, x in adatas.items()}) if a else None


def put(adata, kept) -> None:
    if kept and KEY in adata.obsm: adata.obsm[KEY] = sp.csr_matrix(adata.obsm[KEY]); adata.uns[PEAKS] = kept[0].copy(); adata.uns["atac_fragments"] = {re.sub(r"[/]", "_", s): f for s, f in kept[1].items()}; adata.uns.pop("atac_source", None)
