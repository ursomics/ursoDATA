"""Reports in a plain scientific style: black Arial only, no colour, three-line tables (a rule above and below the
header and one at the end), numbered figures with bold "Figure N." legends, Methods and References.
- build_docx / build_pdf: the report of single figures (data summary, figures, methods).
- build_panels_docx / build_panels_pptx / build_panels_pdf: the multi-panel figures (Figure 1, 2 …), one per page or slide."""
from __future__ import annotations
import textwrap, time

FONT = "Arial"


def _as_document(path, kind):
    """python-docx / python-pptx refuse template files (.dotx/.potx) only because of their content type: open a copy
    that says 'document' / 'presentation' instead. Returns a path (or the original path for .docx/.pptx)."""
    import zipfile, tempfile, os
    from pathlib import Path
    path = Path(path).expanduser()
    if not path.is_file(): raise FileNotFoundError(f"Template not found: {path}")
    if path.suffix.lower() not in (".dotx", ".dotm", ".potx", ".potm"): return str(path)
    fd, tmp = tempfile.mkstemp(suffix=".docx" if kind == "docx" else ".pptx"); os.close(fd)
    with zipfile.ZipFile(path) as zi, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            b = zi.read(it.filename)
            if it.filename == "[Content_Types].xml":
                b = (b.replace(b"wordprocessingml.template.main+xml", b"wordprocessingml.document.main+xml")
                      .replace(b"presentationml.template.main+xml", b"presentationml.presentation.main+xml")
                      .replace(b"ms-word.template.macroEnabledTemplate.main+xml", b"wordprocessingml.document.main+xml")
                      .replace(b"ms-powerpoint.template.macroEnabled.main+xml", b"presentationml.presentation.main+xml"))
            zo.writestr(it, b)
    return tmp


def _tpl(o, kind):
    t = str(o.get(f"template_{kind}") or "").strip()
    return t or None


def _font(run, d, size=None, bold=None):
    """Our black Arial, unless the document comes from the user's template (then its fonts and colours are kept)."""
    from docx.shared import Pt
    if size: run.font.size = Pt(size)
    if bold is not None: run.bold = bold
    if not getattr(d, "_from_template", False): run.font.name = FONT


def _fmt(v):
    return f"{v:,.0f}" if isinstance(v, (int, float)) and abs(v) >= 100 else (f"{v:.1f}" if isinstance(v, float) else str(v))


def _ctx(res, figure_ids, options, composite):
    import importlib
    R = importlib.import_module(".", __package__)
    plots = importlib.import_module(".plots", __package__)
    o = R._opts(res, options)
    recs = {r["id"]: r for r in plots.figures(res)}
    figs = [recs[i] for i in figure_ids if i in recs and (recs[i].get("kind") == "composite") == composite]
    return R, o, figs


# ------------------------------------------------------------------------------------------------ Word
def _doc(template=None):
    from docx import Document
    from ._office import fix_templates; fix_templates("docx")
    from docx.shared import Pt, RGBColor, Cm
    from docx.oxml.ns import qn
    if template:   # the user's own design: keep its styles, page set-up, headers/footers and logo; drop its body text
        d = Document(_as_document(template, "docx")); body = d.element.body
        for el in list(body):
            if not el.tag.endswith("}sectPr"): body.remove(el)
        d._from_template = True
        return d
    d = Document()
    for s in d.sections:
        s.left_margin = s.right_margin = Cm(2.5); s.top_margin = s.bottom_margin = Cm(2.2)
    for name, size, bold in (("Normal", 11, False), ("Title", 18, True), ("Subtitle", 12, False), ("Heading 1", 13, True),
                             ("Heading 2", 11.5, True), ("Caption", 10, False), ("List Number", 10, False)):
        try: st = d.styles[name]
        except KeyError: continue
        f = st.font; f.name = FONT; f.size = Pt(size); f.bold = bold; f.italic = False; f.color.rgb = RGBColor(0, 0, 0)
        rpr = st.element.get_or_add_rPr(); rf = rpr.find(qn("w:rFonts"))
        if rf is None: rf = rpr.makeelement(qn("w:rFonts"), {}); rpr.append(rf)
        for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"): rf.set(qn(a), FONT)
        for t in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"): rf.attrib.pop(qn(t), None)
        pf = st.paragraph_format; pf.space_after = Pt(6 if name == "Normal" else 4)
        if name.startswith("Heading"): pf.space_before = Pt(14); pf.keep_with_next = True
        if name == "Title":   # no coloured rule under the title
            ppr = st.element.get_or_add_pPr(); b = ppr.find(qn("w:pBdr"))
            if b is not None: ppr.remove(b)
    return d


