"""Sample / cell metadata sheets: templates, validation, CSV/TSV/XLSX I/O and merging into AnnData."""
from __future__ import annotations
import re
from pathlib import Path
import numpy as np, pandas as pd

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
        Col("species", True, SPECIES, "Reference genome to use", "human"),
        Col("chemistry", False, CHEMISTRY, "10x chemistry (auto = detect)", "auto"),
        Col("condition", False, desc="e.g. control / treated"),
        Col("batch", False, desc="Batch / run / donor"),
        Col("tissue", False), Col("replicate", False), Col("notes", False),
    ],
    "singlecell_processed": [
        Col("sample_id", True, desc="Unique name, no spaces"),
        Col("path", True, desc="CellRanger/STARsolo/kb/alevin output folder (or .h5)"),
        Col("vdj_bcr", False, desc="Optional: Cell Ranger VDJ (BCR) folder for this sample; adds bcr_* clonotype columns"),
        Col("vdj_tcr", False, desc="Optional: Cell Ranger VDJ (TCR) folder for this sample; adds tcr_* clonotype columns"),
        Col("species", False, SPECIES, "", "human"),
        Col("condition", False), Col("batch", False), Col("tissue", False),
        Col("replicate", False), Col("notes", False),
    ],
    "spatial": [
        Col("sample_id", True, desc="Unique name, no spaces"),
        Col("path", True, desc="Space Ranger output folder (outs/)"),
        Col("species", False, SPECIES, "", "human"),
        Col("hd_bin_um", False, ["", "2", "8", "16"], "Visium HD bin size (blank for standard Visium)"),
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
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")


def blank(template: str, n: int = 4) -> pd.DataFrame:
    cols = TEMPLATES[template]
    df = pd.DataFrame({c["name"]: [c["default"]] * n for c in cols})
    df["sample_id"] = [f"sample{i+1}" for i in range(n)]
    return df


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
            if c["required"] and v == "" and name != "sample_id":
                issues.append(dict(row=i, column=name, level="error", message=f"'{name}' is required"))
            if c["choices"] and v != "" and v not in c["choices"]:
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
                "af_quant", "spatial", "binned_outputs", "outs", "cell_feature_matrix.h5", "cell_feature_matrix", "experiment.xenium")
        from .io.vdj import is_vdj_folder
        from .io.parse import scan_parse, is_parse
        if template == "singlecell_processed" and (is_parse(d) or any(is_parse(p) for p in d.iterdir() if p.is_dir())):
            rows = scan_parse(d); cands = []   # Parse split-pipe: per-sample folders, all-sample only if alone
        else:
            cands = [d] + sorted(p for p in d.iterdir() if p.is_dir())
        for p in cands:
            if template == "singlecell_processed" and is_vdj_folder(p):
                continue  # VDJ (BCR/TCR) runs are listed separately by find_vdj()
            if any((p / k).exists() for k in keys) or any(p.glob("*exprMat_file.csv*")):
                rows.append({"sample_id": _re.sub(r"[^A-Za-z0-9_.-]", "_", p.name), "path": str(p)})
    base = blank(template, 0)
    df = pd.DataFrame(rows[:max_rows]).reindex(columns=list(base.columns)).fillna("")
    for c in TEMPLATES[template]:
        if c["default"] and c["name"] in df:
            df[c["name"]] = df[c["name"]].replace("", c["default"])
    return df


def _base_name(n: str) -> str:
    """Sample name without assay tags, to pair VDJ folders with their GEX folder (p1_GEX <-> p1_VDJ-BCR)."""
    import re as _re
    n = _re.sub(r"(?i)[_\-. ]*(5'?)?(GEX|VDJ|BCR|TCR|IG|TR)([_\-. ]*(B|T|BCR|TCR))?(?=$|[_\-. ])", "", n)
    return _re.sub(r"[_\-. ]+$", "", n).lower()


def find_vdj(folder, gex_rows: list | None = None) -> list:
    """VDJ (BCR/TCR) output folders directly in `folder` (or `folder` itself), each with a guessed matching GEX sample path."""
    from .io.vdj import is_vdj_folder, find_contigs, chain_type
    d = Path(folder).expanduser()
    if not d.is_dir():
        return []
    gex = {_base_name(Path(r["path"]).name): r["path"] for r in (gex_rows or []) if r.get("path")}
    out = []
    for p in [d] + sorted(x for x in d.iterdir() if x.is_dir()):
        if not is_vdj_folder(p):
            continue
        f = find_contigs(p)
        out.append(dict(name=p.name, path=str(p), chain=chain_type(f, p.name) if f else ("TCR" if "TCR" in p.name.upper() else "BCR"),
                        match_path=gex.get(_base_name(p.name), ""), has_contigs=bool(f)))
    return out


def input_type(template: str, row: dict) -> str:
    """Short label of what will be read for a sample row: FASTQ, H5, MTX, STARsolo, kb, alevin, Visium, Xenium, CosMx."""
    if template in ("singlecell_fastq", "bulk") or row.get("fastq_dir") or row.get("fastq_1"):
        return "FASTQ"
    v = str(row.get("path") or "")
    if not v:
        return ""
    p = Path(v).expanduser()
    if p.is_file():
        n = p.name.lower()
        return "H5" if n.endswith(".h5") else "H5AD" if n.endswith(".h5ad") else (p.suffix.lstrip(".").upper() or "FILE")
    from .io.parse import is_parse
    if is_parse(p):
        return "Parse"
    bases = [p, p / "outs"]
    has = lambda *names: any((b / n).exists() for b in bases for n in names)
    if has("experiment.xenium", "cell_feature_matrix.h5"):
        return "Xenium"
    if any(p.glob("*exprMat_file.csv*")):
        return "CosMx"
    if has("spatial", "binned_outputs"):
        return "Visium"
    if has("Solo.out"):
        return "STARsolo"
    if has("counts_filtered", "counts_unfiltered"):
        return "kb"
    if has("af_quant", "quants_mat.mtx"):
        return "alevin"
    try:
        from .io.cellranger import find_cellranger_matrix
        m = find_cellranger_matrix(p)
        return "H5" if str(m).endswith(".h5") else "MTX"
    except Exception:
        return ""
