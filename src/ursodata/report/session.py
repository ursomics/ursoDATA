"""Package report (sessionInfo style) as Word (.docx) or PDF.

Lists the machine (OS, Python, R), the Python and R packages and command-line tools ursoDATA uses with their versions and whether
they are installed (by default only the ones this run used), and the methods and settings of the run. Adapted from ursoTYPE.
"""
from __future__ import annotations
import importlib.metadata as MD
import importlib.util, locale, os, platform, subprocess, sys, textwrap, time
from pathlib import Path


ACCENT = "#000000"   # reports: black Arial text only; table headers a light grey band
DARK = "#000000"
MUTE = "#000000"
STRIPE = "#F2F2F2"
HEAD = "#E6E6E6"

# name shown, distribution names to look up, import name, what ursoDATA uses it for
PY_PACKAGES = [
    ("anndata", ["anndata"], "anndata", "The .h5ad output object"),
    ("numpy", ["numpy"], "numpy", "Arrays"),
    ("scipy", ["scipy"], "scipy", "Sparse count matrices"),
    ("pandas", ["pandas"], "pandas", "Tables and cell metadata"),
    ("h5py", ["h5py"], "h5py", "Reading 10x .h5 and writing .h5ad"),
    ("pyarrow", ["pyarrow"], "pyarrow", "Fast reading of large tables"),
    ("openpyxl", ["openpyxl"], "openpyxl", "Excel sample sheets"),
    ("pyyaml", ["pyyaml", "PyYAML"], "yaml", "Settings files"),
    ("truststore", ["truststore"], "truststore", "Downloads with the system's security certificates"),
    ("certifi", ["certifi"], "certifi", "Fallback certificate list for downloads"),
    ("matplotlib", ["matplotlib"], "matplotlib", "Plot studio figures and the PDF package report"),
    ("pillow", ["pillow", "Pillow"], "PIL", "Images in reports"),
    ("python-pptx", ["python-pptx"], "pptx", "PowerPoint report"),
    ("python-docx", ["python-docx"], "docx", "Word report and Word package report"),
    ("flask", ["flask", "Flask"], "flask", "Web UI"),
    ("PySide6", ["PySide6"], "PySide6", "Desktop app"),
]

# R packages called by R/to_seurat.R
R_PACKAGES = [
    ("Seurat", "Writing the Seurat v5 .rds"),
    ("SeuratObject", "Seurat v5 objects with one counts layer per sample"),
    ("Matrix", "Sparse matrices passed from Python to R"),
    ("jsonlite", "Settings passed from Python to R"),
]

# command-line tools: name, executable, version arguments, what for
TOOLS = [
    ("STAR", "STAR", ["--version"], "Alignment and STARsolo counting"),
    ("kb-python", "kb", ["--version"], "Kallisto | bustools single-cell workflow"),
    ("kallisto", "kallisto", ["version"], "Pseudo-alignment (kb and bulk)"),
    ("bustools", "bustools", ["version"], "Barcode / UMI counting (kb)"),
    ("simpleaf", "simpleaf", ["--version"], "Alevin-fry workflow"),
    ("alevin-fry", "alevin-fry", ["--version"], "Single-cell quantification (simpleaf)"),
    ("salmon", "salmon", ["--version"], "Bulk quantification"),
    ("HISAT2", "hisat2", ["--version"], "Bulk alignment"),
    ("featureCounts", "featureCounts", ["-v"], "Gene counts after HISAT2"),
    ("samtools", "samtools", ["--version"], "BAM sorting and indexing"),
    ("FastQC", "fastqc", ["--version"], "Read quality reports"),
    ("MultiQC", "multiqc", ["--version"], "Summary of the FastQC reports"),
]


# ---------------------------------------------------------------------------------------------------- collecting
def _py_version(dists):
    for d in dists:
        try:
            return MD.version(d)
        except MD.PackageNotFoundError:
            continue
    return ""


