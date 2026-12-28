"""Detect the 10x chemistry of single-cell FASTQ files, and fetch the 10x barcode whitelists.

How "auto" decides, from the first ~20,000 reads of a sample's R1 file:
  1. R1 length: 16 bp barcode + 10 bp UMI (26) = v2 / 5' v1-v2; 16 + 12 (28) = v3 / v4 / 5' v3.
  2. What follows barcode + UMI when R1 is longer: a poly-T run means 3', the template-switch oligo
     (TTTCTTATATGGG) means 5'.
  3. If whitelists are on this computer: the share of R1 barcodes found in each list. This is what tells
     3' v3 (3M-february-2018) from 3' v4 (3M-3pgex-may-2023) and 5' v3 (3M-5pgex-jan-2023).
"""
from __future__ import annotations
import gzip, os
from pathlib import Path
import numpy as np
from .config import CHEMISTRIES
from .paths import data_home

# where the lists can be downloaded (copies of the 10x lists kept by the Teichmann lab's scg_lib_structs)
WL_BASE = "https://raw.githubusercontent.com/Teichlab/scg_lib_structs/master/data/10X-Genomics/"
WHITELISTS = {   # name (as STARsolo / ursoDATA expect it, without .gz) -> (download size in MB, what it is for)
    "737K-august-2016.txt": (2, "10x 3' v2 and 5' v1/v2"),
    "3M-february-2018.txt": (18, "10x 3' v3 / v3.1"),
    "3M-3pgex-may-2023.txt": (13, "10x 3' v4 (GEM-X)"),
    "3M-5pgex-jan-2023.txt": (7, "10x 5' v3 (GEM-X)"),
}
CHEM_LABEL = {"SC3Pv2": "10x 3' v2", "SC3Pv3": "10x 3' v3", "SC3Pv4": "10x 3' v4 (GEM-X)", "SC5P-PE": "10x 5' v1/v2",
              "SC5P-R2": "10x 5' v1/v2 (R2 only)", "SC5P-PE-v3": "10x 5' v3 (GEM-X)"}
TSO = "TTTCTTATATGGG"

_LUT = np.full(256, 255, np.uint8)
for _i, _c in enumerate(b"ACGT"):
    _LUT[_c] = _i


def default_wl_dir() -> Path:
    return data_home() / "whitelists"


def wl_dirs(extra=None) -> list[Path]:
    ds = [Path(x).expanduser() for x in ([extra] if isinstance(extra, (str, Path)) else (extra or [])) if x]
    return ds + [default_wl_dir()]


def find_whitelist(name: str, dirs=None) -> Path | None:
    for d in wl_dirs(dirs):
        for p in (d / name, d / (name + ".gz")):
            if p.exists():
                return p
    return None


def download_whitelist(name: str, dest_dir=None, log=print) -> Path:
    """Download one whitelist (as .gz) into dest_dir (default ~/.ursodata/whitelists). Resumes if cut off."""
    from .references import _download
    if name not in WHITELISTS:
        raise ValueError(f"Unknown whitelist {name}")
    d = Path(dest_dir).expanduser() if dest_dir else default_wl_dir(); d.mkdir(parents=True, exist_ok=True)
    dest = d / (name + ".gz")
    if dest.exists() and not whitelist_ok(dest):
        log(f"  {dest.name} is damaged (an earlier download was cut off or ran twice); downloading it again")
        dest.unlink(); npy = dest.with_name(name + ".u32.npy")
        if npy.exists(): npy.unlink()
        _CACHE.pop(str(dest), None)
    if not dest.exists():
        _download(WL_BASE + name + ".gz", dest, log)
        if not whitelist_ok(dest):
            dest.unlink(); raise IOError(f"The downloaded {dest.name} is damaged. Please click Download again.")
    return dest


def whitelist_ok(p: Path) -> bool:
    """True if the (gzipped) list reads to the end and holds barcodes."""
    try:
        n = 0
        with (gzip.open(p, "rb") if str(p).endswith(".gz") else open(p, "rb")) as f:
            while True:
                b = f.read(8 << 20)
                if not b: break
                n += b.count(b"\n")
        return n > 1000
    except Exception:
        return False


def _encode(lines: list[str], L: int = 16) -> np.ndarray:
    raw = ("\n".join(s[:L] for s in lines if len(s) >= L) + "\n").encode()
    return _encode_raw(raw, L)


def _encode_raw(raw: bytes, L: int = 16) -> np.ndarray:
    a = np.frombuffer(raw, np.uint8)
    n = len(a) // (L + 1)
    a = a[: n * (L + 1)].reshape(n, L + 1)[:, :L]
    v = _LUT[a]; v = v[(v != 255).all(1)].astype(np.uint32)
    out = np.zeros(len(v), np.uint32)
    for k in range(L):
        out = (out << 2) | v[:, k]
    return out


_CACHE: dict = {}


def _load_list(p: Path) -> np.ndarray:
    """Whitelist as a sorted array of 2-bit encoded barcodes; cached next to it as .npy (about 27 MB for 3M)."""
    key = str(p)
    if key in _CACHE:
        return _CACHE[key]
    npy = p.with_name(p.name.replace(".gz", "") + ".u32.npy")
    try:
        if npy.exists() and npy.stat().st_mtime >= p.stat().st_mtime:
            arr = np.load(npy); _CACHE[key] = arr; return arr
    except Exception:
        pass
    try:
        raw = gzip.open(p).read() if p.suffix == ".gz" else p.read_bytes()
    except Exception as e:   # broken or half-written download: remove it so Download fetches a clean copy
        try: p.unlink()
        except Exception: pass
        raise IOError(f"The whitelist file {p.name} was damaged ({e}) and has been removed. Click Download to get it again.") from e
    arr = np.sort(_encode_raw(raw.replace(b"\r", b"")))
    try:
        np.save(npy, arr)
    except Exception:
        pass
    _CACHE[key] = arr
    return arr


