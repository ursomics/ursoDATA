import json, os, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest, anndata as ad
sys.path.insert(0, os.path.dirname(__file__))
import synth
from ursodata.io import read_cellranger, read_starsolo, read_kb, read_alevin_fry, read_spatial, read_bulk
from ursodata import annotate as A, metadata as M
from ursodata.config import Job
from ursodata.build import build_objects


def test_cellranger_folder_h5_and_adt(tmp_path):
    synth.cellranger_dir(tmp_path / "s1", h5=True, adt=True)
    a = read_cellranger(tmp_path / "s1")  # folder preferred
    assert a.shape == (60, 300) and "assay_Antibody_Capture" in a.obsm
    b = read_cellranger(tmp_path / "s1" / "filtered_feature_bc_matrix.h5")
    assert b.shape == (60, 300) and (a.X != b.X).nnz == 0


def test_starsolo_layers(tmp_path):
    p = synth.starsolo_dir(tmp_path)
    a = read_starsolo(p)
    assert set(k for k in a.layers if k is not None) == {"spliced", "unspliced", "ambiguous"} and a.shape == (50, 300)


@pytest.mark.parametrize("wf,lay", [("nac", {"spliced", "unspliced", "ambiguous"}), ("lamanno", {"spliced", "unspliced"}), ("standard", set())])
def test_kb(tmp_path, wf, lay):
    synth.kb_dir(tmp_path, workflow=wf)
    a = read_kb(tmp_path)
    assert a.shape == (40, 300) and set(k for k in a.layers if k is not None) == lay


def test_alevin_usa(tmp_path):
    synth.alevin_dir(tmp_path, usa=True)
    a = read_alevin_fry(tmp_path)
    assert a.shape == (45, 300) and set(k for k in a.layers if k is not None) == {"spliced", "unspliced", "ambiguous"}
    tot = a.layers["spliced"] + a.layers["unspliced"] + a.layers["ambiguous"]
    assert (a.X != tot).nnz == 0
    synth.alevin_dir(tmp_path / "plain", usa=False)
    assert not [k for k in read_alevin_fry(tmp_path / "plain").layers if k is not None]


@pytest.mark.parametrize("hd", [False, True])
def test_spatial(tmp_path, hd):
    synth.visium_dir(tmp_path, hd=hd)
    a = read_spatial(tmp_path, 8 if hd else None, "S1")
    assert a.obsm["spatial"].shape == (30, 2) and "S1" in a.uns["spatial"] and "hires" in a.uns["spatial"]["S1"]["images"]


def test_gene_annotation(tmp_path):
    synth.kb_dir(tmp_path)
    a = read_kb(tmp_path)
    g = synth.gtf_file(tmp_path / "g.gtf")
    A.annotate_genes(a, g)
    assert "MT-CO1" in a.var_names and a.var["mt"].sum() == 2 and a.var["ribo"].sum() == 2
    A.add_qc_metrics(a)
    assert "percent.mt" in a.obs and a.var.loc["MT-CO1", "gene_ids"].startswith("ENSG")


def test_metadata_validation_and_roundtrip(tmp_path):
    df = M.blank("singlecell_fastq", 3)
    df.loc[1, "sample_id"] = "sample1"       # duplicate
    df.loc[2, "sample_id"] = "bad id"        # space
    df.loc[0, "fastq_dir"] = ""              # required
    iss = M.validate(df, "singlecell_fastq")
    msgs = " | ".join(i["message"] for i in iss)
    assert "Duplicate" in msgs and "no spaces" in msgs and "required" in msgs
    good = M.blank("singlecell_processed", 2); good["path"] = "x"
    assert not [i for i in M.validate(good, "singlecell_processed") if i["level"] == "error"]
    for ext in ("csv", "tsv", "xlsx"):
        p = M.write_sheet(good, tmp_path / f"m.{ext}")
        assert M.read_sheet(p).shape == good.shape


def test_bulk_readers(tmp_path):
    files = {}
    for s in ("a", "b"):
        f = tmp_path / f"{s}.tab"
        rows = ["N_unmapped\t5\t5\t5", "N_multimapping\t1\t1\t1"] + [f"G{i}\t{i}\t{i+1}\t{i+2}" for i in range(5)]
        f.write_text("\n".join(rows)); files[s] = f
    a = read_bulk("star", files, strand="forward")
    assert a.shape == (2, 5) and a.X[0, 1] == 2
    q = tmp_path / "quant.sf"; q.write_text("Name\tLength\tEffectiveLength\tTPM\tNumReads\nT1\t10\t5\t100\t10\nT2\t10\t5\t50\t5\nT3\t1\t1\t1\t1\n")
    t2g = pd.DataFrame({"transcript_id": ["T1", "T2", "T3"], "gene_id": ["g1", "g1", "g2"]})
    s = read_bulk("salmon", {"x": q}, tx2gene=t2g)
    assert s.shape == (1, 2) and s[:, "g1"].X[0, 0] == 15 and s.layers["tpm"][0, 0] == 150