def python_packages():
    out = []
    for name, dists, mod, what in PY_PACKAGES:
        v = _py_version(dists)
        if name == "cellbender" and not v:
            from shutil import which
            v = "installed (command line)" if which("cellbender") else ""
        ok = bool(v) or (importlib.util.find_spec(mod) is not None)
        out.append(dict(name=name, version=v or ("installed" if ok else ""), installed=ok, what=what))
    return out


_R_SCRIPT = r"""
cat("R_VERSION=", R.version.string, "\n", sep = "")
cat("R_PLATFORM=", R.version$platform, "\n", sep = "")
si <- sessionInfo()
cat("R_RUNNING=", if (is.null(si$running)) "" else si$running, "\n", sep = "")
cat("R_BLAS=", if (is.null(si$BLAS)) "" else si$BLAS, "\n", sep = "")
cat("R_LAPACK=", if (is.null(si$LAPACK)) "" else si$LAPACK, "\n", sep = "")
cat("R_LIB=", .libPaths()[1], "\n", sep = "")
bioc <- tryCatch(if (requireNamespace("BiocManager", quietly = TRUE)) suppressMessages(as.character(BiocManager::version())) else "", error = function(e) "")
cat("R_BIOC=", bioc, "\n", sep = "")
for (p in c(%s)) cat("PKG ", p, " ", tryCatch(as.character(packageVersion(p)), error = function(e) ""), "\n", sep = "")
"""


def find_rscript(job=None):
    import shutil
    from ..tools import detect_tools
    return (job or {}).get("rscript") or detect_tools().get("Rscript") or shutil.which("Rscript")


def tool_versions(names=None):
    """Version of each command-line tool (only `names` if given); '' when not installed."""
    import re, shutil
    from ..tools import detect_tools
    detect_tools()   # puts the tools environment on PATH
    out = []
    for name, exe, args, what in TOOLS:
        if names is not None and name not in names: continue
        path = shutil.which(exe); v = ""
        if path:
            try:
                r = subprocess.run([path, *args], capture_output=True, text=True, timeout=20)
                txt = (r.stdout + "\n" + r.stderr).strip()
                m = re.search(r"(\d+\.\d+(?:\.\d+)?[a-z0-9]*)", txt)
                v = m.group(1) if m else (txt.splitlines()[0][:40] if txt else "installed")
            except Exception:
                v = "installed"
        out.append(dict(name=name, version=v, installed=bool(path), what=what, path=path or ""))
    return out


def r_info(job=None):
    """R version, platform and the version of each R package ursoDATA uses (one Rscript call)."""
    rs = find_rscript(job)
    info = dict(rscript=rs or "", version="", platform="", running="", blas="", lapack="", lib="", bioc="", packages={})
    if not rs:
        return info
    names = [n for n, _ in R_PACKAGES]
    try:
        r = subprocess.run([rs, "--vanilla", "-e", _R_SCRIPT % ",".join(f"'{n}'" for n in names)], capture_output=True, text=True, timeout=180)
        for line in r.stdout.splitlines():
            if line.startswith("PKG "):
                parts = line.split(" ")
                if len(parts) >= 2 and parts[1] in names:
                    info["packages"][parts[1]] = parts[2].strip() if len(parts) > 2 else ""
            elif line.startswith("R_") and "=" in line:
                k, v = line.split("=", 1)
                info[k[2:].lower()] = v.strip()
    except Exception as e:   # R broken or too slow: report what we have
        info["error"] = str(e)
    return info


def _mem_gb():
    try:
        if sys.platform == "darwin":
            return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5).stdout.strip()) / 1024 ** 3
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except Exception:
        return None


def _os_name():
    if sys.platform == "darwin":
        v = platform.mac_ver()[0]
        return f"macOS {v}" if v else platform.platform()
    if sys.platform.startswith("linux"):
        try:
            d = dict(l.split("=", 1) for l in Path("/etc/os-release").read_text().splitlines() if "=" in l)
            return d.get("PRETTY_NAME", "Linux").strip('"')
        except Exception:
            return platform.platform()
    return f"{platform.system()} {platform.release()} ({platform.version()})"


