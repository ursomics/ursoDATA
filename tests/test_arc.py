"""RNA and ATAC of the same nuclei (Cell Ranger ARC): reading, merging the peaks of samples, and the files."""
import gzip

import h5py
import numpy as np
import pandas as pd
import pytest
import scipy.sparse as sp

anndata = pytest.importorskip("anndata")
from ursodata.io import arc
from ursodata.io.cellranger import read_cellranger

GENES = ["CD3D", "LYZ", "MT-CO1"]


def run(d, peaks, frags, cells=("AAAC-1", "AAAG-1", "AAAT-1"), fragments=True, seed=0):
    """A small Cell Ranger ARC run. frags = (chrom, start, end, cell); the peak counts are its cut sites, as ARC counts them."""
    o = d / "outs"; o.mkdir(parents=True); rng = np.random.default_rng(seed); t = arc.peak_table(peaks)
    A = np.array([[sum((f[3] == c) * ((p.chrom == f[0]) * ((p.start <= f[1] < p.end) + (p.start <= f[2] < p.end))) for f in frags) for c in cells] for p in t.itertuples()])
    M = sp.csc_matrix(np.vstack([rng.integers(1, 9, (len(GENES), len(cells))), A])); s = lambda x: np.array(x, dtype="S")
    with h5py.File(o / "filtered_feature_bc_matrix.h5", "w") as f:
        m = f.create_group("matrix"); q = m.create_group("features"); m["barcodes"] = s(cells); m["data"], m["indices"], m["indptr"], m["shape"] = M.data, M.indices, M.indptr, M.shape
        q["id"] = s([f"ENSG{i}" for i in range(len(GENES))] + peaks); q["name"] = s(GENES + peaks); q["feature_type"] = s(["Gene Expression"] * len(GENES) + ["Peaks"] * len(peaks)); q["genome"] = s(["GRCh38"] * (len(GENES) + len(peaks)))
    pd.DataFrame(dict(barcode=cells, atac_fragments=10, atac_peak_region_fragments=[5, 6, 7], atac_TSS_fragments=[1, 2, 3])).to_csv(o / "per_barcode_metrics.csv", index=False)
    t.assign(gene=[f"G{i}" for i in range(len(t))], distance=0, peak_type="promoter").to_csv(o / "atac_peak_annotation.tsv", sep="\t", index=False)
    if fragments:
        with gzip.open(o / "atac_fragments.tsv.gz", "wt") as h: h.write("# id=x\n" + "".join("\t".join(map(str, f)) + "\t3\n" for f in frags))
    return d


F1 = [("chr1", 100, 180, "AAAC-1"), ("chr1", 150, 900, "AAAG-1"), ("chr1", 90, 200, "AAAC-1"), ("chr2", 20, 60, "AAAT-1"), ("chr1", 120, 160, "TTTT-1")]
F2 = [("chr1", 210, 240, "AAAC-1"), ("chr1", 500, 560, "AAAG-1"), ("chr3", 5, 9, "AAAT-1")]


def test_read(tmp_path):
    a = read_cellranger(run(tmp_path / "s1", ["chr1:100-200", "chr2:10-50"], F1), log=lambda m: None); o = a.obs
    assert a.var_names.tolist() == GENES and a.obsm["atac"].toarray().tolist() == [[2, 0], [1, 0], [0, 1]] and a.uns["atac_peaks"].index.tolist() == ["chr1-100-200", "chr2-10-50"]
    assert o["nCount_ATAC"].tolist() == [2, 1, 1] and o["percent.in_peaks"].tolist() == [50, 60, 70] and a.uns["atac_peaks"]["gene"].tolist() == ["G0", "G1"] and not [k for k in a.obsm if k.startswith("assay_")]
    assert arc.is_arc(tmp_path / "s1") and not arc.is_arc(tmp_path)


def test_fragments_give_the_same_counts(tmp_path):
    d = run(tmp_path / "s1", ["chr1:100-200", "chr2:10-50"], F1); a = read_cellranger(d, log=lambda m: None)
    for n in (2, 100): assert (arc.count_fragments(d / "outs" / "atac_fragments.tsv.gz", a.obs_names, a.uns["atac_peaks"], chunk=n) != a.obsm["atac"]).nnz == 0


def test_union():
    u = arc.union([arc.peak_table(["chr1:100-200", "chr2:10-50"]), arc.peak_table(["chr1:150-300", "chr1:300-400", "chr3:1-10"])])
    assert u.index.tolist() == ["chr1-100-300", "chr1-300-400", "chr2-10-50", "chr3-1-10"]


@pytest.mark.parametrize("fragments", [True, False])
def test_two_samples_to_files(tmp_path, fragments):
    from ursodata.build import build_objects
    from ursodata.config import Job
    from ursodata.export.seurat import stage_for_seurat
    from ursodata.report import Results, methods, plots
    run(tmp_path / "s1", ["chr1:100-200", "chr2:10-50"], F1, fragments=fragments); run(tmp_path / "s2", ["chr1:150-300", "chr3:1-10"], F2, fragments=fragments, seed=1)
    r = build_objects(Job(name="x", outdir=str(tmp_path / "out"), source="cellranger", reference="none", formats=["h5ad"], samples=[dict(sample_id=s, path=str(tmp_path / s)) for s in ("s1", "s2")]), log=lambda m: None)
    a = anndata.read_h5ad(r["h5ad"]); assert a.uns["atac_peaks"].index.tolist() == ["chr1-100-300", "chr2-10-50", "chr3-1-10"] and a.uns["atac_peaks"]["gene"].iloc[0] == "G0"
    X = a.obsm["atac"].toarray().tolist(); assert X[0][0] == (3 if fragments else 2) and X[3:] == [[2, 0, 0], [0, 0, 0], [0, 0, 2]]       # the cut at 200 is only in the merged peak
    assert any("don't compare samples peak by peak" in w for w in r["warnings"]) != fragments
    stage_for_seurat(a, tmp_path / "st", {}); assert len(pd.read_csv(tmp_path / "st" / "atac_peaks.csv")) == 3
    v = pd.read_csv(tmp_path / "st" / "var_meta.csv", dtype=str); assert set(v["mt"]) == {"TRUE", "FALSE"}                                       # R reads "True" as text
    R = Results(tmp_path / "out"); assert "ARC" in methods.methods(R)[0] and {"nCount_ATAC", "percent.in_peaks"} <= {f["args"].get("metric") for f in plots.standard_figures(R, log=lambda m: None)}


def test_with_and_without_atac(tmp_path):
    a = read_cellranger(run(tmp_path / "s1", ["chr1:100-200"], F1), log=lambda m: None); b = a.copy(); del b.obsm["atac"]; w = []
    assert not arc.combine({"a": a, "b": b}, w, lambda m: None) and "b: no ATAC" in w[0] and "atac" not in a.obsm and "nCount_ATAC" not in a.obs


def test_preview_counts_genes_only(tmp_path):
    from ursodata.peek import peek
    run(tmp_path / "s1", ["chr1:100-200", "chr2:10-50"], F1); assert peek([dict(sample_id="s1", path=str(tmp_path / "s1"))])["samples"]["s1"]["genes"] == 3
