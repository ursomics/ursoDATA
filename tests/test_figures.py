"""Figure looks and shapes, panel layouts, report pages and the built-in demo data."""
import json, os

import pytest

pytest.importorskip("anndata"); pytest.importorskip("matplotlib")
from ursodata.report import Results, panels as P, plots, reads


@pytest.fixture(scope="module")
def R(tmp_path_factory):
    from ursodata import demo
    from ursodata.build import build_objects
    from ursodata.config import Job
    d = demo.unpack(tmp_path_factory.mktemp("demo")); out = d / "out"
    rows = [dict(sample_id=s, path=str(d / s), condition=c, batch=b, replicate=r) for s, c, b, r in demo.SAMPLES]
    job = dict(name="demo", outdir=str(out), samples=rows, assay="singlecell", source="cellranger", reference="", formats=["h5ad"], annotate_genes=False)
    log = []; got = build_objects(Job.from_dict(dict(job, dry_run=True)), log=log.append)
    assert got["dry_run"] and not (out / "demo.h5ad").exists() and any("Would read A_rep1" in x for x in log)
    build_objects(Job.from_dict(job), log=lambda *a: None); return Results(out)


def test_demo_data(R): assert R.summary["n_cells"] == 800 and R.summary["samples"] == ["A_rep1", "A_rep2", "B_rep1", "B_rep2"]


@pytest.mark.parametrize("look", ["ursodata", "scanpy", "seurat"])
def test_looks_and_shapes(R, look):
    seen = set()
    for shape in ("violin", "curves", "dots"): seen.add(plots.preview_png(R, "qc_violin", dict(metric="nFeature_RNA", groupby="sample_id"), dict(look=look, shape=shape), dpi=60))
    assert len(seen) == 3 and all(x.startswith(b"\x89PNG") for x in seen)
    for kind in plots.available(R): assert plots.preview_png(R, kind, {}, dict(look=look), dpi=50).startswith(b"\x89PNG")


def test_panel_tools():
    lay = dict(width=180, height=100, edge=0, gap_x=6, gap_y=6); p = P.arrange(4, dict(lay, arrange="grid", ncols=2)); assert p[3] == (93, 53, 87, 47)
    assert P.arrange(3, dict(lay, arrange="left"))[0][3] == 100 and P.arrange(3, dict(lay, arrange="top"))[0][2] == 180
    q = list(p); q[1] = (96, 4, 60, 40); assert P.align(q, 1, "top", 180, 100)[1] == 0
    m = P.match(q, 1, "w", 180, 100); assert all(x[2] == 60 for x in m)
    row = [(0, 0, 30, 30), (35, 0, 30, 30), (150, 0, 30, 30)]; s = P.spread(row, 0, "h"); assert s[0][0] == 0 and s[2][0] == 150 and s[1][0] == 75
    at, guides = P.snap(p, 1, (93.8, .7, 87, 47), 180, 100); assert at[:2] == pytest.approx((93, 0)) and guides
    assert P.clamp((170, -5, 40, 20), 180, 100) == (140, 0, 40, 20)


def test_panel_figure_and_pages(R):
    a = plots.save_figure(R, "qc_violin", dict(metric="nFeature_RNA", groupby="sample_id"), dict(fmt=["png"], dpi=60, shape="curves")); b = plots.save_figure(R, "qc_scatter", {}, dict(fmt=["png"], dpi=60)); again = plots.save_figure(R, "qc_violin", dict(metric="nFeature_RNA", groupby="sample_id"), dict(fmt=["png"], dpi=60))
    assert again["id"] == a["id"] and [r["id"] for r in plots.figures(R)] == [a["id"], b["id"]]          # saved again: same place in the list
    plots.set_order(R, [b["id"], a["id"]]); assert plots.figures(R)[0]["id"] == b["id"]
    f = P.compose(R, [a["id"], b["id"]], width_mm=120, log=lambda *x: None); assert f["kind"] == "composite"
    from ursodata.report import doc
    for kind in ("docx", "pptx"): assert len(doc.preview_pages(R, [a["id"], b["id"]], kind=kind, dpi=40)) >= 2
    assert doc.preview_pages(R, [f["id"]], kind="pptx", panels=True, dpi=40)


