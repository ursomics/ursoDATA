"""Sample / cell metadata sheets: templates, validation, CSV/TSV/XLSX I/O and merging into AnnData."""
from __future__ import annotations
import re
from pathlib import Path
from typing import TYPE_CHECKING

from ._lazy import Lazy
if TYPE_CHECKING: import numpy as np, pandas as pd
else: np, pd = Lazy("numpy"), Lazy("pandas")          # slow to load

SPECIES = ["human", "rhesus_macaque", "pig", "mouse", "rat", "cynomolgus_macaque", "zebrafish", "other"]
CHEMISTRY = ["auto", "SC3Pv2", "SC3Pv3", "SC3Pv4", "SC5P-PE", "SC5P-R2", "SC5P-PE-v3", "10xv2", "10xv3", "10xv4", "5prime", "other"]
STRAND = ["unstranded", "forward", "reverse"]
SEX = ["", "male", "female", "unknown"]
YESNO = ["", "yes", "no"]

# column spec: name, required, choices(None=free text), description
Col = lambda name, req=False, choices=None, desc="", default="": dict(name=name, required=req, choices=choices, desc=desc, default=default)

TEMPLATES = {
    "singlecell_fastq": [
        Col("sample_id", True, desc="Unique name, no spaces (letters, numbers, _ . -)"),
        Col("fastq_dir", True, desc="Folder with this sample's FASTQ files"),
        Col("fastq_prefix", False, desc="Sample name prefix in FASTQ file names (default = sample_id)"),
        Col("vdj_bcr", False, desc="Optional: BCR FASTQ files (a folder, or folder/file prefix; two with ; between them = one library sequenced twice) or BCR results for this sample; without gene expression, leave fastq_dir empty; adds bcr_* columns (clone, clone size, CDR3, V and J genes)"),
        Col("vdj_tcr", False, desc="Optional: TCR FASTQ files (a folder, or folder/file prefix; two with ; between them = one library sequenced twice) or TCR results for this sample; without gene expression, leave fastq_dir empty; adds tcr_* columns (clone, clone size, CDR3, V and J genes)"),
        Col("species", True, SPECIES, "Reference genome to use", "human"),
        Col("chemistry", False, CHEMISTRY, "10x chemistry (auto = detect)", "auto"),
        Col("condition", False, desc="e.g. control / treated"),
        Col("batch", False, desc="Batch / run / donor"),
        Col("tissue", False), Col("replicate", False), Col("notes", False),
    ],
    "singlecell_processed": [
        Col("sample_id", True, desc="Unique name, no spaces"),
        Col("path", True, desc="CellRanger/STARsolo/kb/alevin output folder (or .h5)"),
        Col("vdj_bcr", False, desc="Optional: BCR results (a Cell Ranger VDJ or TRUST4 folder) for this sample; adds bcr_* columns (clone, clone size, CDR3, V and J genes)"),
        Col("vdj_tcr", False, desc="Optional: TCR results (a Cell Ranger VDJ or TRUST4 folder) for this sample; adds tcr_* columns (clone, clone size, CDR3, V and J genes)"),
        Col("species", False, [""] + SPECIES, "Optional: left empty, it is filled in from the genes"),
        Col("condition", False), Col("batch", False), Col("tissue", False),
        Col("replicate", False), Col("notes", False),
    ],
    "spatial": [
        Col("sample_id", True, desc="Unique name, no spaces"),
        Col("path", True, desc="Space Ranger output folder (outs/)"),
        Col("species", False, [""] + SPECIES, "Optional: left empty, it is filled in from the genes"),
        Col("hd_bin_um", False, ["", "cells", "2", "8", "16"], "Visium HD and Stereo-seq: cells or a bin size in µm. Blank = automatic"),
        Col("slide", False), Col("condition", False), Col("batch", False), Col("tissue", False), Col("notes", False),
    ],
    "bulk": [
        Col("sample_id", True, desc="Unique name, no spaces"),
        Col("fastq_1", True, desc="Read 1 FASTQ (or the only file for single-end)"),
        Col("fastq_2", False, desc="Read 2 FASTQ (blank for single-end)"),
        Col("species", True, SPECIES, "", "human"),
        Col("strandedness", False, STRAND, "", "unstranded"),
        Col("condition", False), Col("batch", False), Col("replicate", False), Col("notes", False),
    ],
}
TEMPLATE_LABELS = {
    "singlecell_fastq": "Single-cell from FASTQ", "singlecell_processed": "Single-cell from pipeline output (CellRanger, ...)",
    "spatial": "Spatial from Space Ranger output (Visium / Visium HD)", "bulk": "Bulk RNA-seq from FASTQ",
}
HIDDEN = {"hd_bin_um", "slide"}      # known columns that a new sheet does not show; a table that has them keeps them, and Add column takes them
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")


