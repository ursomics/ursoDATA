"""BCR and TCR: Cell Ranger and TRUST4 results, clone names, FASTQ libraries and the figures."""
import gzip
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

anndata = pytest.importorskip("anndata")
from ursodata import metadata as M
from ursodata.io.vdj import attach_vdj, fill_missing, read_vdj

HEAD = "barcode,is_cell,contig_id,high_confidence,length,chain,v_gene,d_gene,j_gene,c_gene,full_length,productive,cdr3,cdr3_nt,reads,umis,raw_clonotype_id,raw_consensus_id"


def contig(bc, chain, cdr3, clone, c="", umis=5, ok="True"):
    return f"{bc},True,{bc}_{chain},True,500,{chain},{chain}V1,None,{chain}J2,{c or chain + 'C'},True,{ok},{cdr3},{'ACT' * len(cdr3)},100,{umis},{clone},x"


def cells(n=6, sfx="-1"):
    a = anndata.AnnData(np.ones((n, 3), "float32")); a.obs_names = [f"{'ACGT' * 3}{'ACGT'[i // 4]}{'ACGT'[i % 4]}AA{sfx}" for i in range(n)]; return a


def cellranger(d, a):
    b = list(a.obs_names); d.mkdir(parents=True, exist_ok=True)
    rows = [contig(b[0], "TRA", "CAF", "clonotype1"), contig(b[0], "TRB", "CASF", "clonotype1"), contig(b[1], "TRB", "CASF", "clonotype1"), contig(b[2], "TRB", "CTTF", "clonotype2"), contig(b[3], "TRB", "CXXF", "clonotype3", ok="False")]
    (d / "filtered_contig_annotations.csv").write_text("\n".join([HEAD] + rows)); return d


def test_cellranger_clones(tmp_path):
    a = cells(); attach_vdj(a, cellranger(tmp_path / "vdj_t", a), "tcr", log=lambda m: None, sample="s1"); o = a.obs
    assert o["tcr_clonotype"].tolist() == ["s1_clonotype1", "s1_clonotype1", "s1_clonotype2", "", "", ""] and o["tcr_clone_size"].tolist() == [2, 2, 1, 0, 0, 0]
    assert o["tcr_chains"].iloc[0] == "TRA;TRB" and o["tcr_j_genes"].iloc[0] == "TRAJ2;TRBJ2" and o["tcr_cdr3_nt"].iloc[2] == "ACT" * 4
    assert o["has_tcr"].sum() == 3


def test_barcodes_without_suffix(tmp_path):
    d = cellranger(tmp_path / "vdj_t", cells()); a = cells(sfx=""); assert attach_vdj(a, d, "tcr", log=lambda m: None) == 3


def test_antibody_class(tmp_path):
    a = cells(); b = list(a.obs_names); d = tmp_path / "vdj_b"; d.mkdir()
    (d / "filtered_contig_annotations.csv").write_text("\n".join([HEAD, contig(b[0], "IGH", "CARW", "clonotype1", "IGHG1"), contig(b[0], "IGK", "CQQF", "clonotype1"), contig(b[1], "IGK", "CQQF", "clonotype2")]))
    attach_vdj(a, d, "bcr", log=lambda m: None, sample="s"); assert a.obs["bcr_isotype"].tolist() == ["IGHG1", "", "", "", "", ""]


def trust4(f, a):
    ch = lambda loc, aa, nt, umi, c="*": f"{loc}V1*01,*,{loc}J2*01,{c},{nt},{aa},{umi}.00,id,100.00,1"
    b = [x[:-2] for x in a.obs_names]; z = "TGTGCC"
    rows = [(b[0], "abT", ch("TRB", "CA", z, 9, "TRBC1"), ch("TRA", "CV", z + "A", 4, "TRAC")), (b[1], "abT", ch("TRB", "CA", z, 3, "TRBC1"), "*"),
            (b[2], "abT", ch("TRB", "CS", z + "CCC", 5, "TRBC1"), "*"), (b[3], "abT", ch("TRB", "CS", z + "CCC", 1, "TRBC1"), "*")]
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text("#barcode\tcell_type\tchain1\tchain2\tsecondary_chain1\tsecondary_chain2\n" + "".join("\t".join(r) + "\t*\t*\n" for r in rows)); return f


def test_trust4_clones(tmp_path):
    a = cells(); f = trust4(tmp_path / "tcr_barcode_report.tsv", a); t = read_vdj(f, "tcr", "s1"); assert len(t) == 3      # the cell with one UMI is left out
    attach_vdj(a, f, "tcr", log=lambda m: None, sample="s1"); o = a.obs
    assert o["tcr_clonotype"].iloc[0] == o["tcr_clonotype"].iloc[1] != o["tcr_clonotype"].iloc[2] and o["tcr_clone_size"].tolist()[:3] == [2, 2, 1]