def test_panel_slides_are_centered(R):
    from ursodata.report import doc
    pytest.importorskip("pptx"); from pptx import Presentation
    f = next(r for r in plots.figures(R) if r["kind"] == "composite"); p = Presentation(str(doc.build_panels_pptx(R, [f["id"]], log=lambda *x: None)))
    for s in p.slides[0].shapes: assert s.left >= 0 and s.left + s.width <= p.slide_width


def test_figure_stays_with_its_legend(R):
    pytest.importorskip("docx"); from docx import Document
    from ursodata.report import build_docx
    d = Document(str(build_docx(R, [r["id"] for r in plots.figures(R) if r["kind"] != "composite"], log=lambda *x: None))); pics = [p for p in d.paragraphs if p._p.xpath(".//pic:pic")]
    assert pics and all(p.paragraph_format.keep_with_next for p in pics)


def test_clear_background_is_white_in_reports(R):
    """A figure saved with a clear background was black in the preview, the PDF and panel figures."""
    import io
    import numpy as np
    from PIL import Image
    from ursodata.report import doc
    from ursodata.report.style import on_white
    r = plots.save_figure(R, "cells_per_sample", {}, dict(transparent=True), "clear", "Clear")
    try:
        with Image.open(r["files"]["png"]) as im: assert im.mode == "RGBA" and im.getpixel((0, 0))[3] == 0 and on_white(im).getpixel((0, 0)) == (255, 255, 255)
        dark = lambda b: (np.asarray(Image.open(io.BytesIO(b)).convert("L")) < 40).mean()
        for kind in ("docx", "pptx"): assert all(dark(b) < .05 for b in doc.preview_pages(R, ["clear"], {}, kind, dpi=60))
        seen = []; P_ = doc._Pdf(None, "", "", sink=seen.append); P_.new(); P_.image(r["files"]["png"]); P_.close(); assert dark(doc._png(seen[0], 60)) < .05
    finally: plots.remove_figure(R, "clear")


def test_color_sets_are_matplotlibs():
    import matplotlib.pyplot as plt
    from matplotlib.colors import to_hex
    from ursodata.report.colors import SETS
    for k, name in (("tab10", "tab10"), ("set2", "Set2"), ("dark2", "Dark2"), ("paired", "Paired")): cm = plt.get_cmap(name); assert SETS[k] == [to_hex(cm(i)) for i in range(cm.N)] and plots.palette(k, 4) == SETS[k][:4]


def test_undo(monkeypatch):
    pytest.importorskip("PySide6"); monkeypatch.setenv("QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen"))
    try: from ursodata.qt.toolbar import History
    except ImportError as e: pytest.skip(str(e))
    from PySide6.QtWidgets import QApplication      # a full one, because the tests after this one open windows
    app = QApplication.instance() or QApplication([]); box = [1]; h = History(lambda: box[0], lambda v: box.__setitem__(0, v)); h.reset()
    for v in (2, 3): box[0] = v; h.note()
    h.undo(); h.undo(); assert box[0] == 1; h.redo(); assert box[0] == 2; box[0] = 9; h.note(); h.redo(); assert box[0] == 9 and app


