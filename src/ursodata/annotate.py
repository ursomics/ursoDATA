"""Gene annotation (from GTF) + QC metrics + optional reference-based cell-type annotation."""
from __future__ import annotations
import gzip, re, json
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp
import anndata as ad

_ATTR = re.compile(r'(\w+) "([^"]*)"')


def parse_gtf(gtf, extra=()) -> pd.DataFrame:
    """GTF/GFF-like GTF (GENCODE, Ensembl, Cell Ranger) -> gene table indexed by unversioned gene_id."""
    op = gzip.open if str(gtf).endswith(".gz") else open
    rows = []
    with op(gtf, "rt") as f:
        for line in f:
            if line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) < 9 or p[2] != "gene":
                continue
            at = dict(_ATTR.findall(p[8]))
            gid = at.get("gene_id", "")
            rows.append({
                "gene_id_full": gid, "gene_id": re.sub(r"\.\d+$", "", gid),
                "gene_name": at.get("gene_name", gid),
                "gene_biotype": at.get("gene_biotype") or at.get("gene_type", ""),
                "chrom": p[0], "start": int(p[3]), "end": int(p[4]), "strand": p[6],
                **{k: at.get(k, "") for k in extra},
            })
    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError(f"No 'gene' records found in {gtf}")
    return df.drop_duplicates("gene_id").set_index("gene_id")


def tx2gene_from_gtf(gtf) -> pd.DataFrame:
    op = gzip.open if str(gtf).endswith(".gz") else open
    rows = []
    with op(gtf, "rt") as f:
        for line in f:
            if line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) < 9 or p[2] != "transcript":
                continue
            at = dict(_ATTR.findall(p[8]))
            rows.append((at.get("transcript_id", ""), at.get("gene_id", ""), at.get("gene_name", "")))
    return pd.DataFrame(rows, columns=["transcript_id", "gene_id", "gene_name"])


def annotate_genes(adata: ad.AnnData, gtf=None, species: str | None = None) -> ad.AnnData:
    """Add gene_name, biotype, chrom, mt/ribo/hb flags. If var_names are Ensembl IDs (kb/alevin/bulk) and a GTF
    is provided, var_names become unique symbols and IDs are kept in var['gene_ids']."""
    from .io.common import make_unique
    _unver = lambda x: x.astype(str).str.replace(r"\.\d+$", "", regex=True)  # drop ENSG...5 versions, keep 'Sscrofa11.1_' prefixes
    ids = _unver(adata.var["gene_ids"]) if "gene_ids" in adata.var else _unver(pd.Series(adata.var_names.astype(str), index=adata.var_names))
    if gtf is not None:
        g = parse_gtf(gtf)
        hit = ids.isin(g.index)
        if hit.mean() < 0.2 and "gene_name" in g:  # var_names may already be symbols
            by_name = g.reset_index().drop_duplicates("gene_name").set_index("gene_name")
            ids2 = pd.Series(adata.var_names.astype(str), index=adata.var_names)
            hit2 = ids2.isin(by_name.index)
            if hit2.mean() > hit.mean():
                info = by_name.reindex(ids2.values)
                adata.var["gene_name"] = ids2.values
                adata.var["gene_ids"] = [g_ if isinstance(g_, str) else i for g_, i in zip(info["gene_id"].values, ids2.values)]
                adata.var["gene_biotype"] = info["gene_biotype"].fillna("").values
                adata.var["chrom"] = info["chrom"].fillna("").values
                return _flags(adata, species)
        info = g.reindex(ids.values)
        # genes that are not in this GTF (retired or renamed IDs) keep the name from the files, or their ID
        own = adata.var["gene_name"] if "gene_name" in adata.var else pd.Series(adata.var_names, index=adata.var_names)
        own = [str(o) if isinstance(o, str) and o else str(i) for o, i in zip(own.values, ids.values)]
        name = info["gene_name"].values
        adata.var["gene_ids"] = ids.values if "gene_ids" not in adata.var else adata.var["gene_ids"].values
        adata.var["gene_name"] = [n if isinstance(n, str) and n else o for n, o in zip(name, own)]
        adata.var["gene_biotype"] = info["gene_biotype"].fillna("").values
        adata.var["chrom"] = info["chrom"].fillna("").values
        # use symbols as var_names when current names look like IDs
        looks_id = pd.Series(adata.var_names.astype(str)).str.match(r"^(ENS|LOC|Gene)").mean() > 0.5 or hit.mean() > 0.9 and (adata.var_names.astype(str) == adata.var["gene_ids"].values).mean() > 0.5
        if looks_id:
            adata.var_names = make_unique(adata.var["gene_name"].tolist())
    else:
        adata.var["gene_name"] = adata.var.get("gene_name", pd.Series(adata.var_names, index=adata.var_names)).values
    return _flags(adata, species)