def _git_rev():
    here = Path(__file__).resolve().parent
    try:
        r = subprocess.run(["git", "-C", str(here), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _ud_version():
    """Version of the running code: pyproject.toml when run from a source folder (pip -e), else the installed metadata."""
    try:
        import re
        pp = Path(__file__).resolve().parents[3] / "pyproject.toml"
        m = re.search(r'^version\s*=\s*"([^"]+)"', pp.read_text(), re.M) if pp.exists() else None
        if m: return m.group(1)
    except Exception:
        pass
    try: return MD.version("ursodata")
    except Exception: return ""


def machine_info():
    mem = _mem_gb()
    env = os.environ.get("CONDA_DEFAULT_ENV") or (Path(sys.prefix).name if (Path(sys.prefix) / "conda-meta").is_dir() else "")
    return dict(os=_os_name(), platform=platform.platform(), machine=platform.machine(), cpus=os.cpu_count() or 0,
                memory=f"{mem:.0f} GB" if mem else "", python=sys.version.split()[0], python_build=" ".join(sys.version.split()[1:]),
                python_exe=sys.executable, env=env, prefix=sys.prefix, locale=".".join(x for x in locale.getlocale() if x) or "",
                timezone=time.strftime("%Z"), ursodata=_ud_version(), git=_git_rev())


# ---------------------------------------------------------------------------------------------------- what this run used
SETTINGS = [   # job.json key, label, shown when
    ("assay", "Experiment", None), ("source", "Started from / output type", None), ("backend", "Quantification tool", "fastq"),
    ("reference", "Reference genome", None), ("formats", "Outputs", None), ("file_name", "File name", None),
    ("threads", "Threads", "fastq"), ("mem_gb", "Memory (GB)", "fastq"), ("fastqc", "FastQC + MultiQC", "fastq"),
    ("include_unspliced", "Velocity layers", "fastq"), ("kb_workflow", "kb workflow", "kallisto"), ("kb_filter", "bustools filtering", "kallisto"),
    ("alevin_resolution", "Alevin-fry resolution", "alevin"), ("alevin_cells", "Alevin-fry cell calling", "alevin"), ("expect_cells", "Expected cells", "alevin"),
    ("star_bam", "STARsolo BAM", "starsolo"), ("bulk_strand", "Strandedness", "bulk"), ("matrix", "Matrix loaded", "processed"),
    ("hd_bin", "Visium HD bin (µm)", "spatial"), ("split_layers", "One counts layer per sample", None), ("normalize", "Normalized layer", None),
    ("annotate_genes", "Gene annotation from the GTF", None), ("gene_names", "Gene names", None), ("cell_metadata", "Extra cell metadata table", None),
]


def _fmtv(v):
    if isinstance(v, bool): return "yes" if v else "no"
    if isinstance(v, (list, tuple)): return ", ".join(map(str, v)) or "none"
    return str(v) if v not in ("", None) else "(empty)"


def run_settings(job):
    fq = job.get("source") == "fastq"; rows = []
    for k, lab, when in SETTINGS:
        if k not in job: continue
        if when == "fastq" and not fq: continue
        if when == "processed" and fq: continue
        if when in ("kallisto", "alevin", "starsolo") and not (fq and job.get("backend") == when): continue
        if when in ("bulk", "spatial") and job.get("assay") != when: continue
        if k == "expect_cells" and not job.get(k): continue
        rows.append((lab, _fmtv(job[k])))
    rows.append(("Samples", str(len(job.get("samples") or []))))
    return rows


def used(job, res=None):
    """(python, R, tools) names this run used, from its job.json."""
    py = {"anndata", "numpy", "scipy", "pandas", "h5py"}; r, tl = set(), set()
    if not job: return py, r, tl
    fq = job.get("source") == "fastq"; b = job.get("backend"); a = job.get("assay")
    if fq:
        if b in ("starsolo", "star"): tl.add("STAR")
        if b == "kallisto": tl |= ({"kb-python", "kallisto", "bustools"} if a == "singlecell" else {"kallisto"})
        if b == "alevin": tl |= {"simpleaf", "alevin-fry", "salmon"}
        if b == "salmon": tl.add("salmon")
        if b == "hisat2": tl |= {"HISAT2", "featureCounts", "samtools"}
        if b == "star" or job.get("star_bam"): tl.add("samtools")
        if job.get("fastqc"): tl |= {"FastQC", "MultiQC"}
        py.add("truststore")
    if "rds" in (job.get("formats") or []): r |= {"Seurat", "SeuratObject", "Matrix", "jsonlite"}
    if str(job.get("cell_metadata") or "").lower().endswith((".xlsx", ".xls")): py.add("openpyxl")
    if res is not None:
        rd = res.outdir / "report"
        if (res.outdir / "figures").is_dir() and any((res.outdir / "figures").iterdir()): py.add("matplotlib")
        if rd.is_dir() and any(rd.glob("*.pptx")): py |= {"python-pptx", "pillow", "matplotlib"}
        if rd.is_dir() and any(rd.glob("*.docx")): py |= {"python-docx", "matplotlib"}
    return py, r, tl


def collect(res=None, log=None, only_used=True):
    """res: a report.Results (or None). only_used: list only what this run used; otherwise everything ursoDATA can use."""
    log = log or (lambda m: None)
    job = dict(res.job) if res is not None else {}
    log("Package report: reading Python packages")
    m = machine_info(); py = python_packages()
    upy, ur, ut = used(job, res)
    has = bool(job); only = bool(only_used and has)
    log("Package report: asking the command-line tools for their versions")
    tools = tool_versions(ut if only else None)
    need_r = (not only) or bool(ur)
    if need_r: log("Package report: asking R for its version and packages (a few seconds)")
    r = r_info(job) if need_r else dict(rscript="", version="(not used)", platform="", running="", blas="", lapack="", lib="", bioc="", packages={})
    for x in py: x["used"] = x["name"] in upy
    for x in tools: x["used"] = x["name"] in ut
    rp = [dict(name=n, version=r["packages"].get(n, ""), installed=bool(r["packages"].get(n)), what=w, used=n in ur) for n, w in R_PACKAGES]
    proj = None
    if res is not None:
        f = res.facts()
        try:
            from .methods import methods as _m
            meth = _m(res, m["ursodata"])[0]
        except Exception:
            meth = ""
        proj = dict(name=res.name, outdir=str(res.outdir), cells=(f"{f['n_cells']:,} cells × {f['n_genes']:,} genes" if f.get("n_cells") and f.get("n_genes") else ""),
                    samples=str(f.get("n_samples") or ""), reference=f.get("reference") or "", method=meth, settings=run_settings(job) if job else [])
    if only:
        py = [x for x in py if x["used"]]; rp = [x for x in rp if x["used"]]; tools = [x for x in tools if x["used"]]
    return dict(machine=m, python=py, r=r, r_packages=rp, tools=tools, project=proj, generated=time.strftime("%Y-%m-%d %H:%M"),
                has_project=has, only_used=only, used_col=has and not only)


def session_text(info):
    """The sessionInfo()-style block at the top of the report."""
    m, r = info["machine"], info["r"]
    lines = [f"ursoDATA {m['ursodata']}" + (f" (git {m['git']})" if m["git"] else ""),
             f"Python {m['python']} {m['python_build']}".rstrip(),
             f"R: {r['version'] or 'not found'}"]
    if r.get("platform"): lines.append(f"Platform: {r['platform']}")
    lines.append(f"Running under: {r.get('running') or m['os']} ({m['machine']}, {m['cpus']} CPUs" + (f", {m['memory']} RAM" if m["memory"] else "") + ")")
    if m["env"]: lines.append(f"Conda environment: {m['env']} ({m['prefix']})")
    if r.get("bioc"): lines.append(f"Bioconductor: {r['bioc']}")
    lines.append(f"Locale: {m['locale'] or '-'}    Time zone: {m['timezone']}")
    for lab, lst in (("Python packages", info["python"]), ("R packages", info["r_packages"]), ("Command-line tools", info["tools"])):
        if any(x["installed"] for x in lst):
            lines.append(""); lines.append(f"{lab} used in this analysis:" if info["only_used"] else f"{lab}:")
            lines += textwrap.wrap("  ".join(f"{x['name']}_{x['version']}" for x in lst if x["installed"]), 92, break_on_hyphens=False)
    return lines


def _pkg_rows(lst, used_col, first="Package"):
    rows = []
    for x in lst:
        row = [x["name"], x["version"] if x["installed"] else "–", "installed" if x["installed"] else "not installed"]
        if used_col: row.append("yes" if x.get("used") else "")
        rows.append(row + [x["what"]])
    return [first, "Version", "Status"] + (["Used here"] if used_col else []) + ["Used for"], rows


def _machine_rows(info):
    m, r = info["machine"], info["r"]
    rows = [("ursoDATA", m["ursodata"] + (f" (git {m['git']})" if m["git"] else "") + " · https://github.com/ursomics/ursoDATA"),
            ("Operating system", m["os"]), ("Platform", m["platform"]), ("Processor", f"{m['machine']}, {m['cpus']} CPUs"), ("Memory", m["memory"] or "-"),
            ("Python", f"{m['python']} ({m['python_exe']})"), ("Conda environment", f"{m['env']} ({m['prefix']})" if m["env"] else "not a conda environment"),
            ("R", r["version"] or "not found"), ("Rscript", r["rscript"] or "-")]
    if r.get("bioc"): rows.append(("Bioconductor", r["bioc"]))
    if r.get("lib"): rows.append(("R library", r["lib"]))
    rows.append(("Locale / time zone", f"{m['locale'] or '-'} / {m['timezone']}"))
    return rows


def _project_rows(pr):
    rows = [("Run", pr["name"]), ("Output folder", pr["outdir"])]
    for k, lab in (("cells", "Data"), ("samples", "Samples"), ("reference", "Reference")):
        if pr[k]: rows.append((lab, pr[k]))
    return rows


# ---------------------------------------------------------------------------------------------------- writers
def build(res=None, fmt="docx", out=None, log=None, only_used=True):
    fmt = fmt.lower().lstrip(".")
    if fmt not in ("docx", "pdf"): raise ValueError("Format must be docx or pdf")
    if fmt == "docx" and importlib.util.find_spec("docx") is None:
        raise RuntimeError("python-docx is not installed. Choose PDF, or install python-docx.")
    log = log or print
    info = collect(res, log, only_used)
    if out is None:
        base = res.report_dir() if res is not None else Path.home() / "ursodata_out" / "report"
        base.mkdir(parents=True, exist_ok=True)
        from .plots import slug
        out = base / f"{slug(res.name) if res is not None else 'ursodata'}_packages.{fmt}"
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    (_docx if fmt == "docx" else _pdf)(info, out)
    log(f"Package report → {out}")
    return str(out)


def _subtitle(info):
    what = ("only the packages and tools this analysis actually used" if info["only_used"] else
            "every package and tool ursoDATA can use" + (", with the ones this analysis used marked" if info["has_project"] else ""))
    return f"Generated {info['generated']} · sessionInfo-style record of the software behind this analysis · {what}"


def _pkg_heading(info, lang):
    lab = "tools" if lang == "Command-line" else "packages"
    return f"{lang} {lab} used in this analysis" if info["only_used"] else f"{lang} {lab}"


def _title(info):
    pr = info["project"]
    return "ursoDATA package report" + (f": {pr['name']}" if pr else "")


def _docx(info, out):
    from docx import Document
    from ._office import fix_templates; fix_templates("docx")
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor, Cm

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(1.8); sec.top_margin = sec.bottom_margin = Cm(1.6)
    st = doc.styles["Normal"]; st.font.name = "Arial"; st.font.size = Pt(10)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    acc = RGBColor.from_string(ACCENT[1:]); mute = RGBColor.from_string(MUTE[1:])

    def heading(text, size=14, color=acc, space=10):
        para = doc.add_paragraph(); para.paragraph_format.space_before = Pt(space); para.paragraph_format.space_after = Pt(4)
        r = para.add_run(text); r.bold = True; r.font.size = Pt(size); r.font.color.rgb = color
        return para

    def shade(cell, hexcolor):
        tcpr = cell._tc.get_or_add_tcPr(); s = OxmlElement("w:shd")
        s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), hexcolor.lstrip("#")); tcpr.append(s)

    def table(hdr, rows, widths=None, size=8.5):
        t = doc.add_table(rows=1, cols=len(hdr)); t.alignment = WD_TABLE_ALIGNMENT.LEFT; t.style = "Table Grid"
        for j, h in enumerate(hdr):
            c = t.rows[0].cells[j]; c.text = ""; r = c.paragraphs[0].add_run(str(h)); r.bold = True; r.font.size = Pt(size)
            shade(c, HEAD)
        for i, row in enumerate(rows):
            cells = t.add_row().cells
            for j, v in enumerate(row):
                cells[j].text = ""; r = cells[j].paragraphs[0].add_run(str(v)); r.font.size = Pt(size)
                if j == 0:
                    r.bold = True
                if str(v) == "not installed":
                    r.italic = True
                if i % 2:
                    shade(cells[j], STRIPE)
        if widths:
            for row in t.rows:
                for j, w in enumerate(widths):
                    row.cells[j].width = Cm(w)
        return t

    p0 = doc.add_paragraph(); r = p0.add_run(_title(info)); r.bold = True; r.font.size = Pt(20)
    p1 = doc.add_paragraph(); r = p1.add_run(_subtitle(info)); r.font.size = Pt(9.5); r.font.color.rgb = mute

    heading("Session info")
    para = doc.add_paragraph(); para.paragraph_format.space_after = Pt(0)
    for i, line in enumerate(session_text(info)):
        r = para.add_run(line); r.font.name = "Menlo"; r._element.rPr.rFonts.set(qn("w:eastAsia"), "Menlo"); r.font.size = Pt(8)
        if i < len(session_text(info)) - 1:
            r.add_break()

    heading("Machine")
    table(["Item", "Value"], _machine_rows(info), [4.2, 13.2], 9)

    hp = info["used_col"]
    w = [3.2, 2.4, 2.2, 1.6, 8.0] if hp else [3.4, 2.6, 2.4, 9.0]
    heading(_pkg_heading(info, "Python"))
    table(*_pkg_rows(info["python"], hp), w)
    heading(_pkg_heading(info, "R"))
    if not info["r_packages"]:
        doc.add_paragraph("No R package was used in this analysis.")
    else:
        if not info["r"]["rscript"]:
            doc.add_paragraph("R (Rscript) was not found on this machine, so no R package is available. The Seurat .rds output needs it.")
        table(*_pkg_rows(info["r_packages"], hp), w)
    heading(_pkg_heading(info, "Command-line"))
    if not info["tools"]:
        doc.add_paragraph("No command-line tool was used in this analysis (it started from existing pipeline output).")
    else:
        table(*_pkg_rows(info["tools"], hp, "Tool"), w)

    pr = info["project"]
    heading("Methods and settings of this run")
    if not pr:
        doc.add_paragraph("No results folder was loaded, so only the machine and packages are listed.")
    else:
        table(["Item", "Value"], _project_rows(pr), [4.2, 13.2], 9)
        if pr["method"]:
            heading("Methods", 11.5, RGBColor.from_string(DARK[1:]), 8); doc.add_paragraph(pr["method"]).paragraph_format.space_after = Pt(4)
        if pr["settings"]:
            heading("Settings", 11.5, RGBColor.from_string(DARK[1:]), 8); table(["Setting", "Value"], pr["settings"], [7.0, 10.4], 8.5)

    foot = sec.footer.paragraphs[0]; r = foot.add_run(f"ursoDATA {info['machine']['ursodata']} · {info['generated']} · © 2026 J. Ursus (@ursomics)")
    r.font.size = Pt(8); r.font.color.rgb = mute
    doc.save(str(out))


