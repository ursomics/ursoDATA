"""Installing and running the command-line programs on Windows.

Bioconda has no Windows builds, but these do work there: R and Seurat (conda-forge), MultiQC (Python), FastQC (Java) and
kb-python, which brings its own kallisto.exe and bustools.exe. They go into ~/.ursodata/tools, away from any conda or R that is
already on the computer. STAR, salmon, simpleaf and TRUST4 are only made for Mac and Linux."""
from __future__ import annotations
import contextlib, hashlib, io, os, shutil, subprocess, sys, tarfile
from pathlib import Path

PKGS = {   # the program as the app calls it -> conda packages
    "kb": ["pip", "numpy", "pandas", "scipy", "anndata", "h5py", "loompy", "numba", "joblib", "shortuuid", "tqdm", "typing-extensions",
           "jinja2", "nbconvert", "nbformat", "plotly", "requests", "scikit-learn", "biopython"],
    "fastqc": ["openjdk=17", "multiqc"],
    "multiqc": ["multiqc"],
    "Rscript": ["r-base>=4.3"],
    "Seurat": ["r-seurat>=5", "r-hdf5r", "r-jsonlite", "r-matrix"],
}
PYTHON = "python=3.12"
KB = ["kb-python==0.30.2", "ngs-tools==1.8.6"]
MAMBA = ("https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-1/micromamba-win-64.exe",
         "6435d25936a58e4c23c83429f5e9d925405929725a10107aa2c6b38527eadb79")
FASTQC = ("https://conda.anaconda.org/bioconda/noarch/fastqc-0.12.1-hdfd78af_0.tar.bz2",
          "7cc26225d590540ae95cd24940ff42f2da7479dd4cd22ae9ab9298665d06790c", "opt/fastqc-0.12.1/")
REASON = "STAR, salmon, simpleaf and TRUST4 are only made for Mac and Linux. On Windows, kallisto | bustools counts single-cell FASTQ files."
# ngs-tools loads pysam at the start, but only its BAM functions use it, and kb does not need those for FASTQ files.
PYSAM = '''"""Stands in for pysam, which does not exist for Windows. Put here by ursoDATA for kb-python, which only needs it for BAM files."""
def __getattr__(name):
    if name.startswith("__"): raise AttributeError(name)
    def __init__(self, *a, **k): raise RuntimeError("BAM files need pysam, which does not exist for Windows.")
    return type(name, (), {"__init__": __init__})
'''
# kb takes the drive letter of C:\\... for the start of a web address ("unknown url type: c").
KB_START = '''"""Starts kb-python on Windows. Put here by ursoDATA: C:/genome.fa is a file, not a web address of the type "c"."""
import urllib.parse as U
_urlparse = U.urlparse
def urlparse(*a, **k):
    r = _urlparse(*a, **k); return r._replace(scheme="") if len(r.scheme) == 1 else r
U.urlparse = urlparse
if __name__ == "__main__":
    from kb_python.main import main
    main()
'''
OURS = {"pysam.py": PYSAM, "ursodata_kb.py": KB_START}


def bins(prefix) -> list:
    """The folders `conda activate` puts on PATH: the programs find their DLLs there."""
    p = Path(prefix); return [str(x) for x in (p, p / "Library" / "mingw-w64" / "bin", p / "Library" / "usr" / "bin", p / "Library" / "bin", p / "Scripts")]


def mamba() -> Path:
    from .paths import data_home
    return data_home() / "micromamba" / "micromamba.exe"


def cache() -> dict:
    """The packages are unpacked in a folder with a short name: some hold paths of 223 letters, and Windows stops at 260.
    PATH is the usual one: micromamba must not pick up DLLs from the folder it is just filling."""
    return dict(PATH=os.environ.get("PATH", ""), CONDA_PKGS_DIRS=str(Path(os.environ.get("ProgramData") or "C:/ProgramData") / "ursoDATA"))


def _download(url, sha) -> bytes:
    from .net import urlopen
    with urlopen(url, timeout=120) as r: b = r.read()
    if hashlib.sha256(b).hexdigest() != sha: raise RuntimeError(f"The download is not complete or was changed on the way: {url}")
    return b


def get_mamba(log) -> str:
    """micromamba: one small program that installs conda packages, so conda itself isn't needed."""
    f = mamba()
    if not f.exists():
        log("Downloading micromamba, which installs the packages"); f.parent.mkdir(parents=True, exist_ok=True)
        t = f.with_suffix(".part"); t.write_bytes(_download(*MAMBA)); t.replace(f)
    return str(f)