def blank_rows(template: str, n: int = 4) -> list:
    """An empty sheet as a list of rows."""
    return [dict({c["name"]: c["default"] for c in TEMPLATES[template] if c["name"] not in HIDDEN}, sample_id=f"sample{i+1}") for i in range(n)]


def blank(template: str, n: int = 4) -> pd.DataFrame: return pd.DataFrame(blank_rows(template, n), columns=[c["name"] for c in TEMPLATES[template] if c["name"] not in HIDDEN])


def template_spec(template: str) -> list:
    return TEMPLATES[template]


def read_sheet(path) -> pd.DataFrame:
    p = Path(path)
    if p.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(p, dtype=str)
    else:
        df = pd.read_csv(p, sep="\t" if p.suffix.lower() in (".tsv", ".txt") else ",", dtype=str, keep_default_na=False)
    df = df.fillna("")
    df.columns = [str(c).strip() for c in df.columns]
    return df.dropna(how="all")


def write_sheet(df: pd.DataFrame, path) -> Path:
    p = Path(path)
    sep = "\t" if p.suffix.lower() in (".tsv", ".txt") else ","
    if p.suffix.lower() == ".xlsx":
        df.to_excel(p, index=False)
    else:
        df.to_csv(p, sep=sep, index=False)
    return p


def vdj_only(row) -> bool:
    """A sample with a BCR or TCR library and no gene expression."""
    has = lambda c: str(row.get(c) or "").strip().lower() not in ("", "nan")
    return (has("vdj_bcr") or has("vdj_tcr")) and not has("path") and not has("fastq_dir")


def validate(df: pd.DataFrame, template: str, check_paths: bool = False) -> list:
    """Return list of dict(row, column, level, message). Empty list = OK."""
    issues = []
    spec = {c["name"]: c for c in TEMPLATES[template]}
    for c in spec.values():
        if c["required"] and c["name"] not in df.columns:
            issues.append(dict(row=None, column=c["name"], level="error", message=f"Missing required column '{c['name']}'"))
    if "sample_id" in df.columns:
        ids = df["sample_id"].astype(str).str.strip()
        for i, v in enumerate(ids):
            if v == "":
                issues.append(dict(row=i, column="sample_id", level="error", message="sample_id is empty"))
            elif not _ID.match(v):
                issues.append(dict(row=i, column="sample_id", level="error", message=f"'{v}': use letters, numbers, _ . - only (no spaces)"))
        for v in ids[ids.duplicated() & (ids != "")].unique():
            for i in np.where(ids == v)[0]:
                issues.append(dict(row=int(i), column="sample_id", level="error", message=f"Duplicate sample_id '{v}'"))
    for name, c in spec.items():
        if name not in df.columns:
            continue
        for i, v in enumerate(df[name].astype(str)):
            v = v.strip()
            if c["required"] and v == "" and name != "sample_id" and not (name in ("path", "fastq_dir") and vdj_only(df.iloc[i])):
                issues.append(dict(row=i, column=name, level="error", message=f"'{name}' is required"))
            if c["choices"] and v != "" and v not in c["choices"] and not (name == "hd_bin_um" and v.isdigit()):      # Space Ranger can make other bin sizes too
                issues.append(dict(row=i, column=name, level="warning", message=f"'{v}' not in {c['choices']}"))
            if check_paths and v and name in ("fastq_dir", "path", "fastq_1", "fastq_2") and not Path(v).expanduser().exists():
                issues.append(dict(row=i, column=name, level="error", message=f"Path not found: {v}"))
    return issues


