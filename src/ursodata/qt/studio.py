"""Plot studio of the desktop app: single figures, and panel figures put together from saved ones (mixed into Main)."""
from __future__ import annotations
import json
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QFontMetrics, QGuiApplication, QPainter
from PySide6.QtWidgets import (QAbstractButton, QBoxLayout, QButtonGroup, QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QScrollArea, QSizePolicy, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import theme as T
from .panel_canvas import PanelCanvas
from .theme import col, u
from .toolbar import Field, History, Tool, UndoButtons
from .widgets import ArrangeTile, Combo, Fold, Form, GeneField, LookTile, Picture, Segmented, StepField, Strip, Switch, FigTabs, HintText, Tiles, button, dim, h2, row, scaled, swatch

KIND_SUB = {"qc_violin": "Genes, UMIs, % MT", "cells_per_sample": "Bars", "qc_scatter": "Scatter", "umi_rank": "Lines", "top_genes": "Boxes", "qc_table": "Per sample", "reads": "Bars", "fastqc_table": "Table per file", "fastqc": "Quality, GC, adapters", "alignment": "STAR, reads in genes",
            "vdj_cells": "BCR and TCR", "clone_size": "BCR and TCR", "isotype": "BCR", "v_genes": "BCR and TCR", "cdr3_length": "BCR and TCR", "shared_clones": "Between samples", "tissue": "Genes, clusters, counts"}
KIND_ORDER = ["tissue", "qc_violin", "cells_per_sample", "qc_scatter", "umi_rank", "top_genes", "vdj_cells", "clone_size", "isotype", "v_genes", "cdr3_length", "shared_clones", "qc_table", "reads", "fastqc", "fastqc_table", "alignment"]
TABLES = ("qc_table", "fastqc_table")
NO_KEY = TABLES + ("reads", "top_genes", "shared_clones")
USES = {"show_median": (("qc_violin",), "This figure has no median line"), "show_n": (("qc_violin", "cells_per_sample", "reads", "vdj_cells", "clone_size", "isotype", "cdr3_length"), "This figure has no cell counts"),
        "legend": (NO_KEY, "This figure has no color key"), "frame": (TABLES, "A table has no axis lines"), "grid": (TABLES + ("tissue",), "This figure has no grid lines")}      # the first two: figures that have it; the others: figures that don't
READS = ("fastqc", "fastqc_table", "reads", "alignment")      # figures about the FASTQ files
OWN = dict(shape="curves", show_median=True, show_n=True, bold_title=False)      # what Scanpy and Seurat violins draw in their own way
ARG_NAME = {"metric": "Show", "x": "Across", "y": "Up", "n": "Genes", "per": "One bar per"}
PER_FIGURE = ("title", "xlabel", "ylabel")      # texts of one figure: not kept for the next one
ALIGN = [("al_left", "left", "Line up the left edges"), ("al_hcenter", "hcenter", "Line up the middles"), ("al_right", "right", "Line up the right edges"),
         ("al_top", "top", "Line up the top edges"), ("al_vcenter", "vcenter", "Line up the centers"), ("al_bottom", "bottom", "Line up the bottom edges")]


class FigItem(QAbstractButton):
    """A kind of figure in the list on the left."""
    def __init__(self, title, sub):
        super().__init__(); self.title, self.sub = title, sub; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setAttribute(Qt.WA_Hover); self.setFocusPolicy(Qt.TabFocus); self.setAccessibleName(title); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(190), u(48))
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); on = self.isChecked()
        if on or self.underMouse() or self.hasFocus(): p.setPen(Qt.NoPen); p.setBrush(col("sel", 1 if on else .5)); p.drawRoundedRect(self.rect(), u(8), u(8))
        a, b = T.font(1.0), T.font(.88); A, B = QFontMetrics(a), QFontMetrics(b); x, w = u(11), self.width() - u(18); y = (self.height() - A.height() - B.height()) / 2
        p.setFont(a); p.setPen(col("text")); p.drawText(QRectF(x, y, w, A.height()), Qt.AlignVCenter, A.elidedText(self.title, Qt.ElideRight, w)); p.setFont(b); p.setPen(col("muted")); p.drawText(QRectF(x, y + A.height(), w, B.height()), Qt.AlignVCenter, B.elidedText(self.sub, Qt.ElideRight, w))


def kind_label(k):
    from ..report import plots
    return {"reads": "Reads per file", "fastqc_table": "FastQC summary", "alignment": "Alignment"}.get(k, plots.KINDS[k]["label"])


def side_column(w=276):
    """A narrow column of settings that scrolls. Returns (widget, layout)."""
    sc = QScrollArea(); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setFixedWidth(u(w)); inner = QWidget(); inner.setObjectName("pagein"); v = QVBoxLayout(inner); v.setContentsMargins(0, 0, u(12), 0); v.setSpacing(u(10)); sc.setWidget(inner); T.BUS.changed.connect(lambda: sc.setFixedWidth(u(w))); return sc, v


