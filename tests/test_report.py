import numpy as np, pandas as pd, pytest
anndata = pytest.importorskip("anndata"); pytest.importorskip("pptx"); pytest.importorskip("docx"); pytest.importorskip("matplotlib")
import json
from scipy import sparse


def _run(tmp_path):
    rng = np.random.default_rng(0); n, g = 120, 50
    X = sparse.csr_matrix(rng.poisson(1.0, (n, g)).astype("float32"))
    obs = pd.DataFrame({"sample_id": ["A"] * 60 + ["B"] * 60, "condition": ["x"] * 60 + ["y"] * 60,
                        "nCount_RNA": np.asarray(X.sum(1)).ravel(), "nFeature_RNA": (X > 0).sum(1).A1, "percent.mt": rng.uniform(0, 10, n)},
                       index=[f"c{i}" for i in range(n)])
    a = anndata.AnnData(X, obs=obs, var=pd.DataFrame({"gene_name": [f"G{i}" for i in range(g)]}, index=[f"G{i}" for i in range(g)]))
    a.write_h5ad(tmp_path / "t.h5ad")
    (tmp_path / "job.json").write_text(json.dumps(dict(name="t", assay="singlecell", source="fastq", backend="starsolo", reference="human",
                                                        fastqc=True, formats=["h5ad"], samples=[{"sample_id": "A", "chemistry": "SC3Pv3"}])))
    (tmp_path / "run_summary.json").write_text(json.dumps(dict(name="t", n_cells=n, n_genes=g, samples=["A", "B"], outputs={"h5ad": str(tmp_path / "t.h5ad")})))
    return tmp_path


def test_figures_and_reports(tmp_path):
    from ursodata.report import Results, plots, build_pptx, build_docx, methods
    r = Results(_run(tmp_path))
    assert "qc_violin" in plots.available(r) and "reads" not in plots.available(r)
    made = plots.standard_figures(r, dict(fmt=["png", "svg"], dpi=80), log=lambda *a: None)
    assert len(made) >= 6 and all((tmp_path / "figures" / f"{m['id']}.svg").exists() for m in made)
    assert len(plots.figures(r)) == len(made)
    p1 = build_pptx(r, [m["id"] for m in made], log=lambda *a: None); p2 = build_docx(r, [m["id"] for m in made], log=lambda *a: None)
    assert p1.exists() and p2.exists() and (tmp_path / "report" / "references.ris").exists()
    text, refs = methods.methods(r)
    assert "STARsolo" in text and any("bts635" in x for x in refs) and "SC3Pv3" in text


def test_parse_reader(tmp_path):
    import scipy.io as sio
    from ursodata.io.parse import read_parse, scan_parse
    from ursodata import metadata as M
    rng = np.random.default_rng(0)
    for s in ("ctrl", "trt"):
        d = tmp_path / s / "DGE_filtered"; d.mkdir(parents=True)
        X = sparse.random(20, 10, density=0.3, random_state=rng, format="csr")
        sio.mmwrite(str(d / "count_matrix.mtx"), X)
        pd.DataFrame({"gene_id": [f"E{i}" for i in range(10)], "gene_name": [f"G{i}" for i in range(10)], "genome": "hg38"}).to_csv(d / "all_genes.csv", index=False)
        pd.DataFrame({"bc_wells": [f"01_{i:02d}_05" for i in range(20)], "sample": s, "bc1_well": "01"}).to_csv(d / "cell_metadata.csv", index=False)
    assert [r["sample_id"] for r in scan_parse(tmp_path)] == ["ctrl", "trt"]
    a = read_parse(tmp_path / "ctrl")
    assert a.shape == (20, 10) and a.obs_names[0] == "01_00_05" and a.obs["parse_bc1_well"].iloc[0] == "01"
    df = M.scan_folder("singlecell_processed", tmp_path)
    assert M.input_type("singlecell_processed", df.to_dict("records")[0]) == "Parse"


def test_libtype_names():
    from ursodata.libtype import from_name
    assert from_name("PBMC_vdj_t") == "TCR" and from_name("s1_BCR") == "BCR" and from_name("A_rep1") is None


def test_package_report(tmp_path):
    from ursodata.report import Results, session
    res = Results(_run(tmp_path))
    info = session.collect(res, only_used=True)
    names = {x["name"] for x in info["python"]}
    assert {"anndata", "numpy"} <= names and "PySide6" not in names
    out = session.build(res, "pdf", log=lambda m: None)
    from pathlib import Path
    assert out.endswith("_packages.pdf") and Path(out).exists()
    assert {x["name"] for x in info["tools"]} == {"STAR", "FastQC", "MultiQC"}
    assert len(session.collect(res, only_used=False)["python"]) == len(session.PY_PACKAGES)