GENE_NAME_CHOICES = {"symbol": "Gene symbol (e.g. CD3E)", "ensembl": "Ensembl ID (e.g. ENSG00000198851)"}


def set_feature_names(adata: ad.AnnData, which: str = "symbol", gtf=None, log=print) -> ad.AnnData:
    """Gene IDs in the objects. `which` is one ID or a comma list, e.g. "symbol,ensembl,entrez_id":
    the FIRST one becomes the row names, every one is stored as a gene-metadata column
    (symbol -> gene_name, ensembl -> gene_ids, any other GTF gene attribute -> a column of that name).
    Missing values fall back to the gene symbol; duplicate row names get .1, .2 ..."""
    from .io.common import make_unique
    wanted = [w.strip() for w in str(which or "symbol").split(",") if w.strip()] or ["symbol"]
    sym = adata.var["gene_name"].astype(str).values if "gene_name" in adata.var else adata.var_names.astype(str).values
    ids = adata.var["gene_ids"].astype(str).values if "gene_ids" in adata.var else None
    other = [w for w in wanted if w not in ("symbol", "ensembl")]
    g = None
    if other:
        if gtf is None:
            log(f"Gene IDs {other} need a GTF (reference genome); skipped")
        else:
            g = parse_gtf(gtf, extra=tuple(other))
    cols = {"symbol": list(sym), "ensembl": list(ids) if ids is not None else None}
    for w in other:
        if g is None:
            cols[w] = None; continue
        key = pd.Series(ids if ids is not None else sym).str.replace(r"\.\d+$", "", regex=True)
        tab = g[w] if ids is not None else g.reset_index().drop_duplicates("gene_name").set_index("gene_name")[w]
        val = tab.reindex(key.values).fillna("").astype(str).values
        hit = sum(1 for v in val if v)
        if not hit:
            log(f"Gene IDs: no '{w}' attribute in the GTF; skipped"); cols[w] = None; continue
        adata.var[w] = val
        cols[w] = [v if v else s for v, s in zip(val, sym)]
        log(f"Gene IDs: '{w}' found for {hit} of {len(val)} genes")
    if "ensembl" in wanted and ids is None:
        log("Gene IDs: no Ensembl IDs in this data")
    rown = next((w for w in wanted if cols.get(w) is not None), "symbol")
    if rown != wanted[0]:
        log(f"Gene IDs: row names fall back to '{rown}'")
    adata.var_names = make_unique(cols[rown])
    return adata


def _flags(adata, species=None):
    nm = adata.var["gene_name"].fillna("").astype(str)
    chrom = adata.var["chrom"].fillna("").astype(str) if "chrom" in adata.var else pd.Series("", index=adata.var_names)
    if "genome" in adata.var:  # combined (multi-species) reference: strip the '<genome>_' prefix before matching
        px = adata.var["genome"].fillna("").astype(str).values
        nm = pd.Series([n[len(g) + 1:] if g and n.startswith(g + "_") else n for n, g in zip(nm, px)], index=nm.index)
        chrom = pd.Series([c[len(g) + 1:] if g and c.startswith(g + "_") else c for c, g in zip(chrom, px)], index=chrom.index)
    mt = nm.str.match(r"^(MT-|mt-|Mt-)", case=True) | chrom.isin(["MT", "chrM", "M", "Mt"])
    adata.var["mt"] = mt.values
    adata.var["ribo"] = nm.str.match(r"^(RPS|RPL|Rps|Rpl)\d").values
    adata.var["hb"] = nm.str.match(r"^(HB[ABDEGMQZ]\d?|Hb[ab]-)").values & ~nm.str.match(r"^HBEGF|^HBP1|^HBS1L").values
    return adata


