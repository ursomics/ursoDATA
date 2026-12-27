"""Tell gene-expression (GEX) FASTQ from TCR / BCR (VDJ-enriched) FASTQ.

VDJ libraries are amplified with primers in the constant region, so a large share of their read 2 carries the start of
TRAC / TRBC (TCR) or IGHM / IGK / IGL constant genes (BCR). A gene-expression library has well under 1 % such reads.
The constant-region k-mers (human) come from the 10x public PBMC 1k 5' v2 VDJ contigs. File and folder names
(vdj, tcr, bcr, vdj_t, vdj_b) are used too, and win when the reads can't be read.
"""
from __future__ import annotations
import gzip, json, re
from functools import lru_cache
from pathlib import Path

K = 25
_RC = str.maketrans("ACGTN", "TGCAN")


@lru_cache(1)
def _kmers():
    d = json.loads((Path(__file__).parent / "data" / "vdj_constant_kmers_human.json").read_text())
    out = {}
    for lib, ks in d.items():
        s = set(ks); s |= {k[::-1].translate(_RC) for k in ks}; out[lib] = s
    return out


def from_name(name: str) -> str | None:
    n = name.lower()
    if re.search(r"(^|[_\-. /])(tcr|vdj[_\-. ]?t|tr)([_\-. /]|$)", n) or "tcr" in n: return "TCR"
    if re.search(r"(^|[_\-. /])(bcr|vdj[_\-. ]?b|ig)([_\-. /]|$)", n) or "bcr" in n: return "BCR"
    if "vdj" in n: return "VDJ"
    return None


def _reads(path, n):
    op = gzip.open if str(path).endswith(".gz") else open
    out = []
    with op(path, "rt") as f:
        for i, line in enumerate(f):
            if i % 4 == 1:
                out.append(line.strip())
                if len(out) >= n: break
    return out


def detect(fastq_dir, prefix=None, n=4000) -> dict:
    """dict(lib='GEX'|'TCR'|'BCR', frac={'TCR': x, 'BCR': y}, by='reads'|'name')."""
    from .pipelines.fastq import find_fastqs
    from .chemistry import cloud_only
    fq = find_fastqs(fastq_dir, prefix)
    # the file name first, then the folder; "p1_GEX" in a folder called "VDJ data" is gene expression
    own = str(prefix or ""); gex = re.search(r"(^|[_\-. ])(5'?)?gex([_\-. ]|$)", own.lower())
    name_guess = None if gex else from_name(own) or from_name(Path(fastq_dir).name)
    r2 = (fq.get("R2") or [None])[0]
    if r2 is None or cloud_only(r2):
        return dict(lib=name_guess or "GEX", frac={}, by="name")
    seqs = _reads(r2, n)
    km = _kmers(); frac = {}
    for lib, ks in km.items():
        hit = 0
        for s in seqs:
            if any(s[i:i + K] in ks for i in range(0, max(1, len(s) - K + 1), 3)): hit += 1
        frac[lib] = round(hit / max(1, len(seqs)), 3)
    best = max(frac, key=frac.get)
    lib = best if frac[best] >= 0.05 else "GEX"
    if lib == "GEX" and name_guess in ("TCR", "BCR", "VDJ"):
        # The reads found few human constant-region k-mers (mouse cells, a xenograft, or reads that rarely reach the
        # constant region), but the library is named as VDJ: trust the name.
        return dict(lib=name_guess if name_guess != "VDJ" else best, frac=frac, by="name")
    return dict(lib=lib, frac=frac, by="reads")