def test_genes_missing_from_the_genome(tmp_path):
    """Files counted with an older genome have genes that the installed one no longer lists: they keep their name."""
    import anndata, numpy as np, pandas as pd
    from ursodata import annotate as A
    g = tmp_path / "g.gtf"; line = '{c}\tx\tgene\t1\t9\t.\t+\t.\tgene_id "{i}.3"; gene_name "{n}"; gene_type "protein_coding";\n'
    g.write_text(line.format(c="chr1", i="ENSG01", n="CD3E") + line.format(c="chrM", i="ENSG02", n="MT-CO1"))
    var = pd.DataFrame(dict(gene_ids=["ENSG01", "ENSG02", "ENSG99"], genome=["GRCh38"] * 3), index=["CD3E", "MT-CO1", "OLD1"]); a = anndata.AnnData(np.ones((2, 3), "float32"), var=var)
    A.annotate_genes(a, g); assert list(a.var["gene_name"]) == ["CD3E", "MT-CO1", "OLD1"] and list(a.var["mt"]) == [False, True, False] and a.var["gene_biotype"].iloc[2] == ""
    b = anndata.AnnData(np.ones((2, 3), "float32"), var=pd.DataFrame(index=["ENSG01.1", "ENSG02.1", "ENSG99.1"])); A.annotate_genes(b, g); assert list(b.var_names)[:2] == ["CD3E", "MT-CO1"] and str(b.var_names[2]).startswith("ENSG99")


def _axes(R, kind="qc_violin", args=None, **st):
    fig = plots.make(R, kind, args or dict(metric="nFeature_RNA", groupby="sample_id"), plots.coerce_style(dict(dict(frame="look"), **st))); ax = fig.axes[0]; plots.plt.close(fig); return ax


@pytest.mark.parametrize("look", ["ursodata", "scanpy", "seurat"])
def test_axis_lines(R, look):
    want = {"box": {"left", "bottom", "top", "right"}, "xy": {"left", "bottom"}, "x": {"bottom"}, "y": {"left"}, "none": set()}
    for shape in ("violin", "curves"):
        for frame, sides in want.items(): assert {k for k, s in _axes(R, look=look, shape=shape, frame=frame).spines.items() if s.get_visible()} == sides
    assert plots.STYLE_DEFAULTS["frame"] == "xy" and plots.coerce_style(dict(frame="auto"))["frame"] == "xy"
    for kind in ("qc_violin", "qc_scatter", "cells_per_sample", "umi_rank", "top_genes"):
        fig = plots.make(R, kind, {}, dict(look=look)); on = {k for k, s in fig.axes[0].spines.items() if s.get_visible()}; plots.plt.close(fig); assert on == {"left", "bottom"}, kind      # the same start in every look
    assert _axes(R, look="scanpy", shape="violin").spines["top"].get_visible() and not _axes(R, look="seurat", shape="violin").spines["top"].get_visible()


@pytest.mark.parametrize("look", ["ursodata", "scanpy", "seurat"])
def test_color_key_when_chosen(R, look):
    for shape in ("violin", "curves"):
        for place in ("right", "top", "best"): assert len(_axes(R, look=look, shape=shape, legend=place).get_legend().get_texts()) >= 2
        assert _axes(R, look=look, shape=shape, legend="none").get_legend() is None
    assert _axes(R, look="scanpy", shape="violin").get_legend() is None      # as Scanpy draws it
    for on in (True, False): assert ("(n=" in _axes(R, look=look, shape="violin", show_n=on).get_xticklabels()[0].get_text()) == on


def test_older_styles_look_the_same():
    old = plots.record_style(dict(kind="qc_violin", style=dict(look="scanpy", shape="violin", legend="right", show_median=True, show_n=True))); assert (old["legend"], old["show_median"], old["show_n"], old["frame"]) == ("auto", False, False, "xy")
    assert plots.record_style(dict(kind="cells_per_sample", style=dict(look="scanpy", shape="violin", show_n=True)))["show_n"]
    new = dict(plots.STYLE_DEFAULTS, look="scanpy", legend="right"); assert plots.coerce_style(new) == new