def add_to_adata(adata, sheet: pd.DataFrame, sample_id: str, sample_col: str = "sample_id", skip=("path", "fastq_dir", "fastq_1", "fastq_2", "fastq_prefix", "vdj_bcr", "vdj_tcr")):
    """Broadcast the sample's row of the metadata sheet to every cell/obs of `adata`."""
    row = sheet[sheet[sample_col].astype(str) == str(sample_id)]
    adata.obs[sample_col] = str(sample_id)
    if row.empty:
        return adata
    r = row.iloc[0]
    for c in sheet.columns:
        if c == sample_col or c in skip:
            continue
        v = r[c]
        if isinstance(v, str) and v.strip() == "":
            continue
        adata.obs[c] = str(v)
    return adata


def merge_cell_metadata(adata, table, key: str | None = None, sample_prefix: bool = True):
    """Merge a per-cell table (barcode-indexed CSV/TSV) into adata.obs. Matches raw barcode or 'sample_barcode'."""
    df = read_sheet(table) if not isinstance(table, pd.DataFrame) else table
    key = key or df.columns[0]
    df = df.set_index(key)
    names = pd.Index(adata.obs_names.astype(str))
    bc = pd.Index(adata.obs["barcode"].astype(str)) if "barcode" in adata.obs else names
    use = df.reindex(names)
    if use.notna().any(axis=1).sum() == 0:
        use = df.reindex(bc); use.index = names
    for c in use.columns:
        if c not in adata.obs:
            adata.obs[c] = use[c].values
    return adata


def scan_folder(template: str, folder, max_rows: int = 500) -> pd.DataFrame:
    """Pre-fill a sheet from a folder: FASTQ templates group files by sample prefix; processed/spatial templates list sub-folders."""
    import re as _re
    d = Path(folder).expanduser()
    if not d.is_dir():
        raise FileNotFoundError(d)
    rows = []
    if template in ("singlecell_fastq", "bulk"):
        ext = _re.compile(r"\.(fastq|fq)(\.gz)?$")
        groups = {}
        for f in sorted(d.rglob("*")):
            if f.is_file() and ext.search(f.name):
                m = _re.match(r"^(.*?)(_S\d+)?(_L\d{3})?_([RI]?[12])(_001)?\.(fastq|fq)(\.gz)?$", f.name)
                if not m:
                    continue
                key = (str(f.parent), m.group(1))
                groups.setdefault(key, {}).setdefault(m.group(4).lstrip("R"), []).append(str(f))
        for (par, pref), g in groups.items():
            if template == "bulk":
                rows.append({"sample_id": pref, "fastq_1": ",".join(g.get("1", [])), "fastq_2": ",".join(g.get("2", []))})
            else:
                rows.append({"sample_id": pref, "fastq_dir": par, "fastq_prefix": pref})
    else:
        keys = ("matrix.mtx", "matrix.mtx.gz", "filtered_feature_bc_matrix", "filtered_feature_bc_matrix.h5",
                "sample_filtered_feature_bc_matrix", "Solo.out", "counts_filtered", "counts_unfiltered", "quants_mat.mtx",
                "af_quant", "spatial", "binned_outputs", "segmented_outputs", "outs", "cell_feature_matrix.h5", "cell_feature_matrix", "experiment.xenium", "experiment.spatial", "cell_feature_matrix.zarr.zip", "morphology_2d", "morphology_3d", "diffexp_genes")
        from .io.vdj import is_vdj_folder
        from .io.parse import scan_parse, is_parse
        if template == "singlecell_processed" and (is_parse(d) or any(is_parse(p) for p in d.iterdir() if p.is_dir())):
            rows = scan_parse(d); cands = []   # Parse split-pipe: per-sample folders, all-sample only if alone
        else:
            cands = [d] + sorted(p for p in d.iterdir() if p.is_dir())
        if template == "spatial":
            from .io.stereoseq import chips
            for p in list(cands):              # Stereo-seq: a run folder is one sample; loose files of several chips are one each
                c = chips(p)
                if not c or (p != d and rows and rows[0]["path"] == str(d)): continue
                cands.remove(p); clean = lambda x: _re.sub(r"[^A-Za-z0-9_.-]", "_", x)
                rows += [{"sample_id": clean(next(iter(c)) if p.name in ("outs", "feature_expression") else p.name), "path": str(p)}] if len(c) == 1 else [{"sample_id": clean(sn), "path": str(next(iter(g.values())))} for sn, g in c.items()]
                if p == d: cands = [] if len(c) == 1 else [x for x in cands if x.name not in ("outs", "feature_expression", "04.tissuecut", "041.cellcut", "05.cellcut")]; break
        for p in cands:
            if p != d and rows and rows[0]["path"] == str(d) and p.name in keys:
                continue  # a part of the run itself (binned_outputs, segmented_outputs, spatial, outs), not another sample
            if template == "spatial" and _re.match(r"square_\d+um$", p.name) and d.name == "binned_outputs":
                rows = [{"sample_id": _re.sub(r"[^A-Za-z0-9_.-]", "_", d.parent.name), "path": str(d.parent)}]
                break
            if template == "singlecell_processed" and is_vdj_folder(p):
                continue  # VDJ (BCR/TCR) runs are listed separately by find_vdj()
            if any((p / k).exists() for k in keys) or any(p.glob("*exprMat_file.csv*")):
                rows.append({"sample_id": _re.sub(r"[^A-Za-z0-9_.-]", "_", p.name), "path": str(p)})
    if template == "spatial" and not rows:      # folders of folders, such as brain/a, brain/b, liver/c
        rows = [r for p in sorted(d.iterdir()) if p.is_dir() and not p.name.startswith(".") for q in [scan_folder(template, p, 0)] for r in q.attrs["rows"]] if max_rows else []
    base = blank(template, 0)
    df = pd.DataFrame(rows[:max_rows]).reindex(columns=list(base.columns)).fillna("")
    for c in TEMPLATES[template]:
        if c["default"] and c["name"] in df:
            df[c["name"]] = df[c["name"]].replace("", c["default"])
    df.attrs["rows"] = rows
    return df


