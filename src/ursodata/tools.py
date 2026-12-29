"""External-tool detection and subprocess running (logged, dry-run capable)."""
from __future__ import annotations
import os, re, shlex, shutil, subprocess, sys, time
from pathlib import Path
from typing import Callable, Optional, Sequence
from . import winpkgs as W

TOOLS = {
    "fastqc": "FastQC quality reports",
    "multiqc": "MultiQC summary of FastQC reports",
    "STAR": "STAR aligner / STARsolo (single-cell)",
    "hisat2": "HISAT2 aligner (bulk)",
    "hisat2-build": "HISAT2 indexer",
    "samtools": "BAM sorting/indexing",
    "featureCounts": "subread featureCounts (bulk counting after HISAT2)",
    "salmon": "Salmon quantification / alevin",
    "kallisto": "Kallisto (bulk quant)",
    "kb": "kb-python (Kallisto|bustools single-cell)",
    "simpleaf": "simpleaf (Alevin-fry wrapper)",
    "alevin-fry": "alevin-fry",
    # "cellranger" / "spaceranger": not used by this package (10x licence); only their output files are read.
    "run-trust4": "TRUST4 (BCR and TCR from VDJ FASTQ files)",
    "gffread": "gffread (transcriptome FASTA from genome+GTF)",
    "Rscript": "R (needed to write the Seurat .rds)",
}


WIN = os.name == "nt"
FROZEN = bool(getattr(sys, "frozen", False))   # running from the packaged ursoDATA.app


def tools_prefix() -> Path:
    """Where Install puts tools: the conda env running ursoDATA, or (packaged app) ~/.ursodata/tools."""
    if os.environ.get("URSO_TOOLS_PREFIX"):
        return Path(os.environ["URSO_TOOLS_PREFIX"]).expanduser()
    if not FROZEN and not WIN and (Path(sys.prefix) / "conda-meta").is_dir():
        return Path(sys.prefix)
    from .paths import data_home
    return data_home() / "tools"


def _env_bin() -> Path:
    return Path(sys.prefix) / ("Scripts" if os.name == "nt" else "bin")


def _ensure_env_bin_on_path() -> None:
    """Tools installed into the environment that runs ursoDATA (or the app's tools env) are found even if it was not 'activated'."""
    for b in (str(_env_bin()), str(tools_prefix() / ("Scripts" if WIN else "bin"))):
        if Path(b).is_dir() and b not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = b + os.pathsep + os.environ.get("PATH", "")


def detect_tools() -> dict:
    _ensure_env_bin_on_path()
    return {t: shutil.which(t) for t in TOOLS}


# ---------- one-click install of missing tools (conda/mamba, bioconda) ----------
# tool name (as shown in the UI) -> conda packages that provide it
CONDA_PKGS = {
    "STAR": ["star"],
    "kb": ["kb-python"],
    "salmon": ["salmon"],
    "simpleaf": ["simpleaf"],
    "alevin-fry": ["alevin-fry"],
    "fastqc": ["fastqc", "multiqc"],   # the Quality reports option uses both
    "multiqc": ["multiqc"],
    "hisat2": ["hisat2"], "hisat2-build": ["hisat2"],
    "samtools": ["samtools"],
    "featureCounts": ["subread"],
    "kallisto": ["kallisto"],
    "gffread": ["gffread"],
    "run-trust4": ["trust4"],
    "Rscript": ["r-base>=4.3"],
    "Seurat": ["r-seurat>=5", "r-hdf5r", "r-jsonlite", "r-matrix"],
}
if WIN: CONDA_PKGS = W.PKGS



def conda_exe() -> Optional[str]:
    """mamba / micromamba / conda executable, if any."""
    if WIN: return str(W.mamba())     # our own, downloaded by the first install
    cands = [os.environ.get("MAMBA_EXE"), os.environ.get("CONDA_EXE")]
    cands += [shutil.which(x) for x in ("mamba", "micromamba", "conda")]
    root = Path(sys.prefix)
    if root.parent.name == "envs":  # .../miniforge3/envs/<name>
        root = root.parent.parent
    for home in (root, Path.home() / "miniforge3", Path.home() / "mambaforge", Path.home() / "miniconda3", Path.home() / "anaconda3"):
        cands += [str(home / "bin" / x) for x in ("mamba", "conda")] + [str(home / "condabin" / "conda")]
    for c in cands:
        if c and Path(c).exists():
            return c
    return None