def _pdf(info, out):
    """A4 pages drawn with matplotlib: headings, the sessionInfo block and striped tables that wrap and continue on the next page."""
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure

    W, H = 8.27, 11.69; L, R_, T, B = 0.7, 0.7, 0.75, 0.75
    CW = W - L - R_
    from matplotlib import font_manager as _fm
    _have = {x.name for x in _fm.fontManager.ttflist}
    FONT = "Arial" if "Arial" in _have else "DejaVu Sans"; MONO = "Menlo" if "Menlo" in _have else "DejaVu Sans Mono"
    pdf = PdfPages(str(out), metadata={"Title": _title(info), "Creator": f"ursoDATA {info['machine']['ursodata']}"})
    state = dict(fig=None, y=0.0, page=0)

    def new_page():
        if state["fig"] is not None:
            finish()
        f = Figure(figsize=(W, H)); state["fig"] = f; state["y"] = H - T; state["page"] += 1

    def finish():
        f = state["fig"]
        f.text(L / W, 0.4 / H, f"ursoDATA {info['machine']['ursodata']} · {info['generated']} · © 2026 J. Ursus (@ursomics)", fontsize=7, color=MUTE, family=FONT)
        f.text((W - R_) / W, 0.4 / H, f"page {state['page']}", fontsize=7, color=MUTE, family=FONT, ha="right")
        pdf.savefig(f); state["fig"] = None

    def need(h):
        if state["fig"] is None or state["y"] - h < B:
            new_page()

    def put(x, y, s, size, color=DARK, bold=False, family=FONT):
        state["fig"].text(x / W, y / H, s, fontsize=size, color=color, family=family, fontweight="bold" if bold else "normal", va="top")

    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.font_manager import FontProperties
    rend = FigureCanvasAgg(Figure(dpi=72)).get_renderer()
    _w = {}

    def width(s, size, mono=False, bold=False):
        """Width of the text in inches, measured with the font the PDF uses."""
        k = (s, size, mono, bold)
        if k not in _w:
            fp = FontProperties(family=MONO if mono else FONT, size=size, weight="bold" if bold else "normal")
            _w[k] = rend.get_text_width_height_descent(s, fp, ismath=False)[0] / 72
        return _w[k]

    def wrap(s, width_in, size, mono=False, bold=False):
        """Lines that fit `width_in`, measured (so the row and band heights always match the text)."""
        out_ = []
        for part in str(s).split("\n"):
            words, line = part.split(" "), ""
            for wd in words:
                cand = wd if not line else f"{line} {wd}"
                if width(cand, size, mono, bold) <= width_in:
                    line = cand; continue
                if line:
                    out_.append(line)
                while width(wd, size, mono, bold) > width_in and len(wd) > 1:   # a word longer than the cell: break it
                    k = len(wd)
                    while k > 1 and width(wd[:k], size, mono, bold) > width_in:
                        k -= 1
                    out_.append(wd[:k]); wd = wd[k:]
                line = wd
            out_.append(line)
        return out_ or [""]

    def para(s, size=9.5, color=DARK, bold=False, gap=0.06, mono=False):
        lh = size * 1.35 / 72
        for line in wrap(s, CW, size, mono):
            need(lh); put(L, state["y"], line, size, color, bold, MONO if mono else FONT); state["y"] -= lh
        state["y"] -= gap

    def heading(s, size=13, color=ACCENT, before=0.18):
        need(before + size * 1.6 / 72 + 0.3); state["y"] -= before
        put(L, state["y"], s, size, color, True); state["y"] -= size * 1.5 / 72

    def rule(y, lw):
        """Thin black line across the text width at height y (inches), placed in the same coordinates as the text."""
        from matplotlib.lines import Line2D
        f = state["fig"]
        f.lines.append(Line2D([L / W, (W - R_) / W], [y / H, y / H], transform=f.transFigure, color="black", linewidth=lw, figure=f))

    def table(hdr, rows, fracs, size=7.5):
        widths = [f * CW for f in fracs]; lh = size * 1.3 / 72; pad = 0.05

        def lines(cells, kind):
            return [wrap(c, w - 2 * pad, size, bold=(kind == "hdr" or j == 0)) for j, (c, w) in enumerate(zip(cells, widths))]

        def row_h(cells, kind="row"):
            return max(len(x) for x in lines(cells, kind)) * lh + 2 * pad

        def draw(cells, kind):
            h = row_h(cells, kind); f = state["fig"]; y = state["y"]
            if kind == "hdr":   # plain white table: a thin black rule above and below the header, no shading
                rule(y, 0.8); rule(y - h, 0.6)
            x = L
            for j, ((c, w), ls) in enumerate(zip(zip(cells, widths), lines(cells, kind))):
                col = DARK
                for i, ln in enumerate(ls):   # one text per line at a fixed spacing: the band height is exactly lines × lh
                    put(x + pad, y - pad - i * lh, ln, size, col, kind == "hdr" or j == 0)
                x += w
            state["y"] -= h

        need(row_h(hdr, "hdr") + row_h([str(x) for x in rows[0]]) if rows else row_h(hdr, "hdr")); draw(hdr, "hdr")
        for i, r in enumerate(rows):
            r = [str(x) for x in r]
            if state["y"] - row_h(r) < B:
                rule(state["y"], 0.6); new_page(); draw(hdr, "hdr")
            draw(r, "row")
        rule(state["y"], 0.6)
        state["y"] -= 0.12

    new_page()
    put(L, state["y"], _title(info), 18, DARK, True); state["y"] -= 0.36
    para(_subtitle(info), 9, MUTE)
    heading("Session info")
    for line in session_text(info):
        para(line, 7.5, DARK, gap=0, mono=True)
    heading("Machine")
    table(["Item", "Value"], _machine_rows(info), [0.24, 0.76], 8)
    hp = info["used_col"]
    fr = [0.17, 0.13, 0.13, 0.09, 0.48] if hp else [0.18, 0.14, 0.14, 0.54]
    heading(_pkg_heading(info, "Python")); table(*_pkg_rows(info["python"], hp), fr)
    heading(_pkg_heading(info, "R"))
    if not info["r_packages"]:
        para("No R package was used in this analysis.")
    else:
        if not info["r"]["rscript"]:
            para("R (Rscript) was not found on this machine, so no R package is available. The Seurat .rds output needs it.")
        table(*_pkg_rows(info["r_packages"], hp), fr)
    heading(_pkg_heading(info, "Command-line"))
    if not info["tools"]:
        para("No command-line tool was used in this analysis (it started from existing pipeline output).")
    else:
        table(*_pkg_rows(info["tools"], hp, "Tool"), fr)
    pr = info["project"]
    heading("Methods and settings of this run")
    if not pr:
        para("No results folder was loaded, so only the machine and packages are listed.")
    else:
        table(["Item", "Value"], _project_rows(pr), [0.24, 0.76], 8)
        if pr["method"]:
            heading("Methods", 11, DARK, 0.12); para(pr["method"], 9)
        if pr["settings"]:
            heading("Settings", 11, DARK, 0.12); table(["Setting", "Value"], pr["settings"], [0.42, 0.58])
    finish(); pdf.close()
