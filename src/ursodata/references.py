"""Reference genome registry (human/mouse/pig/macaque built in, plus user-uploaded FASTA+GTF) and index builders."""
from __future__ import annotations
from .paths import data_home
import gzip, json, os, shutil, urllib.request
from importlib import resources
from pathlib import Path
from .tools import run, need
from .net import urlopen


def ref_root() -> Path:
    p = Path(os.environ.get("URSO_REF_DIR", data_home() / "references"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def registry() -> dict:
    with resources.files("ursodata").joinpath("data/references.json").open() as f:
        d = json.load(f)
    return {k: v for k, v in d.items() if not k.startswith("_")}


def _meta(name) -> Path:
    return ref_root() / name / "ref.json"


def list_refs() -> list:
    """All references: built-in (downloaded or not) + custom uploads."""
    out = []
    reg = registry()
    for k, v in reg.items():
        m = _meta(k)
        out.append(dict(name=k, label=v["label"], species=v["species"], builtin=True, ready=m.exists(),
                        release=v["release"], dir=str(ref_root() / k)))
    for d in sorted(ref_root().iterdir()):
        if d.is_dir() and d.name not in reg and (d / "ref.json").exists():
            m = json.load(open(d / "ref.json"))
            out.append(dict(name=d.name, label=m.get("label", d.name), species=m.get("species", "other"), builtin=False,
                            ready=True, release=m.get("release", ""), dir=str(d), combined=bool(m.get("combined")),
                            parts=[x.get("name") for x in m.get("parts", [])]))
    return out


def get_ref(name: str) -> dict:
    m = _meta(name)
    if not m.exists():
        raise FileNotFoundError(f"Reference '{name}' is not installed. Run: ud ref fetch {name}  (or ref add for your own FASTA/GTF)")
    r = json.load(open(m)); r["dir"] = str(m.parent); return r


def _download(url, dest: Path, log, timeout: int = 120, tries: int = 20):
    """Stream url to dest, logging progress (~every 5% or 100 MB). If the connection drops or stalls
    for `timeout` seconds, it waits a little and continues from where it stopped (HTTP Range), up to
    `tries` times. A leftover .part file from an earlier attempt is resumed too."""
    import time, urllib.request
    with _dest_lock(dest):          # the same file is never downloaded twice at once (e.g. a double-click)
        if dest.exists():
            log(f"{dest.name} is already downloaded"); return
        _download_locked(url, dest, log, timeout, tries)


_LOCKS = {}


def _dest_lock(dest: Path):
    import threading
    return _LOCKS.setdefault(str(Path(dest).resolve()), threading.Lock())


def _download_locked(url, dest: Path, log, timeout: int, tries: int):
    import time, urllib.request
    log(f"Downloading {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    total, last_err = 0, None
    for attempt in range(1, tries + 1):
        done = tmp.stat().st_size if tmp.exists() else 0
        if total and done >= total:
            break
        req = urllib.request.Request(url, headers={"User-Agent": "ursoDATA", **({"Range": f"bytes={done}-"} if done else {})})
        try:
            with urlopen(req, timeout=timeout) as r:
                if done and r.status != 206:      # server ignored the Range header: start again
                    done = 0
                if r.status == 206:
                    cr = r.headers.get("Content-Range", "")
                    total = int(cr.rsplit("/", 1)[1]) if "/" in cr and cr.rsplit("/", 1)[1].isdigit() else total
                else:
                    total = int(r.headers.get("Content-Length") or 0)
                if done:
                    log(f"  continuing {dest.name} from {done / 1e6:,.0f} MB (attempt {attempt})")
                step = max(total // 20, 100 << 20) if total else 100 << 20
                next_mark = done + step
                with open(tmp, "ab" if done else "wb") as f:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk); done += len(chunk)
                        if done >= next_mark:
                            pct = f" ({done * 100 // total}%)" if total else ""
                            log(f"  {dest.name}: {done / 1e6:,.0f}{' / ' + format(total / 1e6, ',.0f') if total else ''} MB{pct}")
                            next_mark = done + step
            if not total or done >= total:
                break
            last_err = IOError(f"connection closed at {done:,} of {total:,} bytes")
        except Exception as e:                    # dropped / stalled connection, timeouts, resets
            if "CERTIFICATE_VERIFY_FAILED" in str(e) or getattr(e, "code", 0) in (403, 404, 410):
                raise
            last_err = e
        wait = min(60, 3 * attempt)
        log(f"  connection lost ({last_err}); retrying in {wait} s …")
        time.sleep(wait)
    done = tmp.stat().st_size if tmp.exists() else 0
    if total and done < total:
        raise IOError(f"Download of {url} stopped at {done:,} of {total:,} bytes after {tries} tries "
                      f"({last_err}). Click Download again to continue from there.")
    tmp.rename(dest)


def _gunzip(src: Path, dest: Path, log):
    log(f"Decompressing {src.name}")
    with gzip.open(src, "rb") as i, open(dest, "wb") as o:
        shutil.copyfileobj(i, o, 1 << 20)


def fetch(name: str, release: str | None = None, log=print, force: bool = False) -> dict:
    """Download a built-in reference (FASTA + GTF) into the local reference store.
    Skips the download if that release is already installed (pass force=True to re-download)."""
    reg = registry()
    if name not in reg:
        raise KeyError(f"Unknown built-in reference '{name}'. Available: {list(reg)}")
    v = reg[name]; rel = release or v["release"]
    d = ref_root() / name; d.mkdir(parents=True, exist_ok=True)
    m = d / "ref.json"
    if m.exists() and not force:
        meta = json.load(open(m))
        if str(meta.get("release")) == str(rel) and Path(meta["fasta"]).exists() and Path(meta["gtf"]).exists():
            log(f"Reference '{name}' (release {rel}) is already installed in {d}; skipping download.")
            return meta
    out = {}
    for kind, ext in (("fasta", "genome.fa"), ("gtf", "genes.gtf")):
        url = v[kind].format(release=rel)
        gz = d / (ext + ".gz")
        _download(url, gz, log)
        _gunzip(gz, d / ext, log)
        gz.unlink()
    meta = dict(name=name, label=v["label"], species=v["species"], assembly=v["assembly"], release=rel,
                fasta=str(d / "genome.fa"), gtf=str(d / "genes.gtf"), builtin=True)
    json.dump(meta, open(d / "ref.json", "w"), indent=2)
    return meta


def _install_files(d: Path, fasta: str, gtf: str, copy: bool, log) -> dict:
    """Copy (and un-gzip) a FASTA + GTF into reference dir d, then sanity-check them."""
    d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for kind, src, ext in (("fasta", fasta, "genome.fa"), ("gtf", gtf, "genes.gtf")):
        src = Path(src).expanduser()
        if not src.exists():
            raise FileNotFoundError(src)
        dest = d / ext
        if str(src).endswith(".gz"):
            _gunzip(src, dest, log)
        elif copy:
            log(f"Copying {src.name}")
            dest.unlink(missing_ok=True); shutil.copyfile(src, dest)
        else:
            dest.unlink(missing_ok=True); dest.symlink_to(src.resolve())
        paths[kind] = str(dest)
    # sanity check: GTF has gene records and chromosome names overlap FASTA names
    log("Checking FASTA and GTF")
    chroms_fa = set()
    with open(paths["fasta"]) as f:
        for l in f:
            if l.startswith(">"):
                chroms_fa.add(l[1:].split()[0])
    if not chroms_fa:
        raise ValueError("The genome file has no FASTA headers ('>' lines); is it really a FASTA?")
    chroms_gtf, n_gene = set(), 0
    with open(paths["gtf"]) as f:
        for l in f:
            if l.startswith("#"):
                continue
            p = l.split("\t", 3)
            if len(p) > 2:
                chroms_gtf.add(p[0]); n_gene += (p[2] == "gene")
    if n_gene == 0:
        raise ValueError("GTF has no 'gene' lines; use a gene-level GTF (Ensembl/GENCODE/RefSeq-converted)")
    if not (chroms_fa & chroms_gtf):
        raise ValueError(f"FASTA and GTF share no chromosome names (FASTA e.g. {sorted(chroms_fa)[:3]}, GTF e.g. {sorted(chroms_gtf)[:3]})")
    log(f"OK: {len(chroms_fa)} sequences, {n_gene:,} genes")
    return paths


def add_custom(name: str, fasta: str, gtf: str, species: str = "other", label: str | None = None, copy: bool = True, log=print) -> dict:
    """Register a user-supplied reference (FASTA genome + GTF annotation). Files are copied (and un-gzipped) into the store."""
    if not name.replace("_", "").replace("-", "").isalnum():
        raise ValueError("Reference name: letters, numbers, _ and - only")
    if name in registry():
        raise ValueError(f"'{name}' is a built-in reference name; use 'Upload files' next to it instead, or pick another name")
    d = ref_root() / name
    paths = _install_files(d, fasta, gtf, copy, log)
    meta = dict(name=name, label=label or name, species=species, assembly=name, release="custom", builtin=False, **paths)
    json.dump(meta, open(d / "ref.json", "w"), indent=2)
    return meta


def install_builtin(name: str, fasta: str, gtf: str, release: str | None = None, copy: bool = True, log=print) -> dict:
    """Install a built-in reference (human, mouse, rat, ...) from FASTA + GTF files you already have, instead of
    downloading them. The result is identical to 'fetch': same folder, same name, shown as installed."""
    reg = registry()
    if name not in reg:
        raise KeyError(f"Unknown built-in reference '{name}'. Available: {list(reg)}")
    v = reg[name]
    d = ref_root() / name
    (d / "ref.json").unlink(missing_ok=True)  # not 'installed' until the new files pass the checks
    paths = _install_files(d, fasta, gtf, copy, log)
    meta = dict(name=name, label=v["label"], species=v["species"], assembly=v["assembly"], release=release or v["release"],
                builtin=True, source="local files", source_fasta=str(fasta), source_gtf=str(gtf), **paths)
    json.dump(meta, open(d / "ref.json", "w"), indent=2)
    log(f"Installed {v['label']} from local files in {d}")
    return meta


def genome_prefix(ref: dict) -> str:
    """Cell Ranger-style genome prefix for a reference (assembly name, letters/digits only): GRCh38, Sscrofa111, Mmul10 ..."""
    import re as _re
    return _re.sub(r"[^A-Za-z0-9]", "", str(ref.get("assembly") or ref["name"])) or ref["name"]


def build_combined(parts, name: str | None = None, log=print) -> dict:
    """Combine 2+ installed references into one (for libraries with cells from several species: xenograft, barnyard).
    Like Cell Ranger mkref with several genomes: chromosome names, gene IDs and gene names get a '<genome>_' prefix."""
    import re as _re
    parts = list(dict.fromkeys(parts))
    if len(parts) < 2:
        raise ValueError("Pick at least two references to combine")
    refs = [get_ref(n) for n in parts]
    if any(r.get("combined") for r in refs):
        raise ValueError("Combine single-species references only")
    name = name or "+".join(parts)
    d = ref_root() / name; d.mkdir(parents=True, exist_ok=True)
    (d / "ref.json").unlink(missing_ok=True)
    pre = [genome_prefix(r) for r in refs]
    if len(set(pre)) < len(pre):
        pre = [f"{p}{i}" for i, p in enumerate(pre)]
    attr = _re.compile(r'\b(gene_id|gene_name|transcript_id|transcript_name|exon_id|protein_id|ccds_id) "([^"]*)"')
    with open(d / "genome.fa", "w") as fo:
        for r, px in zip(refs, pre):
            log(f"Adding {r['name']} genome as {px}_* ...")
            with open(r["fasta"]) as fi:
                for line in fi:
                    fo.write(">" + px + "_" + line[1:] if line.startswith(">") else line)
    with open(d / "genes.gtf", "w") as fo:
        for r, px in zip(refs, pre):
            log(f"Adding {r['name']} annotation as {px}_* ...")
            with open(r["gtf"]) as fi:
                for line in fi:
                    if line.startswith("#"):
                        continue
                    f = line.split("\t")
                    if len(f) < 9:
                        continue
                    f[0] = f"{px}_{f[0]}"
                    f[8] = attr.sub(lambda m: f'{m.group(1)} "{px}_{m.group(2)}"', f[8])
                    fo.write("\t".join(f))
    meta = dict(name=name, label=" + ".join(r.get("label", r["name"]) for r in refs) + " (combined)", species="mixed",
                assembly="+".join(pre), release="combined", fasta=str(d / "genome.fa"), gtf=str(d / "genes.gtf"), builtin=False,
                combined=True, parts=[dict(name=r["name"], species=r.get("species", r["name"]), prefix=px) for r, px in zip(refs, pre)])
    json.dump(meta, open(d / "ref.json", "w"), indent=2)
    log(f"Combined reference '{name}' ready in {d}. Aligner indexes for it are built on first use and need more memory "
        f"(STAR: roughly the sum of both genomes, e.g. ~64 GB RAM for human + another mammal).")
    return meta


def check_urls(name=None) -> dict:
    res = {}
    for k, v in registry().items():
        if name and k != name:
            continue
        for kind in ("fasta", "gtf"):
            url = v[kind].format(release=v["release"])
            try:
                req = urllib.request.Request(url, method="HEAD")
                with urlopen(req, timeout=20) as r:
                    res[f"{k}.{kind}"] = r.status
            except Exception as e:
                res[f"{k}.{kind}"] = str(e)
    return res


# ----------------------------- index builders ------------------------------
def index_dir(ref: dict, tool: str, tag: str = "") -> Path:
    p = Path(ref["dir"]) / "index" / (tool + (f"_{tag}" if tag else ""))
    return p


def built_indexes(ref_dir) -> list:
    """Names of the finished indexes stored with a reference (e.g. ["kb", "star"])."""
    root = Path(ref_dir) / "index"; out = []
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir()):
        if not d.is_dir() or d.name.startswith(".") or not any(d.iterdir()):
            continue
        if (root / f".{d.name}_building").exists() and not (d / ".ursodata_index_done").exists():
            continue                                   # being built, or left unfinished by a failed attempt
        if d.name == "star" and not ((d / ".ursodata_index_done").exists() or (d / "SAindex").exists()):
            continue
        out.append(d.name)
    return out


def build_index(ref_name: str, tool: str, threads: int = 8, read_len: int = 100, log=print, dry_run: bool = False,
                variant: str = "standard") -> Path:
    """Build an aligner index for a stored reference.
    tool: star | hisat2 | salmon | kallisto | kb | simpleaf   (cellranger / spaceranger mkref: disabled, 10x licence)
    variant (kb/simpleaf): standard | nac (spliced+unspliced)"""
    ref = get_ref(ref_name)
    fa, gtf = ref["fasta"], ref["gtf"]
    tool = tool.lower()
    out = index_dir(ref, tool, variant if tool in ("kb", "simpleaf") and variant != "standard" else "")
    done = out / ".ursodata_index_done"; flag = out.parent / f".{out.name}_building"
    if out.exists() and any(out.iterdir()) and not dry_run:
        # finished = our marker, or (indexes from older versions) no "building" flag and, for STAR, its last file SAindex
        if done.exists() or (not flag.exists() and (tool != "star" or (out / "SAindex").exists())):
            log(f"Index already exists: {out}")
            return out
        log(f"Removing an unfinished index from an earlier attempt: {out}")
        import shutil as _sh
        _sh.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    # Every tool runs inside the index folder: STAR, kb and simpleaf write log / temporary files into the current
    # folder, which is "/" (read-only) for the installed app, so they failed there with exit 102 / 2 / 1.
    if not dry_run:
        flag.write_text("building")
    if tool == "star":
        from .sysinfo import total_mem_gb
        mem = total_mem_gb() or 32
        ram = max(4, min(mem - 2, int(mem * 0.85)))   # STAR's own default (31 GB) is too small for human / mouse
        cmd = ["STAR", "--runMode", "genomeGenerate", "--runThreadN", threads, "--genomeDir", out, "--genomeFastaFiles", fa,
               "--sjdbGTFfile", gtf, "--sjdbOverhang", read_len - 1, "--genomeSAindexNbases", _sa_index_bases(fa),
               "--limitGenomeGenerateRAM", ram * 1024 ** 3, "--outFileNamePrefix", str(out) + "/"]
        if Path(fa).stat().st_size > 1e9 and mem < 48:
            # A mammal genome needs about 32 GB for a full STAR index; a sparse suffix array needs about half,
            # so it also builds on 16-32 GB computers (alignment is slightly slower, results are the same).
            cmd += ["--genomeSAsparseD", 3 if mem < 24 else 2]
            log(f"This computer has {mem} GB memory: building a sparse STAR index (--genomeSAsparseD) that needs less memory.")
        run(cmd, log=log, dry_run=dry_run, cwd=str(out))
    elif tool == "hisat2":
        run(["hisat2-build", "-p", threads, fa, out / "genome"], log=log, dry_run=dry_run, cwd=str(out))
    elif tool == "salmon":
        tx = out.parent / "transcripts.fa"
        if not tx.exists():
            run(["gffread", "-w", tx, "-g", fa, gtf], log=log, dry_run=dry_run, cwd=str(out))
        run(["salmon", "index", "-t", tx, "-i", out, "-p", threads, "-k", 31], log=log, dry_run=dry_run, cwd=str(out))
    elif tool == "kallisto":
        tx = out.parent / "transcripts.fa"
        if not tx.exists():
            run(["gffread", "-w", tx, "-g", fa, gtf], log=log, dry_run=dry_run, cwd=str(out))
        run(["kallisto", "index", "-i", out / "index.idx", tx], log=log, dry_run=dry_run, cwd=str(out))
    elif tool == "kb":
        cmd = ["kb", "ref", "--tmp", out / "tmp", "-i", out / "index.idx", "-g", out / "t2g.txt", "-t", threads]
        if variant == "nac":
            cmd += ["--workflow", "nac", "-f1", out / "cdna.fa", "-f2", out / "nascent.fa", "-c1", out / "cdna_t2c.txt", "-c2", out / "nascent_t2c.txt"]
        elif variant == "lamanno":
            cmd += ["--workflow", "lamanno", "-f1", out / "cdna.fa", "-f2", out / "intron.fa", "-c1", out / "cdna_t2c.txt", "-c2", out / "intron_t2c.txt"]
        else:
            cmd += ["-f1", out / "cdna.fa"]
        run(cmd + [fa, gtf], log=log, dry_run=dry_run, cwd=str(out))
        if not dry_run and not (out / "index.idx").exists(): raise RuntimeError("kb could not build the index: its message is in the lines above.")     # kb ends without an error code
    elif tool == "simpleaf":
        reftype = "spliced+intronic" if variant == "nac" else "spliced+unspliced" if variant == "unspliced" else None
        from .tools import simpleaf_ready
        if not dry_run:
            simpleaf_ready(log)
        cmd = ["simpleaf", "index", "-o", out, "-f", fa, "-g", gtf, "-t", threads, "-r", read_len]
        if reftype:
            cmd += ["--ref-type", reftype]
        run(cmd, log=log, dry_run=dry_run, cwd=str(out))
#     elif tool in ("cellranger", "spaceranger"):
#         exe = "cellranger" if tool == "cellranger" else "spaceranger"
#         run([exe, "mkref", f"--genome={ref_name}", f"--fasta={fa}", f"--genes={gtf}", f"--nthreads={threads}",
#              f"--output-dir={out / ref_name}"], log=log, dry_run=dry_run, cwd=str(out))
#         out = out / ref_name
    else:
        raise ValueError(f"Unknown tool '{tool}'")
    if not dry_run:
        done.write_text("ok"); flag.unlink(missing_ok=True)
    return out


def _sa_index_bases(fasta) -> int:
    import math
    size = Path(fasta).stat().st_size
    return int(min(14, max(4, math.floor(math.log2(max(size, 1000)) / 2 - 1))))
