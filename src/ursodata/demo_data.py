"""Synthetic example outputs (CellRanger, STARsolo, kb, alevin-fry, Space Ranger, GTF) used by tests and `ursodata demo`."""
import gzip, json
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp, scipy.io as sio, h5py

GENES = [f"ENSG{100000+i:011d}" for i in range(300)]
NAMES = ["MT-CO1", "MT-ND1", "RPS6", "RPL3", "HBB"] + [f"GENE{i}" for i in range(295)]


def bcs(n, seed=0):
    r = np.random.default_rng(seed)
    return ["".join(r.choice(list("ACGT"), 16)) + "-1" for _ in range(n)]


def counts(nc, ng=300, seed=0):
    r = np.random.default_rng(seed)
    return sp.csr_matrix(r.poisson(0.8, (ng, nc)).astype(np.int32))  # genes x cells


def write_gz(path, text):
    with gzip.open(path, "wt") as f:
        f.write(text)


def cellranger_dir(d: Path, nc=60, seed=0, h5=False, adt=False):
    d.mkdir(parents=True, exist_ok=True)
    X = counts(nc, seed=seed); b = bcs(nc, seed)
    ng = len(GENES)
    ft = [(GENES[i], NAMES[i], "Gene Expression") for i in range(ng)]
    if adt:
        ft += [("CD3", "CD3", "Antibody Capture"), ("CD19", "CD19", "Antibody Capture")]
        X = sp.vstack([X, sp.csr_matrix(np.random.default_rng(1).poisson(3, (2, nc)))]).tocsr()
    mf = d / "filtered_feature_bc_matrix"; mf.mkdir(exist_ok=True)
    import io
    buf = io.BytesIO(); sio.mmwrite(buf, sp.coo_matrix(X)); write_gz(mf / "matrix.mtx.gz", buf.getvalue().decode())
    write_gz(mf / "barcodes.tsv.gz", "\n".join(b) + "\n")
    write_gz(mf / "features.tsv.gz", "\n".join("\t".join(x) for x in ft) + "\n")
    if h5:
        with h5py.File(d / "filtered_feature_bc_matrix.h5", "w") as f:
            g = f.create_group("matrix"); C = sp.csc_matrix(X)
            g["data"] = C.data; g["indices"] = C.indices; g["indptr"] = C.indptr; g["shape"] = np.array(C.shape)
            g["barcodes"] = np.array(b, dtype="S"); fg = g.create_group("features")
            fg["id"] = np.array([x[0] for x in ft], dtype="S"); fg["name"] = np.array([x[1] for x in ft], dtype="S")
            fg["feature_type"] = np.array([x[2] for x in ft], dtype="S"); fg["genome"] = np.array(["GRCh38"] * len(ft), dtype="S")
    return d


def starsolo_dir(d: Path, nc=50, seed=2):
    for sub in ("Gene/filtered", "Velocyto/filtered"):
        (d / "Solo.out" / sub).mkdir(parents=True, exist_ok=True)
    b = bcs(nc, seed)[:nc]
    for sub, nm in (("Gene/filtered", ["matrix"]), ("Velocyto/filtered", ["spliced", "unspliced", "ambiguous"])):
        for k, n in enumerate(nm):
            sio.mmwrite(str(d / "Solo.out" / sub / f"{n}.mtx"), sp.coo_matrix(counts(nc, seed=seed + k)))
        (d / "Solo.out" / sub / "barcodes.tsv").write_text("\n".join(b) + "\n")
        (d / "Solo.out" / sub / "features.tsv").write_text("".join(f"{GENES[i]}\t{NAMES[i]}\tGene Expression\n" for i in range(300)))
    return d / "Solo.out"


def kb_dir(d: Path, nc=40, seed=3, workflow="nac"):
    c = d / "counts_filtered"; c.mkdir(parents=True, exist_ok=True)
    b = bcs(nc, seed)
    tags = {"nac": ["mature", "nascent", "ambiguous"], "lamanno": ["spliced", "unspliced"], "standard": [None]}[workflow]
    for k, t in enumerate(tags):
        fn = "cells_x_genes.mtx" if t is None else (f"cells_x_genes.{t}.mtx" if workflow == "nac" else f"{t}.mtx")
        sio.mmwrite(str(c / fn), sp.coo_matrix(counts(nc, seed=seed + k).T))
    pre = "cells_x_genes"
    (c / f"{pre}.barcodes.txt").write_text("\n".join(b) + "\n")
    (c / f"{pre}.genes.txt").write_text("\n".join(GENES) + "\n")
    return d


def alevin_dir(d: Path, nc=45, seed=4, usa=True):
    a = d / "af_quant" / "alevin"; a.mkdir(parents=True, exist_ok=True)
    M = sp.hstack([counts(nc, seed=seed + k).T for k in range(3 if usa else 1)])
    sio.mmwrite(str(a / "quants_mat.mtx"), sp.coo_matrix(M))
    (a / "quants_mat_rows.txt").write_text("\n".join(bcs(nc, seed)) + "\n")
    (a / "quants_mat_cols.txt").write_text("\n".join(GENES * (3 if usa else 1)) + "\n")
    return d