def _frac_in(bcs: np.ndarray, wl: np.ndarray) -> float:
    if not len(bcs):
        return 0.0
    i = np.searchsorted(wl, bcs); i[i >= len(wl)] = len(wl) - 1
    return float((wl[i] == bcs).mean())


def cloud_only(path) -> bool:
    """True for a macOS file that is in iCloud / Dropbox / Google Drive / OneDrive but not downloaded ("dataless"):
    reading even its first bytes makes macOS download the whole file first."""
    try:
        st = os.stat(path)
        return bool(getattr(st, "st_flags", 0) & 0x40000000) or (st.st_size > 1 << 20 and getattr(st, "st_blocks", 1) == 0)
    except OSError:
        return False


def _read_r1(path, n=20000, skip=1000):
    """First reads of an R1 FASTQ (skipping the very first, which are often low quality)."""
    seqs = []
    op = gzip.open if str(path).endswith(".gz") else open
    with op(path, "rt") as f:
        for i, line in enumerate(f):
            if i % 4 == 1:
                k = i // 4
                if k >= skip:
                    seqs.append(line.strip())
                if len(seqs) >= n:
                    break
    if not seqs and skip:
        return _read_r1(path, n, 0)
    return seqs


def detect(fastq_dir, prefix=None, whitelist_dir=None, n=20000) -> dict:
    """Guess the chemistry of one sample. Returns dict(chem, label, whitelist, r1_len, end, hits, sure, note)."""
    from .pipelines.fastq import find_fastqs
    fq = find_fastqs(fastq_dir, prefix)
    if cloud_only(fq["R1"][0]):
        gb = os.stat(fq["R1"][0]).st_size / 1e9
        raise ValueError(f"{fq['R1'][0].name} is in cloud storage and not downloaded on this computer; reading it would download "
                         f"the whole file ({gb:.1f} GB) first. Download the folder (right-click > Download Now / Make available offline), "
                         "or type the chemistry in Sample info.")
    seqs = _read_r1(fq["R1"][0], n)
    if not seqs:
        raise ValueError(f"{fq['R1'][0].name} has no reads")
    lens = np.array([len(s) for s in seqs]); r1 = int(np.median(lens))
    umi = 10 if r1 < 28 else 12
    tail = [s[16 + umi: 16 + umi + 30] for s in seqs if len(s) >= 16 + umi + 15]
    end = None
    if tail:
        polyt = np.mean(["TTTTTTTTTT" in t for t in tail]); tso = np.mean([TSO in t for t in tail])
        end = "5'" if tso > 0.2 and tso > polyt else ("3'" if polyt > 0.2 else None)
    bcs = _encode([s[:16] for s in seqs])
    hits = {}
    for name in WHITELISTS:
        p = find_whitelist(name, whitelist_dir)
        if p:
            hits[name] = round(_frac_in(bcs, _load_list(p)), 3)
    # candidates by R1 length (+ 3'/5' when visible)
    if r1 < 28:
        cands = ["SC5P-PE"] if end == "5'" else ["SC3Pv2", "SC5P-PE"]
    else:
        cands = ["SC5P-PE-v3"] if end == "5'" else (["SC3Pv3", "SC3Pv4"] if end == "3'" else ["SC3Pv3", "SC3Pv4", "SC5P-PE-v3"])
    best, sure, note = cands[0], False, ""
    scored = [(hits.get(CHEMISTRIES[c][2]), c) for c in cands if CHEMISTRIES[c][2] in hits]
    if scored:
        frac, c = max(scored)
        if frac >= 0.5:
            best, sure = c, True
            note = f"{frac:.0%} of barcodes are in {CHEMISTRIES[c][2]}"
        else:                       # not one of the lists on this computer: it can still be one that is not here yet
            left = [x for x in cands if CHEMISTRIES[x][2] not in hits]
            if left:
                best = left[0]
                note = f"not {' or '.join(CHEM_LABEL[x] for x in cands if x not in left)}: {frac:.0%} of barcodes match"
                cands = left
            else:
                note = f"only {frac:.0%} of barcodes matched a 10x list; is this 10x data?"
    missing = sorted({CHEMISTRIES[c][2] for c in cands} - set(hits))
    if not sure:
        sure = len(cands) == 1 and not scored
        if missing and not sure:
            other = [CHEM_LABEL[c] for c in cands if c != best]
            note = "; ".join([note] * bool(note) + ["could also be " + " or ".join(other)] * bool(other) + ["downloading the list confirms it"])
    return dict(chem=best, label=CHEM_LABEL[best], whitelist=CHEMISTRIES[best][2], r1_len=r1, end=end, hits=hits,
                sure=sure, note=note, candidates=cands)


def resolve(sample: dict, whitelist_dir=None, log=print) -> str:
    """The sample's chemistry: as written in the sheet, or detected when it is empty / 'auto'."""
    c = str(sample.get("chemistry") or "").strip()
    if c and c.lower() not in ("auto", "detect"):
        from .config import norm_chem
        return norm_chem(c)
    try:
        r = detect(sample["fastq_dir"], sample.get("fastq_prefix") or sample["sample_id"], whitelist_dir)
    except Exception as e:
        log(f"  chemistry: could not detect ({e}); using 10x 3' v3")
        return "SC3Pv3"
    log(f"  chemistry: {r['chem']} = {r['label']} (R1 {r['r1_len']} bp{', ' + r['end'] if r['end'] else ''}"
        f"{'; ' + r['note'] if r['note'] else ''})")
    return r["chem"]