def _base_name(n: str) -> str:
    """Sample name without assay tags, to pair VDJ folders with their GEX folder (p1_GEX <-> p1_VDJ-BCR)."""
    import re as _re
    n = _re.sub(r"(?i)[_\-. ]*(5'?)?(GEX|VDJ|BCR|TCR|IG|TR)([_\-. ]*(B|T|BCR|TCR))?(?=$|[_\-. ])", "", n)
    return _re.sub(r"[_\-. ]+$", "", n).lower()


def gex_key(row: dict) -> str:
    """What names a sample's files: its results folder, or the FASTQ folder and file prefix."""
    if str(row.get("path") or "").strip(): return str(row["path"])
    return str(Path(str(row["fastq_dir"])) / str(row.get("fastq_prefix") or row.get("sample_id") or "")) if str(row.get("fastq_dir") or "").strip() else ""


def match_vdj(name: str, keys) -> str:
    """The gene-expression sample (one of `keys`, see gex_key) a BCR / TCR library belongs to by its name, or ""."""
    import re as _re
    b = _base_name(name)
    for want in (b, _re.sub(r"[_\-. ][tb]$", "", b)):       # 10x also names them <sample>_t and <sample>_b
        m = [k for k in keys if want and _base_name(Path(k).name) == want]
        if m: return m[0]
    return ""


def split_vdj_fastq(rows: list) -> tuple:
    """(gene-expression rows, [BCR / TCR libraries]) of scanned FASTQ samples, told apart by their reads and names."""
    from .libtype import detect
    gex, vdj = [], []
    for r in rows:
        try: lib = detect(r["fastq_dir"], r.get("fastq_prefix") or r.get("sample_id"))["lib"]
        except Exception: lib = "GEX"
        if lib == "GEX": gex.append(r)
        else: vdj.append(dict(name=r["sample_id"], path=gex_key(r), chain="BCR" if lib == "BCR" else "TCR", has_contigs=False, fastq=True))
    keys = [gex_key(r) for r in gex]
    for v in vdj: v["match_path"] = match_vdj(v["name"], keys) or (keys[0] if len(keys) == 1 else "")
    return gex, vdj


