"""Visium HD (cells and bins), Xenium and CosMx outlines, and the tissue map. Small made-up folders with the file names and columns of the real ones."""
import io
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
    assert tissue.zoom_out(tissue.zoom_in(a, mid))["zoom"] == "2" and tissue.zoom_out(a) == dict(a, zoom="1", at="") and tissue.zoom_out(dict(a, zoom="3.4"))["zoom"] == "2" and tissue.zoom_in(dict(zoom="3.4"), mid)["zoom"] == "4"


def test_box_and_drag_on_the_map(hd):
    R = hd[2]; draw = lambda a: (plots.preview_png(R, "tissue", a, {}, dpi=60), tissue.VIEW)[1]; a = dict(sample="s1", color="nCount_RNA"); v = dict(draw(a)); v0 = v; b = v["at"]; X, Y = v["x"], v["y"]; f = lambda x, y: (b[0] + x * (b[1] - b[0]), b[2] + y * (b[3] - b[2]))
    c = tissue.zoom_box(R, a, *f(.5, .4), *f(.8, .6)); v = dict(draw(c)); x0, x1, y0, y1 = X[0] + .5 * (X[1] - X[0]), X[0] + .8 * (X[1] - X[0]), Y[1] + .4 * (Y[0] - Y[1]), Y[1] + .6 * (Y[0] - Y[1])      # y counts down
    assert v["x"][0] <= x0 + 1 and v["x"][1] >= x1 - 1 and v["y"][1] <= y0 + 1 and v["y"][0] >= y1 - 1 and np.ptp(v["x"]) == pytest.approx(x1 - x0, rel=.03)      # the box fills the picture
    assert c["zoom"] in [k for _, k in tissue.zoom_items(c["zoom"])] and "zoom" in plots.caption(R, "tissue", c) and tissue.zoom_box(R, a, *f(-1, -1), *f(2, 2), v0)["zoom"] == "1"
    m = tissue.move(c, -.2, -.1); w = dict(draw(m)); assert w["x"][0] == pytest.approx(v["x"][0] + .2 * np.ptp(v["x"]), abs=1) and w["y"][0] == pytest.approx(v["y"][0] - .1 * (v["y"][1] - v["y"][0]), abs=1)
    im, at, now = tissue.overview(R, m); assert im.ndim == 3 and max(im.shape) == 360 and at[0] <= now[0] < now[1] <= at[1] + 1 and at[2] <= now[2] < now[3] <= at[3] + 1


