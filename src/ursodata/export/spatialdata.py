"""AnnData -> SpatialData .zarr (scverse), the folder that spatialdata, squidpy and napari-spatialdata open.

Written here with zarr and pyarrow, which AnnData needs anyway: the spatialdata package itself is about 1 GB with everything it brings.
Format: container 0.2 (Zarr 3, OME-NGFF 0.5), or 0.1 (Zarr 2, OME-NGFF 0.4) when only zarr 2 is installed (Python 3.10); spatialdata reads both.
Each sample is a coordinate system of its own, in the units of the vendor's positions (full-resolution pixels, or µm for Xenium)."""
from __future__ import annotations
import json, re, shutil, struct, warnings
from pathlib import Path
import numpy as np, pandas as pd
import anndata as ad

REGION, INSTANCE = "region", "instance_id"


def safe_names(names, taken=()) -> list:
    """The names SpatialData allows: letters, numbers, _ . - and no two that differ only in upper and lower case."""
    seen = {t.lower() for t in taken}; out = []
    for x in names:
        n = re.sub(r"[^A-Za-z0-9_.-]", "_", str(x)); n = re.sub(r"^_+", "", n) if n.startswith("__") else n
        n = "x" + n if n in ("", ".", "..", "_index") else n; b, i = n, 1
        while n.lower() in seen: i += 1; n = f"{b}_{i}"
        seen.add(n.lower()); out.append(n)
    return out


# ---------- shapes: a GeoParquet file with the outlines as WKB
def _squares(xy, side):
    h = side / 2; ring = np.array([[-h, -h], [h, -h], [h, h], [-h, h], [-h, -h]])
    r = np.zeros(len(xy), dtype=np.dtype([("order", "u1"), ("type", "<u4"), ("rings", "<u4"), ("n", "<u4"), ("xy", "<f8", (5, 2))])); r["order"], r["type"], r["rings"], r["n"] = 1, 3, 1, 5
    r["xy"] = xy[:, None, :] + ring[None]; return _binary(r)


def _circles(xy):
    r = np.zeros(len(xy), dtype=np.dtype([("order", "u1"), ("type", "<u4"), ("xy", "<f8", (2,))])); r["order"], r["type"], r["xy"] = 1, 1, xy; return _binary(r)


def _binary(r):
    import pyarrow as pa
    off = np.arange(len(r) + 1, dtype=np.int64) * r.dtype.itemsize; big = off[-1] >= 2 ** 31
    return pa.Array.from_buffers(pa.large_binary() if big else pa.binary(), len(r), [None, pa.py_buffer(off if big else off.astype(np.int32)), pa.py_buffer(r.tobytes())])


def _polygons(t, cells):
    """The outline of every one of these cells that has one: (their places in `cells`, WKB)."""
    import pyarrow as pa
    code = pd.Index(cells).get_indexer(t["cell"]); keep = code >= 0; o = np.argsort(code[keep], kind="stable"); code = code[keep][o]
    xy = np.column_stack([t["x"].to_numpy("<f8")[keep][o], t["y"].to_numpy("<f8")[keep][o]]); at = np.flatnonzero(np.r_[True, code[1:] != code[:-1]]) if len(code) else np.zeros(0, int); end = np.r_[at[1:], len(code)]
    who, out = [], []
    for a, b in zip(at, end):
        p = xy[a:b]
        if not np.array_equal(p[0], p[-1]): p = np.vstack([p, p[:1]])      # a ring ends where it starts
        if len(p) < 4: continue
        who.append(code[a]); out.append(struct.pack("<BIII", 1, 3, 1, len(p)) + p.tobytes())
    return np.array(who, dtype=int), pa.array(out, type=pa.binary() if sum(map(len, out)) < 2 ** 31 else pa.large_binary())


def _write_shapes(folder, names, wkb, kind, bounds, radius=None):
    import pyarrow as pa, pyarrow.parquet as pq
    geo = dict(primary_column="geometry", version="1.0.0", creator=dict(library="ursodata", version="1"), columns=dict(geometry=dict(encoding="WKB", crs=None, geometry_types=[kind], bbox=[float(x) for x in bounds])))
    cols = {"geometry": wkb}
    if radius is not None: cols["radius"] = pa.array(np.asarray(radius, dtype=float))
    cols["__index_level_0__"] = pa.array([str(x) for x in names], type=pa.string()); t = pa.table(cols)
    f = lambda n, k, ty: dict(name=n, field_name=k, pandas_type=ty, numpy_type="object" if ty != "float64" else ty, metadata=None)
    pandas = dict(index_columns=["__index_level_0__"], column_indexes=[dict(name=None, field_name=None, pandas_type="unicode", numpy_type="object", metadata=dict(encoding="UTF-8"))],
                  columns=[f("geometry", "geometry", "bytes"), *([f("radius", "radius", "float64")] if radius is not None else []), f(None, "__index_level_0__", "unicode")], creator=dict(library="pyarrow", version=pa.__version__), pandas_version=pd.__version__)
    pq.write_table(t.replace_schema_metadata({"geo": json.dumps(geo), "pandas": json.dumps(pandas)}), Path(folder) / "shapes.parquet", compression="snappy")


