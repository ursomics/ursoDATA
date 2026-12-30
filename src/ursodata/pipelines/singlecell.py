"""FASTQ -> single-cell/spatial quantification. Each runner returns the output folder to be read by ursodata.io."""
from __future__ import annotations
import gzip, shutil
from pathlib import Path
from ..config import Job, CHEMISTRIES, norm_chem
from ..tools import run, need, star_read_cmd, star_check_reads
from .fastq import find_fastqs, run_fastqc, run_multiqc
from .. import references as R


def _join(files):
    return ",".join(str(f) for f in files)


def _whitelist(job: Job, chem: str, work: Path, log) -> Path:
    cb, umi, wl_name, _, _ = CHEMISTRIES[chem]
    from ..chemistry import wl_dirs
    cands = [d / wl_name for d in wl_dirs(job.whitelist_dir)]   # chosen folder, then ~/.ursodata/whitelists
    # (disabled) auto-detection of the whitelist inside a Cell Ranger install - not used, see note above.
    for c in cands:
        for cc in (c, Path(str(c) + ".gz")):
            if cc.exists():
                if cc.suffix == ".gz":
                    dest = work / cc.stem
                    with gzip.open(cc, "rb") as i, open(dest, "wb") as o:
                        shutil.copyfileobj(i, o)
                    return dest
                return cc
    if job.dry_run:
        return Path(wl_name)
    raise FileNotFoundError(f"Barcode whitelist '{wl_name}' not found. Click Download next to 'Barcode whitelist' on the Data step "
                            f"(or run: ud whitelist {wl_name}), or choose a folder that contains it.")


def _starsolo(job, s, outd, log):
    chem = norm_chem(s.get("chemistry", "")); cb, umi, *_ = CHEMISTRIES[chem]
    fq = find_fastqs(s["fastq_dir"], s.get("fastq_prefix") or s["sample_id"])
    idx = R.build_index(job.reference, "star", job.threads, log=log, dry_run=job.dry_run)
    wl = _whitelist(job, chem, outd, log)
    feats = ["Gene", "GeneFull"] + (["Velocyto"] if job.include_unspliced else [])
    cmd = ["STAR", "--runThreadN", job.threads, "--genomeDir", idx,
           "--readFilesIn", _join(fq["R2"]), _join(fq["R1"]), *star_read_cmd(list(fq["R1"]) + list(fq["R2"])),
           "--soloType", "CB_UMI_Simple", "--soloCBwhitelist", wl, "--soloCBstart", 1, "--soloCBlen", cb,
           "--soloUMIstart", cb + 1, "--soloUMIlen", umi, "--soloFeatures", *feats,
           "--soloCellFilter", "EmptyDrops_CR", "--soloUMIdedup", "1MM_CR", "--soloUMIfiltering", "MultiGeneUMI_CR",
           "--soloCBmatchWLtype", "1MM_multi_Nbase_pseudocounts", "--clipAdapterType", "CellRanger4",
           "--outFilterScoreMin", 30, "--soloMultiMappers", "EM",
           "--outFileNamePrefix", str(outd) + "/"]
    if job.star_bam:
        cmd += ["--outSAMtype", "BAM", "SortedByCoordinate", "--outSAMattributes", "NH", "HI", "nM", "AS", "CR", "UR", "CB", "UB", "GX", "GN", "sS", "sQ", "sM"]
    else:
        cmd += ["--outSAMtype", "None"]
    run(cmd, log=log, dry_run=job.dry_run)
    if not job.dry_run: star_check_reads(outd)
    return "starsolo", outd / "Solo.out"


# DISABLED: 10x Genomics Cell Ranger / Space Ranger cannot be used in this package (10x licence).
# The code is kept as comments only. Their *output* folders are still read (see io/cellranger.py, io/spatial.py).
# def _cellranger(job, s, outd, log, spatial=False):
#     fq_dir = Path(s["fastq_dir"]).expanduser()
#     prefix = s.get("fastq_prefix") or s["sample_id"]
#     find_fastqs(fq_dir, prefix)  # existence check
#     exe = "spaceranger" if spatial else "cellranger"
#     tr = R.build_index(job.reference, exe, job.threads, log=log, dry_run=job.dry_run)
#     cmd = [exe, "count", f"--id={s['sample_id']}", f"--transcriptome={tr}", f"--fastqs={fq_dir}", f"--sample={prefix}",
#            f"--localcores={job.threads}", f"--localmem={job.mem_gb}", f"--create-bam={'true' if job.cr_create_bam else 'false'}",
#            f"--output-dir={outd / 'run'}"]
#     if spatial:
#         cmd += [f"--image={s['image']}", f"--slide={s['slide']}", f"--area={s['area']}"]
#         if s.get("probe_set"):
#             cmd += [f"--probe-set={s['probe_set']}"]
#     else:
#         ch = (s.get("chemistry") or "auto")
#         cmd += [f"--chemistry={'auto' if ch.lower()=='auto' else norm_chem(ch)}",
#                 f"--include-introns={'true' if (job.cr_include_introns or job.include_unspliced) else 'false'}"]
#         if job.expect_cells:
#             cmd += [f"--expect-cells={job.expect_cells}"]
#     run(cmd, log=log, dry_run=job.dry_run)
#     return ("spaceranger" if spatial else "cellranger"), outd / "run" / "outs"