def test_microscope_picture(hd, tmp_path):
    from PIL import Image
    from ursodata.io.bigpicture import BigPicture
    R = Results(hd[2].outdir); w = h = 2000; P = Image.fromarray(np.random.default_rng(0).integers(0, 255, (100, 100, 3), np.uint8)).resize((w, h), Image.BICUBIC); im = np.asarray(P)
    for n, s, k in (("hires", 200, .1), ("lowres", 60, .03)): R._img[("s1", n)] = (np.asarray(P.resize((s, s), Image.BOX)), k)          # a scan and the two smaller copies that Space Ranger makes of it
    good = tmp_path / "scan.tif"; P.save(good, compression="tiff_lzw")
    for n, o in (("a.tif", {}), ("b.tif", dict(compression="tiff_adobe_deflate")), ("c.png", {})):
        P.save(tmp_path / n, **o); q = BigPicture(tmp_path / n); g = q.region(10, 20, 90, 70); assert q.size == (w, h) and np.array_equal(g[0], im[20:70, 10:90]) and g[1:] == (10, 20, 1), n
    assert np.abs(BigPicture(good).region(0, 0, w, h)[0].astype(int) - im).max() == 0 and BigPicture(good).region(-9, -9, -1, -1) is None
    P.crop((0, 0, w // 2, h)).save(tmp_path / "other.tif")
    with pytest.raises(ValueError, match="not the picture"): R.set_picture("s1", tmp_path / "other.tif")
    P.transpose(Image.Transpose.ROTATE_180).save(tmp_path / "turned.tif")
    with pytest.raises(ValueError, match="another tissue"): R.set_picture("s1", tmp_path / "turned.tif")
    assert R.full_picture("s1") is None and tissue.settings(R, dict(quality="file"))["quality"] == "auto"
    a = dict(sample="s1", color="nCount_RNA", zoom="4"); lo, hi = [plots.preview_png(R, "tissue", dict(a, quality=x), {}, dpi=60) for x in ("low", "high")]; R.set_picture("s1", good); full = plots.preview_png(R, "tissue", dict(a, quality="file"), {}, dpi=60)
    assert full not in (lo, hi) and full == plots.preview_png(R, "tissue", a, {}, dpi=60) and Results(R.outdir).full_picture("s1").size == (w, h) and R.full_picture("s2") is None
    assert plots.default_name("tissue", dict(a, at="10.5,20.1")) != plots.default_name("tissue", dict(a, at="90.5,20.1"))
    (R.outdir / "report" / "pictures.json").unlink()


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
    _, at, f = tissue.overview(R, dict(zoom="2")); assert at[2] > at[3] and f[2] > f[3]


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


def atera_dir(d, nc=12, ng=20, seed=1):
    """An Atera run: zipped Zarr files with the names, groups and columns of Atera Onboard Analysis 1.1. Returns the counts of all features."""
    import inspect
    import zarr
    from zarr.storage import ZipStore
    d.mkdir(parents=True, exist_ok=True); r = np.random.default_rng(seed); old = {"zarr_format": 2} if "zarr_format" in inspect.signature(zarr.open_group).parameters else {}
    kind = ["Negative Control Codeword"] * 3 + ["Gene Expression"] * ng + ["Genomic Control", "Negative Control Probe", "Unassigned Codeword"]; n = len(kind); M = r.poisson(1.0, (nc, n)); pre = np.arange(nc) * 7 + 5
    words = lambda g, k, v: write_elem(g, k, np.asarray(v, dtype=object)); cat = lambda g, k, v, c: write_elem(g, k, pd.Categorical(np.array(v, dtype=object), pd.Index(c, dtype=object))); from anndata.io import write_elem
    from scipy import sparse
    s = ZipStore(str(d / "cell_feature_matrix.zarr.zip"), mode="w"); g = zarr.open_group(s, mode="w", **old); o = g.create_group("obs"); v = g.create_group("var"); write_elem(g, "X", sparse.csr_matrix(M.astype("int32")))
    words(o, "barcode", [f"c{seed}{chr(97 + i)}-1" for i in range(nc)]); write_elem(o, "cell_id", pre + (1 << 32)); cat(o, "leiden_res_1.0", [["10", "2"][i % 2] for i in range(nc)], ["10", "2"]); cat(o, "azimuth_broad", [["Immune cell", None][i % 2] for i in range(nc)], ["Immune cell", "Neuron"])
    for k, x in (("centroid_column", np.arange(nc) * 20.0 + 10), ("centroid_row", np.arange(nc) * 5.0 + 10), ("cell_area", np.full(nc, 64.0)), ("transcript_counts", M[:, 3:3 + ng].sum(1))): write_elem(o, k, x)
    words(v, "feature_name", [f"C{i}" for i in range(3)] + ["GENE0"] * 2 + [f"GENE{i}" for i in range(2, ng)] + ["G", "N", "U"]); words(v, "feature_id", [f"ENSG{i:011d}" for i in range(n)]); cat(v, "feature_type", kind, sorted(set(kind))); s.close()
    s = ZipStore(str(d / "cells.zarr.zip"), mode="w"); g = zarr.open_group(s, mode="w", **old); g.attrs.update(polygon_set_names=["nucleus", "cell"], segmentation_methods=["stain", "nucleus"]); back = np.arange(nc)[::-1]      # the cells in another order
    write_elem(g, "cell_id", np.c_[pre[back], np.ones(nc)].astype("uint32")); write_elem(g, "cell_summary", np.c_[np.zeros(nc), back + 1.0]); g["cell_summary"].attrs["column_names"] = ["cell_centroid_x", "nucleus_count"]; p = g.create_group("polygon_sets").create_group("1")
    V = np.zeros((nc - 1, 12), "float32"); x, y = back[:-1] * 20.0 + 10, back[:-1] * 5.0 + 10
    for i, (a, b) in enumerate(((-4, -4), (4, -4), (4, 4), (-4, 4), (-4, -4))): V[:, 2 * i], V[:, 2 * i + 1] = x + a, y + b
    write_elem(p, "vertices", V); write_elem(p, "num_vertices", np.full(nc - 1, 5, "int32")); write_elem(p, "cell_index", np.arange(nc - 1).astype("uint32")); write_elem(p, "method", np.ones(nc - 1, "uint32")); s.close()
    (d / "experiment.spatial").write_text(json.dumps(dict(pixel_size=.2119, analysis_sw_version="atera-1.1.1.0"))); seed == 1 and (d / "morphology_2d").mkdir(exist_ok=True); return M


def test_bin_and_slide_are_not_in_a_new_sheet(tmp_path):
    synth.xenium_dir(tmp_path / "x"); assert not {"hd_bin_um", "slide"} & set(M.blank_rows("spatial")[0]) and not {"hd_bin_um", "slide"} & (set(M.blank("spatial")) | set(M.scan_folder("spatial", tmp_path / "x")))
    assert not M.validate(pd.DataFrame([dict(sample_id="a", path="p", hd_bin_um="16", slide="s")]), "spatial") and M.validate(pd.DataFrame([dict(sample_id="a", path="p", hd_bin_um="big")]), "spatial")      # still known when a table has them


def test_atera(tmp_path, monkeypatch):
    from ursodata.io import atera
    from ursodata.peek import peek
    from ursodata.report.methods import pipeline_facts
    M1 = atera_dir(tmp_path / "in" / "a"); atera_dir(tmp_path / "in" / "b" / "outs", seed=2); atera_dir(tmp_path / "two" / "c", seed=3); assert len(M.scan_folder("spatial", tmp_path / "two")) == 1; d = tmp_path / "in" / "a"
    for step in (7, 10 ** 6):      # read in small pieces and at once: the same
        monkeypatch.setattr(atera, "STEP", step); a = atera.read_atera(d)
        assert a.shape == (12, 20) and np.array_equal(a.X.toarray(), M1[:, 3:23]) and (a.X.sum(1).ravel() == a.obs["transcript_counts"].to_numpy()).all() and list(a.obs["genomic_control_counts"]) == list(M1[:, 23])
    assert a.var_names.is_unique and a.var["gene_ids"].iloc[0] == "ENSG00000000003" and list(a.obsm["assay_Negative_Control_Probe"]["N"]) == list(M1[:, 24]) and not any("Codeword" in k for k in a.obsm)
    assert list(a.obs["cluster"].cat.categories) == ["2", "10"] and set(a.obs["azimuth_broad"]) == {"Immune cell", "none"} and a.obs["cell_id"].iloc[1] == str((1 << 32) + 12) and list(a.obs["nucleus_count"]) == list(range(1, 13))
    ol = a.uns["outlines"]; c = ol.groupby("cell")[["x", "y"]].agg(lambda x: (x.min() + x.max()) / 2); assert len(c) == 11 and np.allclose(c.to_numpy(), pd.DataFrame(a.obsm["spatial"], a.obs_names).loc[c.index]) and a.obs["segmentation_method"].iloc[0] == "none" and a.obs["segmentation_method"].iloc[1] == "nucleus"
    # recognized, not taken for Xenium, also when a folder outs is in between
    rows = M.scan_folder("spatial", tmp_path / "in").to_dict("records"); assert [r["sample_id"] for r in rows] == ["a", "b"] and all(M.spatial_source(r["path"]) == "atera" and M.input_type("spatial", r) == "Atera" for r in rows) and len(M.scan_folder("spatial", d)) == 1
    x = tmp_path / "x"; synth.xenium_dir(x); (x / "cell_feature_matrix.zarr.zip").write_bytes(b""); assert M.spatial_source(x) == "xenium" and M.input_type("spatial", dict(path=str(x))) == "Xenium"
    assert pipeline_facts(d) == dict(version="1.1.1.0") and peek(rows, "atera", read=5)["samples"]["a"]["genes"] == 20
    out = tmp_path / "out"; build_objects(Job.from_dict(dict(name="p", outdir=str(out), samples=[{k: v for k, v in r.items() if v == v} for r in rows], assay="spatial", source="spaceranger", reference="", formats=["h5ad", "zarr"], annotate_genes=False)), **QUIET)
    R = Results(str(out)); assert (out / "p.zarr").is_dir() and "tissue" in [k for k in plots.available(R)] and tissue.um_per_unit({}, R.spatial()["kind"], None, {}) == 1.0 and tissue.settings(R, {})["color"] == "cluster"


def _stereo(d, sn, borders=True):
    """A tiny Stereo-seq run as SAW writes it: 3 cells in a cellbin.gef, the same spots in a tissue.gef (bin 1) and in GEM text. Also the counts it should give."""
    import h5py
    f = d / "outs" / "feature_expression"; f.mkdir(parents=True); genes = [("ENSG1", "ACTB"), ("ENSG2", "CD3E"), ("ENSG3", "ACTB")]
    spots = [(100, 100, 0, 2, 7), (101, 100, 1, 1, 7), (149, 149, 0, 1, 0), (160, 110, 2, 3, 8), (161, 110, 2, 1, 8), (210, 210, 1, 5, 9)]      # x, y, gene, count, cell (0 = outside)
    s = pd.DataFrame(spots, columns=["x", "y", "g", "n", "c"]); gt = np.array([(a.encode(), b.encode()) for a, b in genes], dtype=[("geneID", "S64"), ("geneName", "S64")]); by = s.sort_values("g", kind="stable")
    with h5py.File(f / f"{sn}.tissue.gef", "w") as h:
        e = h.create_dataset("geneExp/bin1/expression", data=np.array(list(zip(by.x, by.y, by.n)), dtype=[("x", "<i4"), ("y", "<i4"), ("count", "u1")])); e.attrs["resolution"] = np.array([500], "u4"); n = by.g.value_counts().reindex(range(3)).to_numpy()
        h["geneExp/bin1/gene"] = np.array([(*gt[i], int(n[:i].sum()), int(n[i])) for i in range(3)], dtype=[("geneID", "S64"), ("geneName", "S64"), ("offset", "<u4"), ("count", "<u4")])
    want = s[s.c > 0].groupby(["c", "g"]).n.sum().reset_index(); cells, off = [], 0
    with h5py.File(f / f"{sn}.adjusted.cellbin.gef", "w") as h:
        h.attrs["resolution"] = np.array([500], "u4")
        for c, q in want.groupby("c"): cells.append((c, int(s[s.c == c].x.mean()), int(s[s.c == c].y.mean()), off, len(q), int(q.n.sum()), 2, 40, 0, 0)); off += len(q)
        h["cellBin/cell"] = np.array(cells, dtype=[("id", "<u4"), ("x", "<i4"), ("y", "<i4"), ("offset", "<u4"), ("geneCount", "<u2"), ("expCount", "<u2"), ("dnbCount", "<u2"), ("area", "<u2"), ("cellTypeID", "<u2"), ("clusterID", "<u2")])
        h["cellBin/cellExp"] = np.array(list(zip(want.g, want.n)), dtype=[("geneID", "<u4"), ("count", "<u2")]); h["cellBin/gene"] = np.array([(*x, 0, 0, 0, 0) for x in gt], dtype=[("geneID", "S64"), ("geneName", "S64"), ("offset", "<u4"), ("cellCount", "<u4"), ("expCount", "<u4"), ("maxMIDcount", "<u2")])
        if borders: b = np.full((3, 32, 2), 32767, np.int16); b[:, :4] = [[-4, -4], [4, -4], [4, 4], [-4, 4]]; h["cellBin/cellBorder"] = b
    with h5py.File(f / f"{sn}.protein.tissue.gef", "w") as h: h["geneExp/x"] = [1]       # Stereo-CITE proteins: another table, not read
    top = f"#FileFormat=GEMv0.2\n#BinType=CellBin\n#Stereo-seqChip={sn}\n"; t = s.assign(geneID=[genes[i][0] for i in s.g], geneName=[genes[i][1] for i in s.g], ExonCount=0)
    return top + t[["geneID", "geneName", "x", "y", "n", "ExonCount", "c"]].rename(columns={"n": "MIDCount", "c": "CellID"}).to_csv(sep="\t", index=False), s


def test_stereoseq(tmp_path):
    import gzip
    from ursodata.io.stereoseq import read_stereoseq
    from ursodata.io.spatial import hd_choices
    from ursodata.peek import find
    text, s = _stereo(tmp_path / "A1", "SN1"); _stereo(tmp_path / "B1", "SN2", borders=False); d = tmp_path / "A1"
    df = M.scan_folder("spatial", tmp_path); assert list(df.sample_id) == ["A1", "B1"] and M.spatial_source(d) == "stereoseq" and M.input_type("spatial", dict(path=str(d))) == "Stereo-seq" and hd_choices(d) == ["cells", "10", "25", "50", "100"]
    assert list(M.scan_folder("spatial", d).sample_id) == ["A1"] and list(M.scan_folder("spatial", d / "outs" / "feature_expression").sample_id) == ["SN1"]
    a = read_stereoseq(d); assert list(a.obs_names) == ["7", "8", "9"] and list(a.var_names) == ["ACTB", "CD3E", "ACTB-1"] and a.X.toarray().tolist() == [[2, 1, 0], [0, 0, 4], [0, 5, 0]] and list(a.obs.cell_area) == [10] * 3
    assert a.obsm["spatial"][0].tolist() == [50, 50] and len(a.uns["outlines"]) == 12 and a.uns["outlines"].iloc[0][["x", "y"]].tolist() == [48, 48] and "outlines" not in read_stereoseq(tmp_path / "B1").uns
    b = read_stereoseq(d, 25); assert b.obs_names.tolist() == ["100_100", "150_100", "200_200"] and b.X.sum() == s.n.sum() and b.X.toarray()[0].tolist() == [3, 1, 0] and b.obsm["spatial"][0].tolist() == [62.5, 62.5] and b.uns["spatial"]["SN1"]["metadata"] == {"hd_bin_um": 25, "kind": "bins"}
    assert find(d, "stereoseq").name == "SN1.adjusted.cellbin.gef" and find(d, "stereoseq", "25") is None
    # text files, new and old (gene names only), loose in one folder: one sample each
    g = tmp_path / "gem"; g.mkdir(); gzip.open(g / "Y1.cellbin.gem.gz", "wt").write(text); old = pd.read_csv(io.StringIO(text), sep="\t", comment="#").drop(columns="geneID").rename(columns={"geneName": "geneID"})
    with open(g / "Y2.cellbin.gem", "w") as h: h.write("#FileFormat=GEMv0.1\n" + old.to_csv(sep="\t", index=False))
    df = M.scan_folder("spatial", g); assert list(df.sample_id) == ["Y1", "Y2"]; c = read_stereoseq(df.path[0]); assert (c.X.toarray() == a.X.toarray()).all() and list(c.obs.spots) == [2, 2, 1]
    c = read_stereoseq(df.path[1]); assert list(c.var_names) == ["ACTB", "CD3E"] and c.X.toarray().tolist() == [[2, 1], [4, 0], [0, 5]]
    with pytest.raises(FileNotFoundError, match="tissue.gef"): read_stereoseq(df.path[1], 25)
    with pytest.raises(ValueError, match="2 Stereo-seq samples"): read_stereoseq(g)
    # the whole run, with cells and bins, the tissue map and the .zarr
    r = build_objects(Job(name="s", assay="spatial", source="stereoseq", reference="human", hd_bin="cells,25", outdir=str(tmp_path / "o"), formats=["h5ad", "zarr"], samples=[dict(sample_id="A1", path=str(d)), dict(sample_id="B1", path=str(tmp_path / "B1"))]), log=lambda m: None)
    assert [p["label"] for p in r["parts"]] == ["Cells", "25 µm bins"] and all(p["n_cells"] == 6 for p in r["parts"])
    for p, want, shape in (("cells", "cell", "outlines"), ("25um", "25 µm bin", "bins")):
        R = Results(tmp_path / "o" / p); assert R.has_spatial and f"Every {want} of A1" in tissue.caption(R, dict(sample="A1"))
        plots.preview_png(R, "tissue", dict(sample="A1", color="gene", gene="ACTB"), {}, dpi=60); assert tissue.VIEW["shapes"] == shape and tissue.um_per_unit({}, "stereoseq", None, {}) == 1


def test_map_with_and_without_clusters_and_outlines(tmp_path):
    """One sample has clusters and outlines, the other has none: both are drawn."""
    a = tmp_path / "a"; _stereo(a, "A"); b = tmp_path / "b"; _stereo(b, "B"); job = Job(name="m", assay="spatial", source="stereoseq", outdir=str(tmp_path / "o"), formats=["h5ad"], hd_bin="cells", samples=[dict(sample_id="a", path=str(a)), dict(sample_id="b", path=str(b))])
    build_objects(job, log=lambda *_: None); import anndata
    f = tmp_path / "o" / "m.h5ad"; d = anndata.read_h5ad(f); n = (d.obs["sample_id"] == "b").to_numpy(); names = set(d.obs_names[n]); d.obs["cluster"] = ["1" if i % 2 else "2" for i in range(d.n_obs)]; d.obs.loc[n, "cluster"] = None
    d.obs["cluster"] = d.obs["cluster"].astype("category"); d.uns["outlines"] = d.uns["outlines"][~d.uns["outlines"]["cell"].isin(names)]; d.write_h5ad(f); R = Results(tmp_path / "o")
    assert tissue.settings(R, dict(sample="a"))["color"] == "cluster" and tissue.settings(R, dict(sample="b"))["color"] == "nCount_RNA"
    for s, color, shapes in (("a", "cluster", "outlines"), ("b", "auto", "dots"), ("b", "cluster", "dots")): plots.preview_png(R, "tissue", dict(sample=s, color=color), {}); assert tissue.VIEW["n"] and tissue.VIEW["shapes"] == shapes, (s, color, tissue.VIEW["shapes"])
    assert (R.obs["cluster"][n] == "none").all() and all(set(plots.sample_colors(R, dict(color_by=c), {})) == {"a", "b"} for c in ("cluster", "cell_area", "auto"))      # the table under the map