# ---------- the parts of the folder
def _axes(names): return [dict(name=n, type="channel") if n == "c" else dict(name=n, type="space", unit="unit") for n in names]


def _to(names, system, scale=None):
    """How an element lies in the coordinate system of its sample."""
    return [dict(**(dict(type="identity") if scale is None else dict(type="scale", scale=scale)), input=dict(name="".join(names), axes=_axes(names)), output=dict(name=system, axes=_axes(names)))]


def _image(group, name, im, system, scale, v3):
    g = group.create_group(name); im = np.moveaxis(np.asarray(im)[:, :, :3], 2, 0); chunks = (3, min(1024, im.shape[1]), min(1024, im.shape[2]))
    if v3: g.create_array("s0", data=im, chunks=chunks, dimension_names=["c", "y", "x"])
    else: g.create_dataset("s0", data=im, chunks=chunks, dimension_separator="/")
    ms = dict(axes=[dict(name="c", type="channel"), dict(name="y", type="space"), dict(name="x", type="space")], name=name, coordinateTransformations=_to("cyx", system, [1.0, scale, scale]),
              datasets=[dict(path="s0", coordinateTransformations=[dict(type="scale", scale=[1.0, 1.0, 1.0]), dict(type="translation", translation=[0.0, 0.0, 0.0])])])
    omero = dict(channels=[dict(label=c) for c in "rgb"])
    if v3: g.attrs.update(dict(ome=dict(version="0.5-dev-spatialdata", multiscales=[ms], omero=omero), spatialdata_attrs=dict(version="0.3")))
    else: g.attrs.update(dict(multiscales=[dict(ms, version="0.4-dev-spatialdata")], omero=omero, spatialdata_attrs=dict(version="0.2")))


def _table(adata, region, inst, regions):
    """The counts and the cell table. Pictures and outlines are elements of their own, so they are not kept twice."""
    from .h5ad import _clean
    a = ad.AnnData(X=adata.X, obs=adata.obs.copy(), var=adata.var.copy(), uns={k: v for k, v in adata.uns.items() if k not in ("spatial", "outlines")}); own = (REGION, INSTANCE)
    a.obs = a.obs.drop(columns=[c for c in own if c in a.obs]); a.obs.columns = safe_names(a.obs.columns, own); a.var.columns = safe_names(a.var.columns)
    a = _clean(a); a.obs[REGION] = pd.Categorical(region, categories=regions); a.obs[INSTANCE] = np.asarray(inst, dtype=object).astype(str)
    for k in ("layers", "obsm"):
        old = [x for x in getattr(adata, k).keys() if x is not None]
        for x, n in zip(old, safe_names(old)):
            v = getattr(adata, k)[x]
            if isinstance(v, pd.DataFrame): v = v.set_axis(safe_names(v.columns), axis=1).set_axis(a.obs_names, axis=0)
            getattr(a, k)[n] = v
    a.uns = dict(zip(safe_names(a.uns), a.uns.values())); a.uns["spatialdata_attrs"] = dict(region=regions if len(regions) > 1 else regions[0], region_key=REGION, instance_key=INSTANCE); return a


def elements(adata) -> list:
    """What each sample brings: its name, cells, pictures and shapes."""
    n = adata.n_obs; xy = np.asarray(adata.obsm["spatial"], dtype=float)[:, :2]; sid = adata.obs["sample_id"].astype(str).to_numpy() if "sample_id" in adata.obs else np.array(["sample"] * n)
    ids = list(dict.fromkeys(sid)); sp = adata.uns.get("spatial") or {}; out = []
    for s, safe in zip(ids, safe_names(ids)):
        at = np.flatnonzero(sid == s); m = sp.get(s) or (next(iter(sp.values())) if len(sp) == 1 and len(ids) == 1 else {}); sf = m.get("scalefactors") or {}; md = m.get("metadata") or {}
        out.append(dict(name=safe, at=at, xy=xy[at], images=m.get("images") or {}, scale=sf, kind=str(md.get("kind") or "cells"), um=int(md.get("hd_bin_um") or 0)))
    return out