def install_info() -> dict:
    """What the UI needs to know before offering Install buttons."""
    exe = conda_exe(); prefix = tools_prefix()
    reason = ""
    if not exe:
        reason = "conda/mamba was not found. Install Miniforge, then create the ursodata environment (see README)."
    pk = dict(CONDA_PKGS)
    return dict(available=not reason, reason=reason, conda=exe, prefix=str(prefix), packages=pk, note=W.REASON if WIN else "")


import threading as _threading
_INSTALL_LOCK = _threading.Lock()


def _one_by_one(names, log) -> None:
    """Install each tool on its own (the caller holds the install lock, so it is handed over here)."""
    failed = []
    for n in names:
        _INSTALL_LOCK.release()
        try:
            install_tools([n], log=log)
        except Exception as e:
            log(f"{n}: {e}"); failed.append(n)
        finally:
            _INSTALL_LOCK.acquire()
    if failed:
        raise RuntimeError(f"These could not be installed: {', '.join(failed)}. The log says why.")


def install_tools(names: Sequence[str], log: Optional[Logger] = None) -> None:
    """Install tools into the environment running ursoDATA: <mamba|conda> install -p <prefix> -c conda-forge -c bioconda ..."""
    log = log or _default_log
    info = install_info()
    if not info["available"]:
        raise RuntimeError(info["reason"])
    unknown = [n for n in names if n not in CONDA_PKGS]
    if unknown:
        raise KeyError(f"No install recipe for {unknown}")
    pkgs = list(dict.fromkeys(p for n in names for p in CONDA_PKGS[n]))
    if not _INSTALL_LOCK.acquire(blocking=False):
        log("Another install is running; waiting for it to finish...")
        _INSTALL_LOCK.acquire()
    try:
        prefix = info["prefix"]; new = not (Path(prefix) / "conda-meta").is_dir()
        log(f"Installing {', '.join(names)} into {prefix} (this can take several minutes)")
        if not new and Path(prefix).resolve() == Path(sys.prefix).resolve():
            # Installing into the environment that runs ursoDATA: keep its Python version, so conda cannot swap Python
            # (that would drop pip-installed packages such as PySide6 and leave R libraries half-updated).
            pkgs = [f"python={sys.version_info.major}.{sys.version_info.minor}", *pkgs]
        cmd = [info["conda"], "create" if new else "install", "-y", "-p", prefix, "-c", "conda-forge", "-c", "bioconda", *pkgs]
        try:
            W.install(names, prefix, log, run) if WIN else run(cmd, log=log)
        except RuntimeError:
            if len(names) > 1:     # one program that cannot be installed here must not hold back the others
                log("Installing them together did not work. Trying one at a time...")
                return _one_by_one(names, log)
            import platform
            if sys.platform == "darwin" and platform.machine() == "arm64":
                log("Hint: some bioconda tools have no Apple Silicon (osx-arm64) build. Try installing them one at a time, "
                    "or use the Docker image / a Linux machine (see README).")
            raise
        _ensure_env_bin_on_path()
        if "Seurat" in names or "Rscript" in names:
            _SEURAT_CACHE.clear()
        missing = [n for n in names if n != "Seurat" and not shutil.which(n)]
        if missing:
            raise RuntimeError(f"Install finished but these are still not found on PATH: {missing}")
        log("Done.")
    finally:
        _INSTALL_LOCK.release()


# ---------- removing tools ----------
def _records(prefix) -> dict:
    """What conda installed in this folder: package name -> (names it needs, asked for by name)."""
    import json
    out = {}
    for f in sorted((Path(prefix) / "conda-meta").glob("*.json")):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
            asked = [x for x in [j.get("requested_spec"), *(j.get("requested_specs") or [])] if x and x != "None"]
            out[j["name"]] = ({d.split()[0].split("::")[-1] for d in j.get("depends") or []}, bool(asked))
        except (OSError, ValueError, KeyError, IndexError):
            continue
    return out


