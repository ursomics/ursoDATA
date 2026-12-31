"""The Results page of the desktop app: every figure of the run, its files, and a line per sample (mixed into Main)."""
from __future__ import annotations
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen, QColor
from PySide6.QtWidgets import QButtonGroup, QFileDialog, QHBoxLayout, QMenu, QMessageBox, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget

from . import theme as T
from .common import home_path, reveal, start_dir
from .files import CodeBox, FileRow
from .studio import ARG_NAME, KIND_ORDER, KIND_SUB, READS, FigItem, kind_label, side_column
from .theme import C, col, u
from .toolbar import Tool
from .widgets import GeneField, Combo, Form, MiniMap, Picture, Segmented, StepField, Tabs, ZoomField, button, dim, h1, h2, hline

VIEWS = [("Genes", "nFeature_RNA"), ("UMIs", "nCount_RNA"), ("Mitochondrial", "percent.mt"), ("Ribosomal", "percent.ribo"), ("ATAC", "nCount_ATAC")]      # what the QC violins can show


class KeyDots(QWidget):
    """The names of the groups with their colors, on one line."""
    def __init__(self): super().__init__(); self.items = []; self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def set(self, items): self.items = items; self.setToolTip(", ".join(x for x, _ in items)); self.update()
    def sizeHint(self): return QSize(u(200), u(28))
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); fm = p.fontMetrics(); ws = [fm.horizontalAdvance(n) + u(34) for n, _ in self.items]; n = len(ws)
        while n and sum(ws[:n]) + (u(30) if n < len(ws) else 0) > self.width(): n -= 1
        x = self.width() - sum(ws[:n]) - (u(24) if n < len(ws) and n else 0) + u(8)
        for (name, c), w in list(zip(self.items, ws))[:n]:
            p.setPen(Qt.NoPen); p.setBrush(QColor(c)); d = u(9); p.drawEllipse(QRectF(x, (self.height() - d) / 2, d, d)); p.setPen(col("text")); p.drawText(QRectF(x + d + u(9), 0, w, self.height()), Qt.AlignVCenter, name); x += w
        if n and n < len(ws): p.setPen(col("muted")); p.drawText(QRectF(x, 0, u(30), self.height()), Qt.AlignVCenter, "…")


class SampleTable(QWidget):
    """One line per sample: name, cells, a small curve and the medians."""
    NUM = [("Median genes", "genes"), ("Median UMIs", "umis"), ("Median MT", "mt")]
    def __init__(self): super().__init__(); self.rows, self.head, self.num = [], "", self.NUM; self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def set(self, rows, head, num=None): self.rows, self.head, self.num = rows, head, num or self.NUM; self.updateGeometry(); self.update()
    def sizeHint(self): return QSize(u(500), u(32) + len(self.rows) * u(37) + 2)
    def minimumSizeHint(self): return QSize(u(380), self.sizeHint().height())

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); W = self.width(); num = self.num; small = T.font(.9); sm = QFontMetrics(small); nw = max(sm.horizontalAdvance(t) for t, _ in num) + u(18)
        xe = W - len(num) * nw - u(20); xc = W * .18; curve = xe - xc - u(74) > u(50); xc = xc if curve else min(W * .4, max(xc, xe - u(50))); xs = xc + u(74); H0 = u(32); p.setFont(small); p.setPen(col("muted")); L, R = Qt.AlignVCenter | Qt.AlignLeft, Qt.AlignVCenter | Qt.AlignRight
        for x, w, t in ((0, xc, "Sample"), (xc, u(70), "Cells"), (xs, (xe - xs) * curve, self.head)):
            if w > u(30): p.drawText(QRectF(x, 0, w, H0), L, sm.elidedText(t, Qt.ElideRight, int(w)))
        for i, (t, _) in enumerate(num): p.drawText(QRectF(W - (len(num) - i) * nw, 0, nw, H0), R, t)
        p.fillRect(QRectF(0, H0 - 1, W, 1), col("line")); p.setFont(T.font()); fm = p.fontMetrics()
        for k, r in enumerate(self.rows):
            y, h = H0 + k * u(37), u(37); p.setPen(Qt.NoPen); p.setBrush(QColor(r["color"])); d = u(9); p.drawEllipse(QRectF(0, y + (h - d) / 2, d, d)); p.setPen(col("text"))
            p.drawText(QRectF(u(18), y, xc - u(22), h), L, fm.elidedText(r["name"], Qt.ElideMiddle, int(xc - u(22)))); p.drawText(QRectF(xc, y, u(70), h), L, f"{r['cells']:,}")
            for i, (_, key) in enumerate(num): p.drawText(QRectF(W - (len(num) - i) * nw, y, nw, h), R, r[key])
            if len(r["curve"]) and curve:
                w = min(xe - xs, u(260)); q = QPainterPath(); b = y + h - u(7); t = h - u(13); n = len(r["curve"]) - 1; q.moveTo(xs, b)
                for i, v in enumerate(r["curve"]): q.lineTo(xs + w * i / n, b - t * v)
                line = QPainterPath(q); q.lineTo(xs + w, b); q.closeSubpath(); c = QColor(r["color"]); c.setAlphaF(.24); p.fillPath(q, c); p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(r["color"]), 1.3)); p.drawPath(line)
                p.setPen(QPen(col("text"), 1.4)); mx = xs + w * r["at"]; p.drawLine(int(mx), int(b - t * r["curve"][round(r["at"] * n)]), int(mx), int(b))
            p.fillRect(QRectF(0, y + h - 1, W, 1), col("line"))


