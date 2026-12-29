"""Visium HD (cells and bins), Xenium and CosMx outlines, and the tissue map. Small made-up folders with the file names and columns of the real ones."""
import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(__file__))
import synth
from ursodata import metadata as M
from ursodata.build import build_objects
from ursodata.config import Job
from ursodata.io import read_cosmx, read_spatial, read_xenium
from ursodata.io.spatial import hd_choices
from ursodata.report import Results, plots, tissue

QUIET = dict(log=lambda *a: None)


def hd_dir(d, nc=30, seed=5):
    """A Space Ranger 4 Visium HD run: 8 µm bins, segmented cells with outlines, clusters."""
    import h5py
    from PIL import Image
    synth.visium_dir(d, nc=60, hd=True); outs = d / "outs"; seg = outs / "segmented_outputs"; (seg / "spatial").mkdir(parents=True); r = np.random.default_rng(seed)
    (outs / "binned_outputs" / "square_008um" / "spatial" / "scalefactors_json.json").write_text(json.dumps(dict(spot_diameter_fullres=29.2, tissue_hires_scalef=.1, tissue_lowres_scalef=.03, bin_size_um=8, microns_per_pixel=.274)))
    with h5py.File(outs / "binned_outputs" / "square_008um" / "filtered_feature_bc_matrix.h5") as f, h5py.File(seg / "filtered_feature_cell_matrix.h5", "w") as g:
        m = g.create_group("matrix"); p = f["matrix/indptr"][: nc + 1]
        for k in ("data", "indices"): m[k] = f["matrix"][k][: p[-1]]
        m["indptr"] = p; m["shape"] = np.array([300, nc]); m["barcodes"] = np.array([f"cellid_{i + 1:09d}-1" for i in range(nc)], dtype="S"); f.copy("matrix/features", m)
    xy = r.integers(100, 1900, (nc, 2)).astype(float); sq = np.array([[-20, -20], [20, -20], [20, 20], [-20, 20], [-20, -20]])
    feats = [dict(type="Feature", geometry=dict(type="Polygon", coordinates=[(c + sq).tolist()]), properties=dict(cell_id=i + 1)) for i, c in enumerate(xy)]
    (seg / "cell_segmentations.geojson").write_text(json.dumps(dict(type="FeatureCollection", features=feats)))
    (seg / "spatial" / "scalefactors_json.json").write_text(json.dumps(dict(tissue_hires_scalef=.1, tissue_lowres_scalef=.03, microns_per_pixel=.274)))
    for n, s in (("lowres", 60), ("hires", 200)): Image.fromarray(np.full((s, s, 3), 230, "uint8")).save(seg / "spatial" / f"tissue_{n}_image.png")
    k = seg / "analysis" / "clustering" / "gene_expression_graphclust"; k.mkdir(parents=True)
    pd.DataFrame(dict(Barcode=[f"cellid_{i + 1:09d}-1" for i in range(nc)], Cluster=np.arange(nc) % 3 + 1)).to_csv(k / "clusters.csv", index=False); return xy


@pytest.fixture(scope="module")
def hd(tmp_path_factory):
    d = tmp_path_factory.mktemp("hd") / "brain"; xy = hd_dir(d); out = d.parent / "out"
    build_objects(Job.from_dict(dict(name="hd", outdir=str(out), samples=[dict(sample_id="s1", path=str(d)), dict(sample_id="s2", path=str(d))], assay="spatial", source="spaceranger", reference="", formats=["h5ad"], annotate_genes=False, hd_bin="cells")), **QUIET)
    return d, xy, Results(out)


