"""Orchestration: Job -> per-sample quantification -> AnnData -> annotation -> .h5ad + .rds"""
from __future__ import annotations
import json, os, re, shutil
from pathlib import Path
import numpy as np, pandas as pd, anndata as ad
from .config import VDJ_STEP, ZARR_STEP, Job, genes_step, hd_label, hd_list
from . import annotate as A, metadata as M, references as R
from .io import read_parse, is_parse, read_cellranger, read_spatial, read_starsolo, read_kb, read_alevin_fry, read_bulk, read_xenium, read_cosmx, read_atera, read_stereoseq
from .io import arc
from .io.vdj import attach_vdj, clone_table, fill_missing, read_alone
from .io.bulk import read_bulk as _rb
from .tools import detect_tools, r_has_seurat



def _versions(job, out, log) -> dict:
    """The versions of the packages and tools of this run, for the methods text."""
    try:
        from .report.session import run_versions
        log("Writing down the versions of the packages and tools"); return run_versions(job.to_dict(), out)
    except Exception as e:
        log(f"  The versions could not be read: {e}"); return {}


def _log_default(m): print(m, flush=True)


def layer_names(a):
    """anndata>=0.13 exposes X as layers[None]; ignore it."""
    return [k for k in a.layers.keys() if k is not None]


def _read_one(kind: str, path: str, job: Job, row: dict, log=print):
    kind = kind.lower()
    if kind in ("cellranger", "spaceranger", "xenium", "atera", "cosmx", "stereoseq"):      # the files say it better than the menu: Xenium, Atera, CosMx and Stereo-seq folders are unmistakable
        found = M.spatial_source(path); kind = found if found in ("xenium", "atera", "cosmx", "stereoseq") or found and job.assay == "spatial" else kind
    if kind == "parse" or (kind == "cellranger" and is_parse(path)):
        return read_parse(path, job.matrix)
    if kind in ("cellranger", "spaceranger_matrix"):
        return read_cellranger(path, job.matrix, log)
    if kind == "spaceranger":
        hb = row.get("hd_bin_um") or job.hd_bin
        return read_spatial(path, hb, row.get("sample_id"))
    if kind == "starsolo":
        return read_starsolo(path, which=job.matrix, velocyto=job.include_unspliced)
    if kind in ("kallisto", "kb"):
        return read_kb(path, job.matrix)
    if kind == "alevin":
        return read_alevin_fry(path)
    if kind == "xenium":
        return read_xenium(path)
    if kind == "atera":
        return read_atera(path)
    if kind == "stereoseq":
        return read_stereoseq(path, row.get("hd_bin_um") or job.hd_bin, row.get("sample_id"))
    if kind == "cosmx":
        return read_cosmx(path)
    if kind == "h5ad":
        return ad.read_h5ad(path)
    raise ValueError(f"Unknown input type '{kind}'")


def _combine(adatas: dict) -> ad.AnnData:
    if len(adatas) == 1:
        sid, a = next(iter(adatas.items()))
        a.obs["barcode"] = a.obs_names.astype(str)
        return a
    parts = []
    spatial, outlines = {}, []
    src0 = next((a.uns.get("source") for a in adatas.values() if a.uns.get("source")), None)
    for sid, a in adatas.items():
        a = a.copy()
        a.obs["barcode"] = a.obs_names.astype(str)
        a.obs_names = [f"{sid}_{b}" for b in a.obs_names]
        spatial.update(a.uns.get("spatial", {}))
        if "outlines" in a.uns: outlines.append(a.uns["outlines"].assign(cell=f"{sid}_" + a.uns["outlines"]["cell"].astype(str)))
        a.uns = {}
        parts.append(a)
    layers = set.intersection(*[set(layer_names(p)) for p in parts]) if parts else set()
    for p in parts:
        for k in layer_names(p):
            if k not in layers:
                del p.layers[k]
    obsm_keys = set.intersection(*[set(p.obsm.keys()) for p in parts])
    for p in parts:
        for k in list(p.obsm.keys()):
            if k not in obsm_keys:
                del p.obsm[k]
    comb = ad.concat(parts, join="outer", fill_value=0, merge="first", uns_merge=None)
    # restore gene ids
    for col in ("gene_ids",):
        if col in parts[0].var:
            ids = {}
            for p in parts:
                ids.update(dict(zip(p.var_names, p.var[col])))
            comb.var[col] = [ids.get(g, g) for g in comb.var_names]
    if spatial:
        comb.uns["spatial"] = spatial
    if outlines:
        comb.uns["outlines"] = pd.concat(outlines, ignore_index=True)
    if src0:
        comb.uns["source"] = dict(src0)
    return comb


