"""BCR / TCR (VDJ) FASTQ -> receptors per cell, with TRUST4 (Song et al. 2021, MIT licence).

TRUST4 gets the barcodes of the cells that the gene-expression library already found, so the reads of empty droplets are
skipped and no 10x barcode list is needed. Without gene expression all barcodes are assembled, and io.vdj.real_cells picks
the cells afterwards."""
from __future__ import annotations
import hashlib, os, re, shutil
from pathlib import Path
from ..config import CHEMISTRIES, Job
from ..tools import run
from .fastq import find_fastqs

# IMGT gene segments as TRUST4 ships them (the bioconda package leaves them out); fixed to a release, so runs stay comparable
REF_URL = "https://raw.githubusercontent.com/liulab-dfci/TRUST4/v1.1.11/"
REFS = {"human": ("human_IMGT+C.fa", "human_IMGT+C.fa", "f9bb920092a2b4aab4b1"),
        "mouse": ("mouse/mouse_IMGT+C.fa", "mouse_IMGT+C.fa", "76daf9a5d1374f815ff4")}
TOOL = "run-trust4"
TSO = 13        # bases of the template-switch oligo between UMI and cDNA in read 1


def split_ref(value) -> tuple[Path, str | None]:
    """A sheet value names a folder of FASTQ files, or folder/prefix when several libraries share the folder."""
    p = Path(str(value).strip()).expanduser()
    return (p, None) if p.is_dir() else (p.parent, p.name)


def fastqs(value) -> dict | None:
    """The reads a vdj_bcr / vdj_tcr value points to, or None when it is a finished result (or nothing). A library that
    was sequenced more than once is written as a;b: its reads are put together."""
    from ..io.vdj import find_contigs
    if ";" in str(value or ""):
        parts = [x.strip() for x in str(value).split(";") if x.strip()]; fs = [fastqs(x) for x in parts]
        if not any(fs): return None
        if not all(fs): raise ValueError(f"Only FASTQ files of one library can be put together, not finished results: {value}")
        if len({f for x in fs for f in map(str, x["R2"])}) < sum(len(x["R2"]) for x in fs): raise ValueError(f"The same FASTQ files are listed twice: {value}")
        return {k: sum((list(x.get(k) or []) for x in fs), []) for k in fs[0]}
    if not str(value or "").strip() or str(value).lower() == "nan":
        return None
    d, prefix = split_ref(value)
    if not d.is_dir() or Path(str(value)).expanduser().is_file() or find_contigs(value):
        return None
    try: fq = find_fastqs(d, prefix)
    except FileNotFoundError: return None
    return fq if fq["R2"] else None


def wanted(job: Job) -> list:
    """[(sample row, 'bcr' | 'tcr', value)] of the VDJ libraries that still have to be assembled."""
    return [(r, c, r[f"vdj_{c}"]) for r in job.samples for c in ("bcr", "tcr") if fastqs(r.get(f"vdj_{c}"))]


def species_of(job: Job) -> str:
    from .. import references as R
    s = str(("" if job.reference == "auto" else job.reference) or next((r.get("species") for r in job.samples if r.get("species")), "") or "").lower()
    try: s = str(R.get_ref(job.reference).get("species") or s).lower()
    except Exception: pass
    return "human" if re.search("human|homo", s) else "mouse" if re.search("mouse|mus", s) else s


def reference(species: str, log=print, dry_run=False) -> Path:
    """The gene segments for a species, downloaded once (0.4 MB)."""
    if species not in REFS:
        raise ValueError(f"TRUST4 can assemble human and mouse BCR and TCR, not '{species or 'this genome'}'.")
    from ..paths import data_home
    from ..references import _download
    url, name, sha = REFS[species]; p = data_home() / "trust4" / name
    if p.exists() or dry_run: return p
    p.parent.mkdir(parents=True, exist_ok=True); _download(REF_URL + url, p, log)
    if not hashlib.sha256(p.read_bytes()).hexdigest().startswith(sha):
        p.unlink(); raise IOError(f"The downloaded {name} is damaged. Please run again.")
    return p