def test_hd_cells_and_bins(hd):
    d, xy, _ = hd; assert hd_choices(d) == ["cells", "8"]
    a = read_spatial(d, "cells", "s1"); assert a.shape == (30, 300) and np.allclose(a.obsm["spatial"], xy) and a.uns["source"]["hd_bin"] == "cells"
    assert np.allclose(a.obs["cell_area"], 1600 * .274 ** 2) and set(a.obs["cluster"].astype(str)) == {"1", "2", "3"} and a.uns["outlines"]["cell"].nunique() == 30
    b = read_spatial(d, 0, "s1"); assert b.n_obs == 60 and b.uns["source"]["hd_bin"] == "8" and "outlines" not in b.uns
    with pytest.raises(Exception, match="16"): read_spatial(d, 16, "s1")


def test_hd_folder_is_one_sample(hd):
    d = hd[0]
    for f in (d, d / "outs", d / "outs" / "binned_outputs"): assert len(M.scan_folder("spatial", f)) == 1, f
    assert M.input_type("spatial", dict(path=str(d))) == "Visium HD" and len(M.scan_folder("spatial", d.parent)) == 1
    for v in ("cells", 0, 8): assert Job.from_dict(json.loads(json.dumps(Job(hd_bin=v).to_dict()))).hd_bin == v


def test_tissue_map(hd):
    R = hd[2]; assert "tissue" in plots.available(R)
    assert tissue.settings(R, {})["color"] == "cluster" and [f["args"]["sample"] for f in plots.standard_figures(R, **QUIET) if f["kind"] == "tissue"] == ["s1", "s2"]
    seen = {plots.preview_png(R, "tissue", a, s, dpi=60) for a, s in (({}, {}), (dict(sample="s2", color="gene", gene="mt-co1"), {}), (dict(color="nCount_RNA", picture="hide"), dict(look="seurat")), (dict(color="cell_area", zoom="4", picture="faint"), dict(look="scanpy")))}; assert len(seen) == 4
    a = R.gene("MT-CO1"); import anndata as ad
    x = ad.read_h5ad(R.h5ad); X = x.layers["counts"] if "counts" in x.layers else x.X; X = X.toarray(); assert np.allclose(a, np.log1p(X[:, list(x.var_names).index("MT-CO1")] / X.sum(1) * 1e4))
    assert R.gene_name("nothere") == "" and "s2" in plots.caption(R, "tissue", dict(sample="s2")) and "30 cells" in plots.caption(R, "tissue", {})
    with pytest.raises(ValueError, match="nothere"): plots.preview_png(R, "tissue", dict(color="gene", gene="nothere"), {}, dpi=60)


def test_click_on_the_map(hd):
    R = hd[2]; plots.preview_png(R, "tissue", dict(sample="s1", color="nCount_RNA"), {}, dpi=60); xy = hd[1]; b = tissue.VIEW["at"]; mid = tissue.place((b[0] + b[1]) / 2, (b[2] + b[3]) / 2)
    assert np.allclose([float(v) for v in mid.split(",")], (xy.min(0) + xy.max(0)) / 2, atol=2) and tissue.place(0, 0) is None
    a = tissue.zoom_in({}, mid); assert a["zoom"] == "2" and tissue.zoom_in(a, mid)["zoom"] == "4"
    plots.preview_png(R, "tissue", dict(a, sample="s1"), {}, dpi=60); assert np.ptp(tissue.VIEW["x"]) == pytest.approx(np.ptp(xy[:, 0]) * 1.04 / 2, rel=.01)


def test_xenium_outlines_and_clusters(tmp_path):
    d = synth.xenium_dir(tmp_path / "x"); c = pd.read_parquet(d / "cells.parquet"); sq = np.array([[-5, -5], [5, -5], [5, 5], [-5, 5], [-5, -5]])
    pd.concat([pd.DataFrame(dict(cell_id=r.cell_id, vertex_x=r.x_centroid + sq[:, 0], vertex_y=r.y_centroid + sq[:, 1])) for r in c.itertuples()]).to_parquet(d / "cell_boundaries.parquet", index=False)
    a = read_xenium(d); t = a.uns["outlines"]; assert t["cell"].nunique() == a.n_obs and np.allclose(t.groupby("cell", sort=False)[["x", "y"]].apply(lambda g: g.iloc[:4].mean()).loc[a.obs_names], a.obsm["spatial"])