def _closure(start, links) -> set:
    seen, todo = set(), list(start)
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n); todo += links.get(n, ())
    return seen


def _pkg_name(spec): return re.split(r"[<>=! ]", spec, maxsplit=1)[0]


def removable() -> dict:
    """tool name -> the conda folders ursoDATA may remove it from (its own tools folder, and the environment running it)."""
    if not conda_exe():
        return {}
    found = {}
    for p in dict.fromkeys([Path(tools_prefix()).resolve(), *([] if FROZEN or WIN else [Path(sys.prefix).resolve()])]):
        have = {f.name.rsplit("-", 2)[0] for f in (p / "conda-meta").glob("*.json")}
        if WIN:
            for t in W.extra(p): found.setdefault(t, []).append(str(p))
        for t, pk in CONDA_PKGS.items():
            if not (WIN and t in ("kb", "fastqc")) and _pkg_name(pk[0]) in have: found.setdefault(t, []).append(str(p))
    return found


def removal_plan(name: str, prefix) -> dict:
    """What removing a tool from this folder takes along: its package, everything that needs it, and (only in ursoDATA's own
    tools folder) what came with it and nothing else uses. `tools`: the other ursoDATA tools that go too."""
    if WIN and name in ("kb", "fastqc"): return dict(packages=[name], tools=[], prefix=str(prefix), own=True)
    rec = _records(prefix); prefix = Path(prefix).resolve(); own = prefix != Path(sys.prefix).resolve()
    needs = {n: {d for d in v[0] if d in rec} for n, v in rec.items()}; used_by = {}
    for n, ds in needs.items():
        for d in ds: used_by.setdefault(d, set()).add(n)
    first = _pkg_name(CONDA_PKGS[name][0])
    if first not in rec:
        return dict(packages=[], tools=[], prefix=str(prefix))
    gone = _closure([first], used_by)
    if own:
        came = {_pkg_name(p) for t, pk in CONDA_PKGS.items() if _pkg_name(pk[0]) in gone for p in pk}
        firsts = {_pkg_name(pk[0]) for t, pk in CONDA_PKGS.items() if t not in ("alevin-fry", "kallisto", "multiqc")}
        roots = [n for n, v in rec.items() if n not in gone and (n in firsts or v[1] and n not in came)]
        gone |= _closure(gone | (came & set(rec)), needs) - _closure(roots, needs)
    if gone & {"conda", "mamba"} or (not own and "python" in gone):
        raise RuntimeError(f"{name} cannot be removed on its own from {prefix}.")
    also = [t for t, pk in CONDA_PKGS.items() if t != name and _pkg_name(pk[0]) in gone and _pkg_name(pk[0]) != first]
    return dict(packages=sorted(gone), tools=also, prefix=str(prefix))


def remove_tools(name: str, log: Optional[Logger] = None) -> None:
    """Remove one tool from ursoDATA's folders. The list of packages is worked out above, so conda removes exactly those."""
    log = log or _default_log; exe = conda_exe(); where = removable().get(name)
    if not where:
        raise RuntimeError(f"{name} was not installed by ursoDATA, so ursoDATA cannot remove it.")
    if not _INSTALL_LOCK.acquire(blocking=False):
        log("Another install is running; waiting for it to finish...")
        _INSTALL_LOCK.acquire()
    try:
        for prefix in where:
            plan = removal_plan(name, prefix)
            if not plan["packages"]: continue
            log(f"Removing {name} from {prefix}: {', '.join(plan['packages'])}")
            W.remove(name, prefix, log, run) if plan.get("own") else run([exe, "remove", "-y", "-p", prefix, "--force", *plan["packages"]], log=log)
        _SEURAT_CACHE.clear()
        log("Done.")
    finally:
        _INSTALL_LOCK.release()