def test_samples_without_receptors(tmp_path):
    a, b = cells(), cells(); attach_vdj(a, cellranger(tmp_path / "v", a), "tcr", log=lambda m: None, sample="a"); b.obs_names = [x + "b" for x in b.obs_names]
    c = anndata.concat([a, b], join="outer"); fill_missing(c); o = c.obs
    assert o["has_tcr"].dtype == bool and o["has_tcr"].sum() == 3 and o["tcr_clone_size"].dtype.kind == "i" and (o["tcr_clonotype"].iloc[6:] == "").all()
    c.write_h5ad(tmp_path / "x.h5ad")


# ---------------------------------------------------------------- FASTQ
def fastq(d, name, n=60, r1=26):
    d.mkdir(parents=True, exist_ok=True); rng = np.random.default_rng(1)
    for r, k in (("R1", r1), ("R2", 90)):
        with gzip.open(d / f"{name}_S1_L001_{r}_001.fastq.gz", "wt") as h:
            for i in range(n): h.write(f"@r{i}\n{''.join(rng.choice(list('ACGT'), k))}\n+\n{'I' * k}\n")


def test_fastq_libraries_find_their_sample(tmp_path):
    for x in ("p1", "p1_BCR", "p1_TCR", "p2_GEX", "p2_TCR"): fastq(tmp_path, x)
    rows = M.scan_folder("singlecell_fastq", str(tmp_path)).to_dict("records"); gex, vdj = M.split_vdj_fastq(rows)
    assert sorted(r["sample_id"] for r in gex) == ["p1", "p2_GEX"]
    assert {(v["name"], v["chain"], Path(v["match_path"]).name) for v in vdj} == {("p1_BCR", "BCR", "p1"), ("p1_TCR", "TCR", "p1"), ("p2_TCR", "TCR", "p2_GEX")}
    from ursodata.pipelines.fastq import find_fastqs
    assert all("_BCR" not in Path(f).name and "_TCR" not in Path(f).name for fs in find_fastqs(tmp_path, "p1").values() for f in fs)


def test_gene_expression_in_a_vdj_folder(tmp_path):
    from ursodata.libtype import detect
    d = tmp_path / "VDJ data"; fastq(d, "p1_GEX"); fastq(d, "p1_BCR"); assert detect(d, "p1_GEX")["lib"] == "GEX" and detect(d, "p1_BCR")["lib"] == "BCR"


def test_match_10x_names():
    assert M.match_vdj("pbmc_t", ["/x/pbmc2", "/x/pbmc_5gex"]) == "/x/pbmc_5gex" and M.match_vdj("other_t", ["/x/pbmc"]) == ""


def test_trust4_command(tmp_path):
    from ursodata.config import Job
    from ursodata.pipelines import vdj as V
    fastq(tmp_path / "my reads", "p1_TCR"); said = []
    V.run_trust4(Job(name="v", outdir=str(tmp_path / "out"), source="fastq", samples=[], reference="human", dry_run=True, threads=2), "p1", "tcr", str(tmp_path / "my reads" / "p1_TCR"), log=said.append)
    cmd = next(x for x in said if "run-trust4" in x); assert "bc:0:15,um:16:25" in cmd and "--barcodeWhitelist tcr_cells.txt" in cmd and "my reads" not in cmd     # TRUST4 can't take paths with spaces


def test_trust4_species(tmp_path):
    from ursodata.pipelines import vdj as V
    with pytest.raises(ValueError, match="human and mouse"): V.reference("zebrafish")


# ---------------------------------------------------------------- without gene expression
def alone_job(tmp_path, **kw):
    from ursodata.config import Job
    return Job(**{**dict(name="v", outdir=str(tmp_path / "out"), source="cellranger", samples=[], reference="human", formats=["h5ad", "rds"]), **kw})


def test_receptors_without_gene_expression(tmp_path):
    from ursodata.build import build_objects
    from ursodata.report import Results, methods, plots
    a = cells(); s = [dict(sample_id=x, vdj_tcr=str(cellranger(tmp_path / x / "vdj_t", a)), condition=x) for x in ("s1", "s2")]
    r = build_objects(alone_job(tmp_path, samples=s), log=lambda m: None); o = r["adata"].obs
    assert r["adata"].shape == (6, 0) and o["has_tcr"].all() and o.index.is_unique and set(o["condition"].astype(str)) == {"s1", "s2"} and not list((tmp_path / "out").glob("*.rds"))
    c = pd.read_csv(r["clones"]); assert c["cells"].tolist() == [2, 2, 1, 1] and set(c["receptor"]) == {"TCR"} and c["percent"].iloc[0] == pytest.approx(66.667)
    R = Results(tmp_path / "out"); assert R.vdj_only and R.per_sample()["Cells"].tolist() == [3, 3] and "qc_violin" not in {x if isinstance(x, str) else x["id"] for x in plots.available(R)}
    assert "TCR" in " ".join(map(str, methods.methods(R)))
    assert len(pd.read_csv(tmp_path / "out" / "v_cells.csv")) == 6


def test_not_mixed_with_gene_expression(tmp_path):
    from ursodata.build import build_objects
    s = [dict(sample_id="s1", vdj_tcr=str(cellranger(tmp_path / "vdj_t", cells()))), dict(sample_id="s2", path=str(tmp_path))]
    with pytest.raises(ValueError, match="s1: BCR or TCR without gene expression"): build_objects(alone_job(tmp_path, samples=s), log=lambda m: None)