def add_qc_metrics(adata: ad.AnnData) -> ad.AnnData:
    X = adata.X
    tot = np.asarray(X.sum(1)).ravel()
    ng = np.asarray((X > 0).sum(1)).ravel()
    adata.obs["nCount_RNA"] = tot
    adata.obs["nFeature_RNA"] = ng
    for flag, col in (("mt", "percent.mt"), ("ribo", "percent.ribo"), ("hb", "percent.hb")):
        if flag in adata.var and adata.var[flag].any():
            m = adata.var[flag].values
            adata.obs[col] = 100 * np.asarray(X[:, m].sum(1)).ravel() / np.maximum(tot, 1)
    return adata


# ---------------- cell-type annotation (optional, lightweight) -----------------
def _lognorm(X):
    X = sp.csr_matrix(X, dtype=np.float32)
    s = np.asarray(X.sum(1)).ravel(); s[s == 0] = 1
    X = sp.diags(1e4 / s) @ X
    X.data = np.log1p(X.data)
    return X.tocsr()


def annotate_cell_types(adata: ad.AnnData, reference: str | None = None, label_key: str = "cell_type",
                        markers: dict | str | None = None, out_key: str = "urso_celltype") -> ad.AnnData:
    """Reference-based (centroid correlation to a labelled .h5ad) and/or marker-score annotation.
    Per-cell labels in obs[out_key], confidence in obs[out_key+'_score']."""
    if reference:
        ref = ad.read_h5ad(reference)
        if label_key not in ref.obs:
            raise KeyError(f"'{label_key}' not in reference obs: {list(ref.obs.columns)}")
        sym = lambda a: (a.var["gene_name"].astype(str).values if "gene_name" in a.var else a.var_names.astype(str).values)
        qn, rn = pd.Index(sym(adata)), pd.Index(sym(ref))
        shared = qn.intersection(rn)
        if len(shared) < 200:
            raise ValueError(f"Only {len(shared)} shared genes with reference; check species/gene naming")
        qi = pd.Series(range(len(qn)), index=qn[~qn.duplicated()])[shared].values
        ri = pd.Series(range(len(rn)), index=rn[~rn.duplicated()])[shared].values
        Xq = _lognorm(adata.X)[:, qi].toarray()
        Xr = ref.X if ref.raw is None else ref.X
        Xr = Xr if not sp.issparse(Xr) else Xr.tocsr()
        Xr = _lognorm(Xr)[:, ri]
        labels = ref.obs[label_key].astype(str).values
        cats = sorted(set(labels))
        cent = np.vstack([np.asarray(Xr[labels == c].mean(0)).ravel() for c in cats])
        def z(M):
            M = M - M.mean(1, keepdims=True); sd = M.std(1, keepdims=True); sd[sd == 0] = 1
            return M / sd
        C = z(Xq) @ z(cent).T / Xq.shape[1]
        adata.obs[out_key] = np.array(cats)[C.argmax(1)]
        adata.obs[out_key + "_score"] = C.max(1)
    if markers:
        mk = json.load(open(markers)) if isinstance(markers, (str, Path)) else markers
        L = _lognorm(adata.X)
        names = pd.Series(range(adata.n_vars), index=adata.var["gene_name"].astype(str).values if "gene_name" in adata.var else adata.var_names)
        names = names[~names.index.duplicated()]
        sc = {}
        for ct, genes in mk.items():
            idx = [names[g] for g in genes if g in names.index]
            if idx:
                sc[ct] = np.asarray(L[:, idx].mean(1)).ravel()
        if sc:
            df = pd.DataFrame(sc, index=adata.obs_names)
            adata.obs[out_key + "_marker"] = df.idxmax(1).values
            adata.obs[out_key + "_marker_score"] = df.max(1).values
            if not reference:
                adata.obs[out_key] = adata.obs[out_key + "_marker"]
    return adata


_ENS = {"": "human", "MUS": "mouse", "RNO": "rat", "SSC": "pig", "MMU": "rhesus_macaque"}


