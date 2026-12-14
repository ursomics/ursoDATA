import io, os, sys, time, json
from pathlib import Path
import pandas as pd, pytest
sys.path.insert(0, os.path.dirname(__file__))
import synth
from ursodata.web.server import create_app
from ursodata import metadata as M, cli


@pytest.fixture()
def client():
    return create_app().test_client()


def test_state_and_template(client):
    s = client.get("/api/state").get_json()
    assert [r["name"] for r in s["refs"]][:5] == ["human", "rhesus_macaque", "pig", "mouse", "rat"] and "spatial_fastq" not in s["templates"]
    t = client.get("/api/template/bulk?n=3").get_json()
    assert t["columns"][0] == "sample_id" and len(t["rows"]) == 3


def test_metadata_endpoints(client, tmp_path):
    rows = [{"sample_id": "a", "path": "x", "species": "human"}, {"sample_id": "a", "path": "", "species": "human"}]
    iss = client.post("/api/metadata/validate", json={"kind": "singlecell_processed", "rows": rows}).get_json()["issues"]
    assert any("Duplicate" in i["message"] for i in iss)
    for fmt in ("csv", "tsv", "xlsx"):
        r = client.post("/api/metadata/export", json={"rows": rows, "format": fmt})
        assert r.status_code == 200 and len(r.data) > 20
        back = client.post("/api/metadata/import", data={"file": (io.BytesIO(r.data), f"s.{fmt}")}, content_type="multipart/form-data").get_json()
        assert len(back["rows"]) == 2
    synth.cellranger_dir(tmp_path / "A"); synth.cellranger_dir(tmp_path / "B")
    sc = client.post("/api/metadata/scan", json={"kind": "singlecell_processed", "folder": str(tmp_path)}).get_json()
    assert {r["sample_id"] for r in sc["rows"]} == {"A", "B"}
    fq = tmp_path / "fq"; fq.mkdir()
    for r in ("R1", "R2"): (fq / f"X1_S1_L001_{r}_001.fastq.gz").write_text("")
    sc = client.post("/api/metadata/scan", json={"kind": "singlecell_fastq", "folder": str(fq)}).get_json()
    assert sc["rows"][0]["sample_id"] == "X1" and sc["rows"][0]["fastq_prefix"] == "X1"


def test_job_via_api(client, tmp_path):
    synth.cellranger_dir(tmp_path / "A", h5=True)
    job = dict(name="api", outdir=str(tmp_path / "out"), source="cellranger", formats=["h5ad"], reference="none", gtf=str(synth.gtf_file(tmp_path / "g.gtf")),
               samples=[{"sample_id": "A", "path": str(tmp_path / "A"), "condition": "x"}])
    jid = client.post("/api/jobs", json=job).get_json()["id"]
    for _ in range(100):
        r = client.get(f"/api/jobs/{jid}").get_json()
        if r["status"] in ("done", "failed"): break
        time.sleep(0.1)
    assert r["status"] == "done", r
    assert client.get(f"/api/jobs/{jid}/download/h5ad").status_code == 200


def test_token_auth():
    c = create_app("secret").test_client()
    assert c.get("/api/state").status_code == 401
    assert c.get("/api/state?token=secret").status_code == 200


def test_cli_demo_and_validate(tmp_path, capsys):
    cli.main(["demo", "-o", str(tmp_path / "d")])
    assert (tmp_path / "d" / "out" / "demo.h5ad").exists()
    cli.main(["metadata", "template", "bulk", "-o", str(tmp_path / "t.tsv")])
    with pytest.raises(SystemExit) as e:
        cli.main(["metadata", "validate", "bulk", str(tmp_path / "t.tsv")])
    assert e.value.code == 1  # fastq_1 missing