def test_which_barcodes_are_cells(tmp_path):
    from ursodata.io.vdj import real_cells
    a = cells(); b = [x[:-2] for x in a.obs_names]
    assert list(real_cells(trust4(tmp_path / "tcr_barcode_report.tsv", a), "tcr")) == [b[0]]                     # a pair; one chain with 3, 5 or 1 UMIs is not enough
    assert len(real_cells(cellranger(tmp_path / "vdj_t", a), "tcr")) == 3                                          # Cell Ranger's own cells


def test_library_sequenced_twice(tmp_path):
    from ursodata.pipelines.vdj import fastqs
    for d in ("run1", "run2"): fastq(tmp_path / d, "p1_TCR")
    a, b = (str(tmp_path / d / "p1_TCR") for d in ("run1", "run2")); f = fastqs(f"{a};{b}"); assert len(f["R1"]) == len(f["R2"]) == 2
    with pytest.raises(ValueError, match="listed twice"): fastqs(f"{a};{a}")
    with pytest.raises(ValueError, match="not finished results"): fastqs(f"{a};{cellranger(tmp_path / 'vdj_t', cells())}")


def test_own_sample_names():
    assert {M.own_name(x) for x in ("PBMC_1k_vdj_b", "PBMC_1k_vdj_t", "PBMC_1k_TCR", "PBMC_1k_BCR")} == {"PBMC_1k"}
    df = pd.DataFrame([dict(sample_id="a", fastq_dir="", vdj_tcr="/x/a_TCR", species="human")]); assert not [x for x in M.validate(df, "singlecell_fastq") if "fastq_dir" in str(x)]


# ---------------------------------------------------------------- figures
@pytest.fixture(scope="module")
def res(tmp_path_factory):
    d = tmp_path_factory.mktemp("vdj"); rng = np.random.default_rng(0); n = 80; parts = []
    for s in ("a", "b"):
        a = anndata.AnnData(rng.poisson(2, (n, 20)).astype("float32")); a.obs_names = [f"{s}_{i}" for i in range(n)]; a.obs["sample_id"] = s
        for p, loci in (("bcr", ("IGH", "IGK")), ("tcr", ("TRA", "TRB"))):
            has = (np.arange(n) < 40) if p == "bcr" else (np.arange(n) >= 40); k = rng.integers(0, 12, n); aa = [f"C{'AST'[i % 3] * (6 + i)}F" for i in k]
            for c, v in (("chains", ";".join(loci)), ("v_genes", None), ("j_genes", f"{loci[0]}J1;{loci[1]}J1")): a.obs[f"{p}_{c}"] = [(v or f"{loci[0]}V{i};{loci[1]}V{i % 4}") if h else "" for i, h in zip(k, has)]
            a.obs[f"{p}_cdr3_aa"] = [f"{x};{x}" if h else "" for x, h in zip(aa, has)]; a.obs[f"{p}_cdr3_nt"] = [f"{'ACT' * len(x)};{'ACT' * len(x)}" if h else "" for x, h in zip(aa, has)]
            a.obs[f"{p}_n_contigs"] = np.where(has, 2, 0); a.obs[f"has_{p}"] = has; a.obs[f"{p}_clonotype"] = [f"{s}_clonotype{i}" if h else "" for i, h in zip(k, has)]
            a.obs[f"{p}_clone_size"] = [int(((k == i) & has).sum()) if h else 0 for i, h in zip(k, has)]
        a.obs["bcr_isotype"] = ["IGHM" if i < 20 else "IGHG1" if i < 40 else "" for i in range(n)]; parts.append(a)
    x = anndata.concat(parts); x.obs["nCount_RNA"] = np.asarray(x.X.sum(1)).ravel(); x.obs["nFeature_RNA"] = (x.X > 0).sum(1); x.obs["percent.mt"] = 1.0
    x.write_h5ad(d / "v.h5ad")
    import json
    (d / "v.json").write_text(json.dumps(dict(name="v", source="cellranger", outdir=str(d), samples=[dict(sample_id=s, path=f"/x/{s}", vdj_tcr=f"/x/{s}/vdj_t") for s in "ab"])))
    from ursodata.report import Results
    return Results(d)


def test_figures_in_every_look(res):
    from ursodata.report import clones, plots
    assert set(clones.KINDS) <= set(plots.available(res))
    for k in clones.KINDS:
        for look in ("ursodata", "scanpy", "seurat"): assert plots.preview_png(res, k, {}, dict(look=look))[:4] == b"\x89PNG", (k, look)
    assert [t for t, _ in plots.color_key(res, "clone_size", dict(chain="tcr"), {})]


def test_no_receptor_figures_without_receptors(tmp_path):
    a = cells(); a.obs["sample_id"] = "s"; a.obs["nCount_RNA"] = 1.0; a.obs["nFeature_RNA"] = 1; a.write_h5ad(tmp_path / "x.h5ad")
    from ursodata.report import Results, clones, plots
    assert not set(clones.KINDS) & set(plots.available(Results(tmp_path)))