def _rule(cell, edges):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcPr = cell._tc.get_or_add_tcPr(); b = OxmlElement("w:tcBorders")
    for e in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{e}")
        if e in edges: el.set(qn("w:val"), "single"); el.set(qn("w:sz"), str(edges[e])); el.set(qn("w:color"), "000000")
        else: el.set(qn("w:val"), "nil")
        b.append(el)
    tcPr.append(b)


def _table(d, rows, head=None, size=9.5):
    """Three-line table: thick rule on top, thin rule under the header, thick rule at the end; no shading, no grid."""
    from docx.shared import Pt
    from docx.enum.table import WD_TABLE_ALIGNMENT
    rows = ([list(map(str, head))] if head else []) + [list(map(str, r)) for r in rows]
    t = d.add_table(rows=len(rows), cols=len(rows[0])); t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = d.styles["Normal Table"] if "Normal Table" in [s.name for s in d.styles] else t.style
    n = len(rows)
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            c = t.cell(i, j); c.text = ""; p = c.paragraphs[0]; run = p.add_run(v)
            _font(run, d, size, bool(head and i == 0))
            p.paragraph_format.space_after = Pt(1); p.paragraph_format.space_before = Pt(1)
            e = {}
            if i == 0: e["top"] = 12
            if head and i == 0: e["bottom"] = 6
            if i == n - 1: e["bottom"] = 12
            _rule(c, e)
    return t


def _caption(d, label, title, legend, with_legend=True):
    from docx.shared import Pt
    p = d.add_paragraph(); p.paragraph_format.space_after = Pt(12)
    r = p.add_run(f"{label}. {title.rstrip('.')}." + (" " if legend and with_legend else "")); _font(r, d, 10, True)
    if legend and with_legend:
        r2 = p.add_run(legend); _font(r2, d, 10)
    return p


def _footer(d, res, R):
    from docx.shared import Pt
    for s in d.sections:
        if getattr(d, "_from_template", False) and any(x.text.strip() for x in s.footer.paragraphs): continue   # keep the template's own footer
        p = s.footer.paragraphs[0]; r = p.add_run(f"{res.name} · ursoDATA {R._version()} · {time.strftime('%Y-%m-%d')}"); _font(r, d, 8)


def _style(d, name, fallback="Normal"):
    try: return d.styles[name]
    except KeyError: return d.styles[fallback]


def _head(d, o):
    d.add_paragraph(o["title"], style=_style(d, "Title"))
    meta = [x for x in (o.get("subtitle"), o.get("author"), time.strftime("%B %d, %Y")) if x]
    for m in meta: d.add_paragraph(m)


def _methods(d, res, R):
    from docx.shared import Pt
    para, refs = R.methods.methods(res, R._version())
    d.add_heading("Methods", 1); d.add_paragraph(para)
    d.add_heading("References", 1)
    for i, x in enumerate(refs, 1):
        p = d.add_paragraph(f"{i}. {x}"); p.paragraph_format.left_indent = Pt(14); p.paragraph_format.first_line_indent = Pt(-14)
        for r in p.runs: r.font.size = Pt(9.5)
    (res.report_dir() / "references.ris").write_text(R.methods.ris(refs))


def build_docx(res, figure_ids, options=None, log=print):
    from docx.shared import Inches
    R, o, figs = _ctx(res, figure_ids, options, composite=False)
    d = _doc(_tpl(o, "docx")); _head(d, o)
    if o["summary_slide"]:
        d.add_heading("Data summary", 1); _table(d, R._summary_rows(res), head=["Item", "Value"])
        if res.has_cells:
            ps = res.per_sample().reset_index(); d.add_paragraph()
            _font(d.add_paragraph().add_run("Table 1. Per-sample summary."), d, None, True)
            _table(d, [[_fmt(v) for v in r] for r in ps.values], head=list(ps.columns), size=8.5)
    if figs: d.add_heading("Figures", 1)
    for i, r in enumerate(figs, 1):
        d.add_picture(r["files"]["png"], width=Inches(6.0))
        _caption(d, f"Figure {i}", r["title"], r.get("caption", ""), o["captions"])
    if o["methods_slide"]: _methods(d, res, R)
    _footer(d, res, R)
    out = res.report_dir() / f"{o['file_name']}.docx"; d.save(out); log(f"Saved {out}")
    return out


