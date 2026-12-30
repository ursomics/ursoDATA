"""Which genome the genes of a counted matrix belong to, without asking."""
import anndata as ad
import numpy as np
import pandas as pd
import pytest

from ursodata import references as R
from ursodata.annotate import guess_reference


def obj(names, ids=None):
    a = ad.AnnData(np.ones((2, len(names)), dtype="float32")); a.var_names = names
    if ids is not None: a.var["gene_ids"] = ids
    return a


@pytest.mark.parametrize("code, name", [("", "human"), ("MUS", "mouse"), ("RNO", "rat"), ("SSC", "pig"), ("MMU", "rhesus_macaque"), ("DAR", "")])
def test_from_ids(code, name):
    ids = [f"ENS{code}G{i:011d}" for i in range(60)]; assert guess_reference(obj([f"g{i}" for i in range(60)], ids)) == name
    assert guess_reference(obj([x + ".4" for x in ids])) == name
    assert guess_reference(obj([f"g{i}" for i in range(100)], ids + [f"NegControlProbe_{i}" for i in range(40)]), ["human"]) == name      # Xenium control probes


def test_without_ids():
    up, low = ["CD3E", "GAPDH", "MALAT1", "ACTB"], ["Cd3e", "Gapdh", "Malat1", "Actb"]
    assert (guess_reference(obj(up)), guess_reference(obj(low))) == ("human", "mouse")
    assert guess_reference(obj(low), ["Rat", "rat"]) == "rat" and guess_reference(obj(up), ["zebrafish"]) == "" and guess_reference(obj(["a1", "b2"])) == ""


def test_two_species_and_own_genome(tmp_path, monkeypatch):
    two = obj([f"g{i}" for i in range(80)], [f"GRCh38_ENSG{i:011d}" for i in range(40)] + [f"GRCm39_ENSMUSG{i:011d}" for i in range(40)]); assert guess_reference(two) == ""
    both = [dict(name="human+mouse", ready=True, combined=True, parts=["human", "mouse"], species="mixed", builtin=False)]; refs = R.list_refs()
    monkeypatch.setattr(R, "list_refs", lambda: refs + both); assert guess_reference(two) == "human+mouse"; monkeypatch.setattr(R, "list_refs", lambda: refs)
    monkeypatch.setenv("URSO_REF_DIR", str(tmp_path)); g = tmp_path / "g.gtf"; g.write_text("".join(f'1\tx\tgene\t{i * 9 + 1}\t{i * 9 + 5}\t.\t+\t.\tgene_id "FISH{i}"; gene_name "fa{i}";\n' for i in range(20)))
    own = [dict(name="my_fish", ready=True, builtin=False, species="fish")]; monkeypatch.setattr(R, "list_refs", lambda: refs + own); monkeypatch.setattr(R, "get_ref", lambda n: dict(gtf=str(g)))
    assert guess_reference(obj([f"fa{i}" for i in range(20)])) == "my_fish"


def test_a_run_finds_its_genome(tmp_path, monkeypatch):
    """reference "auto": gene types and chromosomes come from the right genome when it is here, and nothing complains when it isn't."""
    import json
    import scipy.sparse as sp
    from scipy.io import mmwrite
    from ursodata.build import build_objects
    d = tmp_path / "s1"; d.mkdir(); n = 40; ids = [f"ENSMUSG{i:011d}" for i in range(n)]; mmwrite(str(d / "matrix.mtx"), sp.csc_matrix(np.ones((n, 6), dtype=int)))
    (d / "features.tsv").write_text("".join(f"{x}\tGene{i}\tGene Expression\n" for i, x in enumerate(ids))); (d / "barcodes.tsv").write_text("".join(f"{'ACGTAC'[i]}ACGTACGTACGTACG-1\n" for i in range(6)))
    job = lambda o: dict(name="p", outdir=str(tmp_path / o), assay="singlecell", source="cellranger", reference="auto", formats=["h5ad"], samples=[dict(sample_id="s1", path=str(d))])
    said = []; r = build_objects(job("a"), log=said.append); assert not r["warnings"] and any("mouse genome is not downloaded" in x for x in said) and json.load(open(tmp_path / "a" / "job.json"))["reference"] == ""
    g = tmp_path / "g.gtf"; g.write_text("".join(f'chr7\tx\tgene\t{i * 9 + 1}\t{i * 9 + 5}\t.\t+\t.\tgene_id "{x}"; gene_name "Gene{i}"; gene_type "protein_coding";\n' for i, x in enumerate(ids)))
    def get(n):
        if n != "mouse": raise FileNotFoundError(n)
        return dict(name=n, gtf=str(g))
    monkeypatch.setattr(R, "get_ref", get)
    r = build_objects(job("b"), log=said.append); assert set(r["adata"].var["chrom"]) == {"chr7"} and set(r["adata"].var["gene_biotype"]) == {"protein_coding"} and json.load(open(tmp_path / "b" / "job.json"))["reference"] == "mouse"
