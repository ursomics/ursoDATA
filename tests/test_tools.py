"""Installing and removing the command-line tools (conda itself is replaced by a recorder)."""
import json

import pytest

import ursodata.tools as T


def _env(tmp_path, monkeypatch, pkgs):
    d = tmp_path / "tools" / "conda-meta"; d.mkdir(parents=True)
    for n, (needs, asked) in pkgs.items():
        (d / f"{n}-1.0-0.json").write_text(json.dumps(dict(name=n, depends=needs, requested_spec=n if asked else "None")))
    calls = []
    monkeypatch.setenv("URSO_TOOLS_PREFIX", str(tmp_path / "tools")); monkeypatch.setattr(T, "conda_exe", lambda: "conda")
    monkeypatch.setattr(T, "run", lambda cmd, log=None, **k: calls.append(cmd))
    return tmp_path / "tools", calls


PK = {"simpleaf": (["alevin-fry >=0.1", "piscem", "libcxx"], True), "alevin-fry": (["libcxx"], False), "piscem": ([], False), "libcxx": ([], False),
      "salmon": (["libcxx >=19"], True), "r-base": ([], True), "r-seurat": (["r-base >=4", "r-matrix", "r-sp"], True), "r-matrix": (["r-base"], True),
      "r-sp": (["r-base"], False), "my-own": (["r-base"], True)}


def test_plan(tmp_path, monkeypatch):
    p, _ = _env(tmp_path, monkeypatch, PK); plan = lambda n: T.removal_plan(n, p)
    assert plan("simpleaf")["packages"] == ["alevin-fry", "piscem", "simpleaf"]        # libcxx stays: salmon needs it
    assert plan("salmon")["packages"] == ["salmon"] and plan("STAR")["packages"] == []
    assert plan("Seurat")["packages"] == ["r-matrix", "r-seurat", "r-sp"]
    r = plan("Rscript"); assert r["tools"] == ["Seurat"] and "my-own" in r["packages"] and "salmon" not in r["packages"]


def test_shared_environment_keeps_the_rest(tmp_path, monkeypatch):
    """In the environment that runs ursoDATA only the tool itself (and what needs it) goes."""
    p, _ = _env(tmp_path, monkeypatch, PK); monkeypatch.setattr(T.sys, "prefix", str(p))
    assert T.removal_plan("simpleaf", p)["packages"] == ["simpleaf"]


def test_remove(tmp_path, monkeypatch):
    p, calls = _env(tmp_path, monkeypatch, PK)
    T.remove_tools("salmon", log=lambda m: None); assert calls == [["conda", "remove", "-y", "-p", str(p.resolve()), "--force", "salmon"]]
    with pytest.raises(RuntimeError, match="not installed by ursoDATA"): T.remove_tools("STAR", log=lambda m: None)
    assert not T._INSTALL_LOCK.locked()


def test_install_all_goes_on_after_a_failure(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch, PK); done = []
    def run(cmd, log=None, **k):
        if "trust4" in cmd: raise RuntimeError("no build")
        done.append(cmd[-1])
    monkeypatch.setattr(T, "run", run); monkeypatch.setattr(T.shutil, "which", lambda n: "/x/" + n)
    with pytest.raises(RuntimeError, match="could not be installed: run-trust4"): T.install_tools(["salmon", "run-trust4", "STAR"], log=lambda m: None)
    assert done == ["salmon", "star"] and not T._INSTALL_LOCK.locked()


def test_windows(tmp_path, monkeypatch):
    """Windows: four programs from our own micromamba, the rest is named as Mac and Linux only."""
    import io, tarfile
    from pathlib import Path
    from ursodata import winpkgs as W
    p, calls = _env(tmp_path, monkeypatch, {"r-base": ([], True), "r-seurat": (["r-base"], True)}); monkeypatch.setattr(T, "WIN", True); monkeypatch.setattr(T, "CONDA_PKGS", W.PKGS)
    i = T.install_info(); assert i["available"] and set(i["packages"]) == {"kb", "fastqc", "multiqc", "Rscript", "Seurat"} and "Mac and Linux" in i["note"]
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:bz2") as t:
        for n in (W.FASTQC[2] + "htsjdk.jar", W.FASTQC[2] + "../../bad.txt", "bin/fastqc"): f = tarfile.TarInfo(n); f.size = 2; t.addfile(f, io.BytesIO(b"ok"))
    monkeypatch.setattr(W, "get_mamba", lambda log: "mm.exe"); monkeypatch.setattr(W, "_download", lambda url, sha: b.getvalue()); (p / "Lib" / "site-packages").mkdir(parents=True); monkeypatch.setattr(T.shutil, "which", lambda x: x)
    T.install_tools(["fastqc", "kb"], log=lambda m: None)
    assert calls[0][:2] == ["mm.exe", "install"] and {"openjdk=17", "multiqc", W.PYTHON} <= set(calls[0]) and "fastqc" not in calls[0] and calls[1][1:4] == ["-m", "pip", "install"]
    assert (p / "opt" / "fastqc" / "htsjdk.jar").read_text() == "ok" and not list(tmp_path.rglob("bad.txt")) and (p / "Scripts" / "fastqc.bat").exists() and (p / "Lib" / "site-packages" / "pysam.py").exists()
    c = W.command(["fastqc", "--threads", "4", "--outdir", "q c", "a.fastq.gz", "b.fastq.gz"], p); assert c[0].endswith("java.exe") and "-Dfastqc.output_dir=q c" in c and "-Dfastqc.threads=4" in c and c[-2:] == ["a.fastq.gz", "b.fastq.gz"]
    assert W.command(["kb", "info"], p)[1:] == ["-m", "ursodata_kb", "info"]
    (p / "Scripts" / "kb.exe").write_text(""); r = T.removable(); assert {"kb", "fastqc", "Rscript", "Seurat"} <= set(r)
    T.remove_tools("fastqc", log=lambda m: None); assert "fastqc" not in T.removable() and "kb" in T.removable()
    T.remove_tools("kb", log=lambda m: None); assert "uninstall" in calls[-1] and not (p / "Lib" / "site-packages" / "pysam.py").exists()


def test_windows_icon():
    """Small sizes as plain bitmaps, which every part of Windows can show; only 256 is a PNG."""
    import struct
    from pathlib import Path
    b = (Path(__file__).parents[1] / "packaging" / "windows" / "ursoDATA.ico").read_bytes(); n = struct.unpack("<HHH", b[:6])[2]; sizes = set()
    for i in range(n):
        w, _, _, _, planes, bits, size, off = struct.unpack("<BBBBHHII", b[6 + 16 * i:22 + 16 * i]); sizes.add(w or 256); assert planes == 1 and bits == 32 and (b[off:off + 4] == b"\x89PNG") == (w == 0)
    assert {16, 24, 32, 48, 256} <= sizes