def build_panels_docx(res, figure_ids, options=None, log=print):
    """One multi-panel figure per page: the figure at full text width, then 'Figure N. Title.' and its legend."""
    from docx.shared import Inches
    from docx.enum.text import WD_BREAK
    R, o, figs = _ctx(res, figure_ids, options, composite=True)
    if not figs: raise ValueError("No multi-panel figures picked. Make them in the Plot studio (Multi-panel figure).")
    d = _doc(_tpl(o, "docx")); _head(d, dict(o, title=o.get("title") or f"{res.name}: figures"))
    for k, r in enumerate(figs):
        d.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)
        d.add_picture(r["files"]["png"], width=Inches(6.3))
        num, _, t = r["title"].partition(". ")
        _caption(d, num or f"Figure {k + 1}", t or r["title"], r.get("caption", ""), True)
    if o["methods_slide"]: _methods(d, res, R)
    _footer(d, res, R)
    out = res.report_dir() / f"{o['file_name']}_figures.docx"; d.save(out); log(f"Saved {out}")
    return out


def prs_from(template=None):
    """A 16:9 presentation, or the user's own template (.pptx/.potx) with its slides removed and its masters, layouts,
    theme colours/fonts and slide size kept. Returns (prs, W, H in inches, layouts dict, from_template)."""
    from pptx import Presentation
    from ._office import fix_templates; fix_templates("pptx")
    from pptx.util import Inches
    if template:
        prs = Presentation(_as_document(template, "pptx")); ids = prs.slides._sldIdLst
        for sid in list(ids): prs.part.drop_rel(sid.rId); ids.remove(sid)
    else:
        prs = Presentation(); prs.slide_width = Inches(13.333); prs.slide_height = Inches(7.5)
    L = list(prs.slide_layouts); byname = {l.name.lower(): l for l in L}
    pick = lambda *names, default: next((byname[n] for n in names if n in byname), default)
    lay = {"title": pick("title slide", default=L[0]),
           "figure": pick("title only", default=L[5] if len(L) > 5 else L[-1]) if template else (L[6] if len(L) > 6 else L[-1]),
           "blank": pick("blank", default=L[6] if len(L) > 6 else L[-1])}
    return prs, prs.slide_width / 914400, prs.slide_height / 914400, lay, bool(template)


def slide_title(s, txt, fallback):
    """Put the title in the layout's title placeholder when it has one (template look), else call fallback()."""
    ph = s.shapes.title
    if ph is not None: ph.text = txt; return ph
    return fallback()


