"""Report & export: PowerPoint and Word reports from the figures saved in the Plot studio."""
from __future__ import annotations
import time
from pathlib import Path

from .results import Results  # noqa: F401
from . import methods  # noqa: F401


def __getattr__(name):   # matplotlib is slow to import: load report.plots only when it is used
    if name == "plots":
        import importlib
        return importlib.import_module(".plots", __name__)
    raise AttributeError(name)

DEFAULTS = dict(title="", subtitle="", author="", title_slide=True, summary_slide=True, methods_slide=True, captions=True, file_name="")


def defaults(res):
    f = res.facts()
    sub = " · ".join(x for x in (f"{f['n_cells']:,} cells" if f.get("n_cells") else "", f"{f['n_samples']} samples" if f.get("n_samples") else "",
                                  f"{f['n_genes']:,} genes" if f.get("n_genes") else "") if x)
    return dict(title=f"{res.name}: data processing report", subtitle=sub, file_name=__import__("ursodata.report.plots", fromlist=["slug"]).slug(f"{res.name}_report"))


def _version():
    from .session import _ud_version
    return _ud_version()


def _opts(res, options):
    o = dict(DEFAULTS); o.update({k: v for k, v in (options or {}).items() if v not in (None,)})
    d = defaults(res)
    for k in ("title", "subtitle", "file_name"):
        if not str(o.get(k) or "").strip(): o[k] = d[k]
    return o


def _summary_rows(res):
    f = res.facts()
    rows = [("Project", f["name"]), ("Experiment", {"singlecell": "Single-cell RNA-seq", "bulk": "Bulk RNA-seq", "spatial": "Spatial"}.get(f["assay"], f["assay"])),
            ("Started from", "FASTQ files" if f["source"] == "fastq" else "Existing pipeline output"),
            ("Tool", methods.TOOL.get(t := (f["backend"] if f["source"] == "fastq" else f["source"]), (t,))[0]), ("Reference", f["reference"] or "-")]
    if f.get("chemistry"): rows.append(("Chemistry", ", ".join(f["chemistry"])))
    rows += [("Samples", str(f["n_samples"]))]
    if f.get("n_cells"): rows.append(("Cells", f"{f['n_cells']:,}"))
    if f.get("n_genes"): rows.append(("Genes", f"{f['n_genes']:,}"))
    rows.append(("Outputs", " + ".join("." + x for x in f["formats"]) or "-"))
    rows.append(("Made with", f"ursoDATA {_version()}".strip() + time.strftime(", %Y-%m-%d")))
    return rows