def visium_dir(d: Path, nc=30, seed=5, hd=False):
    outs = d / "outs"
    base = outs / "binned_outputs" / "square_008um" if hd else outs
    sd = base / "spatial"; sd.mkdir(parents=True, exist_ok=True)
    b = bcs(nc, seed); X = counts(nc, seed=seed)
    with h5py.File(base / "filtered_feature_bc_matrix.h5", "w") as f:
        g = f.create_group("matrix"); C = sp.csc_matrix(X)
        g["data"] = C.data; g["indices"] = C.indices; g["indptr"] = C.indptr; g["shape"] = np.array(C.shape)
        g["barcodes"] = np.array(b, dtype="S"); fg = g.create_group("features")
        fg["id"] = np.array(GENES, dtype="S"); fg["name"] = np.array(NAMES, dtype="S")
        fg["feature_type"] = np.array(["Gene Expression"] * 300, dtype="S"); fg["genome"] = np.array(["GRCh38"] * 300, dtype="S")
    r = np.random.default_rng(seed)
    df = pd.DataFrame({"barcode": b, "in_tissue": 1, "array_row": r.integers(0, 50, nc), "array_col": r.integers(0, 50, nc),
                       "pxl_row_in_fullres": r.integers(0, 2000, nc), "pxl_col_in_fullres": r.integers(0, 2000, nc)})
    if hd:
        df.to_parquet(sd / "tissue_positions.parquet", index=False)
    else:
        df.to_csv(sd / "tissue_positions.csv", index=False)
    json.dump({"spot_diameter_fullres": 90.0, "tissue_hires_scalef": 0.1, "tissue_lowres_scalef": 0.03, "fiducial_diameter_fullres": 150.0}, open(sd / "scalefactors_json.json", "w"))
    from PIL import Image
    Image.fromarray((r.random((60, 60, 3)) * 255).astype("uint8")).save(sd / "tissue_lowres_image.png")
    Image.fromarray((r.random((200, 200, 3)) * 255).astype("uint8")).save(sd / "tissue_hires_image.png")
    return d


def gtf_file(path: Path):
    lines = []
    for i, g in enumerate(GENES):
        chrom = "chrM" if NAMES[i].startswith("MT-") else "chr1"
        s = 1000 + i * 2000
        lines.append(f'{chrom}\tHAVANA\tgene\t{s}\t{s+1500}\t.\t+\t.\tgene_id "{g}.5"; gene_type "protein_coding"; gene_name "{NAMES[i]}";')
        lines.append(f'{chrom}\tHAVANA\ttranscript\t{s}\t{s+1500}\t.\t+\t.\tgene_id "{g}.5"; transcript_id "ENST{i:011d}.1"; gene_name "{NAMES[i]}";')
    path.write_text("\n".join(lines) + "\n")
    return path


def xenium_dir(d: Path, nc=50, seed=7, parquet=True):
    d.mkdir(parents=True, exist_ok=True)
    r = np.random.default_rng(seed)
    ids = [f"cell{seed}_{i}-1" for i in range(nc)]
    ng = 300
    X = counts(nc, ng, seed=seed)
    ft = [(GENES[i], NAMES[i], "Gene Expression") for i in range(ng)] + [("NegControlProbe_1", "NegControlProbe_1", "Negative Control Probe"),
          ("NegControlCodeword_1", "NegControlCodeword_1", "Negative Control Codeword"), ("UnassignedCodeword_1", "UnassignedCodeword_1", "Unassigned Codeword")]
    X = sp.vstack([X, sp.csr_matrix(r.poisson(0.1, (3, nc)))]).tocsr()
    with h5py.File(d / "cell_feature_matrix.h5", "w") as f:
        g = f.create_group("matrix"); C = sp.csc_matrix(X)
        g["data"] = C.data; g["indices"] = C.indices; g["indptr"] = C.indptr; g["shape"] = np.array(C.shape)
        g["barcodes"] = np.array(ids, dtype="S"); fg = g.create_group("features")
        fg["id"] = np.array([x[0] for x in ft], dtype="S"); fg["name"] = np.array([x[1] for x in ft], dtype="S")
        fg["feature_type"] = np.array([x[2] for x in ft], dtype="S"); fg["genome"] = np.array(["Unknown"] * len(ft), dtype="S")
    df = pd.DataFrame({"cell_id": ids, "x_centroid": r.random(nc) * 1000, "y_centroid": r.random(nc) * 1000, "transcript_counts": 100,
                       "control_probe_counts": 0, "total_counts": 100, "cell_area": r.random(nc) * 80 + 20, "nucleus_area": r.random(nc) * 20 + 5})
    if parquet:
        df.to_parquet(d / "cells.parquet", index=False)
    else:
        df.to_csv(d / "cells.csv.gz", index=False)
    (d / "experiment.xenium").write_text(json.dumps({"pixel_size": 0.2125, "panel_name": "demo"}))
    return d


def cosmx_dir(d: Path, nfov=2, ncell=25, seed=8):
    d.mkdir(parents=True, exist_ok=True)
    r = np.random.default_rng(seed)
    rows, meta = [], []
    genes = [f"GENE{i}" for i in range(40)] + ["MT-CO1"] + [f"NegPrb{i}" for i in range(1, 4)] + ["SystemControl1"]
    for f in range(1, nfov + 1):
        for c in range(1, ncell + 1):
            rows.append([f, c] + list(r.poisson(1.0, len(genes))))
            meta.append([f, c, r.integers(100, 900), r.random() * 5000, r.random() * 5000, r.random() * 2000, r.random() * 2000, r.random() * 100])
    pd.DataFrame(rows, columns=["fov", "cell_ID"] + genes).to_csv(d / "Run_exprMat_file.csv.gz", index=False)
    pd.DataFrame(meta, columns=["fov", "cell_ID", "Area", "CenterX_global_px", "CenterY_global_px", "CenterX_local_px", "CenterY_local_px", "Mean.DAPI"]).to_csv(d / "Run_metadata_file.csv.gz", index=False)
    return d