def test_build_multi_sample_h5ad(tmp_path):
    for i in (1, 2):
        synth.cellranger_dir(tmp_path / f"s{i}", nc=40 + 10 * i, seed=i)
    gtf = synth.gtf_file(tmp_path / "g.gtf")
    sheet = M.blank("singlecell_processed", 2)
    sheet["path"] = [str(tmp_path / "s1"), str(tmp_path / "s2")]
    sheet["condition"] = ["ctrl", "trt"]
    job = Job(name="t", outdir=str(tmp_path / "out"), source="cellranger", samples=sheet.to_dict("records"), gtf=str(gtf),
              reference="none", formats=["h5ad"])
    r = build_objects(job, log=lambda m: None)
    a = ad.read_h5ad(r["h5ad"])
    assert a.n_obs == 50 + 60 and set(a.obs["condition"]) == {"ctrl", "trt"} and a.obs_names[0].startswith("sample1_")
    assert "percent.mt" in a.obs and "gene_name" in a.var


def test_xenium_reader(tmp_path):
    from ursodata.io import read_xenium
    for pq in (True, False):
        d = synth.xenium_dir(tmp_path / f"x{pq}", parquet=pq)
        a = read_xenium(d)
        assert a.shape == (50, 300) and a.obsm["spatial"].shape == (50, 2)
        assert {"assay_Negative_Control_Probe", "assay_Negative_Control_Codeword", "assay_Unassigned_Codeword"} <= set(a.obsm.keys())
        assert "cell_area" in a.obs and a.uns["source"]["type"] == "xenium" and a.uns["source"]["pixel_size_um"] == 0.2125


def test_cosmx_reader(tmp_path):
    from ursodata.io import read_cosmx
    d = synth.cosmx_dir(tmp_path / "c")
    a = read_cosmx(d)
    assert a.shape == (50, 41) and "assay_NegProbes" in a.obsm and "assay_SystemControl" in a.obsm
    assert a.obsm["spatial"].shape == (50, 2) and set(a.obs["fov"]) == {"1", "2"} and a.obs_names[0] == "1_1" and "Mean_DAPI" in a.obs
    assert read_cosmx(d / "Run_exprMat_file.csv.gz").shape == a.shape


def test_scan_imaging(tmp_path):
    synth.xenium_dir(tmp_path / "X1"); synth.cosmx_dir(tmp_path / "C1")
    df = M.scan_folder("spatial", tmp_path)
    assert {"X1", "C1"} == set(df["sample_id"])


def test_chemistry_when_its_list_is_missing(tmp_path):
    """Reads that fit none of the lists on this computer can still be the chemistry whose list is not here yet."""
    import gzip
    from ursodata import chemistry as CH
    r = np.random.default_rng(1); seq = lambda n: "".join(r.choice(list("ACGT"), n)); wl = tmp_path / "wl"; wl.mkdir(); mine = [seq(16) for _ in range(200)]
    with gzip.open(tmp_path / "s_S1_L001_R1_001.fastq.gz", "wt") as f, gzip.open(tmp_path / "s_S1_L001_R2_001.fastq.gz", "wt") as g:
        for i in range(2000): f.write(f"@{i}\n{mine[i % 200]}{seq(12)}\n+\n{'I' * 28}\n"); g.write(f"@{i}\n{seq(60)}\n+\n{'I' * 60}\n")
    (wl / "3M-february-2018.txt").write_text("\n".join(seq(16) for _ in range(500)) + "\n"); real = CH.find_whitelist
    CH.find_whitelist = lambda n, d=None: (wl / n) if (wl / n).exists() else None
    try:
        a = CH.detect(tmp_path, "s"); assert a["chem"] == "SC3Pv4" and not a["sure"] and a["note"].startswith("not 10x 3' v3") and "is this 10x" not in a["note"]
        (wl / "3M-3pgex-may-2023.txt").write_text("\n".join(mine) + "\n"); b = CH.detect(tmp_path, "s"); assert b["chem"] == "SC3Pv4" and b["sure"]
        wl = tmp_path / "wl2"; wl.mkdir()
        for n in ("3M-february-2018.txt", "3M-3pgex-may-2023.txt", "3M-5pgex-jan-2023.txt"): (wl / n).write_text("\n".join(seq(16) for _ in range(300)) + "\n")
        assert "is this 10x data" in CH.detect(tmp_path, "s")["note"]
    finally: CH.find_whitelist = real
