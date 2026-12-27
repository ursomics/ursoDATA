"""The demo data that comes with the app: 800 blood cells in four samples, written as Cell Ranger output folders.

Cells taken from two 10x Genomics datasets (1k and 5k PBMCs from healthy donors, v3 chemistry), licensed CC BY 4.0."""
from __future__ import annotations
import os
from pathlib import Path

FILE = Path(__file__).resolve().parent / "data" / "demo_pbmc.npz"
SAMPLES = [("A_rep1", "groupA", "donor1", "1"), ("A_rep2", "groupA", "donor1", "2"), ("B_rep1", "groupB", "donor2", "1"), ("B_rep2", "groupB", "donor2", "2")]
SOURCE = "Demo data from 10x Genomics (1k and 5k PBMCs from healthy donors, v3 chemistry), CC BY 4.0."


def folder():
    return Path(os.environ.get("URSO_HOME") or Path.home() / ".ursodata") / "demo_pbmc"


def unpack(dest=None):
    """Write the four sample folders (once) and return the folder that holds them."""
    import h5py, numpy as np
    d = Path(dest) if dest else folder(); z = None
    for i, (name, *_ ) in enumerate(SAMPLES):
        f = d / name / "outs" / "filtered_feature_bc_matrix.h5"
        if f.exists(): continue
        if z is None: z = {k: v for k, v in np.load(FILE).items()}
        f.parent.mkdir(parents=True, exist_ok=True); c0, c1 = z["cells"][i], z["cells"][i + 1]; ptr = np.cumsum(np.r_[0, z["nnz"]]); a, b = ptr[c0], ptr[c1]
        gaps = z["gaps"][a:b].astype(np.int64); start = ptr[c0:c1] - a; run = np.cumsum(gaps); base = np.repeat(run[start] - gaps[start], np.diff(ptr[c0:c1 + 1]))
        tmp = f.with_suffix(".part")
        with h5py.File(tmp, "w") as h:
            g = h.create_group("matrix"); kw = dict(compression="gzip"); n = len(z["ids"])
            g.create_dataset("data", data=z["data"][a:b].astype("int32"), **kw); g.create_dataset("indices", data=run - base, **kw)
            g.create_dataset("indptr", data=ptr[c0:c1 + 1] - a, **kw); g.create_dataset("shape", data=np.array([n, c1 - c0], "int32"))
            g.create_dataset("barcodes", data=z["barcodes"][c0:c1], **kw); t = g.create_group("features")
            t.create_dataset("id", data=z["ids"], **kw); t.create_dataset("name", data=z["names"], **kw)
            t.create_dataset("feature_type", data=np.full(n, b"Gene Expression"), **kw); t.create_dataset("genome", data=np.full(n, b"GRCh38"), **kw); t.create_dataset("_all_tag_keys", data=np.array([b"genome"]))
        tmp.replace(f)
    (d / "README.txt").write_text(SOURCE + "\n"); return d