def _fake_fastqc(qc, name, status="pass", drop=0.0):
    """A FastQC report with the sections and columns of FastQC 0.12."""
    import zipfile
    pos = [str(i) for i in range(1, 10)] + ["10-14", "15-19", "20-24", "25-29"]; n = len(pos)
    q = "\n".join(f"{p}\t{36 - drop * i}\t{37 - drop * i}\t{34 - 1.4 * drop * i}\t{38 - .5 * drop * i}\t{30 - 2 * drop * i}\t{39 - .3 * drop * i}" for i, p in enumerate(pos))
    parts = [("Basic Statistics", "pass", "Measure\tValue", "Total Sequences\t2500000\nSequence length\t29\n%GC\t48"), ("Per base sequence quality", status, "Base\tMean\tMedian\tLower Quartile\tUpper Quartile\t10th Percentile\t90th Percentile", q),
             ("Per tile sequence quality", "pass", "Tile\tBase\tMean", "\n".join(f"{t}\t{p}\t{-(t % 3)}" for t in (1101, 1102, 1103) for p in pos)), ("Per sequence quality scores", "pass", "Quality\tCount", "\n".join(f"{k}\t{k * 100.0}" for k in range(12, 38))),
             ("Per base sequence content", "warn", "Base\tG\tA\tT\tC", "\n".join(f"{p}\t25\t30\t25\t20" for p in pos)), ("Per sequence GC content", "pass", "GC Content\tCount", "\n".join(f"{k}\t{2.718 ** (-((k - 48) / 10) ** 2) * 1000}" for k in range(101))),
             ("Per base N content", "pass", "Base\tN-Count", "\n".join(f"{p}\t0.1" for p in pos)), ("Sequence Length Distribution", "pass", "Length\tCount", "29\t2500000.0"),
             ("Sequence Duplication Levels", "pass", "Duplication Level\tPercentage of total", "\n".join(f"{k}\t{v}" for k, v in (("1", 60), ("2", 20), (">10", 15), (">10k+", 5)))),
             ("Overrepresented sequences", "warn", "Sequence\tCount\tPercentage\tPossible Source", "GGGGGGGGGG\t5000\t0.2\tNo Hit\nACGTACGTAC\t2500\t0.1\tTruSeq Adapter (100% over 10bp)"), ("Adapter Content", "pass", "Position\tIllumina Universal Adapter\tPolyA", "\n".join(f"{p}\t{i * .1}\t0.0" for i, p in enumerate(pos)))]
    txt = "##FastQC\t0.12.1\n" + "".join(f">>{a}\t{b}\n" + ("#Total Deduplicated Percentage\t70.0\n" if "Duplication" in a else "") + f"#{h}\n{r}\n>>END_MODULE\n" for a, b, h, r in parts)
    qc.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(qc / f"{name}_fastqc.zip", "w") as z: z.writestr(f"{name}_fastqc/fastqc_data.txt", txt)


@pytest.fixture()
def reads_run(tmp_path):
    for s, d in (("s1", 0), ("s2", 1.2)): _fake_fastqc(tmp_path / "qc" / s, f"{s}_S1_L001_R1_001", drop=d); _fake_fastqc(tmp_path / "qc" / s, f"{s}_S1_L001_R2_001", "fail", drop=2 * d)
    log = "Number of input reads |\t1000\nUniquely mapped reads number |\t700\nUniquely mapped reads % |\t70.00%\nAverage mapped length |\t90.1\nNumber of splices: Annotated (sjdb) |\t50\nMismatch rate per base, % |\t0.30%\nNumber of reads mapped to multiple loci |\t100\n% of reads mapped to multiple loci |\t10.00%\nNumber of reads unmapped: too short |\t200\n"
    p = tmp_path / "quant" / "s1"; (p / "Solo.out" / "Gene").mkdir(parents=True); (p / "Log.final.out").write_text(log); (p / "Solo.out" / "Gene" / "Summary.csv").write_text("Number of Reads,1000\nReads Mapped to Gene: Unique Gene,0.5\n")
    p = tmp_path / "quant" / "s2"; p.mkdir(); (p / "Log.final.out").write_text(log); (p / "ReadsPerGene.out.tab").write_text("N_unmapped\t200\t200\t200\nN_multimapping\t100\t100\t100\nN_noFeature\t150\t400\t150\nN_ambiguous\t50\t0\t50\nG1\t500\t300\t500\n"); return Results(tmp_path)


