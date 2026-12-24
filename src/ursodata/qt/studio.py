"""Plot studio and Report & export pages of the desktop app (mixed into Main)."""
from __future__ import annotations
import json
from pathlib import Path

from PySide6.QtCore import Qt, QSettings, QSize, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
                               QSplitter, QVBoxLayout, QWidget, QFrame, QMessageBox, QTextEdit)


class Preview(QLabel):
    """Shows a PNG scaled to fit, keeping its shape."""
    def __init__(self):
        super().__init__(); self._pm = None; self.setAlignment(Qt.AlignCenter); self.setMinimumSize(320, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setStyleSheet("background: white; border-radius: 8px; color: #555;")

    def set_png(self, data):
        pm = QPixmap(); pm.loadFromData(data); self._pm = pm; self._fit()

    def set_msg(self, t):
        self._pm = None; self.setPixmap(QPixmap()); self.setText(t)

    def resizeEvent(self, e):
        super().resizeEvent(e); self._fit()
        if self._pm and abs(e.size().width() - e.oldSize().width()) > 40 and callable(getattr(self, "on_resize", None)): self.on_resize()

    def _fit(self):
        if self._pm and not self._pm.isNull():
            r = self.devicePixelRatioF() or 1.0
            pm = self._pm.scaled((self.size() - QSize(16, 16)) * r, Qt.KeepAspectRatio, Qt.SmoothTransformation); pm.setDevicePixelRatio(r)
            self.setPixmap(pm)


class StudioMixin:
    # ---------------------------------------------------------------- shared: which output folder
    def _res_row(self, v, which):
        from .app import card
        box, b = card("Results folder", "The output folder of a finished run (it holds job.json and the .h5ad). A run you finish here opens automatically.")
        h = QHBoxLayout(); e = QLineEdit(); e.setPlaceholderText("output folder of a run"); h.addWidget(e, 1)
        ch = QPushButton("Choose…"); ld = QPushButton("Load"); ld.setObjectName("primary"); h.addWidget(ch); h.addWidget(ld); b.addLayout(h)
        info = QLabel(""); info.setWordWrap(True); info.setTextFormat(Qt.RichText); info.linkActivated.connect(self._open_link); b.addWidget(info)
        def pick():
            from PySide6.QtWidgets import QFileDialog
            p = QFileDialog.getExistingDirectory(self, "Output folder of a run", e.text() or str(Path.home()))
            if p: e.setText(p); self.load_results(p)
        ch.clicked.connect(pick); ld.clicked.connect(lambda: self.load_results(e.text())); e.returnPressed.connect(lambda: self.load_results(e.text()))
        setattr(self, f"res_edit_{which}", e); setattr(self, f"res_info_{which}", info)
        v.addWidget(box)

    def _res_empty(self):
        """Start empty; offer the last results folder as a link instead of loading it behind your back."""
        if self.R: return
        last = QSettings("ursoSOFT", "ursoDATA").value("results_dir") or ""
        msg = "No results loaded. Choose the output folder of a finished run, or run a job: its results open here when it finishes."
        if last and Path(last).is_dir(): msg += f"<br><a href='last:{last}'>Open your last results ({Path(last).name})</a>"
        for w in ("plots", "report"): getattr(self, f"res_info_{w}").setText(msg)
        if hasattr(self, "preview"): self.preview.set_msg("Choose a results folder above to see figures.")

    def _open_link(self, u):
        if u.startswith("last:"): return self.load_results(u[5:])
        from .app import reveal
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        if u.startswith("folder:"): return reveal(u[7:], folder=True)
        if u.endswith((".html", ".pdf", ".docx", ".pptx")): return QDesktopServices.openUrl(QUrl.fromLocalFile(u))
        reveal(u)

    def load_results(self, path=None, quiet=False):
        from ..report import Results
        path = (path or "").strip() or (self.outdir.text() if hasattr(self, "outdir") else "")
        try:
            self.R = Results(path)
            if not self.R.job and not self.R.h5ad: raise FileNotFoundError("This folder has no job.json or .h5ad from ursoDATA.")
        except Exception as e:
            self.R = None
            if not quiet: QMessageBox.warning(self, "Results folder", str(e))
            for w in ("plots", "report"):
                getattr(self, f"res_info_{w}").setText(f"<span style='color:#e2b34d'>{e}</span>" if not quiet else "No finished run loaded yet. Run a job, or choose the output folder of an earlier run.")
            if quiet: self._res_empty()
            return
        QSettings("ursoSOFT", "ursoDATA").setValue("results_dir", str(self.R.outdir))
        f = self.R.facts(); bits = [f"<b>{self.R.name}</b>"]
        if f.get("n_cells"): bits.append(f"{f['n_cells']:,} cells")
        if f.get("n_samples"): bits.append(f"{f['n_samples']} samples")
        links = []
        if self.R.multiqc: links.append(f"<a href='{self.R.multiqc}'>Open QC report (MultiQC)</a>")
        if self.R.fastqc_html(): links.append(f"<a href='folder:{self.R.outdir / 'qc'}'>FastQC files ({len(self.R.fastqc_html())})</a>")
        elif f.get("source") == "fastq":
            why = "FastQC was not installed or failed: see the Log" if (self.R.job or {}).get("fastqc") else "FastQC was off"
            links.append(f"<span style='color:gray'>no FastQC files ({why})</span>")
        links.append(f"<a href='folder:{self.R.outdir}'>Open folder</a>")
        txt = " · ".join(bits) + "<br>" + "&nbsp;&nbsp;·&nbsp;&nbsp;".join(links)
        for w in ("plots", "report"):
            getattr(self, f"res_edit_{w}").setText(str(self.R.outdir)); getattr(self, f"res_info_{w}").setText(txt)
        self._studio_fill(); self._gallery_fill(); self._report_fill()

    # ---------------------------------------------------------------- Plot studio
    def _page_plots(self, title, sub):
        from .app import card, dim
        p = self.page(title, sub); v = p.body; self.R = None
        self._res_row(v, "plots")
        box, b = card("Figure", "Pick a figure, change how it looks on the left; the preview updates as you go. Save it to add it to the report.")
        sp = QSplitter(Qt.Horizontal); sp.setChildrenCollapsible(False)
        left = QWidget(); lv = QVBoxLayout(left); lv.setContentsMargins(0, 0, 8, 0); left.setMinimumWidth(470)
        top = QFormLayout(); self.fig_kind = QComboBox(); top.addRow("Figure", self.fig_kind); lv.addLayout(top)
        self.fig_args_box = QWidget(); self.fig_args_form = QFormLayout(self.fig_args_box); self.fig_args_form.setContentsMargins(0, 0, 0, 0); lv.addWidget(self.fig_args_box)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setMinimumHeight(420); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sw = QWidget(); self.style_v = QVBoxLayout(sw); self.style_v.setContentsMargins(0, 0, 6, 0); sc.setWidget(sw); lv.addWidget(sc, 1)
        self._build_style_form()
        rs = QPushButton("Reset look to defaults"); rs.clicked.connect(self._style_reset); lv.addWidget(rs)
        right = QWidget(); rv = QVBoxLayout(right); rv.setContentsMargins(8, 0, 0, 0)
        self.preview = Preview(); self.preview.set_msg("Load a results folder to see figures."); self.preview.on_resize = lambda: getattr(self, "_pv_timer", None) and self._pv_timer.start(); rv.addWidget(self.preview, 1)
        g = QGridLayout(); self.fig_name = QLineEdit(); self.fig_name.setPlaceholderText("automatic, e.g. qc_violin_nCount_RNA")
        self.fig_title = QLineEdit(); self.fig_title.setPlaceholderText("automatic, from the figure")
        g.addWidget(QLabel("File name"), 0, 0); g.addWidget(self.fig_name, 0, 1); g.addWidget(QLabel("Slide title"), 1, 0); g.addWidget(self.fig_title, 1, 1); rv.addLayout(g)
        bh = QHBoxLayout(); sv = QPushButton("Save figure"); sv.setObjectName("primary"); sv.clicked.connect(self._fig_save)
        st = QPushButton("Make the standard QC set"); st.setToolTip("Summary table, cells per sample, UMI / gene / % mt violins, QC scatter, UMI rank, top genes, FastQC")
        st.clicked.connect(self._fig_standard); cp = QPushButton("Copy image"); cp.clicked.connect(self._fig_copy)
        for x in (sv, st, cp): bh.addWidget(x)
        bh.addStretch(1); rv.addLayout(bh)
        sp.addWidget(left); sp.addWidget(right); sp.setSizes([500, 700]); b.addWidget(sp, 1); sp.setMinimumHeight(620)
        v.addWidget(box)
        box, b = card("Saved figures", "Saved as PNG / PDF / SVG in <output folder>/figures. Double-click one to load its settings again.")
        self.gallery = QListWidget(); self.gallery.setViewMode(QListWidget.IconMode); self.gallery.setIconSize(QSize(180, 130)); self.gallery.setResizeMode(QListWidget.Adjust)
        self.gallery.setMinimumHeight(190); self.gallery.setWordWrap(True); self.gallery.setSpacing(8); self.gallery.itemDoubleClicked.connect(self._fig_load)
        b.addWidget(self.gallery)
        gh = QHBoxLayout(); rm = QPushButton("Remove from list"); rm.clicked.connect(self._fig_remove); of = QPushButton("Open figures folder")
        of.clicked.connect(lambda: self.R and self._open_link(f"folder:{self.R.outdir / 'figures'}")); nx = QPushButton("Next: Report & export  →"); nx.setObjectName("primary")
        nx.clicked.connect(lambda: self.go("report"))
        for x in (rm, of): gh.addWidget(x)
        gh.addStretch(1); b.addLayout(gh); v.addWidget(box)
        self._panels_card(v)
        self.fig_kind.currentIndexChanged.connect(self._kind_changed)
        self._pv_timer = QTimer(self, singleShot=True, interval=350); self._pv_timer.timeout.connect(self._fig_preview)
        v.addStretch(1)
        QTimer.singleShot(300, self._res_empty)   # nothing is loaded until you pick a folder (or a run finishes)
        return p

    def _build_style_form(self):
        from ..report.style import STYLE_FIELDS, STYLE_DEFAULTS
        from .app import card, dim
        saved = QSettings("ursoSOFT", "ursoDATA").value("plot_style") or "{}"
        try: self.fig_style = dict(STYLE_DEFAULTS, **json.loads(saved))
        except Exception: self.fig_style = dict(STYLE_DEFAULTS)
        if not self.fig_style.get("_dpi600"):   # one-time move from the old 300 DPI default to 600
            self.fig_style["dpi"] = max(600, int(self.fig_style.get("dpi") or 600)); self.fig_style["_dpi600"] = True
        self.style_w = {}; groups = {}
        for f in STYLE_FIELDS:
            if f["group"] not in groups:
                box, bl = card(f["group"]); fl = QFormLayout(); bl.addLayout(fl); self.style_v.addWidget(box); groups[f["group"]] = fl
            k, t, val = f["key"], f["type"], self.fig_style.get(f["key"], f["default"])
            if t == "bool":
                w = QCheckBox(f["label"]); w.setChecked(bool(val)); w.toggled.connect(self._style_changed); groups[f["group"]].addRow("", w)
            elif t in ("int", "float"):
                w = QSpinBox() if t == "int" else QDoubleSpinBox()
                if t == "float": w.setDecimals(2)
                w.setRange(f.get("min", 0), f.get("max", 1000)); w.setSingleStep(f.get("step", 1)); w.setValue(val)
                w.setKeyboardTracking(False)   # redraw when typing is finished (Enter / leaving the box), not at "1" on the way to "12"
                w.valueChanged.connect(self._style_changed)
                groups[f["group"]].addRow(f["label"], w)
            elif t == "choice":
                w = QComboBox()
                for c, lbl in f["choices"]: w.addItem(lbl, c)
                w.setCurrentIndex(max(0, w.findData(val))); w.currentIndexChanged.connect(self._style_changed); groups[f["group"]].addRow(f["label"], w)
            elif t == "multi":
                # one box per line: side by side, PNG / PDF / SVG did not fit the narrow settings column (SVG was cut off)
                w = QWidget(); hl = QVBoxLayout(w); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(6); w.boxes = {}
                for c, lbl in f["choices"]:
                    cb = QCheckBox(lbl); cb.setChecked(c in val); cb.toggled.connect(self._style_changed); hl.addWidget(cb); w.boxes[c] = cb
                groups[f["group"]].addRow(f["label"], w)
            else:
                w = QLineEdit(str(val)); w.setPlaceholderText(f.get("placeholder", "")); w.textChanged.connect(self._style_changed); groups[f["group"]].addRow(f["label"], w)
            if f.get("help"):   # shown under the field, not only as a tooltip (nobody hovers to find out what 0.9 opacity means)
                w.setToolTip(f["help"]); hl_ = dim(f["help"]); hl_.setStyleSheet(hl_.styleSheet() + " font-size: 90%;")
                groups[f["group"]].addRow("", hl_)
            self.style_w[k] = (t, w)
        for box, field in (("show_title", "title"), ("show_xlabel", "xlabel"), ("show_ylabel", "ylabel")):   # text box greyed when its label is off
            if box in self.style_w and field in self.style_w:
                cb, le = self.style_w[box][1], self.style_w[field][1]
                cb.toggled.connect(le.setEnabled); le.setEnabled(cb.isChecked())

    def _style_read(self):
        out = {}
        for k, (t, w) in self.style_w.items():
            out[k] = (w.isChecked() if t == "bool" else w.value() if t in ("int", "float") else w.currentData() if t == "choice"
                      else [c for c, cb in w.boxes.items() if cb.isChecked()] if t == "multi" else w.text())
        return out

    def _style_set(self, st):
        for k, (t, w) in self.style_w.items():
            if k not in st: continue
            w.blockSignals(True); val = st[k]
            if t == "bool": w.setChecked(bool(val))
            elif t in ("int", "float"): w.setValue(val)
            elif t == "choice": w.setCurrentIndex(max(0, w.findData(val)))
            elif t == "multi":
                for c, cb in w.boxes.items(): cb.blockSignals(True); cb.setChecked(c in val); cb.blockSignals(False)
            else: w.setText(str(val))
            w.blockSignals(False)
        self._style_changed()

    def _style_reset(self):
        from ..report.style import STYLE_DEFAULTS
        self._style_set(STYLE_DEFAULTS)

    def _style_changed(self, *_):
        self.fig_style = self._style_read()
        st = {k: v for k, v in self.fig_style.items() if k not in ("title", "xlabel", "ylabel")}; st["_dpi600"] = True   # labels are per figure
        QSettings("ursoSOFT", "ursoDATA").setValue("plot_style", json.dumps(st)); self._pv_timer.start()

    def _studio_fill(self):
        from ..report import plots
        cur = self.fig_kind.currentData(); self.fig_kind.blockSignals(True); self.fig_kind.clear()
        for k in plots.available(self.R): self.fig_kind.addItem(plots.KINDS[k]["label"], k)
        i = self.fig_kind.findData(cur); self.fig_kind.setCurrentIndex(i if i >= 0 else 0); self.fig_kind.blockSignals(False)
        self._kind_changed()

    def _kind_changed(self, *_):
        from ..report import plots
        from ..report.results import QC_LABEL
        f = self.fig_args_form
        while f.rowCount(): f.removeRow(0)
        self._arg_w = {}; k = self.fig_kind.currentData()
        if not k or not self.R: return self.preview.set_msg("Nothing to show." if self.R else "Load a results folder to see figures.")
        dfl = plots.ARG_DEFAULTS.get(k, {})
        groups = self.R.group_cols() if self.R.has_cells else []; qcs = self.R.qc_cols() if self.R.has_cells else []
        for key, label, typ in plots.KINDS[k]["args"]:
            if typ in ("group", "qc", "qc+group", "per"):
                w = QComboBox()
                opts = ([(c, QC_LABEL[c]) for c in qcs] if typ in ("qc", "qc+group") else []) + ([(c, c) for c in groups] if typ in ("group", "qc+group") else [])
                if typ == "per": opts = [("file", "FASTQ file"), ("sample", "Sample")]
                for c, lbl in opts: w.addItem(lbl, c)
                d = dfl.get(key) or ("condition" if key == "color_by" and "condition" in groups else None)
                if d is not None: w.setCurrentIndex(max(0, w.findData(d)))
                w.currentIndexChanged.connect(lambda *_: self._pv_timer.start())
            elif typ == "int":
                w = QSpinBox(); w.setRange(5, 50); w.setValue(int(dfl.get(key, 20))); w.valueChanged.connect(lambda *_: self._pv_timer.start())
            else:
                w = QLineEdit(); w.setPlaceholderText("none"); w.textChanged.connect(lambda *_: self._pv_timer.start())
            f.addRow(label, w); self._arg_w[key] = w
        self.fig_name.clear(); self.fig_title.clear(); self._pv_timer.start()
        for w in self._arg_w.values():
            if isinstance(w, QComboBox): w.currentIndexChanged.connect(lambda *_: self._style_enable())
        self._style_enable()
        if hasattr(self, "_wrap_spins"): self._wrap_spins()

    def _style_enable(self):
        """Color map only colours numbers (the QC scatter coloured by % mt, UMIs, ...); Palette only colours groups.
        Grey out the one the current figure does not use, so changing it doesn't look broken."""
        from ..report.results import QC_COLS
        if not getattr(self, "style_w", None): return
        k = self.fig_kind.currentData() if hasattr(self, "fig_kind") else None
        cw = getattr(self, "_arg_w", {}).get("color")
        numeric = k == "qc_scatter" and (cw is None or (cw.currentData() if isinstance(cw, QComboBox) else "percent.mt") in QC_COLS)
        for key, on, why in (("cmap", numeric, "Used when a figure colours cells by a number: the QC scatter coloured by % mitochondrial, UMIs, genes …"),
                             ("palette", not numeric, "Used when a figure colours by group (sample, condition, …).")):
            t_w = self.style_w.get(key)
            if not t_w: continue
            w = t_w[1]; w.setEnabled(on); w.setToolTip(why if on else why + " This figure doesn't use it.")
            fl = w.parentWidget().layout() if w.parentWidget() else None
            lbl = fl.labelForField(w) if isinstance(fl, QFormLayout) else None
            if lbl: lbl.setEnabled(on)

    def _fig_args(self):
        out = {}
        for k, w in getattr(self, "_arg_w", {}).items():
            out[k] = w.currentData() if isinstance(w, QComboBox) else w.value() if isinstance(w, QSpinBox) else w.text().strip()
        return out

    def _fig_preview(self):
        if not getattr(self, "R", None) or not self.fig_kind.currentData(): return
        from ..report import plots
        try:
            QGuiApplication.setOverrideCursor(Qt.WaitCursor)
            self.preview.set_png(plots.preview_png(self.R, self.fig_kind.currentData(), self._fig_args(), self.fig_style,
                                                  target_px=int((self.preview.width() - 16) * (self.preview.devicePixelRatioF() or 1.0))))
        except Exception as e:
            self.preview.set_msg(f"Can't draw this figure: {e}")
        finally:
            QGuiApplication.restoreOverrideCursor()

    def _fig_save(self):
        if not getattr(self, "R", None): return
        from ..report import plots
        try:
            r = plots.save_figure(self.R, self.fig_kind.currentData(), self._fig_args(), self.fig_style, self.fig_name.text().strip() or None,
                                  self.fig_title.text().strip() or None)
        except Exception as e:
            return QMessageBox.warning(self, "Save figure", str(e))
        self.status.showMessage("Saved " + ", ".join(Path(x).name for x in r["files"].values()), 6000); self._gallery_fill(); self._report_fill()

    def _fig_standard(self):
        if not getattr(self, "R", None): return
        from ..report import plots
        R, st = self.R, dict(self.fig_style, title="", xlabel="", ylabel="")
        self.bg("Make standard figures", lambda log: plots.standard_figures(R, st, log=log), after=lambda: (self._gallery_fill(), self._report_fill()))

    def _fig_copy(self):
        if self.preview._pm: QGuiApplication.clipboard().setPixmap(self.preview._pm); self.status.showMessage("Figure copied", 4000)

    def _gallery_fill(self):
        if not hasattr(self, "gallery"): return
        from ..report import plots
        self.gallery.clear()
        for r in (plots.figures(self.R) if getattr(self, "R", None) else []):
            it = QListWidgetItem(QIcon(r["files"]["png"]), r["title"]); it.setData(Qt.UserRole, r)
            it.setToolTip(f"{r['id']}\n" + "\n".join(r["files"].values())); self.gallery.addItem(it)
        self._panels_fill()

    # ---------------------------------------------------------------- multi-panel figures (as in ursoUMAP)
    def _panels_card(self, v):
        from .app import card, dim
        from ..report import panels as PN
        box, b = card("Multi-panel figure (Figure 1, 2 …)",
                      "Put saved figures together as one paper figure: click them in the order you want; they get the panel letters A, B, C … "
                      "Panels in a row get the same height, white margins are trimmed and the figure is made at a journal width. "
                      "Saved as Figure_N.png and .pdf in <output folder>/figures and added to the report as one slide, with the legend "
                      "“(A) … (B) …” written from each panel.")
        self.pn_sel = []
        self.pn_list = QListWidget(); self.pn_list.setViewMode(QListWidget.IconMode); self.pn_list.setIconSize(QSize(150, 105))
        self.pn_list.setResizeMode(QListWidget.Adjust); self.pn_list.setSpacing(6); self.pn_list.setWordWrap(True); self.pn_list.setMinimumHeight(200)
        self.pn_list.setMovement(QListWidget.Static); self.pn_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.pn_list.itemClicked.connect(self._pn_toggle); b.addWidget(self.pn_list)
        f = QFormLayout()
        self.pn_num = QSpinBox(); self.pn_num.setRange(1, 99); f.addRow("Figure number", self.pn_num)
        self.pn_cols = QComboBox(); self.pn_cols.addItem("automatic", 0)
        for k in (1, 2, 3, 4): self.pn_cols.addItem(str(k), k)
        f.addRow("Panels per row", self.pn_cols)
        self.pn_w = QComboBox()
        for mm, lbl in PN.WIDTHS: self.pn_w.addItem(lbl, mm)
        self.pn_w.setCurrentIndex(2); f.addRow("Width", self.pn_w)
        self.pn_lab = QSpinBox(); self.pn_lab.setRange(6, 36); self.pn_lab.setValue(12); f.addRow("Letter size (pt)", self.pn_lab)
        self.pn_lower = QCheckBox("Lower-case letters (a, b, c)"); f.addRow("", self.pn_lower)
        self.pn_title = QLineEdit(); self.pn_title.setPlaceholderText("automatic, from what the panels show"); f.addRow("Title", self.pn_title)
        self.pn_leg = QTextEdit(); self.pn_leg.setPlaceholderText("automatic: (A) … (B) … from each panel"); self.pn_leg.setFixedHeight(70); f.addRow("Legend", self.pn_leg)
        b.addLayout(f)
        h = QHBoxLayout(); mk = QPushButton("Make figure"); mk.setObjectName("primary"); mk.clicked.connect(self._pn_make)
        cl = QPushButton("Clear the panels"); cl.clicked.connect(lambda: (self.pn_sel.clear(), self._pn_relabel()))
        h.addWidget(mk); h.addWidget(cl); h.addStretch(1); b.addLayout(h)
        self.pn_out = QLabel(""); self.pn_out.setWordWrap(True); self.pn_out.linkActivated.connect(self._open_link); b.addWidget(self.pn_out)
        v.addWidget(box)

    def _panels_fill(self):
        if not hasattr(self, "pn_list"): return
        from ..report import plots, panels as PN
        recs = plots.figures(self.R) if getattr(self, "R", None) else []
        self.pn_list.clear(); ids = []
        for r in recs:
            if r.get("kind") == "composite": continue
            it = QListWidgetItem(QIcon(r["files"]["png"]), r["title"]); it.setData(Qt.UserRole, r["id"]); it.setSizeHint(QSize(170, 150))
            it.setToolTip(r.get("caption", "")); self.pn_list.addItem(it); ids.append(r["id"])
        self.pn_sel = [x for x in self.pn_sel if x in ids]; self._pn_relabel()
        if self.R: self.pn_num.setValue(PN.next_number(self.R))
        comps = [r for r in recs if r.get("kind") == "composite"]
        self.pn_out.setText("<br>".join(f"<b>{r['title']}</b> <span style='color:gray'>· {r['size_mm'][0]} × {r['size_mm'][1]} mm · "
                                        f"<a href='{r['files']['png']}'>PNG</a> · <a href='{r['files'].get('pdf', r['files']['png'])}'>PDF</a></span>"
                                        for r in comps) if comps else ("" if ids else "Save some figures above first."))

    def _pn_toggle(self, it):
        fid = it.data(Qt.UserRole)
        self.pn_sel.remove(fid) if fid in self.pn_sel else self.pn_sel.append(fid)
        self._pn_relabel()

    def _pn_relabel(self):
        from .app import ACCENT
        low = self.pn_lower.isChecked() if hasattr(self, "pn_lower") else False
        for i in range(self.pn_list.count()):
            it = self.pn_list.item(i); fid = it.data(Qt.UserRole); k = self.pn_sel.index(fid) if fid in self.pn_sel else -1
            t = it.toolTip(); base = it.data(Qt.UserRole + 1) or it.text(); it.setData(Qt.UserRole + 1, base)
            it.setText((f"({chr((97 if low else 65) + k)})  " if k >= 0 else "") + base)
            it.setBackground(QColor(ACCENT) if k >= 0 else QColor(0, 0, 0, 0))
            it.setForeground(QColor("white") if k >= 0 else self.palette().text().color())

    def _pn_make(self):
        if not self.R: return
        if not self.pn_sel:
            return QMessageBox.information(self, "Multi-panel figure", "Click the saved figures to use as panels first, in the order A, B, C …")
        from ..report import panels as PN
        ids = list(self.pn_sel); n = self.pn_num.value(); kw = dict(title=self.pn_title.text().strip(), ncols=self.pn_cols.currentData() or None,
                                                                 width_mm=self.pn_w.currentData(), label_size=self.pn_lab.value(),
                                                                 legend=self.pn_leg.toPlainText().strip(), lowercase=self.pn_lower.isChecked())
        R = self.R; done = {}
        def job(log): done["r"] = PN.compose(R, ids, n, log=log, **kw)
        def after():
            r = done.get("r")
            if not r: return
            self.pn_sel.clear(); self.pn_title.clear(); self.pn_leg.clear()
            self._gallery_fill(); self._report_fill(); self.status.showMessage(f"{r['id'].replace('_', ' ')} saved", 8000)
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            QDesktopServices.openUrl(QUrl.fromLocalFile(r["files"]["png"]))
        self.bg(f"Make Figure {n}", job, after=after)

    def _fig_load(self, it):
        r = it.data(Qt.UserRole); i = self.fig_kind.findData(r["kind"])
        if i < 0: return
        self.fig_kind.setCurrentIndex(i); self._kind_changed()
        for k, w in self._arg_w.items():
            val = r["args"].get(k)
            if val is None: continue
            if isinstance(w, QComboBox): w.setCurrentIndex(max(0, w.findData(val)))
            elif isinstance(w, QSpinBox): w.setValue(int(val))
            else: w.setText(str(val))
        self._style_set(r["style"]); self.fig_name.setText(r["id"]); self.fig_title.setText(r["title"])

    def _fig_remove(self):
        it = self.gallery.currentItem()
        if it and self.R:
            from ..report import plots
            plots.remove_figure(self.R, it.data(Qt.UserRole)["id"]); self._gallery_fill(); self._report_fill()

    # ---------------------------------------------------------------- Report & export
    def _page_report(self, title, sub):
        from .app import card, dim
        p = self.page(title, sub); v = p.body
        self._res_row(v, "report")
        box, b = card("Report of single figures", "Each figure on its own with a numbered legend, plus the data summary and Methods. "
                      "Tick the figures to include; drag to change their order. Make more in the Plot studio. Files go to <output folder>/report.")
        self.rep_list = QListWidget(); self.rep_list.setIconSize(QSize(90, 64)); self.rep_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.rep_list.setMinimumHeight(240); b.addWidget(self.rep_list)
        h = QHBoxLayout(); a1 = QPushButton("Select all"); a2 = QPushButton("Unselect all"); a3 = QPushButton("Go to Plot studio")
        a1.clicked.connect(lambda: self._rep_all(True)); a2.clicked.connect(lambda: self._rep_all(False)); a3.clicked.connect(lambda: self.go("plots"))
        for x in (a1, a2, a3): h.addWidget(x)
        h.addStretch(1); b.addLayout(h)
        fl = QFormLayout(); b.addLayout(fl); self.rep = {}
        for k, lbl in (("title", "Title"), ("subtitle", "Subtitle"), ("author", "Author"), ("file_name", "File name")):
            e = QLineEdit(); fl.addRow(lbl, e); self.rep[k] = e
        self.rep["author"].setPlaceholderText("optional, e.g. your name")
        ch = QHBoxLayout()
        for k, lbl in (("title_slide", "Title page"), ("summary_slide", "Data summary"), ("methods_slide", "Methods + references"), ("captions", "Figure legends")):
            c = QCheckBox(lbl); c.setChecked(True); ch.addWidget(c); self.rep[k] = c
        ch.addStretch(1); fl.addRow("Include", ch)
        bh = QHBoxLayout(); m1 = QPushButton("Make Word"); m1.setObjectName("primary"); m2 = QPushButton("Make PDF"); m3 = QPushButton("Make PowerPoint"); m4 = QPushButton("Open report folder")
        m1.clicked.connect(lambda: self._rep_make("docx")); m2.clicked.connect(lambda: self._rep_make("pdf")); m3.clicked.connect(lambda: self._rep_make("pptx"))
        m4.clicked.connect(lambda: self.R and self._open_link(f"folder:{self.R.report_dir()}"))
        for x in (m1, m2, m3, m4): bh.addWidget(x)
        bh.addStretch(1); b.addLayout(bh)
        self.rep_out = QLabel(""); self.rep_out.setTextFormat(Qt.RichText); self.rep_out.setWordWrap(True); self.rep_out.linkActivated.connect(self._open_link); b.addWidget(self.rep_out)
        v.addWidget(box)
        box, b = card("Multi-panel figure report", "The multi-panel figures (Figure 1, Figure 2 …) made in the Plot studio, one per page or slide with "
                      "\u201cFigure N. Title.\u201d and its legend, ready for a manuscript or a talk. Uses the title, author and file name above.")
        self.pan_list = QListWidget(); self.pan_list.setIconSize(QSize(90, 64)); self.pan_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.pan_list.setMinimumHeight(140); b.addWidget(self.pan_list)
        self.pan_none = dim("No multi-panel figures yet. Make them in the Plot studio under \u201cMulti-panel figure\u201d."); b.addWidget(self.pan_none)
        bh = QHBoxLayout(); n1 = QPushButton("Make Word"); n1.setObjectName("primary"); n2 = QPushButton("Make PowerPoint"); n3 = QPushButton("Make PDF")
        n1.clicked.connect(lambda: self._rep_make("docx", True)); n2.clicked.connect(lambda: self._rep_make("pptx", True)); n3.clicked.connect(lambda: self._rep_make("pdf", True))
        for x in (n1, n2, n3): bh.addWidget(x)
        bh.addStretch(1); b.addLayout(bh)
        self.pan_out = QLabel(""); self.pan_out.setTextFormat(Qt.RichText); self.pan_out.setWordWrap(True); self.pan_out.linkActivated.connect(self._open_link); b.addWidget(self.pan_out)
        v.addWidget(box)
        box, b = card("Templates (optional)", "Use your own lab or company design. Word: a .docx or .dotx (its styles, fonts, page set-up, header, "
                      "footer and logo are kept; its body text is replaced). PowerPoint: a .pptx or .potx (its slide masters, layouts, theme and slide "
                      "size are used; its slides are replaced). Without a template the reports use plain black Arial.")
        self.tpl = {}
        for kind, lbl, filt in (("docx", "Word template", "Word (*.docx *.dotx)"), ("pptx", "PowerPoint template", "PowerPoint (*.pptx *.potx)")):
            h = QHBoxLayout(); e = QLineEdit(); e.setReadOnly(True); e.setPlaceholderText("none: plain black Arial")
            e.setText(QSettings("ursoSOFT", "ursoDATA").value(f"template_{kind}") or "")
            c1 = QPushButton("Choose…"); c2 = QPushButton("Clear")
            c1.clicked.connect(lambda _=False, k=kind, f=filt: self._tpl_pick(k, f)); c2.clicked.connect(lambda _=False, k=kind: self._tpl_set(k, ""))
            h.addWidget(QLabel(lbl)); h.addWidget(e, 1); h.addWidget(c1); h.addWidget(c2); b.addLayout(h); self.tpl[kind] = e
        v.addWidget(box)
        box, b = card("Methods text", "Ready to paste into a paper: what was run, with versions where known and numbered references.")
        self.rep_methods = QPlainTextEdit(readOnly=True); self.rep_methods.setMinimumHeight(200); b.addWidget(self.rep_methods)
        h = QHBoxLayout(); c1 = QPushButton("Copy text"); c2 = QPushButton("Save references (.ris for EndNote / Zotero)")
        c1.clicked.connect(lambda: (QGuiApplication.clipboard().setText(self.rep_methods.toPlainText()), self.status.showMessage("Methods copied", 4000)))
        c2.clicked.connect(self._rep_ris)
        h.addWidget(c1); h.addWidget(c2); h.addStretch(1); b.addLayout(h); v.addWidget(box)
        box, b = card("Package report", "A record of the software behind this analysis, in the style of R's sessionInfo(): operating system and platform, "
                      "Python and R versions, every Python and R package and command-line tool (STAR, kb, FastQC …) with its version and whether it is installed, "
                      "and the methods and settings of the run. It lists only what this run actually used (from its settings); tick the box to list everything "
                      "ursoDATA can use instead. Handy for a methods section or for repeating the analysis on another machine.")
        self.pkg_all = QCheckBox("List every package and tool ursoDATA can use (installed or not), not only the ones this run used"); b.addWidget(self.pkg_all)
        h = QHBoxLayout(); k1 = QPushButton("Package report (.docx)"); k1.setObjectName("primary"); k2 = QPushButton("Package report (.pdf)")
        k1.clicked.connect(lambda: self._pkg_report("docx")); k2.clicked.connect(lambda: self._pkg_report("pdf"))
        h.addWidget(k1); h.addWidget(k2); h.addStretch(1); b.addLayout(h)
        self.pkg_out = QLabel(""); self.pkg_out.setTextFormat(Qt.RichText); self.pkg_out.setWordWrap(True); self.pkg_out.linkActivated.connect(self._open_link); b.addWidget(self.pkg_out)
        v.addWidget(box)
        self.nav_row(v, "plots", None)
        return p

    def _tpl_pick(self, kind, filt):
        from PySide6.QtWidgets import QFileDialog
        f, _ = QFileDialog.getOpenFileName(self, "Choose a template", str(Path.home()), filt)
        if f: self._tpl_set(kind, f)

    def _tpl_set(self, kind, path):
        QSettings("ursoSOFT", "ursoDATA").setValue(f"template_{kind}", path); self.tpl[kind].setText(path)

    def _rep_all(self, on):
        for i in range(self.rep_list.count()): self.rep_list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _report_fill(self):
        if not hasattr(self, "rep_list"): return
        from ..report import plots, defaults, methods
        keep = {self.rep_list.item(i).data(Qt.UserRole): self.rep_list.item(i).checkState() for i in range(self.rep_list.count())}
        self.rep_list.clear()
        if not getattr(self, "R", None): return
        keep.update({self.pan_list.item(i).data(Qt.UserRole): self.pan_list.item(i).checkState() for i in range(self.pan_list.count())})
        self.pan_list.clear()
        for r in plots.figures(self.R):   # single figures in the report list, multi-panel figures in their own list
            lst = self.pan_list if r.get("kind") == "composite" else self.rep_list
            it = QListWidgetItem(QIcon(r["files"]["png"]), f"{r['title']}    ({r['id']})"); it.setData(Qt.UserRole, r["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(keep.get(r["id"], Qt.Checked)); lst.addItem(it)
        self.pan_list.setVisible(self.pan_list.count() > 0); self.pan_none.setVisible(self.pan_list.count() == 0)
        d = defaults(self.R)
        for k in ("title", "subtitle", "file_name"): self.rep[k].setPlaceholderText(d[k])
        try:
            from ..report import _version
            para, refs = methods.methods(self.R, _version()); self._refs = refs
            self.rep_methods.setPlainText(para + "\n\nReferences\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(refs, 1)))
        except Exception as e:
            self.rep_methods.setPlainText(f"(methods not available: {e})")

    def _rep_opts(self):
        o = {k: (w.isChecked() if isinstance(w, QCheckBox) else w.text().strip()) for k, w in self.rep.items()}
        for k, e in getattr(self, "tpl", {}).items(): o[f"template_{k}"] = e.text().strip()
        return o

    def _rep_make(self, kind, panels=False):
        if not getattr(self, "R", None): return QMessageBox.information(self, "Report", "Load a results folder first.")
        from .. import report as RP
        lst, out = (self.pan_list, self.pan_out) if panels else (self.rep_list, self.rep_out)
        ids = [lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked]
        if panels and not ids: return QMessageBox.information(self, "Multi-panel figure report", "Tick at least one multi-panel figure (make them in the Plot studio).")
        R, o, done = self.R, self._rep_opts(), {}
        tp = o.get(f"template_{kind}")
        if tp and not Path(tp).is_file():
            QMessageBox.warning(self, "Template", f"The template file is missing:\n{tp}\n\nThe report will use plain black Arial."); o[f"template_{kind}"] = ""
        if panels: fn = lambda *a, **k: RP.build_panels(*a[:2], kind=kind, options=a[2], **k)
        else: fn = {"pptx": RP.build_pptx, "docx": RP.build_docx, "pdf": RP.build_pdf}[kind]
        def job(log): done["p"] = fn(R, ids, o, log=log)
        def after():
            p = done.get("p")
            if p: out.setText(f"✓ <a href='{p}'>{Path(p).name}</a> &nbsp; ({len(ids)} figures) &nbsp;·&nbsp; <a href='folder:{Path(p).parent}'>Show in folder</a>")
        name = {"pptx": "PowerPoint", "docx": "Word", "pdf": "PDF"}[kind]
        self.bg(f"Make {name} " + ("multi-panel figure report" if panels else "report"), job, after=after)

    def _pkg_report(self, fmt):
        from ..report import session
        R, only, done = getattr(self, "R", None), not self.pkg_all.isChecked(), {}
        def job(log): done["p"] = session.build(R, fmt, log=log, only_used=only)
        def after():
            p = done.get("p")
            if p: self.pkg_out.setText(f"✓ <a href='{p}'>{Path(p).name}</a> &nbsp;·&nbsp; <a href='folder:{Path(p).parent}'>Show in folder</a>"
                                       + ("" if R else " &nbsp;(no results folder loaded: machine and packages only)"))
        self.bg(f"Package report (.{fmt})", job, after=after)

    def _rep_ris(self):
        if not getattr(self, "R", None) or not getattr(self, "_refs", None): return
        from ..report import methods
        p = self.R.report_dir() / "references.ris"; p.write_text(methods.ris(self._refs)); self._open_link(f"folder:{p.parent}")
