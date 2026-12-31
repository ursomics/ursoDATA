"""Read a finished run's output folder: job.json, run_summary.json, the .h5ad cells table and the FastQC / MultiQC files."""
from __future__ import annotations
import json, re, zipfile
from pathlib import Path

from typing import TYPE_CHECKING

from .._lazy import Lazy
if TYPE_CHECKING: import numpy as np, pandas as pd
else: np, pd = Lazy("numpy"), Lazy("pandas")          # slow to load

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
        self.job, self.summary = rd("job.json"), rd("run_summary.json"); self.parts = []       # Visium HD read in several ways: [(name, folder)]
        if self.summary.get("parts"): self.parts = self._parts(self.outdir)
        if self.parts:                          # the folder that holds them all: open the first
            self.outdir = self.parts[0][1]; self.job, self.summary = rd("job.json"), rd("run_summary.json")
        else: self.parts = [p for p in self._parts(self.outdir.parent)]; self.parts = self.parts if any(p.resolve() == self.outdir.resolve() for _, p in self.parts) else []
        self.name = self.summary.get("name") or self.job.get("name") or self.outdir.name
        self.h5ad = self._find_h5ad()
        self._obs = self._var = None; self._top = None; self._fq = None
        self._sp = self._ol = self._genes = None; self._img, self._gene, self._full = {}, {}, {}

    @staticmethod
    def _parts(d):
        try: t = json.loads((d / "run_summary.json").read_text()).get("parts") or []
        except (OSError, ValueError, AttributeError): return []
        return [(p["label"], d / p["dir"]) for p in t if (d / p["dir"] / "run_summary.json").exists()]

    @property
    def part(self) -> str:
        """Which of them this is: Cells, 8 µm bins ... Empty for all other runs."""
        return next((n for n, p in self.parts if p.resolve() == self.outdir.resolve()), "")

    # ---- files
    def _find_h5ad(self):
        p = (self.summary.get("outputs") or {}).get("h5ad")
        if p and Path(p).exists(): return Path(p)
        if p and (self.outdir / Path(p).name).exists(): return self.outdir / Path(p).name
        return self._any("*.h5ad", p)

    # A folder can hold files of an earlier run (other samples, another program), so only what belongs to the last run is shown.
    def _any(self, pattern, named):
        """A file with another name, only when the run says that it made one (renamed by hand) or doesn't say what it made."""
        return next(iter(sorted(self.outdir.glob(pattern))), None) if named or not self.summary.get("outputs") else None

    @property
    def sample_ids(self) -> list: return [str(s.get("sample_id")) for s in self.job.get("samples") or []]

    @property
    def from_fastq(self) -> bool:
        """The last run started from FASTQ files (gene expression, or BCR and TCR)."""
        if not self.job or self.job.get("source", "fastq") == "fastq": return True
        return any(str(r.get(f"vdj_{c}") or "").strip() and (self.outdir / "vdj" / str(r.get("sample_id")) / f"{c}_barcode_report.tsv").exists() for r in self.job.get("samples") or [] for c in ("bcr", "tcr"))

    @property
    def run_key(self) -> str:
        """What tells the runs of one folder apart: the kind of data and the samples."""
        return "|".join([str(self.job.get("assay") or ""), str(self.job.get("source") or "")] + sorted(self.sample_ids)) if self.job else ""

    def _fastqc_files(self, end):
        """The FastQC files of this run's samples."""
        qc = self.outdir / "qc"
        if not qc.is_dir() or not self.from_fastq or not self.job.get("fastqc", True): return []
        ids = set(self.sample_ids); bulk = {re.sub(r"(\.(fastq|fq|txt|gz|bz2))+$", "", Path(f.strip()).name) for s in self.job.get("samples") or [] for k in ("fastq_1", "fastq_2") for f in str(s.get(k) or "").split(",") if f.strip()}
        return [p for p in sorted(qc.rglob("*" + end)) if not ids or (p.parent.name in ids if p.parent != qc else not bulk or p.name[:-len(end)] in bulk)]

    @property
    def rds(self):
        p = (self.summary.get("outputs") or {}).get("rds")
        return Path(p) if p and Path(p).exists() else self.outdir / Path(p).name if p and (self.outdir / Path(p).name).exists() else self._any("*.rds", p)

    @property
    def zarr(self):
        """The SpatialData folder."""
        p = (self.summary.get("outputs") or {}).get("zarr")
        return Path(p) if p and Path(p).exists() else self.outdir / Path(p).name if p and (self.outdir / Path(p).name).exists() else self._any("*.zarr", p)

    @property
    def multiqc(self):
        p = self.outdir / "qc" / "multiqc_report.html"
        return p if p.exists() and self._fastqc_files("_fastqc.zip") else None

    def fastqc_html(self):
        return self._fastqc_files("_fastqc.html")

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
            for c in self._obs:           # a sample without a condition or clusters: a group of its own, so that no figure trips over empty values
                v = self._obs[c]
                if not pd.api.types.is_numeric_dtype(v) and v.isna().any() and not v.isna().all():
                    if str(v.dtype) == "category": self._obs[c] = (v if "none" in v.cat.categories else v.cat.add_categories("none")).fillna("none")
                    else: self._obs[c] = v.astype(object).where(v.notna(), "none")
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

    # ---- positions in the tissue (Visium, Visium HD, Xenium, Atera, CosMx)
    @property
    def has_spatial(self) -> bool:
        if self._sp is None and self.h5ad:
            import h5py
            with h5py.File(self.h5ad, "r") as f: self._sp = "spatial" in f.get("obsm", {})
        return bool(self._sp)

    def spatial(self) -> dict:
        """xy (cells x 2), the kind of data, the outlines table and what is known about each sample. Pictures are read when they are drawn."""
        if not isinstance(self._sp, dict):
            import h5py
            from anndata.io import read_elem
            with h5py.File(self.h5ad, "r") as f:
                u = f["uns"]; src = read_elem(u["source"]) if "source" in u else {}; sm = {}
                for k in u.get("spatial", {}): sm[k] = {x: read_elem(u["spatial"][k][x]) for x in ("scalefactors", "metadata") if x in u["spatial"][k]}
                self._sp = dict(xy=np.asarray(f["obsm"]["spatial"][()], dtype=float)[:, :2], kind=str(src.get("type", "")), samples=sm, outlines=read_elem(u["outlines"]) if "outlines" in u else None)
        return self._sp

    def tissue_image(self, sample, big=False):
        """(picture, its pixels per coordinate unit) or None. big = the high-resolution one."""
        import h5py
        sf = (self.spatial()["samples"].get(sample) or {}).get("scalefactors") or {}
        for k in ("hires", "lowres") if big else ("lowres", "hires"):
            if (sample, k) in self._img: return self._img[(sample, k)]
            with h5py.File(self.h5ad, "r") as f:
                p = f"uns/spatial/{sample}/images/{k}"
                if p in f and f"tissue_{k}_scalef" in sf:
                    if k == "hires": self._img = {q: v for q, v in self._img.items() if q[1] != "hires"}      # one large picture at a time
                    self._img[(sample, k)] = (f[p][()], float(sf[f"tissue_{k}_scalef"])); return self._img[(sample, k)]
        return None

    def _picture_files(self):
        """Where the microscope pictures of these samples are, as chosen by the person; the other bin sizes of the same run know them too."""
        d = {}
        for o in ([p for p in sorted(self.outdir.parent.iterdir()) if p.is_dir() and p != self.outdir] if (self.outdir.parent / "job.json").exists() else []) + [self.outdir]:
            try: d.update(json.loads((o / "report" / "pictures.json").read_text()))
            except (OSError, ValueError): pass
        return d

    def full_picture(self, sample):
        """The microscope picture that was chosen for this sample (io.bigpicture), or None."""
        if sample not in self._full:
            p = self._picture_files().get(sample); self._full[sample] = None
            if p and Path(p).is_file():
                try: self._full[sample] = self._check_picture(sample, p)
                except Exception: pass
        return self._full[sample]

    def _check_picture(self, sample, path):
        from ..io.bigpicture import BigPicture
        b = BigPicture(path); im = self.tissue_image(sample)
        if im is None: raise ValueError(f"{sample} has no tissue picture, so the place of the cells in this file is not known.")
        w, h = im[0].shape[1] / im[1], im[0].shape[0] / im[1]
        if abs(b.size[0] - w) > .01 * w + 2 or abs(b.size[1] - h) > .01 * h + 2: raise ValueError(f"This is not the picture that Space Ranger used for {sample}. That one has about {w:,.0f} x {h:,.0f} pixels, this one has {b.size[0]:,} x {b.size[1]:,}.")
        from PIL import Image
        big = self.tissue_image(sample, big=True); r = []; e = min(1500, w / 4, h / 4)          # a few places must look the same in both: two samples often have pictures of one size
        for fx, fy in ((.5, .5), (.3, .3), (.7, .3), (.3, .7), (.7, .7)):
            q, left, up, k = b.region(fx * w - e, fy * h - e, fx * w + e, fy * h + e, px=600); x0, y0 = int(left * big[1]), int(up * big[1]); m = big[0][y0:y0 + round(q.shape[0] / k * big[1]), x0:x0 + round(q.shape[1] / k * big[1]), :3].astype(float).mean(2)
            if min(m.shape) < 8 or m.std() < 1e-9: continue
            t = np.asarray(Image.fromarray(q).convert("L").resize(m.shape[::-1], Image.BOX), dtype=float)
            if t.std() > 1e-9: r.append(np.corrcoef(t.ravel(), m.ravel())[0, 1])
        if r and max(r) < .3: raise ValueError(f"This picture shows another tissue than {sample}. Choose the picture that was given to Space Ranger for this sample.")
        return b

    def set_picture(self, sample, path):
        """Use this file as the microscope picture of a sample; ValueError when it does not fit."""
        b = self._check_picture(sample, path); f = self.report_dir() / "pictures.json"; d = self._picture_files(); d[sample] = str(path); f.write_text(json.dumps(d, indent=1)); self._full[sample] = b

    def outlines(self, cells):
        """([corners of every cell], index into cells) for these rows of the cells table."""
        t = self.spatial()["outlines"]
        if self._ol is None:
            code = pd.Index(self.obs.index.astype(str)).get_indexer(t["cell"].astype(str)); xy = t[["x", "y"]].to_numpy(np.float32); cut = np.flatnonzero(np.r_[True, code[1:] != code[:-1]]) if len(code) else np.zeros(0, int)
            end = np.r_[cut[1:], len(code)]; at = np.full((len(self.obs), 2), -1); ok = code[cut] >= 0; at[code[cut][ok]] = np.c_[cut, end][ok]; self._ol = (xy, at)
        xy, at = self._ol; at = at[cells]; who = np.flatnonzero(at[:, 0] >= 0); return [xy[a:b] for a, b in at[who]], who

    def gene_name(self, name) -> str:
        """The gene as it is written in this dataset (capital letters don't matter, Ensembl IDs work too); empty when it is not there."""
        q = str(name or "").strip().lower()
        if not q: return ""
        if self._genes is None:
            self.obs; v = self._var; g = {}
            for c in ("gene_ids", "gene_name"):
                if c in v: g.update({str(x).lower(): i for i, x in reversed(list(enumerate(v[c])))})
            g.update({str(x).lower(): i for i, x in reversed(list(enumerate(v.index)))}); self._genes = g
        i = self._genes.get(q); return "" if i is None else str(self._var["gene_name"].iloc[i] if "gene_name" in self._var else self._var.index[i])

    def gene_names(self) -> list:
        self.obs; v = self._var; return sorted(set((v["gene_name"] if "gene_name" in v else v.index.to_series()).astype(str)))

    def good_gene(self) -> str:
        """A gene to start with: the one with the most counts that is not mitochondrial, ribosomal or a long non-coding RNA."""
        return next((g for g in self.top_genes(30)[0] if not re.match(r"(?i)(mt-|rp[sl]\d|malat1|neat1|gm\d|hb[ab])", g)), self.top_genes(1)[0][0])

    def gene(self, name) -> np.ndarray:
        """Log-normalized counts (10,000 per cell) of one gene in every cell. Reads the file in pieces."""
        g = self.gene_name(name)
        if g not in self._gene:
            import h5py
            j = self._genes[g.lower()]; n = len(self.obs); out = np.zeros(n); tot = np.zeros(n)
            with h5py.File(self.h5ad, "r") as f:
                X = f["layers/counts"] if "layers" in f and "counts" in f["layers"] else f["X"]
                if isinstance(X, h5py.Dataset):
                    for i in range(0, n, 4000): x = X[i:i + 4000]; out[i:i + 4000] = x[:, j]; tot[i:i + 4000] = x.sum(1)
                elif X.attrs.get("encoding-type") == "csc_matrix":
                    p = X["indptr"][j:j + 2]; out[X["indices"][p[0]:p[1]]] = X["data"][p[0]:p[1]]; m = X["indices"].shape[0]
                    for i in range(0, m, 5_000_000): tot += np.bincount(X["indices"][i:i + 5_000_000], X["data"][i:i + 5_000_000], n)
                else:
                    p = X["indptr"][()]; m = int(p[-1])
                    for i in range(0, m, 5_000_000):
                        e = min(i + 5_000_000, m); d = X["data"][i:e]; row = np.repeat(np.arange(n), np.clip(p[1:], i, e) - np.clip(p[:-1], i, e)); tot += np.bincount(row, d, n); w = X["indices"][i:e] == j; out += np.bincount(row[w], d[w], n)
            self._gene[g] = np.log1p(out / np.maximum(tot, 1) * 1e4)
        return self._gene[g]

    # ---- FastQC (read straight from the *_fastqc.zip files; MultiQC is not needed)
    def fastqc_sections(self):
        """{file: {section: (status, header, lines)}} of every FastQC report."""
        if self._fq is None: self.fastqc()
        return self._fq[1]

    def fastqc(self) -> pd.DataFrame:
        from .reads import sections
        if self._fq is not None: return self._fq[0].copy()
        rows = []; secs = {}
        for z in self._fastqc_files("_fastqc.zip"):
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