def test_nothing_from_an_earlier_run_in_the_same_folder(reads_run, tmp_path):
    """FASTQ results of other samples stay on the disk, but are not shown for a new run in that folder (CosMx after FASTQ)."""
    job = lambda **k: (tmp_path / "job.json").write_text(json.dumps(k)); summ = lambda **k: (tmp_path / "run_summary.json").write_text(json.dumps(k)); reads_ = {"fastqc", "fastqc_table", "reads", "alignment"}; get = lambda: Results(tmp_path)
    (tmp_path / "qc" / "multiqc_report.html").write_text("x"); (tmp_path / "old.rds").write_text("x"); fq = dict(assay="singlecell", source="fastq", backend="starsolo", fastqc=True)
    job(**fq, samples=[dict(sample_id="s1"), dict(sample_id="s2")]); summ(outputs=dict(rds=str(tmp_path / "old.rds"))); R = get(); assert reads_ <= set(plots.available(R)) and R.multiqc and R.rds; plots.save_figure(R, "fastqc_table"); assert len(plots.figures(R)) == 1
    job(assay="spatial", source="cosmx", fastqc=True, samples=[dict(sample_id="Lung6")]); summ(outputs=dict(h5ad="new.h5ad")); R = get()
    assert not reads_ & set(plots.available(R)) and R.multiqc is None and not R.fastqc_html() and R.rds is None and not plots.figures(R) and (tmp_path / "figures").is_dir()
    job(**fq, samples=[dict(sample_id="s2")]); R = get(); assert set(R.fastqc()["Sample"]) == {"s2"} and list(reads.star_logs(R)) == ["s2"] and not plots.figures(R); plots.save_figure(R, "reads"); assert len(plots.figures(R)) == 1
    job(**dict(fq, backend="kb"), samples=[dict(sample_id="s2")]); assert "alignment" not in plots.available(get())
    job(**fq, samples=[dict(sample_id="s2"), dict(sample_id="s1")]); assert [r["kind"] for r in plots.figures(get())] == ["fastqc_table"]      # the first run again: its figure is back
    recs = json.loads((tmp_path / "report" / "figures.json").read_text()); [r.pop("run") for r in recs]; (tmp_path / "report" / "figures.json").write_text(json.dumps(recs)); assert len(plots.figures(get())) == 2      # figures without a run
    for r in recs: os.utime(r["files"]["png"], (1e9, 1e9))
    assert not plots.figures(get())


def test_fastqc_figures(reads_run):
    from ursodata.report import reads
    R = reads_run; assert {"fastqc", "fastqc_table", "reads", "alignment"} <= set(plots.available(R)) and list(reads.names(R).values()) == ["s1 R1", "s1 R2", "s2 R1", "s2 R2"]
    assert [v for _, v in reads.file_choices(R)][:3] == ["all", "R1", "R2"]
    for k in reads.PLOTS:
        for f in ("all", "R2", "s2_S1_L001_R2_001"): assert plots.preview_png(R, "fastqc", dict(plot=k, file=f), {}, dpi=50).startswith(b"\x89PNG")
    ax = plots.make(R, "fastqc", dict(plot="quality", file="R2")).axes[0]; assert {t.get_text() for t in ax.get_legend().get_texts()} == {"Fail"}


def test_reads_in_genes(reads_run):
    from ursodata.report import reads
    g = reads.in_genes(reads_run); assert g["s1"] == {"In genes": 500, "Multi-mapped": 100, "Not in genes": 200, "Unmapped": 200} and g["s2"]["In genes"] == 500 and sum(g["s2"].values()) == 1000
    for k in reads.ALIGN: assert plots.preview_png(reads_run, "alignment", dict(plot=k), {}, dpi=50).startswith(b"\x89PNG")