_SEURAT_CACHE: dict = {}
_SEURAT_WHY: dict = {"msg": ""}   # why the last Seurat check failed (shown in the app log)


def r_has_seurat(rscript: str = "Rscript", refresh: bool = False) -> bool:
    """True if R has Seurat >= 5 installed (cached; uses packageVersion so the package is not loaded).
    Uses the same Rscript that detect_tools() finds (the ursoDATA environment first), so the green Rscript row
    and the Seurat row always talk about the same R."""
    import re
    _ensure_env_bin_on_path()
    path = shutil.which(rscript) or (rscript if Path(rscript).exists() else None)
    key = path or rscript
    if key in _SEURAT_CACHE and not refresh:
        return _SEURAT_CACHE[key]
    ok = False
    if path:
        try:
            r = subprocess.run([path, "-e", "cat('URSO_SEURAT=', as.character(packageVersion('Seurat')), '\\n', sep = '')"],
                               capture_output=True, text=True, timeout=120, env=tool_env(), **W.quiet())
            m = re.search(r"URSO_SEURAT=(\d+)\.", r.stdout)
            ok = bool(m) and int(m.group(1)) >= 5
            if m and not ok:
                SEURAT_WHY = f"{path} has Seurat {m.group(1)}.x; ursoDATA needs Seurat 5 or newer."
            elif not ok:
                tail = (r.stderr or r.stdout).strip().splitlines()[-1:] or ["no output"]
                SEURAT_WHY = f"{path} cannot load Seurat: {tail[0]}"
            else:
                SEURAT_WHY = ""
        except Exception as e:
            ok = False; SEURAT_WHY = f"{path}: {e}"
    else:
        SEURAT_WHY = "Rscript was not found."
    _SEURAT_WHY["msg"] = SEURAT_WHY
    _SEURAT_CACHE[key] = ok
    return ok


def simpleaf_ready(log=None) -> None:
    """simpleaf refuses to run (exit 1) until ALEVIN_FRY_HOME is set and `simpleaf set-paths` has run once."""
    if not os.environ.get("ALEVIN_FRY_HOME"):
        from .paths import data_home
        os.environ["ALEVIN_FRY_HOME"] = str(data_home() / "alevin_fry_home")
    home = Path(os.environ["ALEVIN_FRY_HOME"]); home.mkdir(parents=True, exist_ok=True)
    if not (home / "simpleaf_info.json").exists() and shutil.which("simpleaf"):
        run(["simpleaf", "set-paths"], log=log, cwd=str(home))


Logger = Callable[[str], None]


def _default_log(msg: str) -> None:
    print(msg, flush=True)


def tool_env() -> dict:
    """Environment for external tools. The installed app starts with a bare environment (no conda activation) and
    PyInstaller's own library paths, which Java (FastQC), Perl and R tools can trip over: give them what
    `conda activate` would (JAVA_HOME, a UTF-8 locale) and drop the app-internal library paths."""
    e = os.environ.copy()
    _ensure_env_bin_on_path(); e["PATH"] = os.environ["PATH"]
    if WIN:
        e["PATH"] = os.pathsep.join([*W.bins(tools_prefix()), e["PATH"]]); e.update(PYTHONUTF8="1", PYTHONNOUSERSITE="1"); e.setdefault("MAMBA_ROOT_PREFIX", str(W.mamba().parent))
    if FROZEN:
        for k in ("DYLD_LIBRARY_PATH", "LD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH", "PYTHONHOME", "PYTHONPATH", "TCL_LIBRARY", "TK_LIBRARY"):
            orig = e.pop(k + "_ORIG", None)
            if orig is not None: e[k] = orig
            else: e.pop(k, None)
    if not e.get("JAVA_HOME"):
        for pre in (tools_prefix(), Path(sys.prefix)):
            for jh in (pre / "lib" / "jvm", pre):
                if (jh / "bin" / "java").exists():
                    e["JAVA_HOME"] = str(jh); break
            if e.get("JAVA_HOME"): break
    if not WIN and not e.get("LANG") and not e.get("LC_ALL"):
        e["LANG"] = "en_US.UTF-8"
    return e