def _kb(job, s, outd, log):
    chem = norm_chem(s.get("chemistry", "")); tech = CHEMISTRIES[chem][3]
    fq = find_fastqs(s["fastq_dir"], s.get("fastq_prefix") or s["sample_id"])
    wf = job.kb_workflow if job.include_unspliced else "standard"
    variant = {"nac": "nac", "lamanno": "lamanno"}.get(wf, "standard")
    idx = R.build_index(job.reference, "kb", job.threads, log=log, dry_run=job.dry_run, variant=variant)
    reads = []
    for r1, r2 in zip(fq["R1"], fq["R2"]):
        reads += [str(r1), str(r2)]
    cmd = ["kb", "count", "-i", idx / "index.idx", "-g", idx / "t2g.txt", "-x", tech, "-o", outd, "-t", job.threads,
           "-m", f"{job.mem_gb}G", "--overwrite"]
    if variant != "standard":
        cmd += ["--workflow", variant, "-c1", idx / "cdna_t2c.txt", "-c2", idx / ("nascent_t2c.txt" if variant == "nac" else "intron_t2c.txt")]
    if job.kb_filter:
        cmd += ["--filter", "bustools"]
    run(cmd + reads, log=log, dry_run=job.dry_run)
    if not job.dry_run and not (Path(outd) / "counts_unfiltered").is_dir(): raise RuntimeError("kb could not count these FASTQ files: its message is in the lines above.")     # kb ends without an error code
    return "kallisto", outd


def _alevin(job, s, outd, log):
    chem = norm_chem(s.get("chemistry", "")); sa_chem = CHEMISTRIES[chem][4]
    fq = find_fastqs(s["fastq_dir"], s.get("fastq_prefix") or s["sample_id"])
    variant = "nac" if job.include_unspliced else "standard"
    idx = R.build_index(job.reference, "simpleaf", job.threads, log=log, dry_run=job.dry_run, read_len=91, variant=variant)
    if not job.dry_run:
        from ..tools import simpleaf_ready
        simpleaf_ready(log)
    cmd = ["simpleaf", "quant", "-i", idx / "index", "--t2g-map", idx / "ref" / "t2g_3col.tsv", "-c", sa_chem,
           "-r", job.alevin_resolution, "-o", outd, "-t", job.threads, "-1", _join(fq["R1"]), "-2", _join(fq["R2"])]
    if job.alevin_cells == "knee":
        cmd += ["--knee"]
    elif job.alevin_cells == "expect-cells" and job.expect_cells:
        cmd += ["--expect-cells", job.expect_cells]
    elif job.alevin_cells == "forced-cells" and job.expect_cells:
        cmd += ["--forced-cells", job.expect_cells]
    else:
        wl = _whitelist(job, chem, outd.parent if outd.parent.exists() else outd, log)
        cmd += ["--unfiltered-pl", wl, "--min-reads", 10]
    run(cmd, log=log, dry_run=job.dry_run)
    return "alevin", outd


RUNNERS = {"starsolo": _starsolo, "kallisto": _kb, "alevin": _alevin}   # "cellranger": _cellranger  (disabled)


def run_singlecell(job: Job, log=print) -> dict:
    """Run backend on every sample; returns {sample_id: (source_kind, path)} ready for the readers."""
    out = {}
    root = Path(job.outdir) / "quant"
    qc = Path(job.outdir) / "qc"
    if job.assay == "spatial":
        raise ValueError("Spatial data cannot be built from FASTQ in ursoDATA. Run your own pipeline (e.g. Space Ranger) "
                         "and choose 'Existing pipeline output' (Space Ranger outs folder, Xenium or CosMx).")
    if job.backend not in RUNNERS:
        raise ValueError(f"Unknown single-cell backend '{job.backend}' (available: {', '.join(RUNNERS)}).")
    for s in job.samples:
        sid = s["sample_id"]
        outd = root / sid
        outd.mkdir(parents=True, exist_ok=True)
        log(f"=== {sid}: FASTQ -> {job.backend} ===")
        if str(s.get("chemistry") or "").strip().lower() in ("", "auto", "detect"):
            from ..chemistry import resolve
            s["chemistry"] = resolve(s, job.whitelist_dir, log=log)      # kept in run_summary.json too
        if job.fastqc:
            fq = find_fastqs(s["fastq_dir"], s.get("fastq_prefix") or sid)
            from .vdj import fastqs
            vdj = [f for c in ("vdj_bcr", "vdj_tcr") for fs in (fastqs(s.get(c)) or {}).values() for f in fs]
            run_fastqc(sum(fq.values(), []) + vdj, qc / sid, job.threads, log=log, dry_run=job.dry_run, multiqc=False)   # one MultiQC for all samples below
        out[sid] = RUNNERS[job.backend](job, s, outd, log)
    if job.fastqc: run_multiqc(qc, *[d / str(s["sample_id"]) for s in job.samples for d in (qc, root)], log=log, dry_run=job.dry_run)      # FastQC and STAR on one page
    return out
