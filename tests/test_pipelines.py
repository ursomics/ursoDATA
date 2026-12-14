"""Dry-run tests: verify the exact commands built for each FASTQ backend (no external tools needed)."""
import os, sys
from pathlib import Path
import pytest
sys.path.insert(0, os.path.dirname(__file__))
import synth
from ursodata.config import Job
from ursodata.build import build_objects
from ursodata import references as R, metadata as M
from ursodata.pipelines.fastq import find_fastqs


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("URSO_REF_DIR", str(tmp_path / "refs"))
    fa = tmp_path / "g.fa"; fa.write_text(">chr1\nACGT\n>chrM\nACGT\n")
    gtf = synth.gtf_file(tmp_path / "g.gtf")
    R.add_custom("mygenome", str(fa), str(gtf), "pig")
    fq = tmp_path / "fq"; fq.mkdir()
    for lane in (1, 2):
        for r in ("R1", "R2", "I1"):
            (fq / f"S1_S1_L00{lane}_{r}_001.fastq.gz").write_text("")
    for r in ("R1", "R2"):
        (fq / f"B1_{r[1]}.fastq.gz").write_text("")
    return tmp_path, fq


def run_dry(tmp, fq, **kw):
    sheet = M.blank("singlecell_fastq", 1); sheet["sample_id"] = "S1"; sheet["fastq_dir"] = str(fq)
    lines = []
    job = Job(outdir=str(tmp / "out"), source="fastq", samples=sheet.to_dict("records"), reference="mygenome", dry_run=True,
              whitelist_dir=str(tmp), **kw)
    r = build_objects(job, log=lines.append)
    assert r["dry_run"]
    return [l for l in lines if l.startswith("$ ")]


def test_find_fastqs(env):
    tmp, fq = env
    f = find_fastqs(fq, "S1")
    assert len(f["R1"]) == 2 and len(f["R2"]) == 2 and len(f["I1"]) == 2
    b = find_fastqs(fq, "B1"); assert len(b["R1"]) == 1


def test_starsolo_commands(env):
    tmp, fq = env
    cmds = run_dry(tmp, fq, backend="starsolo", include_unspliced=True)
    joined = "\n".join(cmds)
    assert "fastqc" in joined and "genomeGenerate" in joined and "--soloFeatures Gene GeneFull Velocyto" in joined
    assert "--soloUMIlen 12" in joined and "_R2_001.fastq.gz,/" in joined  # lanes comma-joined, R2 first
    cmds2 = run_dry(tmp, fq, backend="starsolo", include_unspliced=False, fastqc=False)
    assert "Velocyto" not in "\n".join(cmds2) and "fastqc" not in "\n".join(cmds2)


def test_kb_commands(env):
    tmp, fq = env
    j = "\n".join(run_dry(tmp, fq, backend="kallisto", kb_workflow="nac", include_unspliced=True))
    assert "kb ref" in j and "--workflow nac" in j and "kb count" in j and "-x 10XV3" in j and "--filter bustools" in j
    j2 = "\n".join(run_dry(tmp, fq, backend="kallisto", include_unspliced=False))
    assert "--workflow" not in j2.split("kb count")[1]


def test_alevin_commands(env):
    tmp, fq = env
    j = "\n".join(run_dry(tmp, fq, backend="alevin", include_unspliced=True, alevin_resolution="cr-like-em"))
    assert "simpleaf index" in j and "spliced+intronic" in j and "simpleaf quant" in j and "-r cr-like-em" in j


def test_cellranger_spaceranger_not_runnable(env):
    """10x Cell Ranger / Space Ranger are not run by this package (licence); only their output is read."""
    tmp, fq = env
    with pytest.raises(ValueError, match="Unknown single-cell backend"):
        run_dry(tmp, fq, backend="cellranger")
    sheet = M.blank("singlecell_fastq", 1); sheet.loc[0, ["sample_id", "fastq_dir"]] = ["S1", str(fq)]
    job = Job(outdir=str(tmp / "out"), assay="spatial", source="fastq", backend="spaceranger", samples=sheet.to_dict("records"), reference="mygenome", dry_run=True, fastqc=False)
    with pytest.raises(ValueError, match="Spatial data cannot be built from FASTQ"):
        build_objects(job, log=lambda *_: None)
    assert "spatial_fastq" not in M.TEMPLATES


@pytest.mark.parametrize("backend,needle", [("star", "--quantMode GeneCounts"), ("hisat2", "featureCounts"), ("salmon", "salmon quant"), ("kallisto", "kallisto quant")])
def test_bulk_commands(env, backend, needle):
    tmp, fq = env
    sheet = M.blank("bulk", 1); sheet.loc[0, ["sample_id", "fastq_1", "fastq_2"]] = ["B1", str(fq / "B1_1.fastq.gz"), str(fq / "B1_2.fastq.gz")]
    lines = []
    job = Job(outdir=str(tmp / "out"), assay="bulk", source="fastq", backend=backend, samples=sheet.to_dict("records"), reference="mygenome", dry_run=True)
    build_objects(job, log=lines.append)
    assert needle in "\n".join(lines)


def test_custom_reference_validation(tmp_path, monkeypatch):
    monkeypatch.setenv("URSO_REF_DIR", str(tmp_path / "refs"))
    fa = tmp_path / "g.fa"; fa.write_text(">chrZ\nACGT\n"); gtf = synth.gtf_file(tmp_path / "g.gtf")
    with pytest.raises(ValueError, match="chromosome"):
        R.add_custom("bad", str(fa), str(gtf))
    names = [r["name"] for r in R.list_refs()]
    assert names[:5] == ["human", "rhesus_macaque", "pig", "mouse", "rat"]