def read_format(fq: dict, whitelist_dir=None, log=print, dry_run=False) -> tuple[str, bool]:
    """(TRUST4 --readFormat, whether read 1 also holds cDNA) from the length and the barcodes of read 1."""
    from .. import chemistry as C
    r1 = Path(fq["R1"][0]); d = dict(chem="SC5P-PE", r1_len=26)
    try: d = C.detect(r1.parent, re.sub(r"(_S\d+)?(_L\d{3})?_(R?1)(_\d+)?\.(fastq|fq)(\.gz)?$", "", r1.name), whitelist_dir)
    except Exception as e: log(f"  read layout: could not be checked ({e}); using 10x 5' v1/v2")
    n = CHEMISTRIES[d["chem"]][1] if d.get("chem") in CHEMISTRIES else 10
    if d["r1_len"] >= 40 and not d.get("sure"): n = 10       # a long read 1 and no barcode list: 5' v1/v2, the usual kit
    long = d["r1_len"] >= 16 + n + TSO + 30
    return f"bc:0:15,um:16:{15 + n}" + (f",r1:{16 + n + TSO}:-1" if long else ""), long


def _near(files, work: Path, stem: str, dry_run=False) -> list:
    """Short links to the files inside the work folder: TRUST4 can't open a path with a space in it."""
    out = []
    for i, f in enumerate(files, 1):
        f = Path(f).expanduser().resolve(); link = work / (f"{stem}_{i}" + ".fastq" + (".gz" if f.suffix == ".gz" else ""))
        if not dry_run:
            if link.is_symlink() or link.exists(): link.unlink()
            try: os.symlink(f, link)
            except OSError:
                if re.search(r"[\s*?\[\]{}~\\]", str(f)): raise RuntimeError(f"TRUST4 can't read files in a folder with spaces in its name: {f.parent}. Rename or move that folder.") from None
                out.append(str(f)); continue
        out.append(link.name)
    return out


def need(job: Job, todo: list, log=print) -> None:
    """Stop early when BCR / TCR reads can't be assembled here; get the gene segments."""
    if not todo: return
    if not shutil.which(TOOL):
        raise RuntimeError("TRUST4 is not available for Windows. Take the BCR and TCR reads out of the samples, or attach Cell Ranger VDJ results instead." if os.name == "nt" else
                           "TRUST4 is needed to read BCR and TCR FASTQ files. Install it under Packages, or run: conda install -c conda-forge -c bioconda trust4")
    reference(species_of(job), log)


def run_trust4(job: Job, sample_id: str, chain: str, value, barcodes=None, log=print, alone=False) -> Path:
    """Assemble one VDJ library. barcodes: the cells of the sample; alone = without gene expression, so all barcodes. Returns TRUST4's barcode report."""
    fq = fastqs(value); work = (Path(job.outdir) / "vdj" / sample_id).resolve(); work.mkdir(parents=True, exist_ok=True); dry = job.dry_run
    log(f"=== {sample_id}: {chain.upper()} FASTQ -> TRUST4 ===")
    ref = reference(species_of(job), log, dry); fmt, long = read_format(fq, job.whitelist_dir, log, dry); near = "imgt.fa"; cells = f"{chain}_cells.txt"
    r1, r2 = (_near(fq[k], work, f"{chain}_{k}", dry) for k in ("R1", "R2")); made = [x for x in r1 + r2 if "/" not in x] + [near] + ([] if alone else [cells])
    if not dry:
        (work / near).write_bytes(ref.read_bytes())
        if not alone: (work / cells).write_text("\n".join(sorted({re.sub(r"-\d+$", "", str(b)) for b in barcodes})) + "\n")
    else: log(f"# in {work}: {', '.join(r1 + r2)} = {', '.join(str(x) for x in fq['R1'] + fq['R2'])}; {near} = {ref}" + ("" if alone else f"; {cells} = the cells of {sample_id}"))
    cmd = [TOOL, "-f", near, "--ref", near]
    if long: cmd += [x for a, b in zip(r1, r2) for x in ("-1", a, "-2", b)]
    else: cmd += [x for f in r2 for x in ("-u", f)]
    cmd += [x for f in r1 for x in ("--barcode", f)] + [x for f in r1 for x in ("--UMI", f)]
    cmd += ["--readFormat", fmt] + ([] if alone else ["--barcodeWhitelist", cells]) + ["--clean", 1, "-t", job.threads, "-o", chain]
    try: run(cmd, log=log, cwd=str(work), dry_run=dry, env={"PERL_BADLANG": "0"})      # no pages of locale warnings
    finally:
        if not dry:
            for f in made + [x.name for x in work.glob(f"{chain}_toassemble*")]: (work / f).unlink(missing_ok=True)
    return work / f"{chain}_barcode_report.tsv"