def guess_reference(adata, species=()) -> str:
    """The genome that the genes of a counted matrix belong to: by the Ensembl IDs, then a genome the user added, then the species
    in the sample table, then the way the gene names are written (CD3E or Cd3e). "" when nothing fits."""
    from . import references as R
    refs = R.list_refs(); names = pd.Series(adata.var_names.astype(str)); ids = adata.var["gene_ids"].astype(str) if "gene_ids" in adata.var else names
    code = ids.str.extract(r"^(?:.+_)?ENS([A-Z]*)G\d{6,}", expand=False); n = code.value_counts(); n = n[n >= max(1, .02 * len(ids))]
    found = {_ENS.get(c, c) for c in n.index}
    if len(found) > 1:      # cells of several species: only their combined genome fits
        return next((r["name"] for r in refs if r.get("combined") and r["ready"] and set(r.get("parts") or []) == found), "")
    if n.sum() >= .3 * len(ids) and found <= {r["name"] for r in refs}: return found.pop()
    keys = set(ids.str.replace(r"\.\d+$", "", regex=True)) | set(names)
    for r in refs:
        if r["ready"] and not r.get("builtin") and not r.get("combined"):
            g = parse_gtf(R.get_ref(r["name"])["gtf"]); have = set(g.index) | set(g["gene_name"])
            if len(keys & have) > .5 * len(names): return r["name"]
    if found: return ""                    # an animal without a genome here
    want = {str(s).strip().lower() for s in species if str(s).strip() and str(s).lower() != "nan"}
    if want: return next((r["name"] for r in refs if len(want) == 1 and r.get("builtin") and want <= {r["name"].lower(), str(r["species"]).lower()}), "")
    a = names[names.str.match(r"^[A-Za-z]{3,}")]
    if len(a) and (a.str.upper() == a).mean() > .7: return "human"
    return "mouse" if len(a) and (a.str.capitalize() == a).mean() > .6 else ""


def detect_genomes(adata, known: dict | None = None) -> dict:
    """Genome prefixes of a multi-species object ({prefix: species label}). Uses `known` (from a combined
    reference) or infers Cell Ranger-style prefixes ('GRCh38_', 'mm10_') from gene IDs. {} if single-species."""
    ids = (adata.var["gene_ids"] if "gene_ids" in adata.var else pd.Series(adata.var_names, index=adata.var_names)).astype(str)
    if known:
        px = [p for p in known if ids.str.startswith(p + "_").any()]
        return {p: known[p] for p in px} if len(px) >= 2 else {}
    tok = ids.str.extract(r"^([A-Za-z0-9.]+?)_", expand=False).dropna()
    vc = tok.value_counts()
    vc = vc[vc >= max(50, 0.01 * len(ids))]
    return {p: p for p in vc.index} if len(vc) >= 2 and vc.sum() > 0.8 * len(ids) else {}


def call_species(adata, genomes: dict, min_frac: float = 0.9, log=print):
    """Per cell: UMIs per genome, fraction, and a species call (>= min_frac of UMIs from one genome, else 'mixed').
    Adds var['genome'] and obs: species, umis_<sp>, frac_<sp>."""
    import numpy as np
    ids = (adata.var["gene_ids"] if "gene_ids" in adata.var else pd.Series(adata.var_names, index=adata.var_names)).astype(str)
    g = np.array([next((p for p in genomes if i.startswith(p + "_")), "") for i in ids])
    adata.var["genome"] = g
    tot = np.asarray(adata.X.sum(axis=1)).ravel().astype(float)
    best, bestf = np.array([""] * adata.n_obs, dtype=object), np.zeros(adata.n_obs)
    for p, sp in genomes.items():
        u = np.asarray(adata.X[:, g == p].sum(axis=1)).ravel().astype(float)
        f = np.divide(u, tot, out=np.zeros_like(u), where=tot > 0)
        adata.obs[f"umis_{sp}"] = u
        adata.obs[f"frac_{sp}"] = f.round(4)
        m = f > bestf
        best[m], bestf[m] = sp, f[m]
    call = np.where(tot == 0, "none", np.where(bestf >= min_frac, best, "mixed"))
    adata.obs["species"] = pd.Categorical(call)
    vc = pd.Series(call).value_counts()
    log("Species call per cell (>= {:.0%} of UMIs): ".format(min_frac) + ", ".join(f"{k} {v:,}" for k, v in vc.items()))
    return adata
