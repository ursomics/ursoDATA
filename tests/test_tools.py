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