def test_cosmx_new_export(tmp_path):
    d = synth.cosmx_dir(tmp_path / "c"); f = d / "Run_exprMat_file.csv.gz"; e = pd.read_csv(f); e.rename(columns=lambda c: c.replace("NegPrb", "Negative")).to_csv(f, index=False)
    m = pd.read_csv(d / "Run_metadata_file.csv.gz"); sq = np.array([[-9, -9], [9, -9], [9, 9], [-9, 9]])
    pd.concat([pd.DataFrame(dict(fov=int(r.fov), cellID=int(r.cell_ID), x_global_px=r.CenterX_global_px + sq[:, 0], y_global_px=r.CenterY_global_px + sq[:, 1])) for r in m.itertuples()]).to_csv(d / "Run-polygons.csv.gz", index=False)
    a = read_cosmx(d); assert not [g for g in a.var_names if g.startswith("Negative")] and a.uns["outlines"]["cell"].nunique() == a.n_obs
    out = tmp_path / "out"; build_objects(Job.from_dict(dict(name="c", outdir=str(out), samples=[dict(sample_id="c1", path=str(d))], assay="spatial", source="cosmx", reference="", formats=["h5ad"], annotate_genes=False)), **QUIET)
    R = Results(out); assert plots.preview_png(R, "tissue", {}, {}, dpi=60) and tissue.VIEW["y"][0] < tissue.VIEW["y"][1]      # CosMx counts from the bottom


def test_plain_visium(tmp_path):
    synth.visium_dir(tmp_path / "v"); out = tmp_path / "out"
    build_objects(Job.from_dict(dict(name="v", outdir=str(out), samples=[dict(sample_id="v", path=str(tmp_path / "v"))], assay="spatial", source="spaceranger", reference="", formats=["h5ad"], annotate_genes=False)), **QUIET)
    R = Results(out); assert plots.preview_png(R, "tissue", {}, {}, dpi=60) and "spots" in plots.caption(R, "tissue", {})


def test_cells_and_bins_together(hd, tmp_path):
    d = hd[0]; job = dict(name="b", outdir=str(tmp_path / "o"), samples=[dict(sample_id="s1", path=str(d))], assay="spatial", source="spaceranger", reference="", formats=["h5ad"], annotate_genes=False, hd_bin="cells, 8"); log = []
    r = build_objects(Job.from_dict(job), log=log.append); assert [(p["label"], p["n_cells"]) for p in r["parts"]] == [("Cells", 30), ("8 µm bins", 60)] and (tmp_path / "o" / "8um" / "b_8um.h5ad").exists()
    assert [x.split(":")[0] for x in log if "▶" in x] == [f"▶ Step {i}/6" for i in range(1, 7)]
    a = Results(tmp_path / "o"); b = Results(tmp_path / "o" / "8um"); assert a.part == "Cells" and b.part == "8 µm bins" and len(b.parts) == 2 and not hd[2].parts
    assert Job.load(tmp_path / "o" / "job.json").hd_bin == "cells, 8"
    with pytest.raises(ValueError, match="16 µm bins not found"): build_objects(Job.from_dict(dict(job, hd_bin="8,16")), **QUIET)
    assert build_objects(Job.from_dict(dict(job, hd_bin="cells,8", dry_run=True, outdir=str(tmp_path / "p"))), **QUIET)["dry_run"]


def _zarr(d, src, tmp_path, n=1, **k):
    r = build_objects(Job.from_dict(dict(name="z", outdir=str(tmp_path / "z"), samples=[dict(sample_id=f"s {i + 1}", path=str(d), **{"my note": "x"}) for i in range(n)], assay="spatial", source=src, reference="", formats=["h5ad", "zarr"], annotate_genes=False, **k)), **QUIET)
    import zarr; return r, zarr.open_group(r["zarr"], mode="r")