class ResultsMixin:
    # ------------------------------------------------------------ which run (shared by Results, Plot studio and Report)
    def _with_empty(self, content, text):
        """The page, or a short note with buttons while no results are open."""
        st = QStackedWidget(); w = QWidget(); w.setObjectName("page"); v = QVBoxLayout(w); v.setSpacing(u(10)); v.addStretch(2); t = h1("No results yet"); t.setAlignment(Qt.AlignCenter); v.addWidget(t); d = dim(text, k=1.0); d.setAlignment(Qt.AlignCenter); v.addWidget(d); v.addSpacing(u(8)); h = QHBoxLayout(); h.setSpacing(u(10)); h.addStretch(1)
        last = button("", self._open_last); h.addWidget(last); h.addWidget(button("Choose a results folder", self.pick_results)); h.addWidget(button("Try the demo data", lambda: (self.go("data"), self.load_demo()))); h.addStretch(1); v.addLayout(h); v.addStretch(3); st.addWidget(w); st.addWidget(content); st.last = last; return st

    def _last_dir(self):
        d = QSettings("ursoSOFT", "ursoDATA").value("results_dir") or ""; return d if d and Path(d).is_dir() else ""

    def _open_last(self): self.load_results(self._last_dir())

    def _folder_btn(self):
        """Shows the results folder; its menu opens another one."""
        b = button("", None, "menu"); m = QMenu(b); b.setMenu(m); m.aboutToShow.connect(lambda: self._part_menu(m)); m.addAction("Choose another folder", self.pick_results); m.addAction("Open this folder", lambda: self.R and reveal(str(self.R.outdir), folder=True)); self._folder_btns = getattr(self, "_folder_btns", []) + [b]; return b

    def _part_menu(self, m):
        """Visium HD read in several ways: the menu of the folder offers all of them."""
        for a in getattr(m, "parts", []): m.removeAction(a)
        m.parts = []; top = m.actions()[0]
        for n, d in self.R.parts if self.R else []: a = QAction(n, m); a.setCheckable(True); a.setChecked(n == self.R.part); a.triggered.connect(lambda _=False, d=d: self._pick_part(str(d))); m.insertAction(top, a); m.parts.append(a)
        if m.parts: m.parts.append(m.insertSeparator(top))

    def _pick_part(self, d):
        """Cells or another bin size of the same run; the figure stays, at the same place of the tissue."""
        if self.R and str(self.R.outdir) == str(d): return
        k = self.res_kind; v = {x: dict(y) for x, y in self._res_vals.items()}; self.load_results(str(d))
        if k in self.res_kinds:
            if "tissue" in v and v["tissue"].get("color") not in (None, "gene", "auto") and v["tissue"]["color"] not in self.R.obs: v["tissue"].pop("color")
            self._res_vals = v; self._res_show(k)

    def pick_results(self):
        d = QFileDialog.getExistingDirectory(self, "Output folder of a finished run", str(self.R.outdir) if self.R else self._last_dir() or start_dir())
        if d: self.load_results(d); self.go(self.current if self.current in ("results", "plots", "report") else "results")

    def _open_link(self, x):
        if x.startswith("go:"): return self.go(x[3:])
        if x.startswith("folder:"): return reveal(x[7:], folder=True)
        if x.endswith((".html", ".pdf", ".docx", ".pptx", ".png")): return QDesktopServices.openUrl(QUrl.fromLocalFile(x))
        reveal(x)

    def load_results(self, path=None, quiet=False):
        """Open the output folder of a finished run on the Results, Plot studio and Report pages."""
        from ..report import Results
        try:
            R = Results((path or "").strip() or self.outdir.text())
            if not R.job and not R.h5ad: raise FileNotFoundError("This folder has no job.json or .h5ad from ursoDATA.")
        except Exception as e:
            if not quiet: QMessageBox.warning(self, "Results folder", str(e))
            return
        self.R = R; QSettings("ursoSOFT", "ursoDATA").setValue("results_dir", str(R.outdir)); t = home_path(str(R.outdir)) if not R.part else f"{R.outdir.parent.name}, {R.part}"; self._drawn = {}
        for b in self._folder_btns: b.setText(b.fontMetrics().elidedText(t, Qt.ElideMiddle, u(260))); b.setToolTip(str(R.outdir))
        self._results_fill(); self._studio_fill(); self._gallery_fill(); self._report_fill()
        if self.current in ("results", "plots", "report"): self._res_shown(self.current)
        self.update_nav()

    def _res_shown(self, key):
        pg = self.pages[key]; last = self._last_dir(); pg.last.setVisible(bool(last)); pg.last.setText(f"Open your last results ({Path(last).name})" if last else ""); pg.setCurrentIndex(1 if self.R else 0)
        if self.R: QTimer.singleShot(0, {"results": self._res_draw, "plots": self._studio_draw, "report": self._rep_draw}[key])

    def _look_changed(self):
        """Other colors or another text size: what is drawn with them is drawn again."""
        if not hasattr(self, "_drawn"): return
        self._drawn = {}
        if self.R and self.current in ("results", "plots", "report"): self._res_shown(self.current)

    # ------------------------------------------------------------ the page
    def _page_results(self):
        self._drawn = {}; w = QWidget(); w.setObjectName("page"); ov = QVBoxLayout(w); ov.setContentsMargins(0, 0, 0, 0); inner = QWidget(); inner.setObjectName("pagein"); v = QVBoxLayout(inner); v.setContentsMargins(u(40), u(20), u(40), u(20)); v.setSpacing(u(18)); sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(inner); ov.addWidget(sc)
        b = QHBoxLayout(); b.setSpacing(u(28)); v.addLayout(b, 1); b.addWidget(self._res_list()); L = QVBoxLayout(); L.setSpacing(u(12)); b.addLayout(L, 1)
        th = QHBoxLayout(); self.res_tabs = Tabs(VIEWS, "nFeature_RNA"); self.res_tabs.picked.connect(lambda k: self._res_arg("metric", k)); self.res_key = KeyDots(); th.addWidget(self.res_tabs); th.addWidget(self.res_key, 1); L.addLayout(th)
        self.res_pic = Picture("", paper=False); self.res_pic.setMinimumHeight(u(330)); self.res_pic.on_resize = self._res_redraw; L.addWidget(self.res_pic, 1); self.res_table = SampleTable(); L.addWidget(self.res_table)
        side, side_ = side_column(286); side_.setSpacing(u(9)); top = QWidget(); s = QVBoxLayout(top); s.setContentsMargins(0, 0, 0, 0); s.setSpacing(u(9)); side_.addWidget(top); s.addWidget(h2("Look")); s.addWidget(self._style_field("look")); f = Form(); s.addLayout(f); self.res_form = f; self.res_part = f.add("Data", Combo((), self._pick_part))
        self.res_shape = f.add("Shape", self._style_field("shape")); q = QWidget(); self.res_args = Form(q); f.add("", q, wide=True); self.res_link = f.add("", button("", lambda: self._open_link(self._reads_report(self._res_fig()[1])[1]), "link"), wide=True); self.res_palette = f.add("Colors", self._style_field("palette")); f.add("Save as", self._style_field("fmt")); self.res_box = q
        sv = button("Save figure", self._res_save, "primary"); s.addWidget(sv); s.addWidget(button("Edit in Plot studio", self._res_edit)); cp = button("Copy image", self._res_copy); s.addWidget(cp); self.no_tools.append(cp); s = side_; s.addSpacing(u(4)); s.addWidget(hline()); self.res_files_h = h2("Finished files"); s.addWidget(self.res_files_h); self.res_files = {k: FileRow(k) for k in ("h5ad", "rds", "zarr", "clones")}; q = QVBoxLayout(); q.setSpacing(0); [q.addWidget(x) for x in self.res_files.values()]; s.addLayout(q); self.res_codes = {k: CodeBox(k, lambda t: self.status.showMessage(t, 3000), narrow=True) for k in ("h5ad", "rds", "zarr", "clones")}; [s.addWidget(x) for x in self.res_codes.values()]; s.addStretch(1); b.addWidget(side)
        self.res_side = top; self._res_timer = QTimer(self, singleShot=True, interval=120); self._res_timer.timeout.connect(self._res_draw); T.BUS.changed.connect(lambda: self.res_pic.setMinimumHeight(u(330)))
        qm = QMenu(self); qm.aboutToShow.connect(lambda: self._quality_menu(qm)); self.res_quality = Tool("report", "Quality report", "FastQC and MultiQC reports of the reads", menu=qm)
        self.toolbar.add("results", [[Tool("folder", "Open results", "Open the output folder of an earlier run", self.pick_results), Tool("open", "Show folder", "Open the folder of this run", lambda: self.R and reveal(str(self.R.outdir), folder=True))], [self.res_quality], None, [Tool("copy", "Copy image", "Copy the figure", self._res_copy)]])
        return self._with_empty(w, "Run your data first, or open the output folder of an earlier run.")

    def _res_list(self):
        """Every figure of this run, as in Plot studio. A narrow window shows the same choice as a drop-down list."""
        w = QWidget(); w.setObjectName("pagein"); v = self.res_v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(u(2)); v.addStretch(1); sc = self.res_list = QScrollArea(); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setWidget(w)
        fit = lambda: (w.setFixedWidth(u(188)), sc.setFixedWidth(u(198))); fit(); T.BUS.changed.connect(fit); self.res_g = QButtonGroup(self); self.res_kinds = {}; self.res_kind, self._res_vals = "qc_violin", {}; return sc

    def _res_fit(self):
        """The list needs room next to the figure."""
        wide = self.width() >= u(1260); self.res_list.setVisible(wide)
        if hasattr(self, "res_pick"): self.res_args.show_row(self.res_pick, not wide)

    def _res_show(self, kind):
        """Show another kind of figure; every kind keeps its own settings."""
        if kind not in self.res_kinds: return
        self.res_kind = kind; self.res_kinds[kind].setChecked(True); self._res_form(); self._res_redraw()

    def _res_arg(self, key, v):
        if self.res_kind == "tissue" and key in ("sample", "quality"):
            t = self._res_vals["tissue"]
            if key == "sample": t.update(at="", quality="auto", sample=v)      # another tissue: its middle
            else: t["quality"] = self._pick_quality(t["sample"], v)
            QTimer.singleShot(0, self._res_form); return self._res_redraw()
        self._res_vals.setdefault(self.res_kind, {})[key] = v; self._res_uses(); self._res_redraw()

    def _res_map(self, a, form=True):
        """Another field of the tissue map: closer, further or beside it."""
        self._res_vals["tissue"] = dict(self._res_vals.get("tissue", {}), zoom=a["zoom"], at=a["at"]); self._res_form() if form else self._res_uses(); self._res_redraw()

    def _res_map_now(self): return dict(dict(zoom="1", at=""), **self._res_vals.get("tissue", {}))

    def _res_click(self, fx, fy): self._tissue_closer(self.res_pic, self._res_map_now(), self._res_map, fx, fy)

    def _tissue_closer(self, pic, a, go, fx, fy):
        """A click on the tissue map: closer, around that place."""
        from ..report import tissue
        at = tissue.place(fx, fy, getattr(pic, "view", None))
        if at: go(tissue.zoom_in(a, at))

    def _quality_items(self, sample):
        """Low, high, and the microscope picture once it is chosen."""
        from ..report import tissue
        return [x for x in tissue.QUALITY if x[1] != "file"] + ([("Microscope file", "file"), ("Choose another file...", "pick")] if self.R.full_picture(sample) else [("Microscope file...", "pick")])

    def _pick_quality(self, sample, v):
        """The choice under Picture; "pick" asks for the microscope file. Without one it is Automatic."""
        if v != "pick": return v
        had = "file" if self.R.full_picture(sample) else "auto"
        f = QFileDialog.getOpenFileName(self, f"The microscope picture of {sample} that was given to Space Ranger", start_dir(), "Pictures (*.tif *.tiff *.btf *.svs *.png *.jpg *.jpeg);;All files (*)")[0]
        if not f: return had
        try: QGuiApplication.setOverrideCursor(Qt.WaitCursor); self.R.set_picture(sample, f); err = ""
        except Exception as e: err = str(e)
        finally: QGuiApplication.restoreOverrideCursor()
        if err: QMessageBox.warning(self, "Microscope file", err); return had
        return "file"

    def _map_drawn(self, pic, kind):
        """The place on the tissue that this picture shows."""
        if kind == "tissue": from ..report import tissue; pic.view = dict(tissue.VIEW)

    def _map_uses(self, pic, form, zoom, mini, mouse, now, go):
        """The mouse on the tissue map, and the small map beside a zoomed one (Results and Plot studio)."""
        from ..report import tissue
        a = now(); on = str(a.get("zoom") or "1") != "1"; move = on and getattr(self, "_map_mouse", "box") == "move"; view = lambda: getattr(pic, "view", None) or tissue.VIEW
        for w in (mini, mouse): form.show_row(w, on)
        for k, b in mouse.btns.items(): b.setChecked(k == ("move" if move else "box"))
        pic.set_map(lambda x, y: self._tissue_closer(pic, now(), go, x, y), lambda *c: go(tissue.zoom_box(self.R, now(), *c, view())), (lambda x, y: go(tissue.move(now(), x, y, view()))) if move else None, (lambda: go(tissue.zoom_out(now()))) if on else None,
                    lambda: view().get("at"), ("Drag to move." if move else "Draw a box or click to zoom in.") + " Right-click to zoom out."); zoom.show_zoom(float(a.get("zoom") or 1))
        if on: mini.show_field(*tissue.overview(self.R, a))

    def _map_zoom(self, combo, now, go):
        """The zoom list with its minus and plus button."""
        from ..report import tissue
        return ZoomField(combo, lambda d: go(tissue.zoom_in(now(), now()["at"]) if d > 0 else tissue.zoom_out(now())))

    def _map_rows(self, form, now, go, uses):
        """(small map, what the mouse does) under Zoom."""
        def pick(k): self._map_mouse = k; uses()
        mouse = Segmented([("Zoom", "box"), ("Move", "move")], getattr(self, "_map_mouse", "box"), fill=True, tips=["Draw a box to zoom in", "Drag the map to another place"]); mouse.picked.connect(pick)
        form.add("Mouse", mouse); return form.add("Place", MiniMap(lambda at: go(dict(now(), at=at)))), mouse

    def _res_form(self):
        """The settings of the figure: what it shows, how it is grouped and colored."""
        from ..report import plots
        k = self.res_kind; f = self.res_args; f.clear(); had = self._res_vals.get(k, {}); vals = dict(plots.ARG_DEFAULTS.get(k, {}))
        if k == "qc_scatter": vals["color"] = "sample_id"
        vals.update(had)
        if k == "tissue": from ..report import tissue; vals = tissue.settings(self.R, vals); vals["gene"] = vals["gene"] or self.R.good_gene()
        self.res_pick = f.add("Figure", Combo([(b.title, x) for x, b in self.res_kinds.items()], self._res_show)); self.res_pick.set(k)
        for key, label, t in plots.KINDS[k]["args"]:
            if t in ("num", "hidden") or key == "metric": continue          # cut-off lines are set in Plot studio; the violins have tabs
            if t == "gene": w = self.res_gene = GeneField(self.R.gene_names(), vals[key], lambda v, key=key: self._res_arg(key, v))
            elif t == "int": sb = QSpinBox(); sb.setRange(5, 50); sb.setKeyboardTracking(False); sb.setValue(int(vals.get(key) or 20)); sb.valueChanged.connect(lambda v, key=key: self._res_arg(key, v)); w = StepField(sb); w.val = sb; vals[key] = sb.value()
            else:
                items = tissue.zoom_items(vals.get(key)) if t == "tzoom" else self._quality_items(vals["sample"]) if t == "tquality" else self._arg_items(k, t); keys = [x for _, x in items]; v = vals.get(key); w = Combo(items, lambda v, key=key: self._res_arg(key, v))
                if v not in keys or (key in ("color", "color_by") and v == "sample_id" and key not in had): v = next((x for x in ("auto", "condition", "sample_id") if x in keys), keys[0] if keys else None)
                w.set(v); vals[key] = v
            if t == "tzoom": w = self.res_zoom = self._map_zoom(w, self._res_map_now, lambda a: QTimer.singleShot(0, lambda: self._res_map(a)))
            f.add(ARG_NAME.get(key, label), w)
            if t == "tquality": self.res_quality = w
            if t == "tzoom": self.res_mini, self.res_mouse = self._map_rows(f, self._res_map_now, lambda a: self._res_map(a, False), self._res_uses)
            if t in ("receptor", "tsample"): f.show_row(w, len(keys) > 1)
        if k == "qc_violin":
            on = [m for _, m in VIEWS if self.res_tabs.btns[m].isEnabled()]
            if vals.get("metric") not in on or "metric" not in had: vals["metric"] = "nFeature_RNA" if "nFeature_RNA" in on else (on or [None])[0]
            self.res_tabs.set(vals["metric"])
        self._res_vals[k] = vals; self._res_uses(); self._res_fit()

    def _res_uses(self):
        """Only the settings that change this figure are shown."""
        from ..report.results import QC_COLS
        k, a = self._res_fig(); tab, fixed = self._own_colors(k, a); f = self.res_form; f.show_row(self.res_shape, k == "qc_violin"); self.res_tabs.setVisible(k == "qc_violin"); num = k == "tissue" and (a.get("color") == "gene" or a.get("color") in QC_COLS + ["cell_area"]); f.show_row(self.res_palette, not tab and not fixed and not num)
        if k == "tissue": self.res_args.show_row(self.res_quality, a.get("picture") != "hide" and self.R.tissue_image(a["sample"]) is not None); self.res_args.show_row(self.res_gene, a.get("color") == "gene"); self._map_uses(self.res_pic, self.res_args, self.res_zoom, self.res_mini, self.res_mouse, self._res_map_now, self._res_map)
        else: self.res_pic.set_map()
        link = k in READS and bool(self.R.multiqc or self.R.fastqc_html()); f.show_row(self.res_link, link)
        if link: self.res_link.setText(self._reads_report(a)[0])
        for g in (f, self.res_args):
            for its in g._rows.values(): its[0].ensurePolished()
        w = max([its[0].sizeHint().width() for g in (f, self.res_args) for its in g._rows.values() if len(its) > 1 and not (its[0].isHidden() and its[0].testAttribute(Qt.WA_WState_ExplicitShowHide))] or [0]); [g.setColumnMinimumWidth(0, w) for g in (f, self.res_args)]      # one label width for both parts
        self.res_table.setVisible(self._res_ok and k not in READS and k != "qc_table")      # those figures are about files, or are this table

    def _quality_menu(self, m):
        m.clear()
        if not self.R: return
        if self.R.multiqc: m.addAction("Open the quality report (MultiQC)", lambda: self._open_link(str(self.R.multiqc)))
        n = len(self.R.fastqc_html())
        if n: m.addAction(f"Show the FastQC files ({n})", lambda: self._open_link(f"folder:{self.R.outdir / 'qc'}"))
        if m.isEmpty():
            j = self.R.job or {}; m.addAction("Only for runs that start from FASTQ files" if j.get("source") != "fastq" else "FastQC was not installed or failed, see the log" if j.get("fastqc") else "Quality reports were off for this run").setEnabled(False)

    def _results_fill(self):
        R = self.R
        self.res_part.clear(); [self.res_part.addItem(n, str(d)) for n, d in R.parts]; self.res_part.set(str(R.outdir)); self.res_form.show_row(self.res_part, bool(R.parts))
        for k, f in (("rds", R.rds), ("h5ad", R.h5ad), ("zarr", R.zarr), ("clones", R.clones_csv)): self.res_codes[k].set(f); self.res_files[k].set(f)
        try: cells = R.has_cells and (R.vdj_only or any(k in R.obs for _, k in VIEWS))
        except Exception: cells = False
        self._res_ok = cells; from ..report import plots
        for _, k in VIEWS: self.res_tabs.btns[k].setVisible(cells and k in R.obs); self.res_tabs.btns[k].setEnabled(cells and k in R.obs)
        for b in self.res_kinds.values(): self.res_g.removeButton(b); self.res_v.removeWidget(b); b.hide(); b.deleteLater()
        self.res_kinds = {}; self._res_vals = {}; av = plots.available(R)
        for i, k in enumerate(x for x in KIND_ORDER if x in av): b = FigItem(kind_label(k), KIND_SUB[k]); b.clicked.connect(lambda _=False, k=k: self._res_show(k)); self.res_g.addButton(b); self.res_v.insertWidget(i, b); self.res_kinds[k] = b
        self.res_side.setEnabled(bool(self.res_kinds)); self.res_table.setVisible(cells)
        if "tissue" in self.res_kinds: self.res_kind = "tissue"      # tissue data: the map comes first
        if self.res_kinds: self._res_show(self.res_kind if self.res_kind in self.res_kinds else next(iter(self.res_kinds)))

    def _res_fig(self): return self.res_kind, dict(self._res_vals.get(self.res_kind, {}))

    def _res_redraw(self): self._drawn.pop("results", None); self._res_timer.start()

    def _res_draw(self):
        if not self.R or self.current != "results" or self._drawn.get("results"): return
        self._drawn["results"] = True
        if not self.res_kinds: self.res_key.set([]); return self.res_pic.set_msg("The figures are drawn from the AnnData file (.h5ad). Switch it on under Options and run again to see them.")
        from ..report import plots as P
        from ..report.results import QC_COLS, QC_LABEL
        kind, a = self._res_fig(); st = dict(self.fig_style, title="", xlabel="", ylabel=""); own = st["look"] == "ursodata" and kind in P.SCREEN and a.get("color") not in QC_COLS; d = max(self.res_pic.devicePixelRatioF() or 1.0, 1.5)
        try:
            QGuiApplication.setOverrideCursor(Qt.WaitCursor); self.res_pic.set_paper(not own); self.res_key.setVisible(own or kind == "qc_violin")
            if own:
                lab = 0
                if kind == "qc_violin": f1, f2 = QFontMetrics(T.font(.97)), QFontMetrics(T.font(.85)); gs = [str(x) for x in self.R.obs[a["groupby"]].astype(str).unique()]; lab = min(u(240), max([f1.horizontalAdvance(x) for x in gs] + [f2.horizontalAdvance("median 00,000")]) + u(10))
                png, key = P.screen_figure(self.R, kind, a, st, self.res_pic.width(), self.res_pic.height(), dict(bg=C["bg"], fg=C["text"], muted=C["muted"], grid=C["border"]), font_px=T.font(.97).pointSizeF() * self.logicalDpiY() / 72, label_px=lab, dpr=d); self.res_pic.set_png(png); self.res_key.set(key)
            else: self.res_pic.set_png(P.preview_png(self.R, kind, a, st, target_px=int(self.res_pic.width() * d))); self.res_key.set([]); self._map_drawn(self.res_pic, kind)
            if self._res_ok: self._res_rows(P, a, st, QC_LABEL)
        except Exception as e: self.res_pic.set_msg(f"This figure can't be drawn: {e}")
        finally: QGuiApplication.restoreOverrideCursor()

    def _res_rows(self, P, a, st, names):
        import numpy as np
        from ..report import looks as L
        if self.R.vdj_only:
            t = self.R.per_sample(); t.index = t.index.astype(str); cols = P.sample_colors(self.R, dict(color_by="auto"), st); num = [(c, c) for c in t.columns if c.endswith((" clones", " clone"))]
            return self.res_table.set([dict(name=x, color=cols[x], cells=int(t.loc[x, "Cells"]), curve=(), at=0, **{c: f"{int(t.loc[x, c]):,}" for c, _ in num}) for x in cols], "", num)
        o = self.R.obs; k = a.get("metric") or "nFeature_RNA"; k = k if k in o else next((x for x in ("nFeature_RNA", "nCount_RNA") if x in o), None)
        if k is None: return self.res_table.setVisible(False)
        c = "auto" if self.res_kind == "tissue" else a.get("color_by") or a.get("color") or "auto"; c = c if c in o or c == "auto" else "auto"; s = o["sample_id"].astype(str); cols = P.sample_colors(self.R, dict(color_by=c), st); top = float(np.nanmax(o[k])) or 1.0; g = np.linspace(0, top, 90); med = lambda q, c, f: f.format(q[c].median()) if c in q else ""; rows = []
        for name in cols:
            q = o[s == name]; v = q[k].astype(float).dropna().values; y = L.density(v, g) if len(v) else np.zeros(90); m = float(np.median(v)) if len(v) else 0
            rows.append(dict(name=name, color=cols[name], cells=len(q), curve=y / max(y.max(), 1e-12), at=min(1.0, m / top), genes=med(q, "nFeature_RNA", "{:,.0f}"), umis=med(q, "nCount_RNA", "{:,.0f}"), mt=med(q, "percent.mt", "{:.1f}%"), atac=med(q, "nCount_ATAC", "{:,.0f}")))
        self.res_table.set(rows, names.get(k, k), SampleTable.NUM + [("Median ATAC", "atac")] if "nCount_ATAC" in o else None)

    def _res_save(self):
        if not self.R: return
        from ..report import plots as P
        kind, a = self._res_fig()
        try: r = P.save_figure(self.R, kind, a, dict(self.fig_style, title="", xlabel="", ylabel=""))
        except Exception as e: return QMessageBox.warning(self, "Save figure", str(e))
        self.status.showMessage("Saved " + " and ".join(Path(x).name for x in r["files"].values()) + ". It is also in Plot studio and Report."); self._gallery_fill(); self._report_fill()

    def _res_edit(self):
        kind, a = self._res_fig(); self._studio_mode("single"); self._fig_put(kind, a); self.go("plots")

    def _res_copy(self):
        """The figure as it is saved, on white."""
        if not self.R or not self.res_kinds: return
        from ..report import plots as P
        from PySide6.QtGui import QPixmap
        kind, a = self._res_fig(); pm = QPixmap(); pm.loadFromData(P.preview_png(self.R, kind, a, self.fig_style, dpi=300)); QGuiApplication.clipboard().setPixmap(pm); self.status.showMessage("The figure is copied")
