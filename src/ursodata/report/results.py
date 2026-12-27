"""Read a finished run's output folder: job.json, run_summary.json, the .h5ad cells table and the FastQC / MultiQC files."""
from __future__ import annotations
import json, re, zipfile
from pathlib import Path

import numpy as np
import pandas as pd

QC_COLS = ["nCount_RNA", "nFeature_RNA", "percent.mt", "percent.ribo", "percent.hb",
           "nCount_ATAC", "nFeature_ATAC", "atac_fragments", "percent.in_peaks", "percent.TSS"]
QC_LABEL = {"nCount_RNA": "UMIs per cell", "nFeature_RNA": "Genes per cell", "percent.mt": "% mitochondrial",
            "percent.ribo": "% ribosomal", "percent.hb": "% hemoglobin", "nCount_ATAC": "ATAC cut sites per cell", "nFeature_ATAC": "Peaks per cell",
            "atac_fragments": "ATAC fragments per cell", "percent.in_peaks": "% ATAC fragments in peaks", "percent.TSS": "% ATAC fragments at gene starts"}
GROUP_COLS = ["sample_id", "condition", "batch", "replicate", "tissue", "species", "group", "donor", "treatment"]


class Results:
    """Everything the Plot studio and the report need from one output folder."""

    def __init__(self, outdir):
        self.outdir = Path(outdir).expanduser()
        if not self.outdir.is_dir():
            raise FileNotFoundError(f"Output folder not found: {self.outdir}")
        rd = lambda n: json.loads((self.outdir / n).read_text()) if (self.outdir / n).exists() else {}
        self.job, self.summary = rd("job.json"), rd("run_summary.json")
        self.name = self.summary.get("name") or self.job.get("name") or self.outdir.name
        self.h5ad = self._find_h5ad()
        self._obs = self._var = None; self._top = None; self._fq = None

    # ---- files
    def _find_h5ad(self):
        p = (self.summary.get("outputs") or {}).get("h5ad")
        if p and Path(p).exists(): return Path(p)
        if p and (self.outdir / Path(p).name).exists(): return self.outdir / Path(p).name
        hs = sorted(self.outdir.glob("*.h5ad"))
        return hs[0] if hs else None

    @property
    def rds(self):
        p = (self.summary.get("outputs") or {}).get("rds")
        return Path(p) if p and Path(p).exists() else next(iter(sorted(self.outdir.glob("*.rds"))), None)

    @property
    def multiqc(self):
        p = self.outdir / "qc" / "multiqc_report.html"
        return p if p.exists() else None

    def fastqc_html(self):
        return sorted((self.outdir / "qc").rglob("*_fastqc.html")) if (self.outdir / "qc").exists() else []

    @property
    def vdj_only(self):
        """A run of BCR / TCR libraries without gene expression: cells, but no genes."""
        return bool(self.summary.get("vdj_only"))

    @property
    def clones_csv(self):
        p = (self.summary.get("outputs") or {}).get("clones"); p = Path(p) if p else None
        return p if p and p.exists() else self.outdir / p.name if p and (self.outdir / p.name).exists() else None

    def report_dir(self):
        d = self.outdir / "report"; d.mkdir(parents=True, exist_ok=True); return d

    # ---- cells
    @property
    def has_cells(self):
        return self.h5ad is not None

    @property
    def obs(self) -> pd.DataFrame:
        if self._obs is None:
            if not self.h5ad: raise FileNotFoundError("No .h5ad in this output folder. Tick AnnData .h5ad under Outputs and run again.")
            import anndata as ad
            a = ad.read_h5ad(self.h5ad, backed="r")
            self._obs, self._var = a.obs.copy(), a.var.copy(); a.file.close()
            if "sample_id" not in self._obs: self._obs["sample_id"] = "all"
            for p in ("bcr", "tcr"):      # a name for the cells without a receptor, so they can be a group of their own
                for c in (f"{p}_chains", f"{p}_isotype"):
                    if c in self._obs and f"has_{p}" in self._obs:
                        v = self._obs[c].astype(str); has = self._obs[f"has_{p}"].astype(bool); self._obs[c] = v.where(v != "", np.where(has, "not found", f"no {p.upper()}"))
        return self._obs

    def group_cols(self):
        o = self.obs; out = []
        for c in GROUP_COLS + [c for c in o.columns if c not in GROUP_COLS]:
            if c in o and c not in out and c not in QC_COLS and c != "barcode" and not re.match(r"(bcr|tcr)_(cdr3|v_genes|j_genes|clonotype)", c):
                n = o[c].astype(str).nunique()
                if 1 <= n <= 60 and (c in GROUP_COLS or str(o[c].dtype) in ("category", "object", "str", "string")):
                    out.append(c)
        return out

    def qc_cols(self):
        return [c for c in QC_COLS if c in self.obs]

    def per_sample(self) -> pd.DataFrame:
        o = self.obs; g = o.groupby(o["sample_id"].astype(str), sort=False, observed=True)
        t = pd.DataFrame({"Cells": g.size()})
        for c, lbl in (("nCount_RNA", "Median UMIs"), ("nFeature_RNA", "Median genes"), ("percent.mt", "Median % mt"), ("nCount_ATAC", "Median ATAC cut sites"), ("percent.in_peaks", "Median % in peaks")):
            if c in o: t[lbl] = g[c].median()
        for p in ("tcr", "bcr"):
            if f"has_{p}" in o and o[f"has_{p}"].astype(bool).any(): t[f"% with {p.upper()}"] = 100 * o[f"has_{p}"].astype(bool).groupby(o["sample_id"].astype(str), sort=False).mean()
            if self.vdj_only and f"{p}_clone_size" in o:
                d = o[o[f"has_{p}"].astype(bool)]; q = d.groupby(d["sample_id"].astype(str), sort=False); size = q[f"{p}_clone_size"]
                t[f"{p.upper()} cells"] = q.size(); t[f"{p.upper()} clones"] = d[f"{p}_clonotype"].astype(str).groupby(d["sample_id"].astype(str), sort=False).nunique(); t[f"Largest {p.upper()} clone"] = size.max()
                for k in (f"{p.upper()} cells", f"{p.upper()} clones", f"Largest {p.upper()} clone"): t[k] = t[k].fillna(0).astype(int)
                t = t.drop(columns=[f"% with {p.upper()}"], errors="ignore")
        for c in ("condition", "batch"):
            if c in o: t[c.capitalize()] = g[c].first().astype(str)
        t.index.name = "Sample"
        return t

    def top_genes(self, n=20):
        """Genes taking the largest share of each cell's counts: (gene names, cells × n fraction matrix). Read in chunks."""
        if self._top is not None and self._top[0].shape[1] >= n:
            return self._top[1][:n], self._top[0][:, :n]
        import anndata as ad
        a = ad.read_h5ad(self.h5ad, backed="r"); X = a.X; nobs = a.n_obs; step = 4000
        tot = np.zeros(nobs); gs = np.zeros(a.n_vars)
        for i in range(0, nobs, step):
            x = X[i:i + step]; tot[i:i + step] = np.asarray(x.sum(1)).ravel(); gs += np.asarray(x.sum(0)).ravel()
        idx = np.argsort(-gs)[:max(n, 30)]
        frac = np.zeros((nobs, len(idx)))
        for i in range(0, nobs, step):
            x = X[i:i + step][:, idx]; x = x.toarray() if hasattr(x, "toarray") else np.asarray(x)
            frac[i:i + step] = x / np.maximum(tot[i:i + step, None], 1)
        var = a.var; names = (var["gene_name"] if "gene_name" in var else var.index.to_series()).astype(str).values[idx]
        a.file.close(); self._top = (frac * 100, list(names))
        return self._top[1][:n], self._top[0][:, :n]

    # ---- FastQC (read straight from the *_fastqc.zip files; MultiQC is not needed)
    def fastqc_sections(self):
        """{file: {section: (status, header, lines)}} of every FastQC report."""
        if self._fq is None: self.fastqc()
        return self._fq[1]

    def fastqc(self) -> pd.DataFrame:
        from .reads import sections
        if self._fq is not None: return self._fq[0].copy()
        rows = []; secs = {}
        qc = self.outdir / "qc"
        for z in sorted(qc.rglob("*_fastqc.zip")) if qc.exists() else []:
            try:
                with zipfile.ZipFile(z) as zf:
                    nm = next(n for n in zf.namelist() if n.endswith("fastqc_data.txt"))
                    txt = zf.read(nm).decode("utf8", "replace")
            except Exception:
                continue
            r = {"File": z.name[:-len("_fastqc.zip")]}; secs[r["File"]] = sections(txt)
            for k, col in (("Total Sequences", "Reads"), ("%GC", "% GC"), ("Sequence length", "Length")):
                m = re.search(rf"^{re.escape(k)}\t(.+)$", txt, re.M)
                if m: r[col] = m.group(1).strip()
            m = re.search(r"^#Total Deduplicated Percentage\t(.+)$", txt, re.M)
            if m: r["% duplicate"] = round(100 - float(m.group(1)), 1)
            fails = re.findall(r"^>>(.+?)\t(warn|fail)$", txt, re.M)
            r["Flags"] = ", ".join(f"{a} ({b})" for a, b in fails) or "all pass"
            rd = re.search(r"_(R[12]|I[12])(?:_\d+)?$", r["File"])
            r["Read"] = rd.group(1) if rd else ""
            r["Sample"] = re.sub(r"(_S\d+)?(_L\d{3})?_(R[12]|I[12])(_\d+)?$", "", r["File"])
            rows.append(r)
        df = pd.DataFrame(rows)
        if not df.empty and "Reads" in df: df["Reads"] = pd.to_numeric(df["Reads"], errors="coerce")
        self._fq = (df, secs); return df.copy()

    # ---- run facts for the report and methods
    def chemistry(self) -> pd.DataFrame:
        rows = []
        for s in self.job.get("samples") or []:
            c = (self.summary.get("chemistry") or {}).get(str(s.get("sample_id"))) or s.get("chemistry") or ""
            if c and str(c).lower() not in ("auto", "detect") and not self.vdj_only: rows.append({"Sample": s.get("sample_id", ""), "Chemistry": c})
        return pd.DataFrame(rows)

    def facts(self):
        j, s = self.job, self.summary
        f = dict(name=self.name, assay=j.get("assay", ""), source=j.get("source", ""), backend=j.get("backend", ""),
                 reference=j.get("reference", ""), n_samples=len(s.get("samples") or j.get("samples") or []),
                 n_cells=s.get("n_cells"), n_genes=s.get("n_genes"), fastqc=bool(j.get("fastqc")), formats=j.get("formats") or [],
                 versions=s.get("versions") or {}, warnings=s.get("warnings") or [])
        f.update(n_peaks=s.get("n_peaks"), peaks_merged=s.get("peaks_merged"))
        rows = [(c, str(r.get(f"vdj_{c}") or "").strip()) for r in j.get("samples") or [] for c in ("bcr", "tcr")]; rows = [(c, p) for c, p in rows if p and p.lower() != "nan"]
        done = lambda c, r: (self.outdir / "vdj" / str(r.get("sample_id")) / f"{c}_barcode_report.tsv").exists()
        fq = {(c, r.get("sample_id")) for r in j.get("samples") or [] for c in ("bcr", "tcr") if str(r.get(f"vdj_{c}") or "").strip() and done(c, r)}
        f.update(vdj_only=self.vdj_only, vdj=[c.upper() for c in ("bcr", "tcr") if any(x == c for x, _ in rows)], vdj_fastq=bool(fq), vdj_results=len(rows) > len(fq), vdj_trust4=any("trust4" in p.lower() or p.endswith(".tsv") for _, p in rows))
        try:
            ch = self.chemistry(); f["chemistry"] = sorted(set(ch["Chemistry"])) if not ch.empty else []
        except Exception:
            f["chemistry"] = []
        return f
