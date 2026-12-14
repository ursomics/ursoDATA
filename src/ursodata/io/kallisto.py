"""kb-python (kallisto | bustools) output. Workflows: standard, nac (mature/nascent/ambiguous), lamanno (spliced/unspliced)."""
from __future__ import annotations
from pathlib import Path
import pandas as pd
import anndata as ad
from .common import read_mtx, read_lines, build_adata


def _first(d: Path, patterns):
    for pat in patterns:
        hits = sorted(d.glob(pat))
        if hits:
            return hits[0]
    return None


def read_kb(path, which: str = "filtered") -> ad.AnnData:
    """path = kb count output dir. which = 'filtered' (counts_filtered) or 'unfiltered'."""
    p = Path(path).expanduser()
    cand = [p / f"counts_{which}", p / "counts_unfiltered", p / "counts_filtered", p]
    d = next((c for c in cand if c.exists() and list(c.glob("*.mtx"))), None)
    if d is None:
        raise FileNotFoundError(f"No kb count matrices under {p} (looked for counts_{which}/*.mtx)")
    stem = None
    mats = {}
    for f in sorted(d.glob("*.mtx")):
        # names: cells_x_genes.mtx | cells_x_genes.mature.mtx | spliced.mtx ...
        n = f.name[:-4]
        tag = "total" if n == "cells_x_genes" else n.split(".")[-1]
        if n.startswith("cells_x_genes"):
            stem = "cells_x_genes"
        mats[tag] = f
    stem = stem or "cells_x_genes"
    # barcodes & genes
    bc = _first(d, ["*.barcodes.txt", "barcodes.txt"])
    gn = _first(d, ["*.genes.txt", "genes.txt"])
    gnames = _first(d, ["*.genes.names.txt", "genes.names.txt"])
    if bc is None or gn is None:
        raise FileNotFoundError(f"barcodes/genes txt missing in {d}")
    barcodes = read_lines(bc)
    ids = read_lines(gn)
    names = read_lines(gnames) if gnames else None

    # decide main matrix + layers
    layer_map = {}
    main = None
    if "total" in mats:
        main = read_mtx(mats["total"])
    if "mature" in mats or "nascent" in mats:  # nac workflow
        for src, dst in (("mature", "spliced"), ("nascent", "unspliced"), ("ambiguous", "ambiguous")):
            if src in mats:
                layer_map[dst] = read_mtx(mats[src])
    if "spliced" in mats or "unspliced" in mats:  # lamanno workflow
        for t in ("spliced", "unspliced", "ambiguous"):
            if t in mats:
                layer_map[t] = read_mtx(mats[t])
    if main is None:
        if "spliced" in layer_map and "unspliced" in layer_map:
            main = layer_map["spliced"] + layer_map["unspliced"]
            if "ambiguous" in layer_map:
                main = main + layer_map["ambiguous"]
        else:
            main = next(iter(layer_map.values())) if layer_map else None
    if main is None:
        raise FileNotFoundError(f"No count matrix recognised in {d}")
    a = build_adata(main, barcodes, ids, names)
    for k, M in layer_map.items():
        a.layers[k] = M.astype("float32")
    a.uns["source"] = {"type": "kallisto_bustools", "path": str(d), "layers": sorted(layer_map)}
    return a