class StudioMixin:
    # ------------------------------------------------------------ the look of a figure (shared with Results)
    def _style_init(self):
        from ..report.style import STYLE_DEFAULTS, STYLE_FIELDS, upgrade
        self.no_tools, self.style_w, self.STYLE = [], {}, {f["key"]: f for f in STYLE_FIELDS}
        try: s = json.loads(QSettings("ursoSOFT", "ursoDATA").value("plot_style") or "{}")
        except Exception: s = {}
        if s and "look" not in s and s.get("palette") == "ursus": s["palette"] = "look"          # from before the looks: the old default colors
        if s: s = upgrade(s)
        self.fig_style = dict(STYLE_DEFAULTS, **{k: v for k, v in s.items() if k in STYLE_DEFAULTS}); self._own = dict(OWN); self._keep_own()
        if not s.get("_dpi600"): self.fig_style["dpi"] = max(600, int(self.fig_style.get("dpi") or 600))

    def _style_field(self, key, tool=False):
        """The control for one setting. The same setting can have more than one control (Results, Plot studio, tool row): all follow."""
        f = self.STYLE[key]; t = f["type"]; pick = lambda v: self._style_pick(key, v)
        if key == "look": w = Tiles(LookTile, f["choices"]); w.picked.connect(pick); t = "seg"
        elif key == "shape": w = Segmented([(b, a) for a, b in f["choices"]], fill=True, tight=True); w.picked.connect(pick); t = "seg"
        elif key == "palette": w = Combo(fn=pick); w.setIconSize(QSize(46, 14)); t = "palette"
        elif t == "bool": w = Switch(f.get("help", f["label"])); w.toggled.connect(pick); w.setAccessibleName(f["label"])
        elif t in ("int", "float"):
            sb = QSpinBox() if t == "int" else QDoubleSpinBox(); sb.setRange(f.get("min", 0), f.get("max", 1000)); sb.setSingleStep(f.get("step", 1)); sb.setKeyboardTracking(False); sb.setAccessibleName(f["label"])
            if t == "float": sb.setDecimals(2 if f.get("step", 1) < .5 else 1)
            if f.get("min") == 0 and "0 = " in f.get("help", ""): sb.setSpecialValueText("Auto")
            sb.valueChanged.connect(pick); w = StepField(sb); w.val = sb; t = "num"
        elif t == "choice": w = Combo([(b, a) for a, b in f["choices"]], pick); t = "combo"
        elif t == "multi":
            w = button("", None, "menu"); m = QMenu(w); w.setMenu(m); w.acts = {}
            for c, lbl in f["choices"]: a = m.addAction(lbl); a.setCheckable(True); w.acts[c] = a; a.triggered.connect(lambda *_: pick([c for c, a in w.acts.items() if a.isChecked()] or ["png"]))
        else: w = QLineEdit(); w.setPlaceholderText(f.get("placeholder", "")); w.textEdited.connect(pick)
        if f.get("help") and t != "seg": w.setToolTip(f["help"])
        self.style_w.setdefault(key, []).append((t, w)); return w

    def _style_pick(self, key, v):
        if self._syncing or self.fig_style.get(key) == v: return
        s = self.fig_style; was = s["look"]; s[key] = v
        if key == "look":           # each package draws violins; ursoDATA goes back to the shape used before
            if v == "ursodata": s.update(self._own)
            elif was == "ursodata": s.update(shape="violin", show_median=False, show_n=False)
            if v != "ursodata": s["bold_title"] = v == "seurat"      # Seurat's titles are bold
        self._keep_own()
        self._style_changed()

    def _keep_own(self):
        """What the ursoDATA look goes back to after a look at the others."""
        if self.fig_style["look"] == "ursodata": self._own = {k: self.fig_style[k] for k in OWN}

    _syncing = False

    def _style_changed(self):
        s = {k: v for k, v in self.fig_style.items() if k not in PER_FIGURE}; s["_dpi600"] = True; QSettings("ursoSOFT", "ursoDATA").setValue("plot_style", json.dumps(s)); self._style_sync(); self._fig_changed(); self._drawn.pop("results", None)
        if self.current == "results": self._res_timer.start()

    def _style_sync(self):
        """Every control shows the setting it stands for."""
        self._syncing = True; s = self.fig_style
        try:
            for k, ws in self.style_w.items():
                for t, w in ws:
                    v = s[k]
                    if t == "seg": w.set(v)
                    elif t == "bool": w.setChecked(bool(v))
                    elif t == "num": w.val.setValue(v)
                    elif t == "combo": w.set(v)
                    elif t in ("tool", "check"): w.setChecked(bool(v))
                    elif t == "multi": [a.setChecked(c in v) for c, a in w.acts.items()]; w.setText(", ".join(c.upper() for c in w.acts if c in v))
                    elif t == "palette":
                        if w.property("look") != s["look"] or not w.count(): self._palettes(w, s["look"])
                        w.set(v)
                    elif t == "text" and w.text() != str(v): w.setText(str(v))
        finally: self._syncing = False
        for key, acts in getattr(self, "menu_acts", {}).items(): [a.setChecked(k == s[key]) for k, a in acts.items()]
        self._style_words()

    def _palettes(self, w, look):
        from ..report.colors import palette
        w.clear(); w.setProperty("look", look)
        for k, lbl in self.STYLE["palette"]["choices"]: w.addItem(swatch(palette(k, 4, look)), lbl, k)

    def _style_words(self):
        """The short summary next to each closed section."""
        s = self.fig_style
        if not hasattr(self, "folds"): return
        g = lambda v: f"{v:g}"; self.folds["size"].summary(f"{g(s['width'])} × {g(s['height'])} in"); self.folds["text"].summary(f"{s['font']}, {g(s['font_size'])} pt")
        self.folds["lines"].summary(", ".join(x for x, on in (("Median", s["show_median"]), ("cell counts", s["show_n"]), ("grid", s["grid"])) if on).capitalize() or "None"); self.folds["points"].summary(("Shown" if s["show_points"] else "Off") + f", {g(round(100 * s['alpha']))}%"); self.folds["axes"].summary(", ".join(x for x in ("Own text" if any(s[k] for k in PER_FIGURE) else "", dict(self.STYLE["frame"]["choices"])[s["frame"]] if s["frame"] != "xy" else "") if x) or "Automatic")

    def _style_reset(self):
        from ..report.style import STYLE_DEFAULTS
        self.fig_style = dict(STYLE_DEFAULTS); self._own = dict(OWN); self._style_changed()

    # ------------------------------------------------------------ page
    def _page_plots(self):
        self.studio_mode = "single"; w = QWidget(); w.setObjectName("page"); v = QVBoxLayout(w); v.setContentsMargins(u(40), u(18), u(28), u(12)); v.setSpacing(u(14))
        h = QHBoxLayout(); self.mode_seg = Segmented([("Single figure", "single"), ("Panel figure", "panel")], "single"); self.mode_seg.picked.connect(self._studio_mode); h.addWidget(self.mode_seg); h.addStretch(1); h.addWidget(dim("Figures from", wrap=False, k=1.0)); h.addWidget(self._folder_btn()); v.addLayout(h)
        self.studio_stack = QStackedWidget(); self.studio_stack.addWidget(self._single_page()); self.studio_stack.addWidget(self._panel_page()); v.addWidget(self.studio_stack, 1)
        g = QHBoxLayout(); g.setSpacing(u(16)); g.addWidget(h2("Saved figures")); self.b_all = button("Save default figures", self._fig_apply); g.addWidget(self.b_all); g.addStretch(1); self.strip_hint = dim("", wrap=False); g.addWidget(self.strip_hint)
        self.strip_single = [button("Remove", self._fig_remove, "link", "Take it off the list (the files stay in the folder)"), button("Open folder", lambda: self.R and self._open_link(f"folder:{self.R.outdir / 'figures'}"), "link")]
        for b in self.strip_single: g.addWidget(b)
        v.addLayout(g); self.strip = Strip("Saved figures show up here. Save default figures makes the usual set at once."); self.strip.clicked.connect(self._strip_click); self.strip.double.connect(self._strip_double); v.addWidget(self.strip)
        self._pv_timer = QTimer(self, singleShot=True, interval=250); self._pv_timer.timeout.connect(self._fig_draw); self._pan_timer = QTimer(self, singleShot=True, interval=200); self._pan_timer.timeout.connect(self._pan_draw)
        self.fig_hist = History(self._fig_state, lambda s: self._fig_put(*s, hist=False)); self.pan_hist = History(lambda: dict(figs=self.pans, at=self.pan_i), self._pan_put); self._studio_tools(); self._style_sync(); self._pan_sync(); self._studio_mode("single"); return self._with_empty(w, "Run your data first, or open the output folder of an earlier run.")

    def _studio_tools(self):
        f = self._style_field; font = f("font", True); font.setFixedWidth(u(150)); size = f("font_size", True); size.setFixedWidth(u(72)); size.setToolTip("Text size in points")
        def bump(d): self._style_pick("font_size", max(4.0, min(40.0, float(self.fig_style["font_size"]) + d)))
        def toggle(key, icon, tip): t = Tool(icon, tip=tip, fn=lambda on: self._style_pick(key, on), check=True); self.style_w.setdefault(key, []).append(("tool", t)); return t
        self.menu_acts = {}
        def pick(key, icon, tip, none):
            m = QMenu(self); acts = self.menu_acts[key] = {}
            for k, lbl in self.STYLE[key]["choices"]: a = m.addAction(none if k == "none" else lbl, lambda k=k: (self._style_pick(key, k), self._style_sync())); a.setCheckable(True); acts[k] = a
            t = Tool(icon, tip=tip, menu=m); self.style_w.setdefault(key, []).append(("menu", t)); return t
        m = QMenu(self)
        for key, lbl in (("bold_title", "Title"), ("bold_label", "Axis names"), ("bold_tick", "Numbers and names on the axes"), ("bold_legend", "Color key")):
            a = m.addAction(lbl); a.setCheckable(True); a.triggered.connect(lambda on, key=key: self._style_pick(key, on)); self.style_w.setdefault(key, []).append(("check", a))
        bold = Tool("bold", tip="Bold text", menu=m); axes = pick("frame", "axes", "Axis lines: where and how thick", "No lines"); m = axes.menu(); m.addSeparator(); self.menu_acts["axis_width"] = acts = {}
        for n in (0.0, .5, 1.0, 1.5, 2.0, 3.0): a = m.addAction(f"{n:g} pt thick" if n else "Automatic thickness", lambda n=n: (self._style_pick("axis_width", n), self._style_sync())); a.setCheckable(True); acts[n] = a
        self._undo_fig, self._undo_pan = UndoButtons(self.fig_hist), UndoButtons(self.pan_hist)
        self.toolbar.add("plots_single", [self._undo_fig.pair(), [Field(font, "Font"), Field(size, "Size"), Tool("smaller", tip="Smaller text", fn=lambda: bump(-1)), Tool("bigger", tip="Bigger text", fn=lambda: bump(1)), bold],
                                          [toggle("show_title", "title", "Title"), pick("legend", "legend", "Color key: where it goes", "No color key"), axes, toggle("grid", "grid", "Grid lines"), toggle("show_median", "median", "Median line"), toggle("show_n", "count", "Cell counts")],
                                          None, [Tool("reset", "Reset look", "Back to the first settings", self._style_reset), Tool("copy", "Copy image", "Copy the figure", self._fig_copy)]])
        self.al_tools = [Tool(ic, tip=tip, fn=lambda k=k: self._pan_align(k)) for ic, k, tip in ALIGN]
        self.same_tools = [Tool("same_w", tip="Give every panel the width of this one", fn=lambda: self._pan_match("w")), Tool("same_h", tip="Give every panel the height of this one", fn=lambda: self._pan_match("h")), Tool("spread_h", tip="Equal gaps from left to right", fn=lambda: self._pan_spread("h")), Tool("spread_v", tip="Equal gaps from top to bottom", fn=lambda: self._pan_spread("v"))]
        self.toolbar.add("plots_panel", [self._undo_pan.pair(), self.al_tools[:3], self.al_tools[3:], self.same_tools, None, [Tool("cross", "Clear panels", "Start with an empty figure", self._pan_clear), Tool("copy", "Copy image", "Copy the figure", self._pan_copy)]])

    def _studio_mode(self, m):
        self.studio_mode = m; self.mode_seg.set(m); self.studio_stack.setCurrentIndex(0 if m == "single" else 1); [b.setVisible(m == "single") for b in self.strip_single]; self._all_button(); self.strip_hint.setText("Double-click one to edit it again" if m == "single" else "Click figures in the order you want them"); self._strip_marks()
        if self.current == "plots": self.tool_row(); self._studio_draw()

    def _studio_draw(self): (self._fig_draw if self.studio_mode == "single" else self._pan_draw)()

    def _gallery_fill(self):
        """The saved figures, then the panel figures made from them."""
        from ..report import plots
        recs = [r for r in plots.figures(self.R) if Path(r["files"].get("png", "")).is_file()] if self.R else []; self.recs = {r["id"]: r for r in recs}; one = [r for r in recs if r.get("kind") != "composite"]; many = [r for r in recs if r.get("kind") == "composite"]
        self.strip.fill([(r["id"], r["files"]["png"], r["title"]) for r in one + many]); self._pan_known(); self._pan_tabs_fill(); self._strip_marks(); self._drawn.pop("panel", None); self._all_button()

    def _strip_marks(self):
        from ..report.panels import letter
        if self.studio_mode == "panel": self.strip.badges({p["id"]: letter(i, "lower" if self.pan["lay"]["letters"] in ("lower", "paren") else "upper") for i, p in enumerate(self.pan["panels"])})
        else: self.strip.badges({})

    def _strip_click(self, fid):
        if self.studio_mode == "single": return self.strip.select(fid)
        if self.recs[fid].get("kind") == "composite": self._strip_marks(); return self._pan_load(self.recs[fid])
        self._pan_toggle(fid)

    def _strip_double(self, fid):
        r = self.recs.get(fid)
        if not r: return
        if r.get("kind") == "composite": self._studio_mode("panel"); return self._pan_load(r)
        if self.studio_mode == "single": self._fig_load(r)

    # ------------------------------------------------------------ single figures
    def _single_page(self):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(24)); L = QWidget(); L.setFixedWidth(u(196)); T.BUS.changed.connect(lambda: L.setFixedWidth(u(196))); lv = QVBoxLayout(L); lv.setContentsMargins(0, 0, 0, 0); lv.setSpacing(u(2)); self.kind_g = QButtonGroup(self); self.kinds = {}; self.kind_v = lv
        self.kind_note = dim("The FastQC and alignment figures appear here for FASTQ runs.", k=.88); self.kind_note.setContentsMargins(u(11), u(10), 0, 0); lv.addWidget(self.kind_note); lv.addStretch(1); ls = QScrollArea(); ls.setWidgetResizable(True); ls.setWidget(L); L.setObjectName("pagein"); ls.setFixedWidth(u(202)); ls.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); T.BUS.changed.connect(lambda: ls.setFixedWidth(u(202))); h.addWidget(ls)
        m = QVBoxLayout(); m.setSpacing(u(12)); self.preview = Picture("", paper=True); self.preview.on_resize = lambda: self._fig_changed(False); m.addWidget(self.preview, 1); nh = self.names_l = QBoxLayout(QBoxLayout.LeftToRight); nh.setSpacing(u(14)); self.fig_name, self.fig_title = QLineEdit(), QLineEdit()
        for lbl, e, tip in (("File name", self.fig_name, "Files with this name are replaced when you save"), ("Slide title", self.fig_title, "Title of the figure in reports")): q = QHBoxLayout(); q.setSpacing(u(10)); t = dim(lbl, wrap=False); t.setMinimumWidth(u(74)); q.addWidget(t); q.addWidget(e, 1); e.setToolTip(tip); e.textEdited.connect(lambda *_: self.fig_hist.soon()); nh.addLayout(q, 1)
        m.addLayout(nh); h.addLayout(m, 1); sc, v = side_column(); R = QVBoxLayout(); R.setSpacing(u(12)); R.addWidget(sc, 1); h.addLayout(R); f = self._style_field
        lh = QHBoxLayout(); lh.addWidget(h2("Look")); lh.addStretch(1); v.addLayout(lh); v.addWidget(f("look")); self.fig_form = Form(); v.addLayout(self.fig_form); self.w_shape = self.fig_form.add("Shape", f("shape")); self.args_form = Form(); v.addLayout(self.args_form); self.col_form = Form(); v.addLayout(self.col_form)
        self.w_palette = self.col_form.add("Colors", f("palette")); self.w_cmap = self.col_form.add("Color scale", f("cmap")); self.folds = {}; self._fold_forms = {}
        for k, t in (("size", "Size and file"), ("text", "Text"), ("lines", "Lines and labels"), ("points", "Points"), ("axes", "Title and axes")): fo = Fold(t); v.addWidget(fo); self.folds[k] = fo; q = Form(); fo.v.addLayout(q); self._fold_forms[k] = q
        F = self._fold_forms; extra = lambda form, key, lbl: self._only_without_tools(form, form.add(lbl, f(key)))
        for key, lbl in (("width", "Width (in)"), ("height", "Height (in)"), ("dpi", "Resolution (dpi)"), ("fmt", "Format"), ("transparent", "Clear background")): F["size"].add(lbl, f(key))
        for key, lbl in (("font", "Font"), ("font_size", "Text size (pt)")): extra(F["text"], key, lbl)
        for key, lbl in (("bold_title", "Bold title"), ("bold_label", "Bold axis names"), ("bold_tick", "Bold numbers"), ("bold_legend", "Bold color key")): F["text"].add(lbl, f(key))
        for key, lbl in (("title_size", "Title size"), ("label_size", "Axis names"), ("tick_size", "Numbers"), ("legend_size", "Color key")): F["text"].add(lbl, f(key))
        for key, lbl in (("show_median", "Median line"), ("show_n", "Cell counts"), ("grid", "Grid lines"), ("legend", "Color key")): extra(F["lines"], key, lbl)
        self.w_cut = {}
        for k, lbl in (("lo", "Lower cutoff"), ("hi", "Upper cutoff")): e = QLineEdit(); e.setPlaceholderText("None"); e.setToolTip("Draws a dashed line at this value"); e.editingFinished.connect(self._fig_changed); self.w_cut[k] = F["lines"].add(lbl, e)
        self.cut_note = dim("Nothing to set for this figure.", k=.9); F["lines"].add("", self.cut_note, wide=True)
        for key, lbl in (("show_points", "Cells on the violins"), ("point_size", "Point size"), ("alpha", "Strength")): F["points"].add(lbl, f(key))
        extra(F["axes"], "show_title", "Title")
        for key, lbl in (("title", "Title text"), ("show_xlabel", "Bottom name"), ("xlabel", "Text"), ("show_ylabel", "Side name"), ("ylabel", "Text"), ("frame", "Axis lines"), ("axis_width", "Thickness (pt)"), ("log_y", "Log scale"), ("rotate_x", "Tilt names (°)")): F["axes"].add(lbl, f(key))
        v.addStretch(1); bh = QHBoxLayout(); bh.setContentsMargins(0, 0, u(12), 0); bh.setSpacing(u(8)); cp = button("Copy image", self._fig_copy); self.no_tools.append(cp); bh.addWidget(cp); bh.addWidget(button("Save figure", self._fig_save, "primary"), 1); R.addLayout(bh); self._kind = None; self._arg_w = {}; return w

    def _only_without_tools(self, form, w):
        """This setting sits in the tool row; it shows here only while the tool row is hidden."""
        class Both:
            def setVisible(self, on): form.show_row(w, on)
        self.no_tools.append(Both()); return w

    def _studio_fill(self):
        """The kinds of figures this run can show."""
        from ..report import plots
        for b in self.kinds.values(): self.kind_g.removeButton(b); self.kind_v.removeWidget(b); b.hide(); b.deleteLater()
        self.kinds = {}; av = plots.available(self.R); self.fig_name.clear(); self.fig_title.clear(); self.kind_note.setVisible("fastqc_table" not in av)
        for i, k in enumerate(x for x in KIND_ORDER if x in av):
            b = FigItem(kind_label(k), KIND_SUB[k]); b.clicked.connect(lambda _=False, k=k: self._fig_put(k, {}, names=("", ""))); self.kind_g.addButton(b); self.kind_v.insertWidget(i, b); self.kinds[k] = b
        self._pan_open(); k = self._kind if self._kind in av else (next((x for x in KIND_ORDER if x in av), None))
        if k: self._fig_put(k, dict(metric="nFeature_RNA") if k == "qc_violin" and "nFeature_RNA" in self.R.obs else {}, hist=False)
        else: self._kind = None; self.preview.set_msg("This folder has no cells or FastQC files to draw. Figures need the AnnData file (.h5ad).")
        self.fig_hist.reset()

    def _fig_state(self): return [self._kind, self._fig_args(), dict(self.fig_style), (self.fig_name.text(), self.fig_title.text())]

    def _fig_put(self, kind, args=None, style=None, names=("", ""), hist=True):
        """Show this figure with these settings."""
        if kind not in self.kinds: return
        self.kinds[kind].setChecked(True); fresh = kind != self._kind; self._kind = kind; self._args_build(args or {})
        if style is not None: self.fig_style = dict(self.fig_style, **{k: v for k, v in style.items() if k in self.fig_style}); self._keep_own()
        elif fresh: self.fig_style.update({k: "" for k in PER_FIGURE})
        self.fig_name.setText(names[0]); self.fig_title.setText(names[1]); self._style_sync(); self._fig_uses(); self._fig_changed(hist)

    def _arg_items(self, k, t):
        """The choices of a setting of type t for figure k, as [(text, value), ...] (Plot studio and Results)."""
        from ..report import clones, reads, tissue
        from ..report.results import QC_LABEL
        if t in ("tsample", "tcolor", "tzoom", "tpicture"): return {"tsample": lambda: [(s, s) for s in tissue.samples(self.R)], "tcolor": lambda: tissue.color_items(self.R), "tzoom": lambda: tissue.ZOOM, "tpicture": lambda: tissue.PICTURE}[t]()
        cells = self.R.has_cells; gs = [(g, g) for g in self.R.group_cols()] if cells and t in ("group", "color", "qc+group") else []; qc = [(QC_LABEL[c], c) for c in self.R.qc_cols()] if cells and t in ("qc", "qc+group") else []
        return {"qc": qc, "group": gs, "color": [("Automatic", "auto")] + gs, "qc+group": gs + qc, "per": [("FASTQ file", "file"), ("Sample", "sample")],
                "receptor": [(clones.NAMES[p], p) for p in clones.receptors(self.R.obs)] if t == "receptor" else [], "locus": clones.loci(self.R.obs) if t == "locus" else [],
                "fqplot": [(v[0], p) for p, v in reads.PLOTS.items()], "fqfile": reads.file_choices(self.R) if t == "fqfile" else [], "align": reads.align_choices(self.R) if t == "align" else []}[t]

    def _args_build(self, vals):
        """The choices of this kind of figure (what to show, how to group and color)."""
        from ..report import clones, plots
        k = self._kind; f = self.args_form; f.clear(); self._arg_w = {}; d = dict(plots.ARG_DEFAULTS.get(k, {}), **{a: b for a, b in vals.items() if b not in (None,)}); cells = self.R.has_cells; gs = [(g, g) for g in self.R.group_cols()] if cells else []
        recs = clones.receptors(self.R.obs) if cells and k in clones.KINDS else []
        if d.get("chain") == "auto" and recs: d["chain"] = recs[0]
        if d.get("locus") == "auto" and recs: d["locus"] = clones._locus(self.R, {})
        self._arg_keep = {}
        if k == "tissue": from ..report import tissue; d = tissue.settings(self.R, d)
        for key, label, t in plots.KINDS[k]["args"]:
            if t == "hidden": self._arg_keep[key] = d.get(key); continue
            if t == "gene": w = GeneField(self.R.gene_names(), d.get(key) or self.R.good_gene(), lambda *_: self._fig_changed()); f.add(label, w); self._arg_w[key] = w; continue
            if t == "num": e = self.w_cut[key]; e.setText("" if d.get(key) in (None, "") else str(d[key])); self._arg_w[key] = e; continue
            if t == "int": sb = QSpinBox(); sb.setRange(5, 50); sb.setKeyboardTracking(False); sb.setValue(int(d.get(key) or 20)); sb.valueChanged.connect(self._fig_changed); w = StepField(sb); w.val = sb
            else:
                items = tissue.zoom_items(d.get(key)) if t == "tzoom" else self._quality_items(d["sample"]) if t == "tquality" else self._arg_items(k, t); w = Combo(items, self._fig_quality if t == "tquality" else lambda *_: (self._fig_uses(), self._fig_changed())); v = d.get(key) or ("condition" if key == "color_by" and any(g == "condition" for g, _ in gs) else None)
                if key == "color" and k != "tissue" and key not in vals and any(g == "condition" for g, _ in gs): v = "condition"
                if v == "auto" and t == "qc+group": v = "condition" if any(g == "condition" for g, _ in gs) else "sample_id"
                w.set(v)
            self._arg_w[key] = w
            if t == "tzoom": w = self.fig_zoom = self._map_zoom(w, self._fig_args, self._tissue_map)
            f.add(ARG_NAME.get(key, label), w)
            if t == "tzoom": self.fig_mini, self.fig_mouse = self._map_rows(f, self._fig_args, self._tissue_map, self._fig_uses)
            if t == "tsample": f.show_row(w, len(items) > 1); w.activated.connect(lambda *_: (self._arg_keep.update(at=""), self._arg_w["quality"].refill(self._quality_items(self._fig_args()["sample"]), "auto"), self._fig_changed()))
        if k in READS: self.b_report = button("", self._open_reads_report, "link"); f.add("", self.b_report, wide=True)

    def _reads_report(self, args=None):
        """(words, file) of the original report behind this figure: FastQC's own page for one file, MultiQC's for all."""
        x = (self._fig_args() if args is None else args).get("file"); one = next((p for p in self.R.fastqc_html() if p.name == f"{x}_fastqc.html"), None)
        return ("Open the original FastQC report", str(one)) if one else ("Open the MultiQC report", str(self.R.multiqc)) if self.R.multiqc else ("Open the FastQC reports", f"folder:{self.R.outdir / 'qc'}")

    def _open_reads_report(self): self._open_link(self._reads_report()[1])

    def _tissue_map(self, a):
        """Another field of the tissue map in Plot studio: closer, further or beside it."""
        from ..report import tissue
        self._arg_keep["at"] = a["at"]; self._arg_w["zoom"].refill(tissue.zoom_items(a["zoom"]), a["zoom"]); self._fig_changed()

    def _fig_quality(self, v):
        s = self._fig_args()["sample"]; v = self._pick_quality(s, v); self._arg_w["quality"].refill(self._quality_items(s), v); self._fig_changed()

    def _tissue_click(self, fx, fy): self._tissue_closer(self.preview, self._fig_args(), self._tissue_map, fx, fy)

    def _fig_args(self):
        out = dict(self._arg_keep) if getattr(self, "_arg_keep", None) else {}
        for k, w in self._arg_w.items(): out[k] = w.currentData() if isinstance(w, Combo) else w.val.value() if isinstance(w, StepField) else w.text().strip()
        return out

    def _own_colors(self, k, a):
        """(a table, a plot whose colors are fixed): there the Colors setting does nothing."""
        one = a.get("file") not in ("all", "R1", "R2"); return k in TABLES or a.get("plot") == "table" or (a.get("plot") == "over" and one), k == "fastqc" and (a.get("plot") in ("content", "tile") or (a.get("plot") == "quality" and one))

    def _fig_uses(self):
        """Only the settings that change this figure are shown."""
        from ..report.results import QC_COLS
        k = self._kind; vio, sca = k == "qc_violin", k == "qc_scatter"; c = self._fig_args().get("color"); tis = k == "tissue"; num = sca and c in QC_COLS or tis and (c in QC_COLS + ["gene", "cell_area"]); s = self.fig_style; self.fig_form.show_row(self.w_shape, vio); self.col_form.show_row(self.w_cmap, num)
        if tis: a = self._fig_args(); self.args_form.show_row(self._arg_w["gene"], c == "gene"); self.args_form.show_row(self._arg_w["quality"], a["picture"] != "hide" and self.R.tissue_image(a["sample"]) is not None)
        if tis: self._map_uses(self.preview, self.args_form, self.fig_zoom, self.fig_mini, self.fig_mouse, self._fig_args, self._tissue_map)
        else: self.preview.set_map()
        if k in READS and (self.R.multiqc or self.R.fastqc_html()): self.b_report.setText(self._reads_report()[0])
        elif k in READS: self.b_report.hide()
        a = self._fig_args() if k in ("fastqc", "alignment") else {}; tab, fixed = self._own_colors(k, a)
        self.col_form.show_row(self.w_palette, not num and not tab and not fixed)
        for key, (kinds, why) in USES.items():
            for t, w in self.style_w.get(key, []):
                if t in ("tool", "menu"): on = k in kinds if key in ("show_median", "show_n") else k not in kinds; on = on and not (tab and key in ("legend", "frame", "grid")); w.setEnabled(on); w.setToolTip(w.accessibleName() if on else why)
        for e in self.w_cut.values(): self._fold_forms["lines"].show_row(e, vio)
        self._fold_forms["lines"].show_row(self.cut_note, not vio and self.tools_on()); self.folds["points"].setVisible(sca or tis or k == "v_genes" or (vio and s["shape"] == "violin"))

    def _fig_changed(self, hist=True, *_):
        self._drawn.pop("single", None)
        if self._kind: self._fig_uses()
        if self.current == "plots" and self.studio_mode == "single": self._pv_timer.start()
        if hist is not False: self.fig_hist.soon()

    def _fig_draw(self):
        if not self.R or not self._kind or self.current != "plots" or self.studio_mode != "single" or self._drawn.get("single"): return
        from ..report import plots
        self._drawn["single"] = True; self.fig_name.setPlaceholderText(plots.default_name(self._kind, self._fig_args())); self.fig_title.setPlaceholderText(self.fig_style["title"] or plots.auto_title(self._kind, self._fig_args()))
        try: QGuiApplication.setOverrideCursor(Qt.WaitCursor); self.preview.set_png(plots.preview_png(self.R, self._kind, self._fig_args(), self.fig_style, target_px=int(self.preview.width() * max(1.5, self.preview.devicePixelRatioF() or 1.0)))); self._map_drawn(self.preview, self._kind)
        except Exception as e: self.preview.set_msg(f"This figure can't be drawn: {e}")
        finally: QGuiApplication.restoreOverrideCursor()

    def _fig_save(self):
        if not self.R or not self._kind: return
        from ..report import plots
        try: r = plots.save_figure(self.R, self._kind, self._fig_args(), self.fig_style, self.fig_name.text().strip() or None, self.fig_title.text().strip() or None)
        except Exception as e: return QMessageBox.warning(self, "Save figure", str(e))
        self.status.showMessage("Saved " + " and ".join(Path(x).name for x in r["files"].values())); self._gallery_fill(); self._report_fill(); self.strip.select(r["id"])

    def _fig_copy(self):
        if self.preview._pm: QGuiApplication.clipboard().setPixmap(self.preview._pm); self.status.showMessage("The figure is copied")

    def _fig_load(self, r):
        from ..report import plots
        self._fig_put(r["kind"], r.get("args") or {}, plots.record_style(r), (r["id"], r["title"])); self.strip.select(r["id"])

    def _fig_remove(self):
        from ..report import plots
        ids = [k for k, t in self.strip.th.items() if t.isChecked()]
        if not ids: return self.status.showMessage("Click a saved figure first, then Remove")
        for i in ids: plots.remove_figure(self.R, i)
        self._gallery_fill(); self._report_fill()

    def _fig_standard(self):
        if not self.R: return
        from ..report import plots
        R, st = self.R, dict(self.fig_style, title="", xlabel="", ylabel=""); self.bg("Save default figures", lambda log: plots.standard_figures(R, st, log=log), after=lambda: (self._gallery_fill(), self._report_fill()))

    AUTO = "Saving the figures"

    def _auto_figures(self, outdir):
        """After a run: every standard figure (no panel figures) goes into its folder "figures", for each kind of Visium HD cells and bins."""
        wait = self._auto_next = getattr(self, "_auto_next", [])
        if self.AUTO in self.tasks: return None if outdir in wait else wait.append(outdir)      # the figures of the run before are still being saved
        st = dict(self.fig_style, title="", xlabel="", ylabel=""); n = []
        def job(log):
            from ..report import Results, plots
            try:
                R = Results(outdir)
                for r in [Results(d) for _, d in R.parts] or [R]: n.extend(plots.standard_figures(r, st, log=log, auto=True))
            except Exception as e: log(f"Warning: the figures were not saved: {e}")          # the data files are fine
        def done():
            self._gallery_fill(); self._report_fill()
            self.status.showMessage(f"{len(n)} figures are saved in the folder figures" if n else "The figures were not saved. The log on the Run page says why.")
            if wait: self._auto_figures(wait.pop(0))
        self.bg(self.AUTO, job, after=done)

    # What stays with each figure when a change is applied to all: its texts, its size and the axis settings that fit its data
    OWN = ("title", "xlabel", "ylabel", "width", "height", "log_y", "rotate_x")

    def _all_button(self):
        """The button beside "Saved figures": the figures save themselves after a run, so it applies the change to them. Without any, it makes them."""
        have = any(r.get("kind") != "composite" for r in getattr(self, "recs", {}).values()); self.b_all.setText("Apply the change" if have else "Save default figures"); self.b_all.setVisible(self.studio_mode == "single" or not have)
        self.b_all.setToolTip("Draw all saved figures again with the look, colors, fonts and lines you see now. Each keeps its own title and size." if have else "Save the default set of figures of this run, in the look you see now. Maps of single genes are not in it.")

    def _fig_apply(self): self._fig_all_look() if self.b_all.text() == "Apply the change" else self._fig_standard()

    def _fig_all_look(self):
        """Give every saved figure the style shown now."""
        from ..report import plots
        recs = [r for r in plots.figures(self.R) if r.get("kind") in plots.KINDS] if self.R else []; s = {k: v for k, v in self.fig_style.items() if k not in self.OWN}
        if not recs: return self.status.showMessage("Save some figures first")
        if QMessageBox.question(self, "Apply the change", f"Draw all {len(recs)} saved figures again the way this one looks? Their files are replaced.") != QMessageBox.Yes: return
        R = self.R
        def job(log):
            order = [r["id"] for r in plots.figures(R)]
            for r in recs: plots.save_figure(R, r["kind"], r.get("args") or {}, dict(plots.record_style(r), **s), r["id"], r["title"]); log(f"Saved {r['id']}")
            plots.set_order(R, order)
        self.bg("Applying the change", job, after=lambda: (self._gallery_fill(), self._report_fill()))

    # ------------------------------------------------------------ panel figures
    def _pan_new(self, number=1):
        from ..report.panels import DEFAULTS
        return dict(lay=dict(DEFAULTS), panels=[], auto=True, number=number, was=0, title="", legend="")          # was: the number it was saved with

    # Figure 1, 2, 3 ... of this folder: self.pans in the order of their numbers; self.pan is the one in view
    @property
    def pan(self): return self.pans[self.pan_i]
    @pan.setter
    def pan(self, s): self.pans[self.pan_i] = s

    def _pan_book(self, figs=None, at=0): self.pans = figs or [self._pan_new()]; self.pan_i = max(0, min(at, len(self.pans) - 1)); self.pan_sel = None

    def _pan_from(self, r):
        from ..report import panels as PN
        f = PN.from_record(r); return f and dict(self._pan_new(), **f, was=f["number"], auto=False, own=True)

    def _pan_open(self):
        """The figures of this folder: the ones being made when it was last open, and the saved ones."""
        from ..report import plots
        recs = plots.figures(self.R) if self.R else []; ids = {r["id"] for r in recs if r.get("kind") != "composite"}; figs, at = [], 0
        self.recs = {r["id"]: r for r in recs}          # the tabs below need them, and the list of saved figures is filled later
        try: d = json.loads(QSettings("ursoSOFT", "ursoDATA").value("panel_figures") or "{}").get(str(self.R.outdir)) or {}; figs = [dict(self._pan_new(), **f) for f in d.get("figs", [])]; at = int(d.get("at", 0))
        except Exception: figs = []
        have = {f[k] for f in figs for k in ("number", "was")}
        for r in recs:
            f = self._pan_from(r) if r.get("kind") == "composite" else None
            if f and f["number"] not in have: figs.append(f)
        now = figs[at] if at < len(figs) else None; figs = [f for f in figs if any(p["id"] in ids for p in f["panels"])]; figs.sort(key=lambda f: f["number"]); self._pan_book(figs, next((i for i, f in enumerate(figs) if f is now), 0)); self._pan_known(ids); self.pan_hist.reset(); self._pan_sync()

    def _pan_known(self, ids=None):
        """Leave out panels whose saved figure is gone."""
        ids = {k for k, r in self.recs.items() if r.get("kind") != "composite"} if ids is None else ids; i = self.pan_i
        for k, f in enumerate(self.pans):
            ps = [p for p in f["panels"] if p["id"] in ids]
            if len(ps) != len(f["panels"]): f["panels"] = ps; self.pan_i = k; self._pan_layout(); self.pan_sel = None
        self.pan_i = i

    def _pan_keep(self):
        """Remember the figures of this folder, also the ones not saved yet (the last 20 folders)."""
        if not self.R: return
        q = QSettings("ursoSOFT", "ursoDATA")
        try: d = json.loads(q.value("panel_figures") or "{}")
        except Exception: d = {}
        d.pop(str(self.R.outdir), None); d[str(self.R.outdir)] = dict(figs=self.pans, at=self.pan_i); q.setValue("panel_figures", json.dumps(dict(list(d.items())[-20:])))

    def _pan_state(self, f):
        from ..report import panels as PN
        return "" if not f["panels"] else "saved" if PN.is_saved(f, self.recs.get(f"Figure_{f['number']}")) else "changed"

    def _pan_tabs_fill(self):
        if hasattr(self, "fig_tabs"): self.fig_tabs.fill([(f"Figure {f['number']}", self._pan_state(f)) for f in self.pans], self.pan_i); n = sum(bool(f["panels"]) for f in self.pans); self.pan_all.setVisible(n > 1); self.pan_all.setText(f"Make all {n} figures")

    def _pan_show(self):
        """Another figure is in view."""
        self.pan_sel = None; self._strip_marks(); self._pan_pick(None); self._drawn.pop("panel", None); self._pan_keep()
        if self.current == "plots" and self.studio_mode == "panel": self._pan_timer.start()

    def _pan_go(self, i):
        if i == self.pan_i: return self._pan_tabs_fill()
        if self.pan_hist.t.isActive(): self.pan_hist.note()
        self.pan_i = i
        if self.pan_hist.now: self.pan_hist.now["at"] = i          # looking at another figure is not a step to undo
        self._pan_show()

    def _pan_free(self, after=0):
        """The first number that is not in use."""
        used = {f["number"] for f in self.pans} | {int(k.split("_")[1]) for k, r in self.recs.items() if r.get("kind") == "composite" and k.split("_")[-1].isdigit()}
        return next(n for n in range(after + 1, 1000) if n not in used)

    def _pan_sorted(self, f):
        """Keep the figures in the order of their numbers, with f in view."""
        self.pans.sort(key=lambda x: x["number"]); self.pan_i = next(i for i, x in enumerate(self.pans) if x is f); self._pan_show(); self.pan_hist.soon()

    def _pan_add(self):
        n = self._pan_new(self._pan_free()); L = self.pan["lay"]; n["lay"].update({k: L[k] for k in L if k not in ("height", "arrange", "ncols")}); self.pans.append(n); self._pan_sorted(n)          # same width, spaces, letters and look as the figure before it

    def _pan_twin(self):
        import copy
        n = copy.deepcopy(self.pan); n.update(number=self._pan_free(self.pan["number"]), was=0); self.pans.append(n); self._pan_sorted(n)

    def _pan_renumber(self, n):
        """Give the figure in view another number; a figure that has it takes the old one."""
        f = self.pan
        if n == f["number"]: return
        for o in self.pans:
            if o["number"] == n: o["number"] = f["number"]
        f["number"] = n; self._pan_sorted(f)

    def _pan_move(self, d):
        i = self.pan_i + d
        if 0 <= i < len(self.pans): self._pan_renumber(self.pans[i]["number"])

    def _pan_delete(self):
        from ..report import plots
        f = self.pan; n = f["was"] or f["number"]; r = self.recs.get(f"Figure_{n}")
        if any(o is not f and n in (o["number"], o["was"]) for o in self.pans): r = None          # that place now belongs to another figure
        if r and QMessageBox.question(self, "Delete figure", f"Take Figure {f['number']} out of Plot studio and Report? Its PNG and PDF stay in the figures folder.") != QMessageBox.Yes: return
        self.pans.pop(self.pan_i); self._pan_book(self.pans, self.pan_i)
        if r: plots.remove_figure(self.R, r["id"]); self._gallery_fill(); self._report_fill()
        self._pan_show(); self.pan_hist.soon()

    def _pan_menu(self, i, pos): self._pan_go(i); m = QMenu(self); self._pan_menu_fill(m); m.exec(pos); m.deleteLater()

    def _pan_menu_fill(self, m):
        m.clear(); i, n = self.pan_i, self.pan["number"]; m.addAction("Duplicate", self._pan_twin).setEnabled(bool(self.pan["panels"]))
        if i: m.addAction(f"Move left (swap with Figure {self.pans[i - 1]['number']})", lambda: self._pan_move(-1))
        if i < len(self.pans) - 1: m.addAction(f"Move right (swap with Figure {self.pans[i + 1]['number']})", lambda: self._pan_move(1))
        m.addSeparator(); m.addAction(f"Delete Figure {n}", self._pan_delete)

    def _panel_page(self):
        from ..report import panels as PN
        self._pan_book(); w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(24)); m = QVBoxLayout(); m.setSpacing(u(8)); self.fig_tabs = FigTabs(); self.fig_tabs.picked.connect(self._pan_go); self.fig_tabs.added.connect(self._pan_add); self.fig_tabs.menu.connect(self._pan_menu); self.fig_tabs.more.menu().aboutToShow.connect(lambda: self._pan_menu_fill(self.fig_tabs.more.menu())); m.addWidget(self.fig_tabs); self.canvas = PanelCanvas(); self.canvas.picked.connect(self._pan_pick); self.canvas.placed.connect(self._pan_placed); self.canvas.removed.connect(self._pan_remove); self.canvas.double.connect(lambda i: self._pan_edit_fig()); m.addWidget(self.canvas, 1)
        col_ = QWidget(); col_.setFixedWidth(u(300)); T.BUS.changed.connect(lambda: col_.setFixedWidth(u(300)))
        self.canvas_hint = dim("Drag a panel to move it, or a corner to resize it. Pink lines show what it lines up with.", wrap=False, k=.9); self.cap_l = QHBoxLayout(); self.cap_l.setSpacing(u(10)); self.pan_fig = scaled(QLabel(), 1.0, True); self.cap_l.addWidget(self.pan_fig); m.addLayout(self.cap_l); m.addWidget(self.canvas_hint); h.addLayout(m, 1); R = QVBoxLayout(col_); R.setContentsMargins(0, 0, 0, 0); R.setSpacing(u(12)); h.addWidget(col_)
        self.pan_tabs = Segmented([("Layout", "layout"), ("Panel", "panel"), ("Letters", "letters"), ("Legend", "legend")], "layout", fill=True); self.pan_tabs.setProperty("strong", True); th = QHBoxLayout(); th.setContentsMargins(0, 0, u(12), 0); th.addWidget(self.pan_tabs); R.addLayout(th); self.pan_stack = QStackedWidget(); R.addWidget(self.pan_stack, 1); self.pan_tabs.picked.connect(lambda k: self.pan_stack.setCurrentIndex(("layout", "panel", "letters", "legend").index(k)))
        def mm(lo, hi, fn, step=1.0, tip=""):
            s = QDoubleSpinBox(); s.setDecimals(1); s.setRange(lo, hi); s.setSingleStep(step); s.setSuffix(" mm"); s.setKeyboardTracking(False); s.setToolTip(tip); s.valueChanged.connect(lambda v: None if self._syncing else fn(v)); f = StepField(s); f.val = s; return f
        def pair(a, la, b, lb):
            q = QWidget(); g = QHBoxLayout(q); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(u(10))
            for l, x in ((la, a), (lb, b)): c = QVBoxLayout(); c.setSpacing(u(3)); c.addWidget(dim(l, wrap=False, k=.9)); c.addWidget(x); g.addLayout(c, 1)
            return q
        lay = lambda k, again=True: lambda v: self._lay_set(k, v, again); LK = [("Same as each figure", "")] + [(b, a) for a, b in self.STYLE["look"]["choices"]]; W = self.pan_w = {}
        # Layout
        sc, v = side_column(300); self.pan_stack.addWidget(sc); v.addWidget(h2("Figure size")); W["preset"] = Combo([(b, a) for a, b in PN.WIDTHS] + [("Own size", 0)], lambda k: k and self._lay_set("width", float(k))); v.addWidget(W["preset"]); W["width"], W["height"] = mm(40, 400, lay("width")), mm(30, 400, lay("height")); v.addWidget(pair(W["width"], "Width", W["height"], "Height"))
        v.addSpacing(u(4)); v.addWidget(h2("Arrange")); W["arrange"] = Tiles(ArrangeTile, PN.ARRANGE); W["arrange"].picked.connect(lay("arrange")); v.addWidget(W["arrange"]); g = Form(); v.addLayout(g); W["ncols"] = g.add("Panels per row", Combo([("Automatic", 0)] + [(str(i), i) for i in range(1, 7)], lay("ncols"))); self._grid_form = g
        v.addSpacing(u(4)); v.addWidget(h2("Space")); f = Form(); v.addLayout(f); W["gap_x"], W["gap_y"], W["edge"] = f.add("Side by side", mm(0, 40, lay("gap_x"), .5)), f.add("Above and below", mm(0, 40, lay("gap_y"), .5)), f.add("Around the edge", mm(0, 40, lay("edge"), .5))
        v.addSpacing(u(4)); f = Form(); v.addLayout(f)
        for k, lbl, tip in (("line_up", "Line up the axes", "The plot areas of panels in one row or column start and end at the same place"), ("same_height", "Same height in each row", "Changing the height of a panel changes the ones next to it")): s = Switch(tip); s.toggled.connect(lambda on, k=k: None if self._syncing else self._lay_set(k, on, False)); q = row(lbl, s); f.add("", q, wide=True); W[k] = s
        W["look"] = f.add("Look", Combo(LK, lay("look", False))); v.addStretch(1)
        # Panel
        sc, v = side_column(300); self.pan_stack.addWidget(sc); self.pan_none = dim("Click a panel in the figure to change it.", k=1.0); v.addWidget(self.pan_none); b = QWidget(); self.pan_box = b; v.addWidget(b); v.addStretch(1); v = QVBoxLayout(b); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(u(10)); q = QHBoxLayout(); self.pan_name = scaled(QLabel(), 1.06, True); self.pan_name.setWordWrap(True); q.addWidget(self.pan_name, 1); q.addWidget(button("Edit figure", self._pan_edit_fig, "link", "Open it under Single figure")); v.addLayout(q)
        place = lambda k: lambda x: self._pan_num(k, x); W["w"], W["h"], W["x"], W["y"] = (mm(PN.MIN_MM if k in "wh" else 0, 400, place(k)) for k in "whxy"); v.addWidget(pair(W["w"], "Width", W["h"], "Height")); v.addWidget(pair(W["x"], "From left", W["y"], "From top"))
        al = Segmented([(ic, k) for ic, k, _ in ALIGN], icons=True, tight=True, fill=True, tips=[t for _, _, t in ALIGN]); al.picked.connect(lambda k: (al.set(None), self._pan_align(k))); self.no_tools.append(al); v.addWidget(al); f = Form(); v.addLayout(f); W["plook"] = f.add("Look", Combo(LK[1:], lambda k: self._pan_set("look", k)))
        for k, lbl, tip in (("text7", "Keep text at 7 pt", "Off: the panel uses the saved picture as it is"), ("legend", "Show color key", "")): s = Switch(tip); s.toggled.connect(lambda on, k=k: None if self._syncing else self._pan_set(k, on)); f.add("", row(lbl, s), wide=True); W[k] = s
        self.pan_text7 = f; q = QHBoxLayout(); q.setSpacing(u(8)); self.pan_swap = button("Swap", self._pan_swap); q.addWidget(self.pan_swap, 1); q.addWidget(button("Remove", lambda: self._pan_remove(self.pan_sel)), 1); v.addLayout(q)
        # Letters
        sc, v = side_column(300); self.pan_stack.addWidget(sc); v.addWidget(h2("Letters")); W["letters"] = Segmented([(b, a) for a, b in PN.LETTERS], fill=True, tight=True); W["letters"].picked.connect(lay("letters", False)); v.addWidget(W["letters"]); f = Form(); v.addLayout(f)
        def pt(k, lo, hi): s = QDoubleSpinBox(); s.setDecimals(1); s.setRange(lo, hi); s.setSuffix(" pt"); s.setKeyboardTracking(False); s.valueChanged.connect(lambda x: None if self._syncing else self._lay_set(k, x, False)); q = StepField(s); q.val = s; return q
        W["letter_size"] = f.add("Letter size", pt("letter_size", 5, 36)); s = Switch("Bold letters"); s.toggled.connect(lambda on: None if self._syncing else self._lay_set("letter_bold", on, False)); W["letter_bold"] = s; f.add("", row("Bold letters", s), wide=True); W["font_size"] = f.add("Text in panels", pt("font_size", 4, 14))
        v.addStretch(1)
        # Legend, and the number and title under the figure
        sc, v = side_column(300); self.pan_stack.addWidget(sc); v.addWidget(h2("Figure")); f = Form(); v.addLayout(f); n = QSpinBox(); n.setRange(1, 99); n.setKeyboardTracking(False); n.valueChanged.connect(lambda x: None if self._syncing else self._pan_renumber(x)); q = StepField(n); q.val = n; W["number"] = f.add("Number", q)
        self.pan_title = QLineEdit(); self.pan_title.setAccessibleName("Title of the figure"); self.pan_title.setToolTip("Title of the figure in the report. Empty: written for you"); self.pan_title.textEdited.connect(lambda t: self._pan_word("title", t)); self.cap_l.addWidget(self.pan_title, 1); v.addWidget(dim("Legend", wrap=False, k=.9)); self.pan_legend = HintText(); self.pan_legend.setAccessibleName("Legend of the figure"); self.pan_legend.setMinimumHeight(u(230)); self.pan_legend.textChanged.connect(lambda: None if self._syncing else self._pan_word("legend", self.pan_legend.toPlainText())); v.addWidget(self.pan_legend, 1)
        q = QHBoxLayout(); q.setContentsMargins(0, 0, u(12), 0); q.setSpacing(u(8)); cl = button("Clear", self._pan_clear); self.no_tools.append(cl); q.addWidget(cl); self.pan_make = button("Make figure", self._pan_make, "primary"); q.addWidget(self.pan_make, 1); R.addLayout(q); self.pan_all = button("Make all figures", self._pan_make_all, None, "Save every figure again as PNG and PDF, in the order of their numbers"); q = QHBoxLayout(); q.setContentsMargins(0, 0, u(12), 0); q.addWidget(self.pan_all, 1); R.addLayout(q); return w

    # ---- state
    def _places(self): return [(p["x"], p["y"], p["w"], p["h"]) for p in self.pan["panels"]]

    def _set_places(self, ps):
        for p, q in zip(self.pan["panels"], ps): p.update(zip("xywh", (round(float(v), 2) for v in q)))

    def _pan_layout(self):
        """Put the panels where the arrangement says."""
        from ..report import panels as PN
        L, n = self.pan["lay"], len(self.pan["panels"])
        if self.pan["auto"] and n: L["height"] = PN.auto_height(n, L)
        self._set_places(PN.arrange(n, L)); self.pan["own"] = False

    def _pan_changed(self, draw=True):
        self._pan_sync(); self.pan_hist.soon(); self._pan_keep(); self._drawn.pop("panel", None)
        if draw and self.current == "plots" and self.studio_mode == "panel": self._pan_timer.start()

    def _pan_put(self, s):
        """Undo and redo put a whole state back."""
        sel = self.pan_sel if s["at"] == self.pan_i else None; self._pan_book(s["figs"], s["at"]); self.pan_sel = sel; self._pan_known(); s = self.pan; self._pan_keep()
        if self.pan_sel is not None and self.pan_sel >= len(s["panels"]): self.pan_sel = None
        self._strip_marks(); self._pan_sync(); self._drawn.pop("panel", None); self._pan_timer.start()

    def _pan_sync(self):
        """Every control shows the figure as it is now."""
        from ..report import panels as PN
        if not hasattr(self, "pan_title"): return
        self._pan_tabs_fill(); self.pan_fig.setText(f"Figure {self.pan['number']}.")
        L, ps, i = self.pan["lay"], self.pan["panels"], self.pan_sel; W = self.pan_w; self._syncing = True; low = L["letters"] in ("lower", "paren"); name = lambda k: PN.letter(k, "lower" if low else "upper")
        try:
            W["preset"].set(next((a for a, _ in PN.WIDTHS if abs(a - L["width"]) < .1), 0))
            for k in ("width", "height", "gap_x", "gap_y", "edge", "letter_size", "font_size"): W[k].val.setValue(L[k])
            for k in ("line_up", "same_height", "letter_bold"): W[k].setChecked(L[k])
            W["arrange"].set("" if self.pan.get("own") else L["arrange"]); W["ncols"].set(L["ncols"]); self._grid_form.show_row(W["ncols"], L["arrange"] in ("grid", "custom")); W["look"].set(L["look"]); W["letters"].set(L["letters"]); W["number"].val.setValue(self.pan["number"])
            if self.pan_title.text() != self.pan["title"]: self.pan_title.setText(self.pan["title"])
            if self.pan_legend.toPlainText() != self.pan["legend"]: self.pan_legend.setPlainText(self.pan["legend"])
            ids = [p["id"] for p in ps]; self.pan_title.setPlaceholderText(PN.auto_title(self.R, ids) if self.R and ids else "Automatic"); on = i is not None and i < len(ps); self.pan_box.setVisible(on); self.pan_none.setVisible(not on); self.pan_tabs.label("panel", f"Panel {name(i)}" if on else "Panel")
            if on:
                p = ps[i]; r = self.recs.get(p["id"], {}); self.pan_name.setText(r.get("title", "")); [W[k].val.setValue(p[k]) for k in "whxy"]; W["plook"].set(p.get("look") or L["look"] or (r.get("style") or {}).get("look", "ursodata")); W["text7"].setChecked(p.get("text7", True)); W["legend"].setChecked(p.get("legend", True)); drawn = r.get("kind") not in TABLES
                for k in ("plook",): self.pan_text7.show_row(W[k], drawn)
                [W[k].parentWidget().setVisible(drawn) for k in ("text7", "legend")]; self.pan_swap.setVisible(len(ps) > 1); self.pan_swap.setText(f"Swap with {name(i - 1 if i else 1)}")
        finally: self._syncing = False
        for t in getattr(self, "al_tools", []): t.setEnabled(on)
        for t, need in zip(getattr(self, "same_tools", []), (2, 2, 3, 3)): t.setEnabled(on and len(ps) >= need)
        self.pan_make.setEnabled(bool(ps)); self.canvas.set_state(L["width"], L["height"], L["edge"], self._places(), i, [name(k) for k in range(len(ps))])

    def _legend_hint(self):
        from ..report import panels as PN
        ps = self.pan["panels"]
        try: t = PN.auto_legend(self.R, [p["id"] for p in ps], self.pan["lay"]["letters"], ps, self.pan["lay"]) if ps else ""
        except Exception: t = ""
        self.pan_legend.set_hint(t or "Automatic")

    # ---- changes
    def _lay_set(self, k, v, again=True):
        L = self.pan["lay"]
        if L.get(k) == v: return
        old = L["width"], L["height"]; L[k] = v
        if k == "height": self.pan["auto"] = False
        if k == "look":
            for p in self.pan["panels"]: p.pop("look", None)
        if again and k in ("width", "height") and self.pan.get("own"):          # panels moved by hand keep their proportions
            fx, fy = L["width"] / old[0], L["height"] / old[1]; self._set_places([(x * fx, y * fy, w * fx, h * fy) for x, y, w, h in self._places()])
        elif again: self._pan_layout()
        self._strip_marks(); self._pan_changed()

    def _pan_word(self, k, v): self.pan[k] = v; self.pan_hist.soon(); self._pan_keep(); self._pan_tabs_fill()

    def _pan_toggle(self, fid):
        ps = self.pan["panels"]; i = next((k for k, p in enumerate(ps) if p["id"] == fid), None); ps.append(dict(id=fid)) if i is None else ps.pop(i); self.pan_sel = None; self._pan_layout(); self._strip_marks(); self._pan_changed()

    def _pan_pick(self, i):
        self.pan_sel = i if i is not None and i >= 0 else None; self._pan_sync(); k = "panel" if self.pan_sel is not None else "layout"
        if self.pan_tabs.key() not in ("letters", "legend") or self.pan_sel is not None: self.pan_tabs.set(k); self.pan_stack.setCurrentIndex(("layout", "panel").index(k))

    def _pan_place(self, i, q, done=True):
        """Panel i gets this place; the ones next to it follow when a row keeps one height."""
        from ..report import panels as PN
        L = self.pan["lay"]; ps = self._places(); old = ps[i]; q = PN.clamp(q, L["width"], L["height"])
        if L["same_height"] and (abs(q[3] - old[3]) > .01):
            for k, p in enumerate(ps):
                if k != i and abs(p[1] - old[1]) <= 3: ps[k] = PN.clamp((p[0], q[1] if abs(q[1] - old[1]) > .01 else p[1], p[2], q[3]), L["width"], L["height"])
        ps[i] = q; self.pan["own"] = True; self._set_places(ps); self._pan_changed(done)

    def _pan_placed(self, i, q): self._pan_place(i, q)

    def _pan_num(self, k, v):
        i = self.pan_sel
        if i is not None: p = self.pan["panels"][i]; q = dict({a: p[a] for a in "xywh"}, **{k: v}); self._pan_place(i, (q["x"], q["y"], q["w"], q["h"]))

    def _pan_many(self, ps): self.pan["own"] = True; self._set_places(ps); self._pan_changed()

    def _pan_align(self, how):
        from ..report import panels as PN
        L = self.pan["lay"]; ps = self._places()
        if self.pan_sel is not None: ps[self.pan_sel] = PN.align(ps, self.pan_sel, how, L["width"], L["height"], L["edge"]); self._pan_many(ps)

    def _pan_match(self, how):
        from ..report import panels as PN
        L = self.pan["lay"]
        if self.pan_sel is not None: self._pan_many(PN.match(self._places(), self.pan_sel, how, L["width"], L["height"]))

    def _pan_spread(self, how):
        from ..report import panels as PN
        if self.pan_sel is not None: self._pan_many(PN.spread(self._places(), self.pan_sel, how))

    def _pan_set(self, k, v):
        if self.pan_sel is not None: self.pan["panels"][self.pan_sel][k] = v; self._pan_changed()

    def _pan_swap(self):
        """The two figures change places; the frames stay."""
        i = self.pan_sel; ps = self.pan["panels"]
        if i is None or len(ps) < 2: return
        o = i - 1 if i else 1; q = self._places(); ps[i], ps[o] = ps[o], ps[i]; self._set_places(q); self.pan_sel = o; self._strip_marks(); self._pan_changed()

    def _pan_remove(self, i):
        if i is None or i >= len(self.pan["panels"]): return
        self.pan["panels"].pop(i); self.pan_sel = None
        if not self.pan.get("own"): self._pan_layout()
        self._strip_marks(); self._pan_pick(None); self._pan_changed()

    def _pan_clear(self): self.pan = dict(self._pan_new(self.pan["number"]), was=self.pan["was"]); self.pan_sel = None; self._strip_marks(); self._pan_pick(None); self._pan_changed()

    def _pan_edit_fig(self):
        i = self.pan_sel; r = self.recs.get(self.pan["panels"][i]["id"]) if i is not None else None
        if r: self._studio_mode("single"); self._fig_load(r)

    def _pan_load(self, r):
        """A panel figure made earlier, to change it."""
        f = self._pan_from(r)
        if not f: return self._open_link(r["files"]["png"])      # made by an older version: only its picture is known
        i = next((i for i, o in enumerate(self.pans) if f["number"] == o["was"]), None)
        if i is None: i = next((i for i, o in enumerate(self.pans) if f["number"] == o["number"]), None)
        if i is not None: return self._pan_go(i)
        self.pans.append(f); self._pan_sorted(f)

    def _pan_draw(self):
        if not self.R or self.current != "plots" or self.studio_mode != "panel" or self._drawn.get("panel"): return
        if self.canvas.busy(): return self._pan_timer.start()
        from ..report import panels as PN
        self._drawn["panel"] = True; ps = self.pan["panels"]; self.canvas_hint.setVisible(bool(ps)); self._legend_hint()
        if not ps: return self.canvas.set_png(None, "Click Save default figures below, or save your own under Single figure." if not any(r.get("kind") != "composite" for r in self.recs.values()) else "Click the saved figures below in the order you want them: A, B, C.")
        try: QGuiApplication.setOverrideCursor(Qt.WaitCursor); self.canvas.set_png(PN.preview_png(self.R, ps, self.pan["lay"], dpi=self.canvas.dpi()))
        except Exception as e: self.canvas.set_png(None, f"This figure can't be drawn: {e}")
        finally: QGuiApplication.restoreOverrideCursor()

    def _pan_copy(self):
        if self.canvas.pm is not None: QGuiApplication.clipboard().setPixmap(self.canvas.pm); self.status.showMessage("The figure is copied")

    def _pan_make(self): self._pan_save([self.pan])
    def _pan_make_all(self): self._pan_save(self.pans)

    def _pan_save(self, figs):
        figs = [f for f in figs if f["panels"]]
        if not self.R or not figs: return
        import copy
        from ..report import panels as PN, plots
        R, todo = self.R, copy.deepcopy(figs); ns = [f["number"] for f in todo]; keep = {f["number"] for f in self.pans if f["was"]}; old = {f["was"] for f in todo} - keep - {0}
        def job(log):
            for f in todo: PN.save(R, f["panels"], f["lay"], f["number"], f["title"], f["legend"], log=log)
            for n in old: plots.remove_figure(R, f"Figure_{n}")          # saved under another number before
        def after():
            for f, n in zip(figs, ns): f["was"] = n
            self._pan_keep(); self._gallery_fill(); self._report_fill(); self._pan_sync(); one = len(ns) == 1; self.status.showMessage((f"Figure {ns[0]} is" if one else f"{len(ns)} figures are") + " saved as PNG and PDF. " + ("It is" if one else "They are") + " also in Report.", 8000)
        self.bg(f"Make Figure {ns[0]}" if len(ns) == 1 else f"Make {len(ns)} figures", job, after=after)