def build_pptx(res, figure_ids, options=None, log=print):
    from pptx import Presentation
    from ._office import fix_templates; fix_templates("pptx")
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from PIL import Image
    import importlib; plots = importlib.import_module(".plots", __name__)
    o = _opts(res, options); recs = {r["id"]: r for r in plots.figures(res)}
    prs = Presentation(); prs.slide_width = Inches(13.333); prs.slide_height = Inches(7.5); blank = prs.slide_layouts[6]
    W, H = 13.333, 7.5

    def text(s, txt, x, y, w, h, size=18, bold=False, color=(0, 0, 0)):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = tb.text_frame; tf.word_wrap = True
        for i, line in enumerate(str(txt).split("\n")):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); r = p.add_run(); r.text = line
            r.font.size = Pt(size); r.font.bold = bold; r.font.name = "Arial"; r.font.color.rgb = RGBColor(*color)
        return tb

    def table(s, rows, x, y, w, head=None):
        rows = ([head] if head else []) + [list(map(str, r)) for r in rows]
        t = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(0.36 * len(rows))).table
        lens = [max(len(r[j]) for r in rows) + 2 for j in range(len(rows[0]))]
        for j, l in enumerate(lens): t.columns[j].width = Inches(w * l / sum(lens))
        fs = 13 if sum(lens) * 0.11 <= w else max(9, int(13 * w / (sum(lens) * 0.11)))
        for i, r in enumerate(rows):
            for j, v in enumerate(r):
                c = t.cell(i, j); c.text = v; p = c.text_frame.paragraphs[0]
                c.margin_left = c.margin_right = Inches(0.06)
                p.runs[0].font.size = Pt(fs); p.runs[0].font.name = "Arial"; p.runs[0].font.bold = bool(head and i == 0)
                p.runs[0].font.color.rgb = RGBColor(0, 0, 0)
                c.fill.solid(); c.fill.fore_color.rgb = RGBColor(0xE6, 0xE6, 0xE6) if (head and i == 0) else RGBColor(0xFF, 0xFF, 0xFF) if i % 2 else RGBColor(0xF5, 0xF5, 0xF5)

    if o["title_slide"]:
        s = prs.slides.add_slide(blank)
        text(s, o["title"], 0.8, 2.5, W - 1.6, 1.2, 36, True)
        text(s, o["subtitle"], 0.8, 3.7, W - 1.6, 0.6, 20)
        text(s, "\n".join(x for x in (o.get("author") or "", time.strftime("%B %d, %Y")) if x), 0.8, 4.5, W - 1.6, 1, 16, color=(0x55, 0x55, 0x55))
    if o["summary_slide"]:
        s = prs.slides.add_slide(blank); text(s, "Data summary", 0.6, 0.35, W - 1.2, 0.8, 28, True)
        table(s, _summary_rows(res), 0.6, 1.3, 4.6)
        if res.has_cells:
            ps = res.per_sample().reset_index()
            fmt = lambda v: f"{v:,.0f}" if isinstance(v, (int, float)) and abs(v) >= 100 else (f"{v:.1f}" if isinstance(v, float) else str(v))
            table(s, [[fmt(v) for v in r] for r in ps.values[:14]], 5.6, 1.3, W - 6.2, head=list(ps.columns))
    for fid in figure_ids:
        r = recs.get(fid)
        if not r: log(f"Figure {fid} not found, skipped"); continue
        s = prs.slides.add_slide(blank); text(s, r["title"], 0.6, 0.3, W - 1.2, 0.8, 26, True)
        png = r["files"].get("png")
        cap_h = 0.8 if (o["captions"] and r.get("caption")) else 0
        bw, bh = W - 1.2, H - 1.4 - cap_h - 0.3
        with Image.open(png) as im: iw, ih = im.size
        sc = min(bw / iw, bh / ih); w, h = iw * sc, ih * sc
        s.shapes.add_picture(png, Inches((W - w) / 2), Inches(1.25 + (bh - h) / 2), Inches(w), Inches(h))
        if cap_h: text(s, r["caption"], 0.8, H - 0.3 - cap_h, W - 1.6, cap_h, 14, color=(0x33, 0x33, 0x33))
    if o["methods_slide"]:
        para, refs = methods.methods(res, _version())
        s = prs.slides.add_slide(blank); text(s, "Methods", 0.6, 0.35, W - 1.2, 0.8, 28, True)
        text(s, para, 0.8, 1.3, W - 1.6, 2.6, 15)
        text(s, "References\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(refs, 1)), 0.8, 4.0, W - 1.6, 3.2, 11, color=(0x33, 0x33, 0x33))
    out = res.report_dir() / f"{o['file_name']}.pptx"; prs.save(out); log(f"Saved {out}")
    return out


def build_docx(res, figure_ids, options=None, log=print):
    from docx import Document
    from ._office import fix_templates; fix_templates("docx")
    from docx.shared import Inches, Pt
    import importlib; plots = importlib.import_module(".plots", __name__)
    o = _opts(res, options); recs = {r["id"]: r for r in plots.figures(res)}
    d = Document(); st = d.styles["Normal"]; st.font.name = "Arial"; st.font.size = Pt(11)
    d.add_heading(o["title"], 0); d.add_paragraph(o["subtitle"])
    if o.get("author"): d.add_paragraph(o["author"])
    d.add_paragraph(time.strftime("%B %d, %Y"))
    if o["summary_slide"]:
        d.add_heading("Data summary", 1)
        t = d.add_table(rows=0, cols=2); t.style = "Light Grid Accent 1"
        for k, v in _summary_rows(res):
            c = t.add_row().cells; c[0].text = k; c[1].text = v
        if res.has_cells:
            ps = res.per_sample().reset_index(); d.add_paragraph()
            t = d.add_table(rows=1, cols=len(ps.columns)); t.style = "Light Grid Accent 1"
            for j, c in enumerate(ps.columns): t.rows[0].cells[j].text = str(c)
            for r in ps.values:
                cs = t.add_row().cells
                for j, v in enumerate(r): cs[j].text = f"{v:,.0f}" if isinstance(v, (int, float)) and abs(v) >= 100 else (f"{v:.1f}" if isinstance(v, float) else str(v))
    if figure_ids: d.add_heading("Figures", 1)
    for i, fid in enumerate(figure_ids, 1):
        r = recs.get(fid)
        if not r: continue
        d.add_picture(r["files"]["png"], width=Inches(6.3))
        p = d.add_paragraph(); p.add_run(f"Figure {i}. {r['title']}. ").bold = True
        if o["captions"]: p.add_run(r.get("caption", ""))
    if o["methods_slide"]:
        para, refs = methods.methods(res, _version())
        d.add_heading("Methods", 1); d.add_paragraph(para); d.add_heading("References", 2)
        for i, x in enumerate(refs, 1): d.add_paragraph(f"{i}. {x}")
        (res.report_dir() / "references.ris").write_text(methods.ris(refs))
    out = res.report_dir() / f"{o['file_name']}.docx"; d.save(out); log(f"Saved {out}")
    return out