def _fill_species(adata, job, name, out):
    """Samples without a species in the table get the one their genes belong to."""
    no = lambda v: str(v if v is not None else "").strip().lower() in ("", "nan")
    if not any(no(r.get("species")) for r in job.samples): return
    for r in job.samples: r["species"] = name if no(r.get("species")) else r["species"]
    ids = {str(r["sample_id"]): r["species"] for r in job.samples}
    if "sample_id" in adata.obs: adata.obs["species"] = pd.Categorical([ids.get(str(s), name) for s in adata.obs["sample_id"]])
    pd.DataFrame(job.samples).to_csv(out / "sample_metadata.csv", index=False)


def build_objects(job: Job | dict, log=_log_default) -> dict:
    """Run the full job. Returns {'h5ad': path, 'rds': path, 'adata': AnnData, 'warnings': [...] , 'qc': dir}."""
    if isinstance(job, dict):
        job = Job.from_dict(job)
    if job.assay == "spatial" and job.source in ("spaceranger", "stereoseq") and "," in str(job.hd_bin):
        if len(hd_list(job.hd_bin)) > 1: return _build_hd_parts(job, log)
        job.hd_bin = (hd_list(job.hd_bin) or [0])[0]
    out = Path(job.outdir); out.mkdir(parents=True, exist_ok=True)
    warnings = []
    sheet = pd.DataFrame(job.samples)
    if sheet.empty or "sample_id" not in sheet:
        raise ValueError("No samples. Add rows with a sample_id column in the metadata sheet.")
    sheet.to_csv(out / "sample_metadata.csv", index=False)
    alone = [M.vdj_only(r) for r in job.samples] if job.assay == "singlecell" else []
    if any(alone):      # BCR / TCR without gene expression: no genes, so no Seurat object
        if not all(alone):
            raise ValueError(f"{', '.join(str(r['sample_id']) for r, x in zip(job.samples, alone) if x)}: BCR or TCR without gene expression can't be in the same run as samples with it. Run them on their own.")
        job.formats = ["h5ad"]; job.save(out / "job.json"); return _build_vdj_only(job, sheet, out, log)
    if "zarr" in job.formats and job.assay != "spatial":
        warnings.append("SpatialData (.zarr) is only for spatial data, so it was not written."); job.formats = [x for x in job.formats if x != "zarr"]
    if "zarr" in job.formats:
        from importlib.util import find_spec
        if not find_spec("zarr"):          # an older installation from source: say it before the work starts
            warnings.append("The SpatialData file was not written: it needs the Python package zarr. Install it with: pip install zarr"); job.formats = [x for x in job.formats if x != "zarr"]
    job.save(out / "job.json")
    # --- custom reference upload
    if job.fasta and job.gtf and job.reference not in [r["name"] for r in R.list_refs() if r["ready"]]:
        log(f"Registering custom reference '{job.reference}'")
        R.add_custom(job.reference, job.fasta, job.gtf, log=log)
    gtf = job.gtf or None
    if not gtf:
        try:
            gtf = R.get_ref(job.reference).get("gtf")   # a genome with only its FASTA downloaded has no "gtf" yet
        except FileNotFoundError:
            gtf = None
        if not gtf or not Path(gtf).exists():
            gtf = None
            if job.annotate_genes and job.reference != "auto":
                warnings.append(f"The {job.reference} genome is not downloaded, so gene types and chromosomes were left out. The gene names come from your files.")
    from .pipelines import vdj as V
    vdj_fq = V.wanted(job) if job.assay == "singlecell" else []      # BCR / TCR libraries that are still reads
    if not job.dry_run: V.need(job, vdj_fq, log)      # say so now, not after an hour of counting
    # progress markers ("▶ Step i/N: ...") are read by the desktop / web progress bars
    _steps = (["Quantifying FASTQ"] if job.source == "fastq" else []) + ["Reading samples"] \
        + ([VDJ_STEP] if vdj_fq else []) + [genes_step(job.source)] \
        + (["Writing .h5ad"] if "h5ad" in job.formats else []) + (["Writing .rds (Seurat)"] if "rds" in job.formats else []) + ([ZARR_STEP] if "zarr" in job.formats else [])
    _n = len(_steps)

    def step(name):
        log(f"▶ Step {_steps.index(name) + 1}/{_n}: {name}")
    if job.dry_run and job.source != "fastq":      # results of another program: no commands to show, so say what would be read and written
        for r in job.samples:
            p = str(r.get("path") or "").strip(); log(f"Would read {r['sample_id']} ({job.source}): {p or 'no path'}")
            if p and not Path(p).expanduser().exists(): warnings.append(f"{r['sample_id']}: {p} was not found.")
        fname = re.sub(r"\.(rds|h5ad|zarr)$", "", re.sub(r"[^A-Za-z0-9_.-]", "_", (job.file_name or "").strip() or job.name), flags=re.I)
        for r, chain, value in vdj_fq: V.run_trust4(job, r["sample_id"], chain, value, log=log)
        for x in job.formats: log(f"Would write {out / f'{fname}.{x}'}")
        log("Dry run finished - nothing was written.")
        return {"dry_run": True, "warnings": warnings}
    # --- quantify (if FASTQ) or locate processed input
    adatas, spatial_samples = {}, []
    if job.assay == "bulk":
        if job.source == "fastq" and job.dry_run:
            from .pipelines import run_bulk
            run_bulk(job, log)
            log("Dry run finished - commands above were not executed.")
            return {"dry_run": True, "warnings": warnings}
        if job.source == "fastq": step("Quantifying FASTQ")
        else: step("Reading samples")
        a = _build_bulk(job, sheet, gtf, log)
        adatas = {"bulk": a}
    else:
        if job.source == "fastq":
            from .pipelines import run_singlecell
            if not job.dry_run: step("Quantifying FASTQ")
            qout = run_singlecell(job, log)
            if job.dry_run:
                for r, chain, value in vdj_fq: V.run_trust4(job, r["sample_id"], chain, value, log=log)
                log("Dry run finished - commands above were not executed.")
                return {"dry_run": True, "warnings": warnings}
            todo = {sid: (k, str(p)) for sid, (k, p) in qout.items()}
        else:
            if "path" not in sheet:
                raise ValueError("Metadata sheet needs a 'path' column pointing to each sample's output folder")
            todo = {r["sample_id"]: (job.source, r["path"]) for r in job.samples}
        step("Reading samples")
        for i, r in enumerate(job.samples):
            sid = r["sample_id"]
            kind, path = todo[sid]
            log(f"Reading {sid} ({kind}) [{i + 1}/{len(job.samples)}]: {path}")
            a = _read_one(kind, path, job, r, log)
            src = a.uns.get("source", {})
            if src.get("type") in ("visium", "visium_hd"):
                spatial_samples.append(dict(sample_id=sid, outs=str(Path(src["spatial_dir"]).parent), hd_bin=str(src["hd_bin"])))
                if src["hd_bin"] != "0": log(f"Visium HD: {'segmented cells' if src['hd_bin'] == 'cells' else src['hd_bin'] + ' µm bins'}, {a.n_obs:,}")
            if src.get("type") == "stereoseq": log(f"Stereo-seq: {'cells' if src['hd_bin'] == 'cells' else src['hd_bin'] + ' µm bins'}, {a.n_obs:,}, from {src['file']}")
            M.add_to_adata(a, sheet, sid)
            for chain in ("bcr", "tcr"):
                vp = str(r.get(f"vdj_{chain}") or "").strip()
                if vp and vp.lower() != "nan" and not any(x is r and c == chain for x, c, _ in vdj_fq):
                    attach_vdj(a, vp, chain, log=log, sample=sid)
            adatas[sid] = a
    if vdj_fq:
        step(VDJ_STEP)
        for i, (r, chain, value) in enumerate(vdj_fq):
            sid = r["sample_id"]; log(f"Assembling the {chain.upper()} of {sid} [{i + 1}/{len(vdj_fq)}]")
            attach_vdj(adatas[sid], V.run_trust4(job, sid, chain, value, adatas[sid].obs_names, log), chain, log=log, sample=sid)
    merged = arc.combine(adatas, warnings, log); kept = arc.take(adatas)
    adata = _combine(adatas); arc.put(adata, kept)
    fill_missing(adata)
    # --- annotation
    step(genes_step(job.source))
    if job.reference == "auto":      # results of another program: nobody has to say which species it is
        name = A.guess_reference(adata, sheet["species"] if "species" in sheet else ()); gtf = gtf or _gtf_of(name); job.reference = name if gtf else ""
        if name in M.SPECIES: _fill_species(adata, job, name, out)
        job.save(out / "job.json")
        if gtf: log(f"The genes are from the {name} genome.")
        elif job.annotate_genes: log("Gene types and chromosomes are left out" + (f": the {name} genome is not downloaded. It is optional." if name else "."))
    if job.annotate_genes and gtf:
        log("Annotating genes from GTF ..." if job.source == "fastq" else "Adding gene types and chromosomes ...")
        A.annotate_genes(adata, gtf, species=None)
    elif "gene_name" not in adata.var:
        adata.var["gene_name"] = adata.var_names.astype(str)
        A._flags(adata)
    A.set_feature_names(adata, job.gene_names, gtf, log=log)
    if job.assay != "bulk":
        # mixed-species libraries (combined reference or Cell Ranger multi-genome output): call each cell's species
        known = {}
        try:
            known = {x["prefix"]: x.get("species") or x["name"] for x in R.get_ref(job.reference).get("parts", [])}
        except Exception:
            pass
        genomes = A.detect_genomes(adata, known or None)
        if genomes:
            log(f"Mixed-species data: genomes {', '.join(f'{k} ({v})' for k, v in genomes.items())}")
            A.call_species(adata, genomes, log=log)
            A._flags(adata)
        A.add_qc_metrics(adata)
    if job.cell_metadata:
        log("Merging per-cell metadata ...")
        M.merge_cell_metadata(adata, job.cell_metadata)
    if job.celltype_reference or job.celltype_markers:
        log("Annotating cell types ...")
        try:
            A.annotate_cell_types(adata, job.celltype_reference or None, job.celltype_label_key, job.celltype_markers or None)
        except Exception as e:
            warnings.append(f"Cell-type annotation failed: {e}")
    result = {"adata": adata, "warnings": warnings, "qc": str(out / "qc")}
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", job.name)                       # Seurat project name
    fname = re.sub(r"[^A-Za-z0-9_.-]", "_", (job.file_name or "").strip()) or name   # output file names
    fname = re.sub(r"\.(rds|h5ad|zarr)$", "", fname, flags=re.I)
    if "h5ad" in job.formats:
        step("Writing .h5ad")
        from .export import write_h5ad
        p = write_h5ad(adata, out / f"{fname}.h5ad"); result["h5ad"] = str(p)
        log(f"Wrote {p}")
    if "rds" in job.formats:
        step("Writing .rds (Seurat)")
        from .export import write_seurat
        if not shutil.which(job.rscript):
            warnings.append("Rscript not found: .rds not written. Install R + Seurat (see README) or use the Docker image. "
                            "The staged files are in <outdir>/seurat_stage so you can run: Rscript to_seurat.R seurat_stage out.rds")
            from .export.seurat import stage_for_seurat, assay_name
            stage_for_seurat(adata, out / "seurat_stage", dict(split_by="sample_id" if len(adatas) > 1 else "", normalize=job.normalize, project=name,
                                                                spatial={"samples": spatial_samples} if spatial_samples else {}, assay=assay_name({"samples": spatial_samples})))
        else:
            p = write_seurat(adata, out / f"{fname}.rds", split_by="sample_id" if (job.split_layers and job.assay != "bulk") else None, normalize=job.normalize,
                             project=name, rscript=job.rscript, spatial={"samples": spatial_samples} if spatial_samples else None, log=log)
            result["rds"] = str(p)
    if "zarr" in job.formats:
        step(ZARR_STEP)
        from .export.spatialdata import write_spatialdata
        p = write_spatialdata(adata, out / f"{fname}.zarr", log); result["zarr"] = str(p); log(f"Wrote {p}")
    (out / "run_summary.json").write_text(json.dumps({
        "name": job.name, "n_cells": int(adata.n_obs), "n_genes": int(adata.n_vars), "samples": list(adatas),
        "layers": layer_names(adata), "outputs": {k: v for k, v in result.items() if k in ("h5ad", "rds", "zarr")}, **({"n_peaks": int(adata.obsm["atac"].shape[1]), "peaks_merged": merged} if "atac" in adata.obsm else {}),
        "chemistry": {str(r["sample_id"]): r["chemistry"] for r in job.samples if r.get("chemistry")}, "versions": _versions(job, out, log), "warnings": warnings}, indent=2))
    return result