@pytest.mark.parametrize("size", [6, 10, 22])
def test_table_text_stays_in_its_column(reads_run, size):
    from ursodata.report import reads
    for kind, a in (("fastqc_table", {}), ("alignment", dict(plot="table")), ("fastqc", dict(plot="over", file="s1_S1_L001_R1_001"))):
        fig = plots.make(reads_run, kind, a, dict(font_size=size, show_title=False)); fig.canvas.draw(); r = fig.canvas.get_renderer(); ax = fig.axes[0]; b = [t.get_window_extent(r) for t in ax.texts if t.get_text()]
        assert all(x.x0 >= -1 and x.x1 <= fig.bbox.x1 + 1 for x in b)
        assert not any(b[i].overlaps(b[j]) and min(b[i].x1, b[j].x1) - max(b[i].x0, b[j].x0) > 1 and min(b[i].y1, b[j].y1) - max(b[i].y0, b[j].y0) > size * .35 for i in range(len(b)) for j in range(i)); plots.plt.close(fig)


def test_title_above_the_color_key(R):
    fig = plots.make(R, "qc_violin", dict(metric="nFeature_RNA", groupby="sample_id"), dict(plots.STYLE_DEFAULTS, look="seurat", shape="violin", legend="top")); fig.canvas.draw(); ax = fig.axes[0]; r = fig.canvas.get_renderer()
    assert ax.title.get_window_extent(r).y0 >= ax.get_legend().get_window_extent(r).y1 - 1; plots.plt.close(fig)


def test_text_fills_the_line():
    from ursodata.report import doc
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import text_to_path
    P = doc._Pdf(None, "", "", sink=lambda f: None); s = "(A) Distribution of UMIs per cell per sample; line = median (600 cells from 4 samples). (B) Distribution of genes per cell per sample; line = median (600 cells from 4 samples). (C) Distribution of % mitochondrial per sample."
    ls = doc._wrap(s, P.CW, 9.5, P.font); wide = lambda t: text_to_path.get_text_width_height_descent(t, FontProperties(family=P.font, size=9.5), False)[0] / 72
    assert " ".join(ls) == s and all(wide(x) <= P.CW + .01 for x in ls) and all(wide(x) > P.CW * .8 for x in ls[:-1]) and not any(x.endswith(("(A)", "(B)", "(C)")) for x in ls)
    assert "".join(doc._wrap("x" * 400, 2, 10, P.font)) == "x" * 400 and doc._wrap("", 2, 10, P.font) == [""]


@pytest.mark.parametrize("look", ["ursodata", "scanpy", "seurat"])
def test_axis_thickness_and_bold_text(R, look):
    def see(kind, **st):
        fig = plots.make(R, kind, {}, dict(plots.STYLE_DEFAULTS, look=look, legend="right", **st)); fig.canvas.draw(); ax = fig.axes[0]; key = ax.get_legend(); ticks = [t for t in ax.get_xticklabels() + ax.get_yticklabels() if t.get_text()]
        names = [t for t in (ax.xaxis.label, ax.yaxis.label) if t.get_text()]; got = (ax.spines["bottom"].get_linewidth(), ax.xaxis.get_major_ticks()[0].tick1line.get_markeredgewidth(), *({t.get_fontweight() for t in g} for g in ([ax.title] if ax.get_title() else [], names, ticks, key.get_texts() if key else []))); plots.plt.close(fig); return got
    for kind in ("qc_violin", "qc_scatter", "cells_per_sample", "umi_rank", "top_genes"):
        a, b, *text = see(kind); assert a == b == (1.1 if look == "seurat" else .8) and all(x <= {"normal"} for x in text), kind
        a, b, *text = see(kind, axis_width=2.5, bold_title=True, bold_label=True, bold_tick=True, bold_legend=True); assert a == b == 2.5 and all(x <= {"bold"} for x in text) and text[1] and text[2], kind
        assert see(kind, bold_label=True)[3] == {"bold"} and see(kind, bold_label=True)[4] == {"normal"}
    assert plots.record_style(dict(kind="umi_rank", style=dict(look="seurat", frame="xy")))["bold_title"]      # saved before the switch worked for Seurat
