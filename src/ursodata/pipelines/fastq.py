from __future__ import annotations
import re
from pathlib import Path
from ..tools import run

_EXT = r"\.(fastq|fq)(\.gz)?$"


def _library(name: str) -> str:
    """The sample name of a FASTQ file: what stands before _S1_L001_R1_001 or _1."""
    return re.sub(r"(_S\d+)?(_L\d{3})?_([RI]?[12])(_\d+)?" + _EXT, "", name)


def find_fastqs(directory, prefix: str | None = None) -> dict:
    """Find R1/R2/I1/I2 FASTQ files (Illumina bcl2fastq 'name_S1_L001_R1_001.fastq.gz', SRA 'name_1.fastq.gz', ...)."""
    d = Path(directory).expanduser()
    if not d.is_dir():
        raise FileNotFoundError(f"FASTQ folder not found: {d}")
    files = sorted(f for f in d.iterdir() if re.search(_EXT, f.name))
    if prefix:
        same = [f for f in files if _library(f.name) == prefix]         # p1 must not take the files of p1_BCR along
        files = same or [f for f in files if f.name.startswith(prefix)]
    out = {"R1": [], "R2": [], "I1": [], "I2": []}
    for f in files:
        n = f.name
        for key, pats in (("R1", [r"_R1(_|\.)", r"_1\.f"]), ("R2", [r"_R2(_|\.)", r"_2\.f"]),
                          ("I1", [r"_I1(_|\.)"]), ("I2", [r"_I2(_|\.)"])):
            if any(re.search(p, n) for p in pats):
                out[key].append(f); break
    if not out["R1"]:
        raise FileNotFoundError(f"No R1 FASTQ files found in {d}" + (f" with prefix '{prefix}'" if prefix else ""))
    return out


def run_fastqc(files, outdir, threads=4, log=print, dry_run=False, multiqc=True):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    files = [str(f) for f in files]
    if not files:
        return out
    try:
        # --outdir, not -o: FastQC 0.13 (the current conda package) has a Python launcher without the short -o option,
        # so "-o" made every FastQC call fail with exit 2. --outdir works in 0.11, 0.12 and 0.13.
        run(["fastqc", "--threads", threads, "--outdir", out] + files, log=log, dry_run=dry_run)
    except (RuntimeError, FileNotFoundError) as e:
        # Quality reports are extra: a FastQC problem must not stop the run
        log(f"⚠ FastQC failed ({e}); continuing without the quality report. FastQC's own message is in the lines above.")
        return out
    if multiqc: run_multiqc(out, log=log, dry_run=dry_run)
    return out


def run_multiqc(qc, *found, log=print, dry_run=False):
    """One page from the reports of this run's samples (FastQC in qc, STAR's logs in quant), not of an earlier run in the same folder. A problem here never stops the run."""
    found = [p for p in found if dry_run or Path(p).exists()]
    try: run(["multiqc", "-f", "-o", qc, *(found or [qc])], log=log, dry_run=dry_run)
    except FileNotFoundError: log("⚠ MultiQC is not installed: no combined QC page (the FastQC reports are in the qc folder). Install fastqc in Packages to get both.")
    except RuntimeError as e: log(f"⚠ MultiQC failed ({e}); the FastQC reports are still in the qc folder.")