def star_read_cmd(files) -> list:
    """STAR's --readFilesCommand for these FASTQ. Not `zcat`: on macOS /usr/bin/zcat only opens .Z files, so
    STAR read 0 reads there whenever the conda gzip was not first on PATH (the installed app). `gzip -cd` works
    on macOS, Linux and with the conda gzip alike."""
    fs = [str(f) for f in (files or [])]
    return ["--readFilesCommand", "gzip", "-cd"] if any(f.endswith(".gz") for f in fs) else []


def star_check_reads(outdir, log=None) -> None:
    """Stop with a clear message when STAR finished but read no reads at all (empty matrix further on)."""
    import re as _re
    p = Path(outdir) / "Log.final.out"
    if not p.exists(): return
    m = _re.search(r"Number of input reads \|\s*(\d+)", p.read_text(errors="ignore"))
    if m and int(m.group(1)) == 0:
        raise RuntimeError(f"STAR read 0 reads from the FASTQ files (see {p.parent / 'Log.out'}). "
                           "Check that the files open (gzip -t <file>) and are not empty or cloud-only.")


class Stopped(BaseException):
    """The person pressed Stop: the log raises it, so the run ends at its next step.
    A BaseException, so code that retries or skips on ordinary errors does not swallow it."""


def _stop_tree(p):
    """Stop a command and what it started (a shell line runs several programs)."""
    import signal
    try:
        if os.name == "nt": subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=15, **W.quiet())
        else: os.killpg(p.pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError): pass
    try: p.wait(timeout=8)
    except subprocess.TimeoutExpired:
        try: p.kill() if os.name == "nt" else os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass


def run(cmd: Sequence, log: Optional[Logger] = None, cwd: Optional[str] = None,
        dry_run: bool = False, env: Optional[dict] = None, check: bool = True) -> int:
    """Run a command, streaming output to `log`. In dry_run mode only log the command."""
    log = log or _default_log
    cmd = [str(c) for c in cmd]
    log("$ " + " ".join(shlex.quote(c) for c in cmd))
    if dry_run:
        return 0
    if not shutil.which(cmd[0]) and not Path(cmd[0]).exists():
        raise FileNotFoundError(f"'{cmd[0]}' not found on PATH. Install it (conda/Docker, see README) or set its full path.")
    e = tool_env(); e.update(env or {})
    if WIN: cmd = W.command(cmd, tools_prefix())
    with W.own_dlls():
        p = subprocess.Popen(cmd, cwd=cwd, env=e, stdin=subprocess.DEVNULL if WIN else None, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                             encoding="utf-8" if WIN else None, errors="replace", start_new_session=not WIN, **W.quiet())   # its own group, so Stop also ends the programs it starts
    import threading, time
    last = [time.time()]; t0 = time.time(); done = threading.Event()

    def _beat():  # conda/mamba print nothing while downloading or linking when not on a terminal; show it is alive
        while not done.wait(20):
            if time.time() - last[0] >= 20:
                log(f"… still working ({int(time.time() - t0) // 60} min {int(time.time() - t0) % 60:02d} s). Downloading/installing can be quiet for a few minutes.")
                last[0] = time.time()
    threading.Thread(target=_beat, daemon=True).start()
    stop = getattr(log, "stop", None)     # a threading.Event of a run that can be stopped (see jobs.py)
    if stop is not None:
        def _watch():
            while not done.is_set():
                if stop.wait(0.3): return _stop_tree(p)
        threading.Thread(target=_watch, daemon=True).start()
    try:
        for line in p.stdout:  # type: ignore
            last[0] = time.time(); log(line.rstrip())
        rc = p.wait()
    finally:
        done.set()
    if stop is not None and stop.is_set(): raise Stopped("Stopped")
    if check and rc != 0:
        raise RuntimeError(f"Command failed (exit {rc}): {cmd[0]}")
    return rc


def need(tool: str) -> str:
    p = shutil.which(tool)
    if not p:
        raise FileNotFoundError(f"Required tool '{tool}' ({TOOLS.get(tool, '')}) was not found on PATH.")
    return p