def _gtf_of(name):
    try: p = R.get_ref(name).get("gtf") if name else None
    except (FileNotFoundError, KeyError): p = None
    return p if p and Path(p).exists() else None


def _build_hd_parts(job: Job, log) -> dict:
    """Visium HD read in several ways (cells and bin sizes): they are different cells, so each gets its own folder with its own files."""
    from .io.spatial import hd_choices
    out = Path(job.outdir); picks = hd_list(job.hd_bin); tag = lambda x: x if x == "cells" else f"{x}um"
    for r in job.samples:                          # say what is missing before anything is made
        p = str(r.get("path") or "").strip(); have = hd_choices(Path(p).expanduser()) if p else []; no = [hd_label(x) for x in picks if x not in have]
        if no and not (job.dry_run and not have): raise ValueError(f"{r.get('sample_id')}: {' and '.join(no)} not found in {p or 'an empty path'}. " + (f"It has {', '.join(hd_label(x) for x in have)}." if have else "It is not a Visium HD or Stereo-seq folder."))
    out.mkdir(parents=True, exist_ok=True); job.save(out / "job.json"); pd.DataFrame(job.samples).to_csv(out / "sample_metadata.csv", index=False)
    if any(str(r.get("hd_bin_um") or "").strip() for r in job.samples): log("Several kinds of cells or bins are chosen, so the Bin column of the sample table is not used.")
    parts, warn, first = [], [], {}
    for k, x in enumerate(picks):
        def said(m, k=k):                          # the steps count on over all parts
            q = re.match(r"(▶ Step )(\d+)/(\d+)(: .*)", str(m)); log(f"{q[1]}{int(q[2]) + k * int(q[3])}/{int(q[3]) * len(picks)}{q[4]}" if q else m)
        if hasattr(log, "stop"): said.stop = log.stop
        d = out / tag(x); log(f"=== {hd_label(x)} ({k + 1} of {len(picks)}) ===")
        r = build_objects(Job.from_dict(dict(job.to_dict(), hd_bin=int(x) if x.isdigit() else x, outdir=str(d), file_name=f"{_file_name(job)}_{tag(x)}", samples=[{a: b for a, b in s.items() if a != "hd_bin_um"} for s in job.samples])), log=said)
        a = r.pop("adata", None); warn += [w for w in r.get("warnings", []) if w not in warn]
        if job.dry_run: continue
        parts.append(dict(label=hd_label(x), dir=tag(x), n_cells=int(a.n_obs), **{f: r[f] for f in ("h5ad", "rds", "zarr") if f in r})); del a
        first = first or r; job.reference = Job.load(d / "job.json").reference; job.save(out / "job.json")
        (out / "run_summary.json").write_text(json.dumps(dict(name=job.name, parts=parts, samples=[str(s["sample_id"]) for s in job.samples], warnings=warn), indent=2))      # after each part, so that a stopped run can be opened too
    return dict(dry_run=True, warnings=warn) if job.dry_run else dict(first, parts=parts, warnings=warn)