def test_spatialdata_file(hd, tmp_path):
    """Two samples of Visium HD cells: pictures, outlines and one table, linked by region and instance_id."""
    import struct
    import anndata as ad, pyarrow.parquet as pq
    r, g = _zarr(hd[0], "spaceranger", tmp_path, 2, hd_bin="cells"); assert Results(tmp_path / "z").zarr.name == "z.zarr" and not list((tmp_path / "z").glob("*.part"))
    assert g.attrs["spatialdata_attrs"]["version"] in ("0.1", "0.2") and set(g["images"]) == {f"s_{i}_{k}_image" for i in (1, 2) for k in ("hires", "lowres")} and set(g["shapes"]) == {"s_1_cells", "s_2_cells"}
    at = dict(g["images/s_1_hires_image"].attrs); ms = at.get("ome", at)["multiscales"][0]; assert g["images/s_1_hires_image/s0"].shape == (3, 200, 200) and ms["coordinateTransformations"][0]["scale"] == [1, 10, 10] and ms["coordinateTransformations"][0]["output"]["name"] == "s_1"
    try: from anndata.io import read_elem
    except ImportError: from anndata.experimental import read_elem
    t = read_elem(g["tables/table"]); h = ad.read_h5ad(r["h5ad"]); assert abs(t.X - h.X).sum() == 0 and "my_note" in t.obs and "outlines" not in t.uns and dict(g["tables/table"].attrs)["region"] == ["s_1_cells", "s_2_cells"]
    for s in ("s_1_cells", "s_2_cells"):
        p = pq.read_table(tmp_path / "z" / "z.zarr" / "shapes" / s / "shapes.parquet"); q = t[(t.obs["region"] == s).to_numpy()]; assert p.column("__index_level_0__").to_pylist() == list(q.obs["instance_id"]) and len(p) == 30
        for b, c in zip(p.column("geometry").to_pylist(), q.obsm["spatial"]): assert struct.unpack("<BIII", b[:13]) == (1, 3, 1, 5) and np.allclose(np.frombuffer(b[13:]).reshape(-1, 2)[:4].mean(0), c)


def test_spatialdata_of_the_others(hd, tmp_path):
    """Bins are squares; Visium spots and cells without outlines are circles. A second run replaces the file, but never a folder that isn't ours."""
    import pyarrow.parquet as pq
    p = lambda r, s: pq.read_table(f"{r['zarr']}/shapes/{s}/shapes.parquet")
    r, _ = _zarr(hd[0], "spaceranger", tmp_path, hd_bin=8); assert len(p(r, "s_1_square_008um").column("geometry")[0].as_py()) == 93
    v = synth.visium_dir(tmp_path / "v"); r, _ = _zarr(tmp_path / "v", "spaceranger", tmp_path); assert "radius" in p(r, "s_1_spots").column_names
    c = tmp_path / "cx"; synth.cosmx_dir(c); r, g = _zarr(c, "cosmx", tmp_path); assert (p(r, "s_1_cells").column("radius").to_numpy() > 0).all() and not list(g["images"])
    from ursodata.export.spatialdata import safe_names, write_spatialdata
    assert safe_names(["a b", "A_b", "percent.mt", "__x"]) == ["a_b", "A_b_2", "percent.mt", "x"]
    (tmp_path / "mine.zarr").mkdir(); (tmp_path / "mine.zarr" / "notes.txt").write_text("x")
    with pytest.raises(FileExistsError): write_spatialdata(r["adata"], tmp_path / "mine.zarr")
    j = dict(name="z", outdir=str(tmp_path / "sc"), assay="singlecell", source="cellranger", reference="", formats=["zarr"], annotate_genes=False, samples=[dict(sample_id="a", path=str(tmp_path / "v" / "outs"))])
    assert any("only for spatial" in w for w in build_objects(Job.from_dict(j), **QUIET)["warnings"])
