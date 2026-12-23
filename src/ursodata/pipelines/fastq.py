from __future__ import annotations
import re
from pathlib import Path
from ..tools import run

_EXT = r"\.(fastq|fq)(\.gz)?$"


def find_fastqs(directory, prefix: str | None = None) -> dict:
    """Find R1/R2/I1/I2 FASTQ files (Illumina bcl2fastq 'name_S1_L001_R1_001.fastq.gz', SRA 'name_1.fastq.gz', ...)."""
    d = Path(directory).expanduser()
    if not d.is_dir():
        raise FileNotFoundError(f"FASTQ folder not found: {d}")
    files = sorted(f for f in d.iterdir() if re.search(_EXT, f.name))
    if prefix:
        files = [f for f in files if f.name.startswith(prefix)]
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
        run(["fastqc", "-t", threads, "-o", out] + files, log=log, dry_run=dry_run)
    except (RuntimeError, FileNotFoundError) as e:
        # Quality reports are extra: a FastQC problem must not stop the run
        log(f"⚠ FastQC failed ({e}); continuing without the quality report. FastQC's own message is in the lines above.")
        return out
    if multiqc:
        try:
            run(["multiqc", "-f", "-o", out, out], log=log, dry_run=dry_run)
        except FileNotFoundError:
            log("multiqc not installed - skipping the combined report (FastQC HTML files are still available)")
    return out