def place_figure(s, png, legend, W, H, text, top=1.0, leg_size=12):
    """Picture centred in the free area of slide s (below its title), legend text under it."""
    from pptx.util import Inches
    from PIL import Image
    t = s.shapes.title
    if t is not None and t.top is not None and t.height is not None: top = max(0.4, (t.top + t.height) / 914400 + 0.1)
    cap_h = min(1.6, 0.35 + 0.22 * (len(legend) // 150 + 1)) if legend else 0
    bw, bh = W - 1.0, H - top - cap_h - 0.3
    with Image.open(png) as im: iw, ih = im.size
    sc = min(bw / iw, bh / ih); w, h = iw * sc, ih * sc
    s.shapes.add_picture(png, Inches((W - w) / 2), Inches(top + (bh - h) / 2), Inches(w), Inches(h))
    if legend: text(s, legend, 0.6, H - 0.2 - cap_h, W - 1.2, cap_h, leg_size)


def drop_empty_placeholders(s):
    """Body/picture placeholders of a template layout left empty would show 'Click to add text' in PowerPoint."""
    for p in list(s.placeholders):
        if p.placeholder_format.idx != 0 and not (p.has_text_frame and p.text_frame.text.strip()): p._element.getparent().remove(p._element)


def build_panels_pptx(res, figure_ids, options=None, log=print):
    """One multi-panel figure per slide (16:9) with its title, the legend under it and in the speaker notes."""
    from pptx import Presentation
    from ._office import fix_templates; fix_templates("pptx")
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from PIL import Image
    R, o, figs = _ctx(res, figure_ids, options, composite=True)
    if not figs: raise ValueError("No multi-panel figures picked. Make them in the Plot studio (Multi-panel figure).")
    prs, W, H, lay, tpl = prs_from(_tpl(o, "pptx"))

    def text(s, txt, x, y, w, h, size, bold=False):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = tb.text_frame; tf.word_wrap = True
        p = tf.paragraphs[0]; r = p.add_run(); r.text = txt; r.font.size = Pt(size); r.font.bold = bold
        if not tpl: r.font.name = FONT; r.font.color.rgb = RGBColor(0, 0, 0)
        return tb
    sub = "\n".join(x for x in (o.get("subtitle"), o.get("author"), time.strftime("%B %d, %Y")) if x)
    if o["title_slide"]:
        s = prs.slides.add_slide(lay["title"]); slide_title(s, o.get("title") or f"{res.name}: figures", lambda: text(s, o.get("title") or f"{res.name}: figures", 0.8, H * 0.35, W - 1.6, 1.2, 34, True))
        phs = [p for p in s.placeholders if p.placeholder_format.idx == 1]
        if phs: phs[0].text = sub
        else: text(s, sub, 0.8, H * 0.52, W - 1.6, 1.4, 18)
    for r in figs:
        s = prs.slides.add_slide(lay["figure"]); slide_title(s, r["title"], lambda: text(s, r["title"], 0.5, 0.25, W - 1.0, 0.7, 22, True))
        drop_empty_placeholders(s)
        place_figure(s, r["files"]["png"], r.get("caption", "") if o["captions"] else "", W, H, text)
        s.notes_slide.notes_text_frame.text = f"{r['title']}\n\n{r.get('caption', '')}"
    out = res.report_dir() / f"{o['file_name']}_figures.pptx"; prs.save(out); log(f"Saved {out}")
    return out


# ------------------------------------------------------------------------------------------------ PDF
class _Pdf:
    """A4 pages drawn with matplotlib: black Arial text, three-line tables, pictures, wrapped paragraphs."""
    W, H, L, Rm, T, B = 8.27, 11.69, 0.98, 0.98, 0.9, 0.9

    def __init__(self, path, title, footer):
        from matplotlib.backends.backend_pdf import PdfPages
        from matplotlib import font_manager as fm
        have = {x.name for x in fm.fontManager.ttflist}
        self.font = next((f for f in ("Arial", "Helvetica", "Liberation Sans") if f in have), "DejaVu Sans")
        self.pdf = PdfPages(str(path), metadata={"Title": title, "Creator": "ursoDATA"}); self.fig = None; self.page = 0; self.footer = footer
        self.CW = self.W - self.L - self.Rm

    def new(self):
        from matplotlib.figure import Figure
        if self.fig is not None: self.end()
        self.fig = Figure(figsize=(self.W, self.H)); self.y = self.H - self.T; self.page += 1

    def end(self):
        f = self.fig
        f.text(self.L / self.W, 0.45 / self.H, self.footer, fontsize=7.5, family=self.font, color="black")
        f.text((self.W - self.Rm) / self.W, 0.45 / self.H, str(self.page), fontsize=7.5, family=self.font, ha="right", color="black")
        self.pdf.savefig(f); self.fig = None

    def need(self, h):
        if self.fig is None or self.y - h < self.B: self.new()

    def text(self, s, size=10.5, bold=False, gap=0.08, indent=0.0):
        cpl = max(20, int(self.CW / (size * 0.0072)) - int(indent * 12))   # characters per line for Arial at this size
        lines = []
        for para in str(s).split("\n"): lines += textwrap.wrap(para, cpl) or [""]
        lh = size * 1.35 / 72
        for ln in lines:
            self.need(lh)
            self.fig.text((self.L + indent) / self.W, self.y / self.H, ln, fontsize=size, family=self.font, fontweight="bold" if bold else "normal", va="top", color="black")
            self.y -= lh
        self.y -= gap

    def caption(self, label, rest, size=9.5):
        """Bold 'Figure N. Title.' followed by the legend in normal weight, wrapped together."""
        self.text(label, size, bold=True, gap=0.02)
        if rest: self.text(rest, size, gap=0.2)
        else: self.y -= 0.18

    def table(self, rows, head=None, size=9):
        rows = [list(map(str, r)) for r in rows]; head = list(map(str, head)) if head else None
        allr = ([head] if head else []) + rows
        lens = [max(len(r[j]) for r in allr) + 2 for j in range(len(allr[0]))]
        cw = [self.CW * l / sum(lens) for l in lens]
        rh = size * 1.55 / 72
        self.need(rh * (2 + min(len(rows), 3)))
        x0, x1 = self.L / self.W, (self.L + self.CW) / self.W

        def line(y, lw): self.fig.add_artist(__import__("matplotlib").lines.Line2D([x0, x1], [y / self.H] * 2, color="black", lw=lw, transform=self.fig.transFigure))

        def row(r, bold):
            x = self.L
            for v, w in zip(r, cw):
                self.fig.text(x / self.W, (self.y - rh * 0.2) / self.H, v, fontsize=size, family=self.font, fontweight="bold" if bold else "normal", va="top", color="black"); x += w
            self.y -= rh
        line(self.y, 1.0)
        if head: row(head, True); line(self.y + rh * 0.05, 0.5)
        for r in rows:
            if self.y - rh < self.B:
                line(self.y, 1.0); self.new(); line(self.y, 1.0)
                if head: row(head, True); line(self.y + rh * 0.05, 0.5)
            row(r, False)
        line(self.y, 1.0); self.y -= 0.2

    def image(self, png, max_h=None):
        from PIL import Image
        import numpy as np
        with Image.open(png) as im: im = im.convert("RGB"); iw, ih = im.size; arr = np.asarray(im)
        w = self.CW; h = w * ih / iw; mh = max_h or (self.H - self.T - self.B - 1.6)
        if h > mh: h = mh; w = h * iw / ih
        self.need(h + 0.1)
        ax = self.fig.add_axes([(self.L + (self.CW - w) / 2) / self.W, (self.y - h) / self.H, w / self.W, h / self.H]); ax.imshow(arr, interpolation="lanczos"); ax.set_axis_off()
        self.y -= h + 0.12

    def close(self):
        if self.fig is not None: self.end()
        self.pdf.close()


def _pdf_head(P, o):
    P.new(); P.text(o["title"], 18, bold=True, gap=0.12)
    for m in [x for x in (o.get("subtitle"), o.get("author"), time.strftime("%B %d, %Y")) if x]: P.text(m, 11, gap=0.02)
    P.y -= 0.25


def _pdf_methods(P, res, R):
    para, refs = R.methods.methods(res, R._version())
    P.need(1.0); P.text("Methods", 13, bold=True, gap=0.06); P.text(para, 10.5, gap=0.2)
    P.need(0.8); P.text("References", 13, bold=True, gap=0.06)
    for i, x in enumerate(refs, 1): P.text(f"{i}. {x}", 9, gap=0.05)


def build_pdf(res, figure_ids, options=None, log=print):
    R, o, figs = _ctx(res, figure_ids, options, composite=False)
    out = res.report_dir() / f"{o['file_name']}.pdf"
    P = _Pdf(out, o["title"], f"{res.name} · ursoDATA {R._version()} · {time.strftime('%Y-%m-%d')}"); _pdf_head(P, o)
    if o["summary_slide"]:
        P.text("Data summary", 13, bold=True, gap=0.06); P.table(R._summary_rows(res), head=["Item", "Value"])
        if res.has_cells:
            ps = res.per_sample().reset_index(); P.text("Table 1. Per-sample summary.", 9.5, bold=True, gap=0.04)
            P.table([[_fmt(v) for v in r] for r in ps.values], head=list(ps.columns), size=8)
    for i, r in enumerate(figs, 1):
        if i == 1: P.need(3.0); P.text("Figures", 13, bold=True, gap=0.08)
        P.image(r["files"]["png"], max_h=6.2)
        P.caption(f"Figure {i}. {r['title'].rstrip('.')}.", r.get("caption", "") if o["captions"] else "")
    if o["methods_slide"]: _pdf_methods(P, res, R)
    P.close(); log(f"Saved {out}")
    return out


def build_panels_pdf(res, figure_ids, options=None, log=print):
    R, o, figs = _ctx(res, figure_ids, options, composite=True)
    if not figs: raise ValueError("No multi-panel figures picked. Make them in the Plot studio (Multi-panel figure).")
    out = res.report_dir() / f"{o['file_name']}_figures.pdf"
    P = _Pdf(out, o["title"], f"{res.name} · ursoDATA {R._version()} · {time.strftime('%Y-%m-%d')}")
    _pdf_head(P, dict(o, title=o.get("title") or f"{res.name}: figures"))
    for r in figs:
        P.new(); P.image(r["files"]["png"])
        num, _, t = r["title"].partition(". ")
        P.caption(f"{num}. {(t or r['title']).rstrip('.')}.", r.get("caption", ""))
    if o["methods_slide"]: P.new(); _pdf_methods(P, res, R)
    P.close(); log(f"Saved {out}")
    return out