def install(names, prefix, log, run) -> None:
    prefix = Path(prefix); exe = get_mamba(log); new = not (prefix / "conda-meta").is_dir()
    pk = list(dict.fromkeys([PYTHON, *(p for n in names for p in PKGS[n])]))
    run([exe, "create" if new else "install", "-y", "--no-pyc", "-p", prefix, "-c", "conda-forge", "-c", "bioconda", *pk], log=log, env=cache())
    if "fastqc" in names: _fastqc(prefix, log)
    if "kb" in names:
        run([prefix / "python.exe", "-m", "pip", "install", "--no-input", "--no-deps", "--disable-pip-version-check", *KB], log=log)
        for n, x in OURS.items(): (prefix / "Lib" / "site-packages" / n).write_text(x, encoding="utf-8")


def _fastqc(prefix, log):
    """FastQC's conda package has a link in it that Windows refuses, so its files are unpacked here."""
    url, sha, top = FASTQC; out = prefix / "opt" / "fastqc"; log(f"Downloading FastQC: {url}"); b = _download(url, sha)
    shutil.rmtree(out, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(b), mode="r:bz2") as t:
        for m in t:
            rel = m.name[len(top):]
            if not (m.isfile() and m.name.startswith(top) and rel) or ".." in rel.split("/"): continue
            f = out / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(t.extractfile(m).read())
    (prefix / "Scripts").mkdir(exist_ok=True)
    (prefix / "Scripts" / "fastqc.bat").write_text('@echo off\r\nset "F=%~dp0..\\opt\\fastqc"\r\n"%~dp0..\\Library\\bin\\java.exe" -Djava.awt.headless=true -Dfastqc.show_version=true '
                                                   '-cp "%F%;%F%\\htsjdk.jar;%F%\\jbzip2-0.9.jar;%F%\\cisd-jhdf5.jar" uk.ac.babraham.FastQC.FastQCApplication\r\n', encoding="ascii", newline="")


def extra(prefix) -> list:
    """Programs that are there but that conda doesn't know about."""
    p = Path(prefix); return [n for n, f in (("kb", p / "Scripts" / "kb.exe"), ("fastqc", p / "opt" / "fastqc")) if f.exists()]


def remove(name, prefix, log, run) -> None:
    p = Path(prefix)
    if name == "kb":
        run([p / "python.exe", "-m", "pip", "uninstall", "-y", "kb-python", "ngs-tools"], log=log); [(p / "Lib" / "site-packages" / n).unlink(missing_ok=True) for n in OURS]
    else: shutil.rmtree(p / "opt" / "fastqc"); (p / "Scripts" / "fastqc.bat").unlink(missing_ok=True)


def command(cmd, prefix) -> list:
    """How a program is really started. FastQC's own starter is a Perl script: here Java is started directly, with the same settings."""
    if cmd[0] == "kb" and (Path(prefix) / "Lib" / "site-packages" / "ursodata_kb.py").exists(): return [str(Path(prefix) / "python.exe"), "-m", "ursodata_kb", *cmd[1:]]
    d = Path(prefix) / "opt" / "fastqc"
    if cmd[0] != "fastqc" or not d.is_dir(): return cmd
    a, files, opt = list(cmd[1:]), [], {"--threads": "1", "--outdir": "."}
    while a:
        x = a.pop(0)
        if x in opt: opt[x] = a.pop(0)
        else: files.append(x)
    n = max(1, min(int(opt["--threads"]), 6)); cp = ";".join([str(d), *(str(d / j) for j in ("htsjdk.jar", "jbzip2-0.9.jar", "cisd-jhdf5.jar"))])
    return [str(Path(prefix) / "Library" / "bin" / "java.exe"), f"-Xmx{512 * n + 512}m", "-Djava.awt.headless=true", f"-Dfastqc.output_dir={opt['--outdir']}",
            f"-Dfastqc.threads={n}", "-cp", cp, "uk.ac.babraham.FastQC.FastQCApplication", *files]


@contextlib.contextmanager
def own_dlls():
    """The installed app looks for DLLs in its own folder first, and a program it starts would do the same and get the wrong ones."""
    if os.name != "nt" or not getattr(sys, "frozen", False): yield; return
    import ctypes
    k = ctypes.windll.kernel32; k.SetDllDirectoryW(None)
    try: yield
    finally: k.SetDllDirectoryW(getattr(sys, "_MEIPASS", None))


def quiet() -> dict:
    """No black console window for each program the app starts."""
    return dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt" else {}


def app_id() -> None:
    """The taskbar shows our own icon and name, not those of the program that runs us (python.exe)."""
    if os.name != "nt": return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ursoSOFT.ursoDATA")
    except (OSError, AttributeError): pass