def write_spatialdata(adata: ad.AnnData, path, log=lambda m: None) -> Path:
    import zarr
    try: from anndata.io import write_elem
    except ImportError: from anndata.experimental import write_elem
    if "spatial" not in adata.obsm: raise ValueError("SpatialData needs the positions of the cells, and this data has none.")
    p = Path(path); v3 = int(zarr.__version__.split(".")[0]) >= 3; tmp = p.with_name(p.name + ".part")
    if p.exists() and not any((p / x).exists() for x in ("zarr.json", ".zgroup")): raise FileExistsError(f"{p} is there already and is not a SpatialData folder.")
    shutil.rmtree(tmp, ignore_errors=True); tmp.parent.mkdir(parents=True, exist_ok=True); from .. import __version__
    root = zarr.open_group(str(tmp), mode="w", zarr_format=3) if v3 else zarr.open_group(str(tmp), mode="w")
    root.attrs["spatialdata_attrs"] = dict(version="0.2" if v3 else "0.1", spatialdata_software_version=f"ursoDATA {__version__}")
    images, shapes, tables = (root.create_group(k) for k in ("images", "shapes", "tables")); n = adata.n_obs; region, inst = np.empty(n, dtype=object), np.asarray(adata.obs_names, dtype=object); regions = []; outlines = adata.uns.get("outlines")
    for e in elements(adata):
        for k, im in e["images"].items():
            f = float(e["scale"].get(f"tissue_{k}_scalef") or 0)
            if f: _image(images, f"{e['name']}_{k}_image", im, e["name"], 1 / f, v3)
        at, xy, who, r = e["at"], e["xy"], None, None; d = float(e["scale"].get("spot_diameter_fullres") or 0); key = f"{e['name']}_" + (f"square_{e['um']:03d}um" if e["um"] else "spots" if e["kind"] == "spots" else "cells")
        if e["um"] and d: wkb, kind = _squares(xy, d), "Polygon"
        elif outlines is not None and len(outlines):
            who, wkb = _polygons(outlines, inst[at]); kind = "Polygon"
            if not len(who): who = None
            elif len(who) < len(at): log(f"{e['name']}: {len(at) - len(who):,} of {len(at):,} cells have no outline")
        if not e["um"] and who is None:                     # spots, or cells whose outlines aren't known: circles
            area = next((adata.obs[c].to_numpy(float)[at] for c in ("cell_area", "Area") if c in adata.obs and e["kind"] != "spots"), None); r = np.full(len(at), d / 2 if d else 1.0) if area is None else np.sqrt(np.where(area > 0, area, np.nan) / np.pi); m = np.nanmedian(r) if np.isfinite(r).any() else 1.0; r = np.where(np.isfinite(r) & (r > 0), r, m)
            wkb, kind = _circles(xy), "Point"
        elif e["um"] and not d: r = np.ones(len(at)); wkb, kind = _circles(xy), "Point"
        g = shapes.create_group(key); q = xy if who is None else xy[who]; names = inst[at] if who is None else inst[at][who]
        g.attrs.update({"encoding-type": "ngff:shapes", "axes": ["x", "y"], "coordinateTransformations": _to("xy", e["name"]), "spatialdata_attrs": dict(version="0.3" if v3 else "0.2")})
        _write_shapes(tmp / "shapes" / key, names, wkb, kind, _bounds(wkb, kind, q, d / 2 if e["um"] else None), r); region[at] = key; regions.append(key)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore"); write_elem(tables, "table", _table(adata, region, inst, regions))
        tables["table"].attrs.update({"spatialdata-encoding-type": "ngff:regions_table", "region": regions if len(regions) > 1 else regions[0], "region_key": REGION, "instance_key": INSTANCE, "version": "0.2" if v3 else "0.1"})
        zarr.consolidate_metadata(str(tmp))
    if p.exists(): shutil.rmtree(p)
    tmp.replace(p); return p


def _bounds(wkb, kind, xy, half=None):
    if kind == "Point" or half is not None or not len(wkb): return [*(xy.min(0) - (half or 0)), *(xy.max(0) + (half or 0))] if len(xy) else [0, 0, 0, 0]
    lo, hi = np.full(2, np.inf), np.full(2, -np.inf)
    for b in wkb.to_numpy(zero_copy_only=False):
        p = np.frombuffer(b, "<f8", offset=13).reshape(-1, 2); lo, hi = np.minimum(lo, p.min(0)), np.maximum(hi, p.max(0))
    return [*lo, *hi]
