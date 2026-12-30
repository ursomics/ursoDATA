"""Bulk RNA-seq FASTQ -> counts (STAR GeneCounts | HISAT2+featureCounts | Salmon | Kallisto)."""
from __future__ import annotations
import re
from pathlib import Path
from ..config import Job
from ..tools import run, star_read_cmd, star_check_reads
from .fastq import run_fastqc, run_multiqc
from .. import references as R

_STRAND_FC = {"unstranded": 0, "forward": 1, "reverse": 2}


def _reads(s):
    r1 = [x for x in str(s["fastq_1"]).split(",") if x]
    r2 = [x for x in str(s.get("fastq_2", "")).split(",") if x]
    return r1, r2


def run_bulk(job: Job, log=print) -> dict:
    """Returns {'kind': 'star'|'featurecounts'|'salmon'|'kallisto', 'files': {...}, 'tx2gene_gtf': path|None}"""
    root = Path(job.outdir) / "quant"; root.mkdir(parents=True, exist_ok=True); qc = Path(job.outdir) / "qc"
    ref = R.get_ref(job.reference) if not job.dry_run or (R.ref_root() / job.reference / "ref.json").exists() else {"gtf": "genes.gtf"}
    files, kind = {}, job.backend
    if job.fastqc:
        allfq = []
        for s in job.samples:
            r1, r2 = _reads(s); allfq += r1 + r2
        run_fastqc(allfq, qc, job.threads, log=log, dry_run=job.dry_run, multiqc=False)
    if kind == "star":
        idx = R.build_index(job.reference, "star", job.threads, log=log, dry_run=job.dry_run)
        for s in job.samples:
            sid = s["sample_id"]; r1, r2 = _reads(s); od = root / sid; od.mkdir(exist_ok=True)
            run(["STAR", "--runThreadN", job.threads, "--genomeDir", idx, "--readFilesIn", ",".join(r1)] + ([",".join(r2)] if r2 else []) +
                star_read_cmd(r1 + (r2 or [])) + ["--quantMode", "GeneCounts", "--outSAMtype", "BAM", "SortedByCoordinate",
                 "--outFileNamePrefix", str(od) + "/"], log=log, dry_run=job.dry_run)
            if not job.dry_run: star_check_reads(od)
            files[sid] = od / "ReadsPerGene.out.tab"
    elif kind == "hisat2":
        idx = R.build_index(job.reference, "hisat2", job.threads, log=log, dry_run=job.dry_run)
        bams = []
        for s in job.samples:
            sid = s["sample_id"]; r1, r2 = _reads(s); od = root / sid; od.mkdir(exist_ok=True)
            strand = {"forward": "--rna-strandness FR", "reverse": "--rna-strandness RF"}.get(s.get("strandedness", job.bulk_strand), "")
            reads = f"-1 {','.join(r1)} -2 {','.join(r2)}" if r2 else f"-U {','.join(r1)}"
            bam = od / f"{sid}.sorted.bam"
            cmd = (f"hisat2 -p {job.threads} -x {idx}/genome {strand} {reads} --summary-file {od}/hisat2.summary.txt "
                   f"| samtools sort -@ {job.threads} -o {bam} - && samtools index {bam}")
            run(["bash", "-c", cmd], log=log, dry_run=job.dry_run)
            bams.append(bam)
        paired = any(_reads(s)[1] for s in job.samples)
        fc = root / "featureCounts.txt"
        st = _STRAND_FC.get(job.bulk_strand, 0)
        run(["featureCounts", "-T", job.threads, "-a", ref["gtf"], "-o", fc, "-s", st] + (["-p", "--countReadPairs"] if paired else []) + bams,
            log=log, dry_run=job.dry_run)
        files = {"*": fc}; kind = "featurecounts"
    elif kind == "salmon":
        idx = R.build_index(job.reference, "salmon", job.threads, log=log, dry_run=job.dry_run)
        for s in job.samples:
            sid = s["sample_id"]; r1, r2 = _reads(s); od = root / sid
            reads = ["-1", *r1, "-2", *r2] if r2 else ["-r", *r1]
            run(["salmon", "quant", "-i", idx, "-l", "A", *reads, "-p", job.threads, "--validateMappings", "--gcBias", "-o", od], log=log, dry_run=job.dry_run)
            files[sid] = od / "quant.sf"
    elif kind == "kallisto":
        idx = R.build_index(job.reference, "kallisto", job.threads, log=log, dry_run=job.dry_run)
        for s in job.samples:
            sid = s["sample_id"]; r1, r2 = _reads(s); od = root / sid
            reads = [x for pair in zip(r1, r2) for x in pair] if r2 else ["--single", "-l", 200, "-s", 20, *r1]
            run(["kallisto", "quant", "-i", idx / "index.idx", "-o", od, "-t", job.threads, *reads], log=log, dry_run=job.dry_run)
            files[sid] = od / "abundance.tsv"
    else:
        raise ValueError(f"Unknown bulk backend '{kind}' (use star, hisat2, salmon, kallisto)")
    if job.fastqc: run_multiqc(qc, *[qc / (re.sub(r"(\.(fastq|fq|txt|gz|bz2))+$", "", Path(f).name) + "_fastqc.zip") for s in job.samples for r in _reads(s) for f in r or []], *[root / str(s["sample_id"]) for s in job.samples], root / "featureCounts.txt.summary", log=log, dry_run=job.dry_run)
    return {"kind": kind, "files": files, "gtf": ref["gtf"]}