def own_name(name: str) -> str:
    """The sample name of a BCR / TCR library on its own: PBMC_1k_vdj_b and PBMC_1k_vdj_t are both PBMC_1k."""
    b = re.sub(r"(?i)[_\-. ]*(5'?)?(GEX|VDJ|BCR|TCR|IG|TR)([_\-. ]*(B|T|BCR|TCR))?(?=$|[_\-. ])", "", str(name)); b = re.sub(r"[_\-. ][bt]$", "", b)
    return re.sub(r"[^A-Za-z0-9_.-]", "_", b).strip("_.- ") or "sample"


def find_vdj(folder, gex_rows: list | None = None) -> list:
    """VDJ (BCR/TCR) output folders directly in `folder` (or `folder` itself), each with a guessed matching GEX sample path."""
    from .io.vdj import is_vdj_folder, find_contigs, chain_type
    d = Path(folder).expanduser()
    if not d.is_dir():
        return []
    keys = [k for k in map(gex_key, gex_rows or []) if k]
    out = []
    for p in [d] + sorted(x for x in d.iterdir() if x.is_dir()):
        if not is_vdj_folder(p):
            continue
        f = find_contigs(p)
        out.append(dict(name=p.name, path=str(p), chain=chain_type(f, p.name) if f else ("TCR" if "TCR" in p.name.upper() else "BCR"),
                        match_path=match_vdj(p.name, keys), has_contigs=bool(f)))
    return out


def spatial_source(path) -> str:
    """Which program made a spatial output folder: xenium, atera, cosmx, stereoseq or spaceranger; empty when the files don't say."""
    if not str(path or "").strip(): return ""
    from .io.stereoseq import is_stereoseq
    if is_stereoseq(path): return "stereoseq"
    p = Path(str(path)).expanduser(); p = p.parent if p.is_file() else p
    from .io.atera import is_atera
    if is_atera(p): return "atera"
    for b in (p, p / "outs"):
        if any((b / n).exists() for n in ("experiment.xenium", "cell_feature_matrix.h5", "cell_feature_matrix")): return "xenium"
        if b.is_dir() and any(b.glob("*exprMat_file.csv*")): return "cosmx"
        if any((b / n).exists() for n in ("binned_outputs", "segmented_outputs", "spatial")): return "spaceranger"
    return ""


def input_type(template: str, row: dict) -> str:
    """Short label of what will be read for a sample row: FASTQ, H5, MTX, STARsolo, kb, alevin, Visium, Visium HD, Xenium, Atera, CosMx, Stereo-seq."""
    if template in ("singlecell_fastq", "bulk") or row.get("fastq_dir") or row.get("fastq_1"):
        return "FASTQ"
    v = str(row.get("path") or "")
    if not v:
        return ""
    p = Path(v).expanduser()
    from .io.stereoseq import is_stereoseq
    if is_stereoseq(p): return "Stereo-seq"
    if p.is_file():
        n = p.name.lower()
        return "H5" if n.endswith(".h5") else "H5AD" if n.endswith(".h5ad") else (p.suffix.lstrip(".").upper() or "FILE")
    from .io.parse import is_parse
    if is_parse(p):
        return "Parse"
    bases = [p, p / "outs"]
    has = lambda *names: any((b / n).exists() for b in bases for n in names)
    from .io.atera import is_atera
    if is_atera(p):
        return "Atera"
    if has("experiment.xenium", "cell_feature_matrix.h5"):
        return "Xenium"
    if any(p.glob("*exprMat_file.csv*")):
        return "CosMx"
    if has("binned_outputs", "segmented_outputs"):
        return "Visium HD"
    if has("spatial"):
        return "Visium"
    if has("Solo.out"):
        return "STARsolo"
    if has("counts_filtered", "counts_unfiltered"):
        return "kb"
    if has("af_quant", "quants_mat.mtx"):
        return "alevin"
    from .io.arc import is_arc
    if is_arc(p):
        return "RNA, ATAC"
    try:
        from .io.cellranger import find_cellranger_matrix
        m = find_cellranger_matrix(p)
        return "H5" if str(m).endswith(".h5") else "MTX"
    except Exception:
        return ""