def _file_name(job: Job) -> str:
    """Base name of the output files."""
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", (job.file_name or "").strip() or job.name)
    return re.sub(r"\.(rds|h5ad|zarr)$", "", name, flags=re.I)


def _build_vdj_only(job: Job, sheet, out: Path, log) -> dict:
    """BCR / TCR libraries without gene expression: a table of the cells, a table of the clones, and an AnnData file
    with the cells and no genes, which the figures and the report read."""
    from .pipelines import vdj as V
    warnings = []; todo = V.wanted(job); fname = _file_name(job); names = {"h5ad": out / f"{fname}.h5ad", "clones": out / f"{fname}_clones.csv", "cells": out / f"{fname}_cells.csv"}
    steps = ([VDJ_STEP] if todo else []) + ["Reading samples", "Writing .h5ad"]; step = lambda n: log(f"▶ Step {steps.index(n) + 1}/{len(steps)}: {n}")
    given = lambda r: {c: str(r[f"vdj_{c}"]).strip() for c in ("bcr", "tcr") if str(r.get(f"vdj_{c}") or "").strip().lower() not in ("", "nan")}
    if job.dry_run:
        for r in job.samples:
            for c, p in given(r).items():
                if not any(x is r and y == c for x, y, _ in todo): log(f"Would read the {c.upper()} of {r['sample_id']}: {p}")
        for r, c, p in todo: V.run_trust4(job, r["sample_id"], c, p, log=log, alone=True)
        for p in names.values(): log(f"Would write {p}")
        log("Dry run finished - nothing was written."); return {"dry_run": True, "warnings": warnings}
    V.need(job, todo, log); made = {}
    if todo:
        step(VDJ_STEP)
        for i, (r, c, p) in enumerate(todo):
            sid = r["sample_id"]; log(f"Assembling the {c.upper()} of {sid} [{i + 1}/{len(todo)}]")
            if job.fastqc and shutil.which("fastqc"):
                from .pipelines.fastq import run_fastqc
                run_fastqc(sum(V.fastqs(p).values(), []), out / "qc" / str(sid), job.threads, log=log, multiqc=False)
            made[(sid, c)] = V.run_trust4(job, sid, c, p, log=log, alone=True)
    step("Reading samples"); adatas = {}
    for i, r in enumerate(job.samples):
        sid = r["sample_id"]; log(f"Reading {sid} [{i + 1}/{len(job.samples)}]")
        a = read_alone({c: made.get((sid, c), p) for c, p in given(r).items()}, log=log, sample=sid); M.add_to_adata(a, sheet, sid); adatas[sid] = a
    adata = _combine(adatas); fill_missing(adata); adata.uns["source"] = {"type": "vdj"}
    if job.cell_metadata: M.merge_cell_metadata(adata, job.cell_metadata)
    step("Writing .h5ad")
    from .export import write_h5ad
    write_h5ad(adata, names["h5ad"]); clone_table(adata.obs).to_csv(names["clones"], index=False); adata.obs.to_csv(names["cells"], index_label="cell")
    for p in names.values(): log(f"Wrote {p}")
    result = {"adata": adata, "warnings": warnings, "qc": str(out / "qc"), **{k: str(p) for k, p in names.items()}}
    (out / "run_summary.json").write_text(json.dumps({"name": job.name, "n_cells": int(adata.n_obs), "n_genes": 0, "vdj_only": True, "samples": list(adatas), "layers": [],
                                                      "outputs": {k: str(p) for k, p in names.items()}, "versions": _versions(job, out, log), "warnings": warnings}, indent=2))
    return result


def _build_bulk(job: Job, sheet, gtf, log) -> ad.AnnData:
    files = {}
    kind = job.backend
    tx = None
    if job.source == "fastq":
        from .pipelines import run_bulk
        res = run_bulk(job, log)
        kind, files = res["kind"], res["files"]
    else:
        kind = {"star": "star", "salmon": "salmon", "kallisto": "kallisto", "hisat2": "featurecounts", "featurecounts": "featurecounts", "counts": "table"}.get(job.backend, job.backend)
        if "path" in sheet:
            files = {r["sample_id"]: r["path"] for r in job.samples}
        else:
            raise ValueError("Bulk from existing output needs a 'path' column (ReadsPerGene.out.tab / quant.sf / abundance.tsv / counts table)")
    if kind in ("salmon", "kallisto") and gtf:
        tx = A.tx2gene_from_gtf(gtf)
    a = _rb(kind, files, strand=job.bulk_strand, tx2gene=tx)
    for r in job.samples:
        if r["sample_id"] in a.obs_names:
            for k, v in r.items():
                if k not in ("fastq_1", "fastq_2", "path") and str(v).strip():
                    a.obs.loc[r["sample_id"], k] = str(v)
    a.obs["sample_id"] = a.obs_names.astype(str)
    return a
