"""ursoDATA desktop app (PySide6 / Qt) for macOS, Windows and Linux.

Run:  ud desktop      (needs:  pip install PySide6  — bundled in the packaged apps)
Uses the ursoDATA engine directly (no web server). Native file dialogs, system / light / dark appearance.
"""
from __future__ import annotations
import json, os, shutil, subprocess, sys, threading, time
from pathlib import Path

from PySide6.QtCore import (Qt, QEvent, QPoint, QRect, QAbstractTableModel, QModelIndex, QObject, QSettings, QSize, QTimer, Signal, QUrl)
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QFont, QFontDatabase, QFontMetrics, QIcon, QKeySequence, QPalette, QPixmap, QGuiApplication)
from PySide6.QtWidgets import (
    QAbstractItemDelegate, QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QSizePolicy,
    QSpinBox, QSplitter, QStyle, QStackedWidget, QStyledItemDelegate, QTableView, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget, QStatusBar, QStyleFactory, QLayout)

import pandas as pd

from .. import metadata as M, references as R, jobs as J
from ..config import Job
from ..tools import detect_tools, TOOLS, r_has_seurat, install_info, install_tools

MAC, WIN = sys.platform == "darwin", sys.platform.startswith("win")
STATIC = Path(__file__).resolve().parents[1] / "web" / "static"
ACCENT = "#d19a66"

BACKENDS = {
    "singlecell": [("starsolo", "STARsolo"), ("kallisto", "Kallisto | bustools"), ("alevin", "Alevin-fry (simpleaf)")],
    "spatial": [],
    "bulk": [("star", "STAR (GeneCounts)"), ("hisat2", "HISAT2 + featureCounts"), ("salmon", "Salmon"), ("kallisto", "Kallisto")],
}
SOURCES = {
    "singlecell": [("cellranger", "Cell Ranger output (filtered/raw folder or .h5)"), ("starsolo", "STARsolo (Solo.out)"),
                   ("kallisto", "Kallisto | bustools (kb count output)"), ("alevin", "Alevin-fry / simpleaf (af_quant)"),
                   ("parse", "Parse Biosciences (split-pipe DGE_filtered)")],
    "spatial": [("spaceranger", "Space Ranger output (Visium / Visium HD)"), ("xenium", "10x Xenium output bundle"), ("cosmx", "CosMx flat files")],
    "bulk": [("counts", "Counts table (genes × samples)"), ("star", "STAR ReadsPerGene.out.tab"), ("salmon", "Salmon quant.sf"), ("kallisto", "Kallisto abundance.tsv")],
}
from .. import help as H


def short_path(f, keep=2):
    """'…/parent/folder' for long paths (full path goes in the tooltip)."""
    parts = Path(f).parts
    return f if len(parts) <= keep + 1 else "…/" + "/".join(parts[-keep:])

SRC_HINT = {
    "cellranger": "the Cell Ranger run folder, its outs/ folder, the filtered_feature_bc_matrix/ folder, or filtered_feature_bc_matrix.h5. Any of these works; the filtered matrix is used.",
    "starsolo": "the STARsolo output folder that contains Solo.out/.", "kallisto": "the kb count output folder (with counts_filtered/).",
    "alevin": "the simpleaf / alevin-fry output folder (with af_quant/).", "spaceranger": "the Space Ranger run folder or its outs/ folder.",
    "parse": "the split-pipe output folder (one folder per sample with DGE_filtered/, or all-sample/). Each cell keeps its Parse barcode (bc_wells and the well of each round).",
    "xenium": "the Xenium output bundle folder.", "cosmx": "the CosMx flat-file folder (exprMat + metadata files).",
    "counts": "the folder with the counts table.", "star": "the folder with ReadsPerGene.out.tab files.", "salmon": "the folder with one quant.sf per sample.",
}
STEPS = [("data", "Data & outputs", "What are you starting from, and what do you want out?", "folder"),
         ("refs", "Reference genome", "Pick the genome used for alignment and gene annotation.", "dna"),
         ("samples", "Sample info", "One row per sample. Add condition, batch and other details; everything here is attached to every cell.", "table"),
         ("options", "Options", "Spliced/unspliced layers, annotation and resources.", "sliders"),
         ("run", "Run", "Check the summary, preview the commands, then run.", "play"),
         ("plots", "Plot studio", "QC figures of a finished run. Change the look, check the preview, and save them as PNG, PDF or SVG.", "chart"),
         ("report", "Report & export", "A PowerPoint or Word report from your saved figures, with a data summary, methods and references.", "doc")]
NSTEP = 5   # numbered steps that make the data; the rest are Tools (use the results), listed under the Run button
TOOL_ICON = {"plots": "✎", "report": "⇩"}   # same glyphs as ursoUMAP / ursoTYPE
BADGE = {"Parse": "#c58af0", "VDJ": "#c58af0", "FASTQ": "#3fb950", "H5": "#e3893f", "H5AD": "#e3893f", "MTX": "#4fa3f7", "Visium": "#2fbfa5", "Xenium": "#2fbfa5", "CosMx": "#2fbfa5",
         "BCR": "#4fa3f7", "TCR": "#c58af0"}


def _clean(v):
    return "" if v is None or (isinstance(v, float) and v != v) else v


def skey(r):
    return (str(r.get("path") or r.get("fastq_dir") or r.get("fastq_1") or ""), str(r.get("fastq_prefix") or ""))


def template_kind(assay, fastq):
    return {"singlecell": ("singlecell_fastq", "singlecell_processed"), "spatial": ("spatial", "spatial"), "bulk": ("bulk", "singlecell_processed")}[assay][0 if fastq else 1]


# --------------------------------------------------------------------------------------------- appearance
def dark_palette():
    p = QPalette()
    c = lambda h: QColor(h)
    for role, col in ((QPalette.Window, "#1c1c1c"), (QPalette.WindowText, "#e6e6e6"), (QPalette.Base, "#262626"), (QPalette.AlternateBase, "#2c2c2c"),
                      (QPalette.ToolTipBase, "#2b2b2b"), (QPalette.ToolTipText, "#e6e6e6"), (QPalette.Text, "#e6e6e6"), (QPalette.Button, "#2d2d2d"),
                      (QPalette.ButtonText, "#e6e6e6"), (QPalette.BrightText, "#ffffff"), (QPalette.Highlight, "#2f5f8f"), (QPalette.HighlightedText, "#ffffff"),
                      (QPalette.Link, "#4fa3f7"), (QPalette.PlaceholderText, "#7d7d7d"), (QPalette.Mid, "#3a3a3a"), (QPalette.Dark, "#141414"), (QPalette.Light, "#3a3a3a")):
        p.setColor(role, c(col))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, c("#6b6b6b"))
    return p


def apply_appearance(app: QApplication, mode: str):
    """mode: system | light | dark. macOS/Windows: native style following the colour scheme; Linux: Fusion + palette."""
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):
        hints.setColorScheme({"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}.get(mode, Qt.ColorScheme.Unknown))
    native_ok = MAC or WIN
    if not native_ok:
        app.setStyle(QStyleFactory.create("Fusion"))
        dark = mode == "dark" or (mode == "system" and hasattr(hints, "colorScheme") and hints.colorScheme() == Qt.ColorScheme.Dark)
        app.setPalette(dark_palette() if dark else app.style().standardPalette())


def is_dark(w: QWidget) -> bool:
    return w.palette().color(QPalette.Window).lightness() < 128


# --------------------------------------------------------------------------------------------- background work
class Bridge(QObject):
    line = Signal(str)
    done = Signal(str, bool, str)      # title, ok, error
    seurat = Signal(bool, str)         # Seurat check result from a worker thread: ok, why not


def scaled(w, k, bold=None):
    """Font k times the app font; re-applied on zoom (see Main.zoom)."""
    w.setProperty("fscale", k)
    if bold is not None: w.setProperty("fbold", bold)
    f = QFont(QApplication.font()); f.setPointSizeF(QApplication.font().pointSizeF() * k)
    if bold: f.setWeight(QFont.DemiBold)
    w.setFont(f); return w


class Badge(QLabel):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        col = BADGE.get(text, "#8b8b8b")
        self.setAlignment(Qt.AlignCenter); self.setMinimumWidth(58)
        self.setStyleSheet(f"QLabel{{color:{col};border:1px solid {col};border-radius:4px;font-weight:600;padding:1px 4px;}}"); scaled(self, 0.8)


def h1(text):
    return scaled(QLabel(text), 1.75, True)


def h2(text):
    return scaled(QLabel(text), 1.2, True)


def dim(text, wrap=True):
    l = QLabel(text); l.setWordWrap(wrap); l.setTextInteractionFlags(Qt.TextSelectableByMouse)
    l.setStyleSheet("color: palette(placeholder-text);"); return l


def _indicator_images(chevron=False):
    """Check mark and radio dot as small SVG files, for the custom (bigger) checkboxes and radio buttons."""
    import tempfile
    d = Path(tempfile.gettempdir()) / "ursodata_ui"; d.mkdir(exist_ok=True)
    chk, dot = d / "check.svg", d / "dot.svg"
    if chevron:
        cv = d / "chevron.svg"
        if not cv.exists():
            cv.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M4 6l4 4 4-4" fill="none" stroke="#9a9a9a" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')
        up = d / "chevron_up.svg"
        if not up.exists():
            up.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M4 10l4-4 4 4" fill="none" stroke="#9a9a9a" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')
        return cv.as_posix()
    if not chk.exists():
        chk.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="#1e1e1e" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    if not dot.exists():
        dot.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="4.5" fill="{ACCENT}"/></svg>')
    return chk.as_posix(), dot.as_posix()


class FormLayout(QFormLayout):
    """Label | field form that looks the same on every OS: left-aligned labels, fields that fill the width.
    (macOS's default centres the form, right-aligns labels and keeps fields narrow.)"""
    def __init__(self, *a):
        super().__init__(*a)
        self.setLabelAlignment(Qt.AlignLeft | Qt.AlignTop); self.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow); self.setRowWrapPolicy(QFormLayout.DontWrapRows)
        self.setHorizontalSpacing(18); self.setVerticalSpacing(10)


class FlowLayout(QLayout):
    """Lays widgets left to right and wraps to the next line, like the web UI's flowchart."""
    def __init__(self, parent=None, spacing=6):
        super().__init__(parent); self._items = []; self.setSpacing(spacing); self.setContentsMargins(0, 0, 0, 0)
    def addItem(self, it): self._items.append(it)
    def count(self): return len(self._items)
    def itemAt(self, i): return self._items[i] if 0 <= i < len(self._items) else None
    def takeAt(self, i): return self._items.pop(i) if 0 <= i < len(self._items) else None
    def expandingDirections(self): return Qt.Orientations(0)
    def hasHeightForWidth(self): return True
    def heightForWidth(self, w): return self._do(QRect(0, 0, w, 0), True)
    def setGeometry(self, r): super().setGeometry(r); self._do(r, False)
    def sizeHint(self): return self.minimumSize()
    def minimumSize(self):
        sz = QSize()
        for it in self._items: sz = sz.expandedTo(it.minimumSize())
        return sz
    def _do(self, r, test):
        x, y, line = r.x(), r.y(), 0; sp = self.spacing()
        for it in self._items:
            h = it.sizeHint()
            if x + h.width() > r.right() and line > 0: x, y, line = r.x(), y + line + sp, 0
            if not test: it.setGeometry(QRect(QPoint(x, y), h))
            x += h.width() + sp; line = max(line, h.height())
        return y + line - r.y()


class AboutStep(QFrame):
    """'About this step' box, like ursoUMAP: input -> this step -> output, then why / what it does / what to check."""
    _all = []
    def __init__(self, key, settings):
        super().__init__(); self.setObjectName("about"); self.settings = settings; a = H.ABOUT[key]
        v = QVBoxLayout(self); v.setContentsMargins(18, 10, 18, 14); v.setSpacing(8)
        self.head = QToolButton(); self.head.setObjectName("abouthead"); self.head.setCursor(Qt.PointingHandCursor)
        self.head.setToolButtonStyle(Qt.ToolButtonTextOnly); scaled(self.head, 1.05, True); v.addWidget(self.head)
        self.body = QWidget(); bh = QHBoxLayout(self.body); bh.setContentsMargins(0, 0, 0, 0); bh.setSpacing(18); v.addWidget(self.body)
        fl = QHBoxLayout(); fl.setSpacing(6)
        self.inp_sub = QLabel(); self.out_sub = QLabel()
        for i, (cls, title, sub) in enumerate((("abox", a["inp"], self.inp_sub), ("astep", f"{a['icon']}  {a['step']}", None), ("abox", a["out"], self.out_sub))):
            f = QFrame(); f.setObjectName(cls); f.setFixedSize(132, 128); fv = QVBoxLayout(f); fv.setContentsMargins(8, 8, 8, 8); fv.setSpacing(6)
            fv.addStretch(1)
            t = QLabel(title); t.setWordWrap(True); t.setAlignment(Qt.AlignCenter); scaled(t, 1.0, True); fv.addWidget(t)
            if sub is not None:
                sub.setObjectName("aboutsub"); sub.setWordWrap(True); sub.setAlignment(Qt.AlignCenter); scaled(sub, 0.85, True); fv.addWidget(sub)
            fv.addStretch(1); fl.addWidget(f)
            if i < 2:
                ar = QLabel("→"); ar.setObjectName("farrow"); scaled(ar, 1.3); fl.addWidget(ar)
        bh.addLayout(fl)
        tv = QVBoxLayout(); tv.setSpacing(6)
        for lbl, key2 in (("Why", "why"), ("What it does", "does"), ("What to check", "check")):
            l = QLabel(f'<span style="color:{ACCENT};font-weight:700">{lbl}</span>&nbsp;&nbsp;{a[key2]}'); l.setTextFormat(Qt.RichText); l.setWordWrap(True); tv.addWidget(l)
        self.more = dim(a["more"]); self.more.setVisible(False); scaled(self.more, 0.92)
        self.more_btn = QLabel('<a href="#" style="color:gray">More detail</a>'); self.more_btn.setTextFormat(Qt.RichText); scaled(self.more_btn, 0.85)
        self.more_btn.linkActivated.connect(self._toggle_more); tv.addWidget(self.more_btn); tv.addWidget(self.more); tv.addStretch(1)
        bh.addLayout(tv, 1)
        AboutStep._all.append(self)
        self.head.clicked.connect(self._flip)
        self.set_open(str(settings.value("about_open", "true")).lower() != "false")

    def _flip(self):
        on = self.body.isHidden()
        for x in AboutStep._all: x.set_open(on, x is self)

    def set_open(self, on, save=False):
        self.body.setVisible(on); self.head.setText(("▾" if on else "▸") + "  About this step")
        if save: self.settings.setValue("about_open", "true" if on else "false")

    def _toggle_more(self, *_):
        on = not self.more.isVisible(); self.more.setVisible(on)
        self.more_btn.setText(f'<a href="#" style="color:gray">{"Less detail" if on else "More detail"}</a>')

    def set_io(self, inp, out):
        self.inp_sub.setText(inp); self.inp_sub.setVisible(bool(inp)); self.out_sub.setText(out); self.out_sub.setVisible(bool(out))


class FlowChart(QWidget):
    """Input → QC → Quantify → Metadata → Annotate → Process → Outputs, same as the web UI."""
    def __init__(self):
        super().__init__(); self.fl = FlowLayout(self, 6); self._sig = None
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
    def node(self, cap, text, kind=""):
        f = QFrame(); f.setObjectName("fnode" + kind); v = QVBoxLayout(f); v.setContentsMargins(12, 8, 12, 8); v.setSpacing(1)
        c = QLabel(cap.upper()); c.setObjectName("fcap"); scaled(c, 0.75); v.addWidget(c)
        t = QLabel(text); scaled(t, 1.0, True); v.addWidget(t); return f
    def set_nodes(self, nodes, outs):
        sig = (tuple(nodes), tuple(outs))
        if sig == self._sig: return
        self._sig = sig
        while self.fl.count():
            it = self.fl.takeAt(0)
            w = it.widget()
            if w: w.hide(); w.setParent(None); w.deleteLater()
        for cap, text, io in nodes:
            self.fl.addWidget(self.node(cap, text, "io" if io else ""))
            a = QLabel("→"); a.setObjectName("farrow"); scaled(a, 1.3); a.setAlignment(Qt.AlignCenter); a.setMinimumHeight(40); self.fl.addWidget(a)
        ow = QWidget(); ov = QVBoxLayout(ow); ov.setContentsMargins(0, 0, 0, 0); ov.setSpacing(6)
        for o in outs or ["none selected"]: ov.addWidget(self.node("Output", o, "out" if outs else ""))
        self.fl.addWidget(ow); self.updateGeometry()


def with_hint(w, key_or_text):
    """The option widget (or layout) with a one-line grey explanation under it."""
    text = H.OPTIONS.get(key_or_text, key_or_text)
    box = QWidget(); v = QVBoxLayout(box); v.setContentsMargins(0, 0, 0, 4); v.setSpacing(2)
    if isinstance(w, QWidget): v.addWidget(w)
    else: v.addLayout(w)
    t = dim(text); scaled(t, 1.0); t.setObjectName("hint"); v.addWidget(t); box.inner = w; return box


def card(title=None, desc=None):
    box = QFrame(); box.setObjectName("card")
    v = QVBoxLayout(box); v.setContentsMargins(20, 16, 20, 18); v.setSpacing(8)
    if title: v.addWidget(h2(title))
    if desc: v.addWidget(dim(desc))
    return box, v


def path_row(placeholder="", folder=True, parent=None, caption="Choose"):
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
    e = QLineEdit(); e.setPlaceholderText(placeholder); h.addWidget(e, 1)
    b = QPushButton("Choose…"); h.addWidget(b)

    def pick():
        start = e.text() or str(Path.home())
        p = QFileDialog.getExistingDirectory(parent, caption, start) if folder else QFileDialog.getOpenFileName(parent, caption, start)[0]
        if p: e.setText(p)
    b.clicked.connect(pick)
    return w, e


# --------------------------------------------------------------------------------------------- sample sheet model
class SheetModel(QAbstractTableModel):
    changed = Signal()

    def __init__(self):
        super().__init__(); self.cols, self.rows, self.spec = [], [], {}; self.err, self.warn = {}, {}; self.cell = {}

    def set_data(self, cols, rows, spec=None):
        self.beginResetModel(); self.cols = list(cols); self.rows = [dict(r) for r in rows]
        if spec is not None: self.spec = spec
        self.endResetModel(); self.changed.emit()

    def rowCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.rows)
    def columnCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.cols)

    def data(self, ix, role=Qt.DisplayRole):
        if not ix.isValid(): return None
        r, c = self.rows[ix.row()], self.cols[ix.column()]
        if role in (Qt.DisplayRole, Qt.EditRole): return str(_clean(r.get(c, "")))
        if role == Qt.BackgroundRole:
            lvl = getattr(self, "cell", {}).get((ix.row(), c))   # only the cell that has the problem is tinted
            if lvl == "error": return QColor(220, 70, 70, 60)
            if lvl == "warning": return QColor(220, 170, 40, 50)
        if role == Qt.ToolTipRole:
            m = self.err.get(ix.row()) or self.warn.get(ix.row())
            return "\n".join(m) if m else self.spec.get(c, {}).get("desc") or None
        return None

    def headerData(self, s, o, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            if o == Qt.Horizontal: return self.cols[s] + (" *" if self.spec.get(self.cols[s], {}).get("required") else "")
            return str(s + 1)
        if role == Qt.ToolTipRole and o == Qt.Horizontal: return self.spec.get(self.cols[s], {}).get("desc") or None
        return None

    def flags(self, ix): return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable

    def setData(self, ix, v, role=Qt.EditRole):
        if role != Qt.EditRole: return False
        self.rows[ix.row()][self.cols[ix.column()]] = v; self.dataChanged.emit(ix, ix); self.changed.emit(); return True

    def mark(self, issues):
        self.err, self.warn, self.cell = {}, {}, {}
        for x in issues:
            if x["row"] is None: continue
            k = (x["row"], x["column"])
            if self.cell.get(k) != "error": self.cell[k] = x["level"]
            (self.err if x["level"] == "error" else self.warn).setdefault(x["row"], []).append(f"{x['column']}: {x['message']}")
        if self.rows: self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, len(self.cols) - 1))

    def add_row(self, at=None):
        r = {c: self.spec.get(c, {}).get("default", "") for c in self.cols}
        if "sample_id" in r: r["sample_id"] = f"sample{len(self.rows) + 1}"
        at = len(self.rows) if at is None else at
        self.beginInsertRows(QModelIndex(), at, at); self.rows.insert(at, r); self.endInsertRows(); self.changed.emit()

    def remove_rows(self, rows):
        for i in sorted(set(rows), reverse=True):
            self.beginRemoveRows(QModelIndex(), i, i); self.rows.pop(i); self.endRemoveRows()
        self.changed.emit()

    def add_col(self, name):
        if name and name not in self.cols:
            self.set_data(self.cols + [name], [dict(r, **{name: ""}) for r in self.rows])


class NavDelegate(QStyledItemDelegate):
    """Sidebar step: a round number (filled with the accent colour for the current step), a bold title and a grey subtitle."""
    def paint(self, p, opt, ix):
        from PySide6.QtGui import QPainter, QPen, QBrush
        p.save(); p.setRenderHint(QPainter.Antialiasing)
        r = opt.rect.adjusted(2, 2, -2, -2); sel = bool(opt.state & QStyle.State_Selected); hov = bool(opt.state & QStyle.State_MouseOver)
        if sel or hov:
            p.setPen(Qt.NoPen); p.setBrush(QColor(128, 128, 128, 46 if sel else 22)); p.drawRoundedRect(r, 9, 9)
        f = QFont(opt.font); fm = QFontMetrics(f); d = int(fm.height() * 1.45); x = r.left() + 10; cy = r.center().y()
        circ = QRect(x, cy - d // 2, d, d); text = opt.palette.color(QPalette.Text); grey = QColor(text); grey.setAlpha(150)
        if sel:
            p.setPen(Qt.NoPen); p.setBrush(QColor(ACCENT)); p.drawEllipse(circ); p.setPen(QColor("white"))
        else:
            p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(128, 128, 128, 150), 1.4)); p.drawEllipse(circ); p.setPen(grey)
        nf = QFont(f); nf.setWeight(QFont.DemiBold); nf.setPointSizeF(f.pointSizeF() * 0.85); p.setFont(nf)
        p.drawText(circ, Qt.AlignCenter, ix.data(Qt.UserRole + 3) or str(ix.row() + 1))
        tx = circ.right() + 12; tw = r.right() - tx - 6
        tf = QFont(f); tf.setWeight(QFont.DemiBold); sf = QFont(f); sf.setPointSizeF(f.pointSizeF() * 0.86)
        th, sh = QFontMetrics(tf).height(), QFontMetrics(sf).height(); top = cy - (th + sh + 2) // 2
        p.setFont(tf); p.setPen(text); p.drawText(QRect(tx, top, tw, th), Qt.AlignLeft | Qt.AlignVCenter, QFontMetrics(tf).elidedText(ix.data(Qt.UserRole + 1) or "", Qt.ElideRight, tw))
        p.setFont(sf); p.setPen(grey); p.drawText(QRect(tx, top + th + 2, tw, sh), Qt.AlignLeft | Qt.AlignVCenter, QFontMetrics(sf).elidedText(ix.data(Qt.UserRole + 2) or "", Qt.ElideRight, tw))
        p.restore()


class ChoiceDelegate(QStyledItemDelegate):
    def __init__(self, model, parent=None):
        super().__init__(parent); self.m = model

    def createEditor(self, parent, opt, ix):
        ch = self.m.spec.get(self.m.cols[ix.column()], {}).get("choices")
        if ch:
            cb = QComboBox(parent); cb.setEditable(True); cb.addItems([str(x) for x in ch]); return cb
        return super().createEditor(parent, opt, ix)

    def setEditorData(self, ed, ix):
        if isinstance(ed, QComboBox): ed.setCurrentText(ix.data(Qt.EditRole) or "")
        else: super().setEditorData(ed, ix)

    def setModelData(self, ed, model, ix):
        if isinstance(ed, QComboBox): model.setData(ix, ed.currentText())
        else: super().setModelData(ed, model, ix)


class SheetView(QTableView):
    """Excel-like: type to edit, Enter moves down, Cmd/Ctrl+V pastes a block from Excel, Cmd/Ctrl+D fills down, Delete clears."""
    def __init__(self, model):
        super().__init__(); self.m = model; self.setModel(model); self.setItemDelegate(ChoiceDelegate(model, self))
        self.setAlternatingRowColors(True); self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed | QAbstractItemView.AnyKeyPressed)
        self.horizontalHeader().setDefaultSectionSize(150); self.horizontalHeader().setStretchLastSection(True)
        self.verticalHeader().setDefaultSectionSize(30)
        self.setContextMenuPolicy(Qt.CustomContextMenu); self.customContextMenuRequested.connect(self._menu)
        model.changed.connect(self._hide_unused); model.modelReset.connect(self._hide_unused)

    def _hide_unused(self):
        """vdj_bcr / vdj_tcr columns only when a BCR / TCR folder is attached."""
        for j, c in enumerate(self.m.cols):
            self.setColumnHidden(j, c.startswith("vdj_") and not any(str(r.get(c) or "").strip() for r in self.m.rows))

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.Paste): return self.paste()
        if e.matches(QKeySequence.Copy): return self.copy()
        if e.key() == Qt.Key_D and e.modifiers() & (Qt.ControlModifier | Qt.MetaModifier): return self.fill_down()
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.state() != QAbstractItemView.EditingState:
            for ix in self.selectedIndexes(): self.m.setData(ix, "")
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.state() != QAbstractItemView.EditingState:
            ix = self.currentIndex()
            if ix.isValid() and ix.row() + 1 < self.m.rowCount(): self.setCurrentIndex(self.m.index(ix.row() + 1, ix.column()))
            return
        super().keyPressEvent(e)

    def moveCursor(self, action, mods):
        """Tab / Shift+Tab move down / up the column (like Enter), wrapping to the next / previous column."""
        ix = self.currentIndex()
        if ix.isValid() and action in (QAbstractItemView.MoveNext, QAbstractItemView.MovePrevious):
            r, c, n, nc = ix.row(), ix.column(), self.m.rowCount(), self.m.columnCount()
            if action == QAbstractItemView.MoveNext:
                r, c = (r + 1, c) if r + 1 < n else (0, (c + 1) % nc)
            else:
                r, c = (r - 1, c) if r > 0 else (n - 1, (c - 1) % nc)
            return self.m.index(r, c)
        return super().moveCursor(action, mods)

    def closeEditor(self, ed, hint):
        super().closeEditor(ed, hint)
        if hint == QAbstractItemDelegate.SubmitModelCache:   # Enter after typing: go to the cell below
            ix = self.currentIndex()
            if ix.isValid() and ix.row() + 1 < self.m.rowCount(): self.setCurrentIndex(self.m.index(ix.row() + 1, ix.column()))

    def paste(self):
        txt = QGuiApplication.clipboard().text()
        if not txt: return
        ix = self.currentIndex(); r0, c0 = (ix.row(), ix.column()) if ix.isValid() else (0, 0)
        for dr, line in enumerate(txt.replace("\r", "").rstrip("\n").split("\n")):
            while r0 + dr >= self.m.rowCount(): self.m.add_row()
            for dc, v in enumerate(line.split("\t")):
                if c0 + dc < self.m.columnCount(): self.m.rows[r0 + dr][self.m.cols[c0 + dc]] = v.strip()
        self.m.set_data(self.m.cols, self.m.rows)

    def copy(self):
        ix = sorted(self.selectedIndexes(), key=lambda i: (i.row(), i.column()))
        if not ix: return
        rows = {}
        for i in ix: rows.setdefault(i.row(), []).append(i.data() or "")
        QGuiApplication.clipboard().setText("\n".join("\t".join(v) for v in rows.values()))

    def fill_down(self):
        ix = self.selectedIndexes()
        if not ix: return
        cols = {}
        for i in ix: cols.setdefault(i.column(), []).append(i.row())
        for c, rs in cols.items():
            rs = sorted(rs); src = rs[0] - 1 if len(rs) == 1 and rs[0] > 0 else rs[0]
            v = self.m.rows[src].get(self.m.cols[c], "")
            for r in rs: self.m.setData(self.m.index(r, c), v)

    def _menu(self, pos):
        ix = self.indexAt(pos); m = QMenu(self)
        m.addAction("Fill down", self.fill_down)
        if ix.isValid():
            m.addAction("Fill whole column with this value", lambda: [self.m.setData(self.m.index(r, ix.column()), ix.data()) for r in range(self.m.rowCount())])
        m.addSeparator()
        m.addAction("Insert row", lambda: self.m.add_row(ix.row() + 1 if ix.isValid() else None))
        m.addAction("Delete selected rows", lambda: self.m.remove_rows([i.row() for i in self.selectedIndexes()]))
        m.addSeparator()
        m.addAction("Add column…", self.add_column)
        if ix.isValid():
            m.addAction("Rename column…", lambda: self.rename_column(ix.column()))
            m.addAction("Delete column", lambda: self.delete_column(ix.column()))
        m.exec(self.viewport().mapToGlobal(pos))

    def add_column(self):
        n, ok = QInputDialog.getText(self, "Add column", "Column name (e.g. donor, age, treatment)")
        if ok and n.strip(): self.m.add_col(n.strip())

    def rename_column(self, c):
        old = self.m.cols[c]; n, ok = QInputDialog.getText(self, "Rename column", "New name", text=old)
        if ok and n.strip() and n not in self.m.cols:
            cols = list(self.m.cols); cols[c] = n.strip()
            self.m.set_data(cols, [{(n.strip() if k == old else k): v for k, v in r.items()} for r in self.m.rows])

    def delete_selected_rows(self):
        rs = {i.row() for i in self.selectedIndexes()} or ({self.currentIndex().row()} if self.currentIndex().isValid() else set())
        if not rs and self.m.rows: rs = {len(self.m.rows) - 1}
        if rs: self.m.remove_rows(list(rs))

    def delete_selected_columns(self):
        cs = sorted({i.column() for i in self.selectedIndexes()} or ({self.currentIndex().column()} if self.currentIndex().isValid() else set()))
        if not cs:
            QMessageBox.information(self, "Delete column", "Click a cell or a column header first, then − Column."); return
        names = [self.m.cols[c] for c in cs]
        req = [n for n in names if self.m.spec.get(n, {}).get("required")]
        msg = f"Delete column{'s' if len(names) > 1 else ''} {', '.join(names)}?" + (f"\n\n{', '.join(req)} {'is' if len(req) == 1 else 'are'} required." if req else "")
        if QMessageBox.question(self, "Delete column", msg) != QMessageBox.Yes: return
        self.m.set_data([x for x in self.m.cols if x not in names], [{k: v for k, v in r.items() if k not in names} for r in self.m.rows])

    def delete_column(self, c):
        n = self.m.cols[c]
        if self.m.spec.get(n, {}).get("required") and QMessageBox.question(self, "Delete column", f"'{n}' is required. Delete anyway?") != QMessageBox.Yes:
            return
        self.m.set_data([x for x in self.m.cols if x != n], [{k: v for k, v in r.items() if k != n} for r in self.m.rows])


# --------------------------------------------------------------------------------------------- main window
class DropZone(QFrame):
    """Tall dashed drop area with a drawn folder icon; clicking it opens the folder chooser."""
    def __init__(self, on_click):
        super().__init__(); self._on_click = on_click; self._on = False; self._hover = False
        self.setObjectName("dropzone"); self.setMinimumHeight(190); self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Drop folders or FASTQ / output files anywhere in the window, or click here to choose folders.")
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 18, 16, 18); lay.setSpacing(6)
        self.icon = QLabel(); self.icon.setAlignment(Qt.AlignCenter); self.icon.setFixedHeight(76)
        self.title = QLabel("Drag folders or files here"); self.title.setAlignment(Qt.AlignCenter)
        f = self.title.font(); f.setPointSizeF(f.pointSizeF() * 1.25); f.setBold(True); self.title.setFont(f)
        self.sub = QLabel("or click to choose · drop anywhere in the window · a dropped file adds its folder with only that sample ticked")
        self.sub.setAlignment(Qt.AlignCenter); self.sub.setWordWrap(True)
        for w in (self.icon, self.title, self.sub): w.setAttribute(Qt.WA_TransparentForMouseEvents); w.setStyleSheet("border: none; background: transparent;")
        lay.addStretch(1); lay.addWidget(self.icon); lay.addWidget(self.title); lay.addWidget(self.sub); lay.addStretch(1)
        self.set_active(False)

    def _pixmap(self, color):
        from PySide6.QtGui import QPainter, QPen, QPainterPath
        dpr = self.devicePixelRatioF() or 1.0; W, H = 84, 70
        pm = QPixmap(int(W * dpr), int(H * dpr)); pm.setDevicePixelRatio(dpr); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); c = QColor(color)
        fill = QColor(c); fill.setAlpha(40); p.setPen(QPen(c, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(fill)
        path = QPainterPath(); path.moveTo(6, 16); path.lineTo(6, 62); path.lineTo(78, 62); path.lineTo(78, 22); path.lineTo(40, 22)
        path.lineTo(33, 12); path.lineTo(10, 12); path.quadTo(6, 12, 6, 16); p.drawPath(path)
        p.setBrush(Qt.NoBrush); p.drawLine(42, 30, 42, 52); p.drawLine(33, 44, 42, 53); p.drawLine(51, 44, 42, 53)
        p.end(); return pm

    def set_active(self, on):
        self._on = on; hot = on or self._hover
        col = ACCENT
        a = QColor(ACCENT); bg = f"background: rgba({a.red()},{a.green()},{a.blue()},0.14);" if on else ("background: rgba(127,127,127,0.06);" if self._hover else "background: transparent;")
        self.setStyleSheet(f"QFrame#dropzone {{ border: 2px dashed {ACCENT if hot else 'palette(mid)'}; border-radius: 12px; {bg} }}")
        self.icon.setPixmap(self._pixmap(col))
        self.title.setStyleSheet(f"border: none; background: transparent; color: {ACCENT if hot else 'palette(text)'};")
        self.sub.setStyleSheet("border: none; background: transparent; color: gray;")
        self.title.setText("Drop to add" if on else "Drag folders or files here")

    def enterEvent(self, e): self._hover = True; self.set_active(self._on); super().enterEvent(e)
    def leaveEvent(self, e): self._hover = False; self.set_active(self._on); super().leaveEvent(e)
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()): self._on_click()
        super().mouseReleaseEvent(e)


from .studio import StudioMixin


class Main(StudioMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ursoDATA"); self.resize(1360, 900); self.setMinimumSize(1060, 700); self.setAcceptDrops(True)
        self.settings = QSettings("ursoSOFT", "ursoDATA")
        self.bridge = Bridge(); self.bridge.line.connect(self.log); self.bridge.done.connect(self._task_done)
        self.bridge.seurat.connect(self._seurat_checked)
        self.kind = "singlecell_fastq"; self.job_rec = None; self.seen = 0; self.issues = []; self.tasks = {}
        self.folders, self.scanned, self.src_of, self.type_of, self.vdj = [], [], {}, {}, []
        self.pick, self.refs, self.mix_busy = [], [], False
        self.tools, self.seurat = detect_tools(), False
        self.model = SheetModel(); self.model.changed.connect(self.validate_soon)
        self.vtimer = QTimer(self, singleShot=True, interval=350); self.vtimer.timeout.connect(self.validate)
        self._build()
        self.refresh_mode(); self.load_template(); self.refresh_refs(first=True); self.go("data")
        self._wire_flow()
        threading.Thread(target=self._check_seurat, daemon=True).start()
        self.refresh_tools()

    # ------------------------------------------------------------ chrome
    def _build(self):
        self._style()
        root = QWidget(); hl = QHBoxLayout(root); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(0)
        # sidebar
        side = QFrame(); side.setObjectName("side"); side.setMinimumWidth(220); self.side = side
        sv = QVBoxLayout(side); sv.setContentsMargins(14, 16, 14, 12); sv.setSpacing(10)
        br = QHBoxLayout(); logo = QLabel(); pm = QPixmap(str(STATIC / "logo.png"))
        if not pm.isNull(): logo.setPixmap(pm.scaled(34, 34, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        br.addWidget(logo); t = QLabel("<b>urso</b><b style='color:%s'>DATA</b><br><span style='color:gray'>FASTQ / pipeline output<br>→ .rds + .h5ad</span>" % ACCENT)
        scaled(t, 1.15); br.addWidget(t, 1); sv.addLayout(br)
        self.nav = QListWidget(); self.nav.setObjectName("nav"); self.nav.setIconSize(QSize(20, 20)); self.nav.setFocusPolicy(Qt.NoFocus)
        for i, (k, title, _, ic) in enumerate(STEPS[:NSTEP]):
            it = QListWidgetItem(f"{i + 1}   {title}"); it.setData(Qt.UserRole, k); it.setData(Qt.UserRole + 1, title); self.nav.addItem(it)
        self.nav.setItemDelegate(NavDelegate(self.nav)); self.nav.setMouseTracking(True)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.currentRowChanged.connect(lambda r: self.go(STEPS[r][0]) if r >= 0 else None)
        sg = QLabel("STEPS"); sg.setStyleSheet("color:gray;font-weight:600;letter-spacing:1px"); scaled(sg, 0.8); sv.addWidget(sg)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sv.addWidget(self.nav)
        self.run_side = QPushButton("▶  Run"); self.run_side.setObjectName("primary"); self.run_side.setMinimumHeight(36); self.run_side.clicked.connect(lambda: self.run_job(False))
        sv.addWidget(self.run_side)
        dry = QPushButton("Preview (dry run)"); dry.setToolTip("Show every command without running anything"); dry.clicked.connect(lambda: self.run_job(True)); sv.addWidget(dry)
        # Tools: use the results of a run (not numbered), like ursoUMAP / ursoTYPE
        sv.addSpacing(8); tg = QLabel("TOOLS"); tg.setStyleSheet("color:gray;font-weight:600;letter-spacing:1px"); scaled(tg, 0.8); sv.addWidget(tg)
        self.nav_tools = QListWidget(); self.nav_tools.setObjectName("nav"); self.nav_tools.setFocusPolicy(Qt.NoFocus)
        for k, title, _, ic in STEPS[NSTEP:]:
            it = QListWidgetItem(title); it.setData(Qt.UserRole, k); it.setData(Qt.UserRole + 1, title); it.setData(Qt.UserRole + 3, TOOL_ICON.get(k, "•")); self.nav_tools.addItem(it)
        self.nav_tools.setItemDelegate(NavDelegate(self.nav_tools)); self.nav_tools.setMouseTracking(True)
        self.nav_tools.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.nav_tools.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_tools.currentRowChanged.connect(lambda r: self.go(STEPS[NSTEP + r][0]) if r >= 0 else None); sv.addWidget(self.nav_tools)
        sv.addSpacing(6)
        sv.addWidget(self._segmented([("A", "small"), ("A", "normal"), ("A", "large")], self._text_size_key(), self.set_text_size, "size"))
        sv.addWidget(self._segmented([("☀  Light", "light"), ("Auto", "system"), ("☾  Dark", "dark")],
                                     self.settings.value("appearance", "dark"), self.set_appearance, "theme"))
        sv.addSpacing(4)
        mv = QVBoxLayout(); mv.setSpacing(6)
        tl = QLabel("PACKAGES IN THIS MACHINE"); tl.setStyleSheet("color:gray;font-weight:600;letter-spacing:1px"); scaled(tl, 0.8); mv.addWidget(tl)
        tdesc = dim("Software ursoDATA uses. Green = installed and ready. Red = not installed; you only need it for the "
                    "option it belongs to. Hover a name to see which step uses it."); scaled(tdesc, 0.85); mv.addWidget(tdesc)
        self.tool_box = QVBoxLayout(); self.tool_box.setSpacing(2); mv.addLayout(self.tool_box)
        self.inst_all = QPushButton("Install all missing"); self.inst_all.clicked.connect(lambda: self.install(self._missing())); mv.addWidget(self.inst_all)
        self.inst_why = dim(""); mv.addWidget(self.inst_why)
        sv.addLayout(mv); sv.addStretch(1)
        cr = QLabel("© 2026 J. Ursus (@ursomics)"); cr.setStyleSheet("color:gray"); scaled(cr, 0.85); sv.addSpacing(8); sv.addWidget(cr)
        # the whole sidebar scrolls when the text is zoomed far in, so nothing is ever squeezed or clipped
        ssc = QScrollArea(); ssc.setWidgetResizable(True); ssc.setFrameShape(QFrame.NoFrame); ssc.setObjectName("side")
        ssc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); side.setObjectName("sidein"); ssc.setWidget(side); self.side_scroll = ssc
        self.split = QSplitter(Qt.Horizontal); self.split.setChildrenCollapsible(False); self.split.setHandleWidth(5)
        self.split.setStyleSheet("QSplitter::handle { background: transparent; border-right: 1px solid rgba(128,128,128,0.35); }"
                                 " QSplitter::handle:hover { border-right: 2px solid %s; }" % ACCENT)
        self.split.addWidget(ssc); hl.addWidget(self.split)
        # run log (shown on the Run page) and sample-sheet problems (shown under the sheet); created before the pages
        self.out = QPlainTextEdit(readOnly=True); self.out.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont)); self.out.setMaximumBlockCount(20000)
        self.out.setMinimumHeight(180); self.out.setPlaceholderText("The run log appears here.")
        self.problems = QListWidget(); self.problems.setMaximumHeight(130); self.problems.setVisible(False)
        self.problems.itemDoubleClicked.connect(self._jump_problem)
        # pages
        self.stack = QStackedWidget(); self.split.addWidget(self.stack); self.split.setStretchFactor(1, 1)
        sw = int(self.settings.value("side_width", 0) or 0)
        self._side_w0 = sw or 310; self._split_done = False
        self.split.splitterMoved.connect(lambda *_: self.settings.setValue("side_width", self.split.sizes()[0]))
        self.pages = {}; self.abouts = {k: AboutStep(k, self.settings) for k, *_ in STEPS}
        for k, title, sub, _ in STEPS:
            self.pages[k] = getattr(self, f"_page_{k}")(title, sub); self.stack.addWidget(self.pages[k])
            body = getattr(self.pages[k], "body", None)
            if body is not None and self.abouts[k].parent() is None: body.insertWidget(2, self.abouts[k])
        self.update_flow()
        self.setCentralWidget(root)
        self.status = QStatusBar(); self.setStatusBar(self.status)
        self._menus()

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_split_done", True):
            self._split_done = True
            for ms in (0, 250):
                QTimer.singleShot(ms, self._init_split)

    def _init_split(self):
        tot = sum(self.split.sizes()) or self.split.width()
        left = max(self._side_w0, self.side_scroll.minimumWidth())
        self.split.setSizes([left, max(300, tot - left)])

    def _style(self):
        pt = QApplication.font().pointSizeF(); rh = max(int(28 * max(1.0, pt / 13.0)), int(pt * 1.9) + 16)
        ind = max(26, int(pt * 1.9)); rad = ind // 2 + 1; gap = max(8, ind // 2); chk, dot = _indicator_images()
        ch = int(pt * 2.4); sh = int(pt * 1.7); spx = max(8, int(pt * 0.6)); py = max(4, int(pt * 0.35)); px = max(10, int(pt * 0.8)); chev = _indicator_images(chevron=True); chev_up = chev.replace("chevron.svg", "chevron_up.svg")
        self.setStyleSheet(f"""
            #side {{ border-right: 1px solid palette(mid); }}
            #nav {{ border: none; background: transparent; outline: 0; }}
            #nav::item {{ border-radius: 8px; padding: 4px 8px; margin: 1px 0; }}
            #nav::item:selected {{ background: transparent; }}
            #card {{ border: 1px solid palette(mid); border-radius: 10px; }}
            QTreeWidget::item {{ min-height: {rh}px; }} QListWidget#folders::item {{ min-height: {rh}px; padding: 4px 8px; }} QListWidget#folders {{ border: 1px solid palette(mid); border-radius: 6px; }} QTreeWidget {{ border: 1px solid palette(mid); border-radius: 6px; }}
            QPushButton#primary {{ background: {ACCENT}; color: #1e1e1e; border: none; border-radius: 6px; padding: 6px 16px; font-weight: 600; }}
            QPushButton#primary:hover {{ background: #e0ad7c; }}
            QPushButton#primary:disabled {{ background: #6b5a48; color: #333; }}
            QFrame#about {{ border: 1px solid palette(mid); border-left: 4px solid {ACCENT}; border-radius: 10px; background: palette(base); }}
            QToolButton#abouthead {{ border: none; background: transparent; padding: 2px 0; }}
            QFrame#abox {{ border: 1px solid palette(mid); border-radius: 8px; background: palette(window); }}
            QFrame#astep {{ border: none; border-radius: 8px; background: {ACCENT}; }} QFrame#astep QLabel {{ color: white; }}
            QLabel#aboutsub {{ color: {ACCENT}; }}
            #fnode, #fnodeio, #fnodeout {{ border: 1px solid palette(mid); border-radius: 10px; background: palette(base); }}
            #fnodeio {{ background: palette(alternate-base); }} #fnodeout {{ border: 1px solid {ACCENT}; }}
            QLabel#fcap {{ color: gray; letter-spacing: 1px; }} QLabel#farrow {{ color: gray; padding: 0 4px; }}
            QCheckBox, QRadioButton {{ spacing: {gap}px; }} QRadioButton {{ margin-right: {gap * 2}px; }}
            QCheckBox::indicator, QAbstractItemView::indicator {{ width: {ind}px; height: {ind}px; border: 2px solid #8a8a8a; border-radius: 5px; background: palette(base); }}
            QRadioButton::indicator {{ width: {ind}px; height: {ind}px; border: 2px solid #8a8a8a; border-radius: {rad}px; background: palette(base); }}
            QCheckBox::indicator:hover, QRadioButton::indicator:hover, QAbstractItemView::indicator:hover {{ border-color: {ACCENT}; }}
            QCheckBox::indicator:checked, QAbstractItemView::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url({chk}); }}
            QRadioButton::indicator:checked {{ border-color: {ACCENT}; image: url({dot}); }}
            QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ border-color: #555; background: transparent; }}
            QPushButton {{ min-height: {ch}px; padding: 0 {px}px; border: 1px solid palette(mid); border-radius: 7px; background: palette(button); }}
            QPushButton:hover {{ border-color: {ACCENT}; }} QPushButton:pressed {{ background: palette(mid); }}
            QPushButton:disabled {{ color: gray; }}
            QPushButton#small {{ min-height: {sh}px; max-height: {sh}px; padding: 0 {spx}px; border-radius: 5px; }}
            QLineEdit, QComboBox {{ min-height: {ch}px; padding: 0 {px}px; border: 1px solid palette(mid); border-radius: 7px; background: palette(base); }}
            QLineEdit:focus, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
            QComboBox::drop-down {{ border: none; width: {ch}px; }}
            QComboBox::down-arrow {{ image: url({chev}); width: {ind}px; height: {ind}px; }}
            QComboBox QAbstractItemView {{ border: 1px solid palette(mid); selection-background-color: palette(highlight); padding: 4px; }}
            QAbstractSpinBox {{ min-height: {ch}px; padding: 0 0 0 {px}px; border: 1px solid palette(mid); border-radius: 7px; background: palette(base); }}
            QAbstractSpinBox:focus {{ border: 1px solid {ACCENT}; }}
            QLineEdit#qt_spinbox_lineedit {{ border: none; background: transparent; padding: 0; min-height: 0; }}
            QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0px; border: none; }}
            QToolButton#stepbtn {{ min-width: {ch}px; min-height: {ch}px; max-width: {ch}px; max-height: {ch}px; border: 1px solid palette(mid); border-radius: 7px; background: palette(button); }}
            QToolButton#stepbtn:hover {{ border-color: {ACCENT}; }} QToolButton#stepbtn:pressed {{ background: palette(mid); }}
            QTabBar::tab {{ min-height: {ch}px; padding: 0 {px}px; }}
            QLabel#help {{ border: 1px solid palette(mid); border-radius: 8px; padding: 10px 12px; background: transparent; }}
            QLabel#warn {{ color: #e2b34d; }} QLabel#ok {{ color: #3fb950; }} QLabel#err {{ color: #f0716b; }}
        """)

    def _menus(self):
        mb = self.menuBar()
        f = mb.addMenu("&File")
        f.addAction("Choose data folders…", lambda: self.choose_data(True), QKeySequence.Open)
        f.addSeparator(); f.addAction("Open job file…", self.open_job); f.addAction("Save job file…", self.save_job, QKeySequence.Save)
        f.addSeparator(); f.addAction("Import sample sheet…", self.import_sheet)
        ex = f.addMenu("Export sample sheet")
        for e in ("csv", "tsv", "xlsx"): ex.addAction(e.upper(), lambda e=e: self.export_sheet(e))
        f.addSeparator(); f.addAction("Quit", self.close, QKeySequence.Quit)
        r = mb.addMenu("&Run")
        a = r.addAction("Run", lambda: self.run_job(False)); a.setShortcut(QKeySequence("Ctrl+Return"))
        r.addAction("Preview commands (dry run)", lambda: self.run_job(True))
        v = mb.addMenu("&View")
        for i, s in enumerate(STEPS):
            a = v.addAction(s[1], lambda k=s[0]: self.go(k)); a.setShortcut(QKeySequence(f"Ctrl+{i + 1}"))
        v.addSeparator()
        a = v.addAction("Show run log", lambda: self.go("run")); a.setShortcut(QKeySequence("Ctrl+J"))
        ap = v.addMenu("Appearance"); self.ap_actions = {}
        cur = self.settings.value("appearance", "dark")
        for m, lbl in (("system", "Match system"), ("light", "Light"), ("dark", "Dark")):
            act = ap.addAction(lbl, lambda m=m: self.set_appearance(m)); act.setCheckable(True); act.setChecked(m == cur); self.ap_actions[m] = act
        v.addSeparator()
        zi = v.addAction("Zoom in (bigger text)", lambda: self.zoom(1)); zi.setShortcuts([QKeySequence.ZoomIn, QKeySequence("Ctrl+=")])
        zo = v.addAction("Zoom out (smaller text)", lambda: self.zoom(-1)); zo.setShortcuts([QKeySequence.ZoomOut, QKeySequence("Ctrl+-")])
        v.addAction("Actual size", lambda: self.zoom(0), QKeySequence("Ctrl+0"))
        h = mb.addMenu("&Help"); h.addAction("Open web UI in browser", self.open_web); h.addAction("About ursoDATA", self.about)

    def set_appearance(self, m):
        self.settings.setValue("appearance", m); apply_appearance(QApplication.instance(), m); self._style()
        for k, a in getattr(self, "ap_actions", {}).items(): a.setChecked(k == m)
        for b in getattr(self, "seg_theme", []): b.setChecked(b.property("key") == m)

    def _segmented(self, items, current, on_pick, name):
        """A rounded switch like the web UI's: the chosen option is filled, the others are plain text."""
        fr = QFrame(); fr.setObjectName("seg"); h = QHBoxLayout(fr); h.setContentsMargins(3, 3, 3, 3); h.setSpacing(2)
        grp = QButtonGroup(fr); grp.setExclusive(True); btns = []
        for i, (lbl, key) in enumerate(items):
            b = QPushButton(lbl); b.setCheckable(True); b.setChecked(key == current); b.setProperty("key", key); b.setObjectName("segbtn")
            if name == "size": b.setProperty("fscale", (0.8, 1.0, 1.25)[i]); b.setProperty("fbold", True)
            b.clicked.connect(lambda _=False, key=key: on_pick(key)); grp.addButton(b); h.addWidget(b, 1); btns.append(b)
        fr.setStyleSheet("QFrame#seg { background: rgba(128,128,128,0.18); border-radius: 9px; }"
                         " QPushButton#segbtn { border: 0; background: transparent; color: gray; padding: 6px 4px; border-radius: 7px; min-height: 0; }"
                         " QPushButton#segbtn:checked { background: palette(base); color: palette(text); font-weight: 600; }")
        setattr(self, f"seg_{name}", btns)
        return fr

    TEXT_SIZES = {"small": 0.9, "normal": 1.0, "large": 1.15}

    def _text_size_key(self):
        cur = float(self.settings.value("font_size_v3", default_font_size())) / default_font_size()
        return min(self.TEXT_SIZES, key=lambda k: abs(self.TEXT_SIZES[k] - cur))

    def set_text_size(self, key):
        app = QApplication.instance(); f = QFont(app.font()); size = round(default_font_size() * self.TEXT_SIZES[key], 1)
        f.setPointSizeF(size); app.setFont(f); self.settings.setValue("font_size_v3", size); self.apply_scale()
        for b in getattr(self, "seg_size", []): b.setChecked(b.property("key") == key)

    def zoom(self, d):
        """d = +1 / -1 steps of ~10%, 0 = back to the default size. Everything scales: text, titles, badges, rows."""
        app = QApplication.instance(); f = QFont(app.font())
        size = default_font_size() if d == 0 else f.pointSizeF() * (1.1 if d > 0 else 1 / 1.1)
        size = round(max(10.0, min(40.0, size)), 1)
        f.setPointSizeF(size); app.setFont(f); self.settings.setValue("font_size_v3", size)
        self.apply_scale()
        for b in getattr(self, "seg_size", []): b.setChecked(b.property("key") == self._text_size_key())
        self.statusBar().showMessage(f"Text size {round(100 * size / default_font_size())}%  (Cmd/Ctrl + and − to zoom, Cmd/Ctrl 0 to reset)", 2500)

    def apply_scale(self):
        base = QApplication.font().pointSizeF()
        for w in QApplication.allWidgets():
            k = w.property("fscale")
            if k:
                f = QFont(QApplication.font()); f.setPointSizeF(base * float(k))
                if w.property("fbold"): f.setWeight(QFont.DemiBold)
                w.setFont(f)
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont); mono.setPointSizeF(base * 0.92); self.out.setFont(mono)
        r = base / 13.0                                   # 13 pt = the layout's design size
        self.side.setMinimumWidth(int(250 * max(1.0, r))); self.side_scroll.setMinimumWidth(int(250 * max(1.0, r)) + 14); self.side_scroll.setMaximumWidth(int(560 * max(1.0, r)))
        ih = int(QFontMetrics(QApplication.font()).lineSpacing() * 2 + 18)
        for lw in (self.nav, self.nav_tools):
            for i in range(lw.count()): lw.item(i).setSizeHint(QSize(200, ih))
            lw.setFixedHeight(ih * lw.count() + 8)
        self.run_side.setMinimumHeight(int(36 * max(1.0, r)))
        for w in QApplication.allWidgets():
            if w.property("toolrow"): w.setFixedHeight(int(base * 2.2))
        if hasattr(self, "sheet"): self.sheet.verticalHeader().setDefaultSectionSize(int(base * 2.1))
        self._style(); self._wrap_spins()

    def _wrap_spins(self):
        """Give every number box its own ▲ ▼ buttons next to it (the built-in ones are tiny); the mouse wheel never changes them."""
        from PySide6.QtWidgets import QAbstractSpinBox
        chev = _indicator_images(chevron=True); up = QIcon(chev.replace("chevron.svg", "chevron_up.svg")); dn = QIcon(chev)
        for sb in self.findChildren(QAbstractSpinBox):
            if sb.property("stepped") or sb.parentWidget() is None or sb.parentWidget().layout() is None: continue
            box = QWidget(); h = QHBoxLayout(box); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
            if sb.parentWidget().layout().replaceWidget(sb, box) is None: box.deleteLater(); continue
            h.addWidget(sb, 1)
            for ic, step, tip in ((dn, -1, "Down"), (up, 1, "Up")):
                b = QToolButton(); b.setObjectName("stepbtn"); b.setIcon(ic); b.setToolTip(tip); b.setAutoRepeat(True); b.setFocusPolicy(Qt.NoFocus)
                b.clicked.connect(lambda _=False, s=sb, k=step: s.stepBy(k)); b.setEnabled(sb.isEnabled()); h.addWidget(b)
            sb.setButtonSymbols(QAbstractSpinBox.NoButtons); sb.setProperty("stepped", True); box.setVisible(not sb.isHidden())

    def eventFilter(self, obj, e):
        # Cmd/Ctrl + mouse wheel or trackpad scroll anywhere in the window zooms
        if e.type() == QEvent.Wheel and (e.modifiers() & Qt.ControlModifier) and e.angleDelta().y():
            now = time.monotonic()
            if now - getattr(self, "_last_wheel", 0) > 0.08:
                self._last_wheel = now; self.zoom(1 if e.angleDelta().y() > 0 else -1)
            return True
        if e.type() == QEvent.EnabledChange and isinstance(obj, QWidget) and obj.property("stepped") and obj.parentWidget():
            for b in obj.parentWidget().findChildren(QToolButton, "stepbtn"): b.setEnabled(obj.isEnabled())
        # plain scrolling never changes a number box or a drop-down list: the page scrolls instead
        if e.type() == QEvent.Wheel and isinstance(obj, QWidget):
            from PySide6.QtWidgets import QAbstractSpinBox
            w = obj if isinstance(obj, (QAbstractSpinBox, QComboBox)) else obj.parent() if isinstance(obj.parent(), (QAbstractSpinBox, QComboBox)) else None
            if w is not None and not (isinstance(w, QComboBox) and w.view().isVisible()):
                p = w.parent()
                while p is not None and not isinstance(p, QScrollArea): p = p.parent()
                if p is not None: QApplication.sendEvent(p.verticalScrollBar(), e)
                return True
        return super().eventFilter(obj, e)

    def page(self, title, sub):
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(36, 24, 36, 30); v.setSpacing(14)
        v.addWidget(h1(title)); v.addWidget(dim(sub)); sc.setWidget(w); sc.body = v
        return sc

    def nav_row(self, v, back, nxt):
        h = QHBoxLayout()
        if back:
            b = QPushButton(f"←  {dict((s[0], s[1]) for s in STEPS)[back]}"); b.clicked.connect(lambda: self.go(back)); h.addWidget(b)
        if nxt in TOOL_ICON: nxt = None   # tools are opened from the sidebar, not as the next step
        if nxt:
            b = QPushButton(f"Next: {dict((s[0], s[1]) for s in STEPS)[nxt]}  →"); b.setObjectName("primary"); b.clicked.connect(lambda: self.go(nxt)); h.addWidget(b)
        h.addStretch(1); v.addLayout(h); v.addStretch(1)

    def go(self, key):
        i = [s[0] for s in STEPS].index(key)
        self.stack.setCurrentIndex(i)
        for lw, row in ((self.nav, i if i < NSTEP else -1), (self.nav_tools, i - NSTEP if i >= NSTEP else -1)):   # one highlight across both lists
            if lw.currentRow() != row:
                lw.blockSignals(True); lw.setCurrentRow(row)
                if row < 0: lw.clearSelection()
                lw.blockSignals(False)
        if key == "run": self.update_summary()
        self.update_nav()

    def _wire_flow(self):
        for w in (*self.assay_g.buttons(), *self.start_g.buttons(), self.fastqc, self.annotate_genes, self.f_rds, self.f_h5ad):
            w.toggled.connect(lambda *_: self.update_flow())
        for w in (self.backend, self.source): w.currentIndexChanged.connect(lambda *_: self.update_flow())
        self.update_flow()

    def update_flow(self):
        if not hasattr(self, "annotate_genes") or not hasattr(self, "f_rds"): return
        a, fq = self.assay(), self.fq()
        nm = {"starsolo": "STARsolo", "cellranger": "Cell Ranger", "kallisto": "Kallisto | bustools", "alevin": "Alevin-fry", "parse": "Parse split-pipe", "spaceranger": "Space Ranger",
              "star": "STAR", "hisat2": "HISAT2 + featureCounts", "salmon": "Salmon", "xenium": "Xenium bundle", "cosmx": "CosMx flat files", "counts": "Counts table"}
        nodes = []
        if fq:
            b = self.backend.currentData(); nodes.append(("Input", "FASTQ files", 1))
            if self.fastqc.isChecked(): nodes.append(("QC", "FastQC + MultiQC", 0))
            nodes.append(("Quantify", nm.get(b, b or ""), 0))
        else:
            s = self.source.currentData(); nodes.append(("Input", f"{nm.get(s, s)} output", 1))
        nodes.append(("Metadata", "Sample sheet", 0))
        nodes.append(("Annotate", "GTF genes + QC" if self.annotate_genes.isChecked() else "QC metrics", 0))
        outs = (["Seurat v5 .rds"] if self.f_rds.isChecked() else []) + (["AnnData .h5ad"] if self.f_h5ad.isChecked() else [])
        self._plan = " → ".join(n[1] for n in nodes if n[0] in ("Input", "Quantify")); self._outs = outs
        if hasattr(self, "abouts"): self.update_about()

    def update_about(self):
        if not hasattr(self, "_plan"): return
        fq = self.fq(); outs = getattr(self, "_outs", [])
        o = " + ".join(x.split()[-1] for x in outs) or "none selected"
        n = len(self.scanned) if hasattr(self, "scanned") else 0
        ref = self.reference() if hasattr(self, "pick") else ""
        b = self.backend.currentText() if fq else ""
        src = (self.source.currentText() or "pipeline").split(" (")[0]; src = src if "output" in src.lower() else src + " output"
        io = {"data": (("FASTQ files" if fq else src) if n else "FASTQ files\nor pipeline output", f"{n} samples · {o}" if n else o),
              "refs": (" + ".join(getattr(self, "pick", [])) or ref, "aligner index + GTF" if fq else "GTF genes"),
              "samples": (f"{self.model.rowCount()} rows" if hasattr(self, "model") else "", "every cell"),
              "options": (b or "pipeline output", "threads · memory · layers"),
              "run": (self._plan, o), "plots": ("output folder", "PNG · PDF · SVG"), "report": ("figures + methods", "PowerPoint · Word")}
        for k, (i, out) in io.items(): self.abouts[k].set_io(i, out)

    def _studio_sub(self):
        R = getattr(self, "R", None)
        n = 0
        if R:
            from ..report import plots
            n = len(plots.figures(R))
        return f"{n} figure{'s' if n != 1 else ''} saved"

    def update_nav(self):
        n = len(self.scanned); live = {skey(r) for r in self.model.rows}; on = sum(1 for r in self.scanned if skey(r) in live)
        e = sum(1 for x in self.issues if x["level"] == "error")
        ref = next((r for r in self.refs if r["name"] == self.reference()), None)
        subs = {"data": f"{on} of {n} samples" if n else ("FASTQ or pipeline output" if not getattr(self, "folders", None) else ("FASTQ" if self.fq() else "pipeline output")),
                "refs": ("optional · skipped" if self.ref_skipped() else ("optional · " if not self.fq() else "") + " + ".join(self.pick)
                         + ("" if ref and ref["ready"] else ("" if not self.fq() else "  ⚠"))),
                "samples": f"{self.model.rowCount()} rows" + (f" · {e} errors" if e else ""),
                "options": f"{self.threads.value()} threads · {self.mem.value()} GB", "run": " + ".join(self.formats()) or "no outputs",
                "plots": self._studio_sub(), "report": "PPTX, DOCX, methods, packages"}
        for i, s in enumerate(STEPS):
            it = self.nav.item(i) if i < NSTEP else self.nav_tools.item(i - NSTEP)
            it.setText(f"{s[1]}\n      {subs[s[0]]}"); it.setData(Qt.UserRole + 2, subs[s[0]])
        if hasattr(self, "abouts"): self.update_about()

    # ------------------------------------------------------------ page 1: data & outputs
    def _page_data(self, title, sub):
        p = self.page(title, sub); v = p.body
        box, b = card("Experiment", H.CARDS["experiment"]); fl = FormLayout(); fl.setLabelAlignment(Qt.AlignLeft); b.addLayout(fl)
        self.assay_g = QButtonGroup(self); ah = QHBoxLayout()
        for val, lbl in (("bulk", "Bulk RNA-seq"), ("singlecell", "Single-cell (GEX / VDJ)"), ("spatial", "Spatial")):
            rb = QRadioButton(lbl); rb.setProperty("val", val); self.assay_g.addButton(rb); ah.addWidget(rb); rb.setChecked(val == "singlecell")
        ah.addStretch(1); fl.addRow("Experiment type", ah)
        self.start_g = QButtonGroup(self); sh = QHBoxLayout()
        for val, lbl in (("fastq", "FASTQ files"), ("processed", "Existing pipeline output")):
            rb = QRadioButton(lbl); rb.setProperty("val", val); self.start_g.addButton(rb); sh.addWidget(rb); rb.setChecked(val == "fastq")
        sh.addStretch(1); fl.addRow("Start from", sh)
        self.backend = QComboBox(); self.source = QComboBox()
        self.backend_lbl, self.source_lbl = QLabel("Quantification tool"), QLabel("Output type")
        fl.addRow(self.backend_lbl, self.backend); fl.addRow(self.source_lbl, self.source)
        self.exp_help = QLabel(""); self.exp_help.setObjectName("help"); self.exp_help.setWordWrap(True); self.exp_help.setTextFormat(Qt.RichText); scaled(self.exp_help, 1.12)
        b.addWidget(self.exp_help)
        self.assay_g.buttonClicked.connect(lambda *_: self.refresh_mode()); self.start_g.buttonClicked.connect(lambda *_: self.refresh_mode())
        self.backend.currentIndexChanged.connect(lambda *_: (self.refresh_opts(), self.update_help())); self.source.currentIndexChanged.connect(lambda *_: (self.refresh_opts(), self.render_data(), self.update_help()))
        for val, rbs in (("bulk", 0), ("singlecell", 1), ("spatial", 2)): self.assay_g.buttons()[rbs].setToolTip(H.ASSAY[val])
        for i, val in enumerate(("fastq", "processed")): self.start_g.buttons()[i].setToolTip(H.START[val])
        v.addWidget(box); exp_box = box
        # your data
        box, b = card("Your data"); self.in_desc = dim(""); b.addWidget(self.in_desc)
        bh = QHBoxLayout(); c1 = QPushButton("Choose data folder…"); c1.setObjectName("primary"); c1.clicked.connect(lambda: self.choose_data(True))
        c1.setToolTip("Pick one or more folders" + (" (Cmd-click to pick several)" if MAC else " (Ctrl-click to pick several)") + ". Click again any time to add more folders.")
        self.clear_btn = QPushButton("Clear all"); self.clear_btn.clicked.connect(self.load_template)
        for x in (c1, self.clear_btn): bh.addWidget(x)
        bh.addStretch(1); b.addLayout(bh)
        self.drop_lbl = DropZone(lambda: self.choose_data(True)); self._drop_hint(False); b.addWidget(self.drop_lbl)
        self.folder_list = QListWidget(); self.folder_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.folder_list.setObjectName('folders'); self.folder_list.setTextElideMode(Qt.ElideMiddle); self.folder_list.setIconSize(QSize(24, 24)); self.folder_list.setSpacing(2)
        self.folder_list.customContextMenuRequested.connect(self._folder_menu); b.addWidget(self.folder_list)
        self.folder_list.setToolTip("Tick a folder to use its samples, untick to leave them out.")
        self.folder_list.itemChanged.connect(self._folder_toggled)
        self.rm_folder = QPushButton("Remove selected folder"); self.rm_folder.clicked.connect(self._remove_sel_folder)
        fh = QHBoxLayout(); fh.addWidget(self.rm_folder); fh.addStretch(1); b.addLayout(fh)
        self.in_sum = QLabel(""); self.in_sum.setWordWrap(True); b.addWidget(self.in_sum)
        self.in_note = QLabel(""); self.in_note.setObjectName("warn"); self.in_note.setWordWrap(True); b.addWidget(self.in_note)
        # chemistry + barcode whitelist: right under the chosen data, shown once FASTQ samples are listed
        self.chem_card = QWidget(); ccv = QVBoxLayout(self.chem_card); ccv.setContentsMargins(0, 8, 0, 4); ccv.setSpacing(4)
        fl = FormLayout(); fl.setLabelAlignment(Qt.AlignLeft); ccv.addLayout(fl); self.dform = fl
        self.chem_box = QWidget(); cv = QVBoxLayout(self.chem_box); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(4)
        self.chem_lbl = QLabel(""); self.chem_lbl.setWordWrap(True); self.chem_lbl.setTextFormat(Qt.RichText)
        cv.addWidget(self.chem_lbl); chh = QHBoxLayout(); chh.setContentsMargins(0, 0, 0, 0)
        self.chem_again = QPushButton("Detect again"); self.chem_again.clicked.connect(lambda: self._chem_maybe_detect(force=True))
        self.chem_dl_all = QPushButton("Download all 10x lists (40 MB) to check"); self.chem_dl_all.clicked.connect(lambda: self._wl_download(None))
        chh.addWidget(self.chem_again); chh.addWidget(self.chem_dl_all); chh.addStretch(1); cv.addLayout(chh)
        self.chem_rowlbl = QLabel("Chemistry"); fl.addRow(self.chem_rowlbl, self.chem_box)
        self.chem_res, self._chem_key = {}, None
        wlw, self.whitelist_dir = path_row("default: ~/.ursodata/whitelists", True, self, "Folder with the 10x barcode whitelists")
        self.whitelist_dir.setText(str(QSettings("ursoSOFT", "ursoDATA").value("whitelist_dir") or ""))
        self.wl_status = QLabel(""); self.wl_status.setWordWrap(True); self.wl_status.setTextFormat(Qt.RichText); self.wl_status.setObjectName("dim")
        self.wl_dl = QPushButton("Download"); self.wl_dl.setObjectName("primary"); self.wl_dl.clicked.connect(lambda: self._wl_download(self._wl_name()))
        wsh = QVBoxLayout(); wsh.setContentsMargins(0, 0, 0, 0); wsh.setSpacing(6); wsh.addWidget(self.wl_status); wsh.addWidget(self.wl_dl, 0, Qt.AlignLeft)
        self.wl_box = QWidget(); wv = QVBoxLayout(self.wl_box); wv.setContentsMargins(0, 0, 0, 0); wv.setSpacing(4); wv.addLayout(wsh); wv.addWidget(wlw)
        self.wl_lbl = QLabel("Barcode whitelist"); self.wl_lbl.setToolTip(H.OPTIONS.get("whitelist_dir", "") if hasattr(H, "OPTIONS") else "")
        fl.addRow(self.wl_lbl, self.wl_box); self.whitelist_dir.textChanged.connect(self._wl_changed)
        self.chem_card.setVisible(False); b.addWidget(self.chem_card)
        sh2 = QHBoxLayout(); self.sel_all = QPushButton("Select all"); self.sel_none = QPushButton("Unselect all")
        self.sel_all.clicked.connect(lambda: self.set_samples(True)); self.sel_none.clicked.connect(lambda: self.set_samples(False))
        sh2.addWidget(self.sel_all); sh2.addWidget(self.sel_none); sh2.addStretch(1); b.addLayout(sh2)
        self.sample_tree = QTreeWidget(); self.sample_tree.setHeaderLabels(["Sample", "Type", "Path"]); self.sample_tree.setRootIsDecorated(False)
        self.sample_tree.setAlternatingRowColors(True); self.sample_tree.setMinimumHeight(200); self.sample_tree.setUniformRowHeights(True)
        # columns: drag the lines between the headings to make a column wider; double-click a line to fit the names
        hd = self.sample_tree.header(); hd.setSectionResizeMode(QHeaderView.Interactive); hd.setStretchLastSection(True)
        hd.setMinimumSectionSize(60); hd.resizeSection(1, 74); self.sample_tree.setTextElideMode(Qt.ElideMiddle)
        self.sample_tree.setToolTip("Drag the lines between the column headings to resize. Double-click a line to fit the names.")
        self._fitting = False; hd.sectionResized.connect(self._sample_col_resized)
        hd.sectionHandleDoubleClicked.connect(self._sample_col_autofit)
        self.sample_tree.itemChanged.connect(self._sample_toggled); b.addWidget(self.sample_tree)
        # VDJ
        self.vdj_box = QWidget(); vb = QVBoxLayout(self.vdj_box); vb.setContentsMargins(0, 10, 0, 0)
        self.vdj_title = h2("VDJ folders (BCR / TCR)"); vb.addWidget(self.vdj_title)
        vb.addWidget(dim("These are immune-receptor results, not samples, so they're kept out of the list above. Tick one to add its clonotypes "
                         "(bcr_* / tcr_* columns) to the cells of the sample it belongs to."))
        vh = QHBoxLayout(); a1 = QPushButton("Select all"); a2 = QPushButton("Unselect all")
        a1.clicked.connect(lambda: self._vdj_all(True)); a2.clicked.connect(lambda: self._vdj_all(False)); vh.addWidget(a1); vh.addWidget(a2); vh.addStretch(1); vb.addLayout(vh)
        self.vdj_tree = QTreeWidget(); self.vdj_tree.setHeaderLabels(["VDJ folder", "Chain", "Belongs to sample"]); self.vdj_tree.setRootIsDecorated(False)
        self.vdj_tree.header().setSectionResizeMode(0, QHeaderView.Stretch); self.vdj_tree.setMinimumHeight(150)
        self.vdj_tree.itemChanged.connect(self._vdj_toggled); vb.addWidget(self.vdj_tree)
        b.addWidget(self.vdj_box)
        v.addWidget(box)
        # "Your data" comes first: the folder sets FASTQ vs existing output by itself, then you check the experiment below
        v.removeWidget(box); v.insertWidget(v.indexOf(exp_box), box)
        # outputs
        box, b = card("Project & outputs", H.CARDS["project"]); fl = FormLayout(); b.addLayout(fl)
        self.name = QLineEdit("project"); fl.addRow("Project name", with_hint(self.name, "project_name"))
        self.file_name = QLineEdit(); self.file_name.setPlaceholderText("same as project name")
        self.fn_prev = QLabel(""); self.fn_prev.setObjectName("dim")
        fw = QVBoxLayout(); fw.setSpacing(4); fw.addWidget(self.file_name); fw.addWidget(self.fn_prev); fl.addRow("File name", with_hint(fw, "file_name"))
        w, self.outdir = path_row(folder=True, parent=self, caption="Output folder"); self.outdir.setText(str(Path.home() / "ursodata_out")); fl.addRow("Output folder", with_hint(w, "outdir"))
        self.f_rds = QCheckBox("Seurat v5 (.rds) for R: one counts layer per sample"); self.f_rds.setChecked(True)
        self.f_h5ad = QCheckBox("AnnData (.h5ad) for Python: Scanpy / scverse"); self.f_h5ad.setChecked(True)
        fl.addRow("Outputs", self.f_h5ad); fl.addRow("", with_hint(self.f_rds, "formats"))
        def _fn_prev(*_):
            import re as _re
            base = _re.sub(r"[^A-Za-z0-9_.-]", "_", self.file_name.text().strip()) or _re.sub(r"[^A-Za-z0-9_.-]", "_", self.name.text() or "project")
            base = _re.sub(r"\.(rds|h5ad)$", "", base, flags=_re.I)
            ex = [f"{base}.h5ad" for c in [self.f_h5ad] if c.isChecked()] + [f"{base}.rds" for c in [self.f_rds] if c.isChecked()]
            self.fn_prev.setText("→  " + ",  ".join(ex) if ex else "no output selected")
        for x in (self.name, self.file_name): x.textChanged.connect(_fn_prev)
        for x in (self.f_rds, self.f_h5ad): x.toggled.connect(_fn_prev)
        _fn_prev()
        for c in (self.f_rds, self.f_h5ad): c.toggled.connect(lambda *_: self.update_nav())
        v.addWidget(box)
        self.nav_row(v, None, "refs")
        return p

    def assay(self): return self.assay_g.checkedButton().property("val")
    def fq(self): return self.start_g.checkedButton().property("val") == "fastq"
    def formats(self): return [x for x, c in (("h5ad", self.f_h5ad), ("rds", self.f_rds)) if c.isChecked()]

    def refresh_mode(self):
        a = self.assay()
        if a == "spatial":
            for b in self.start_g.buttons(): b.setChecked(b.property("val") == "processed")
        for b in self.start_g.buttons():
            if b.property("val") == "fastq": b.setEnabled(a != "spatial")
        def fill(cb, items):
            cur = cb.currentData(); cb.blockSignals(True); cb.clear()
            for k, lbl in items: cb.addItem(lbl, k)
            i = cb.findData(cur); cb.setCurrentIndex(i if i >= 0 else 0); cb.blockSignals(False)
        fill(self.backend, BACKENDS[a]); fill(self.source, SOURCES[a])
        nk = template_kind(a, self.fq())
        if nk != self.kind: self.kind = nk; self.load_template()
        self.refresh_opts(); self.render_data(); self.update_help()

    def update_help(self):
        if not hasattr(self, "exp_help"): return
        a, fq = self.assay(), self.fq()
        tool = H.tool_help(a, fq, (self.backend if fq else self.source).currentData() or "")
        start = H.START["spatial" if a == "spatial" else ("fastq" if fq else "processed")]
        rows = [("Experiment", H.ASSAY[a]), ("Start", start), ("Tool" if fq else "Output", tool)]
        note = getattr(self, "_auto_note", "") if getattr(self, "folders", None) else ""
        self.exp_help.setText((f"<p style='color:#3fb950'>✓ {note}</p>" if note else "") + "<table cellspacing='0' cellpadding='3'>" + "".join(
            f"<tr><td style='color:{ACCENT};font-weight:600;padding-right:12px;white-space:nowrap' valign='top'>{k}</td><td>{v}</td></tr>" for k, v in rows if v) + "</table>")

    # ---- your data logic
    def pick_folders(self, start, title):
        """One or more folders. macOS: the native Finder panel with Cmd-click multi-select. Elsewhere: Qt's folder dialog with multi-select."""
        if MAC:
            try:
                lines = [f'set fs to (choose folder with prompt {json.dumps(title + " (Cmd-click to pick several)")} default location (POSIX file {json.dumps(start)}) with multiple selections allowed)',
                         'set out to ""', 'repeat with f in fs', 'set out to out & (POSIX path of f) & linefeed', 'end repeat', 'return out']
                args = ["osascript", "-e", "activate"]
                for ln in lines: args += ["-e", ln]
                r = subprocess.run(args, capture_output=True, text=True, timeout=1800)
                self.raise_(); self.activateWindow()
                if r.returncode == 0:
                    return [x.strip().rstrip("/") or "/" for x in r.stdout.splitlines() if x.strip()]
                if "-128" in r.stderr: return []  # Cancel
                self.log(f"Finder folder window failed ({r.stderr.strip()}); using the built-in folder window instead.")
            except (OSError, subprocess.TimeoutExpired) as e:
                self.log(f"Finder folder window failed ({e}); using the built-in folder window instead.")
        dlg = QFileDialog(self, title, start); dlg.setFileMode(QFileDialog.Directory)
        dlg.setOption(QFileDialog.ShowDirsOnly, True); dlg.setOption(QFileDialog.DontUseNativeDialog, True)
        for v in dlg.findChildren(QAbstractItemView):
            v.setSelectionMode(QAbstractItemView.ExtendedSelection)
        if not dlg.exec(): return []
        return [str(Path(x)) for x in dlg.selectedFiles()]

    _picking = False; _picked_at = 0.0

    def choose_data(self, add=True):
        # one folder window at a time; ignore a click that was queued while the window was open (it would open a second one)
        if self._picking or time.time() - self._picked_at < 1.0: return
        start = self.folders[-1] if self.folders else str(Path.home())
        self._picking = True
        for b in self.findChildren(QPushButton):
            if b.text().startswith("Choose data folder"): b.setEnabled(False)
        try:
            ds = self.pick_folders(start, "Folders with your FASTQ files" if self.fq() else "Folders with your results (one sub-folder per sample)")
        finally:
            QApplication.processEvents(); self._picking = False; self._picked_at = time.time()
            for b in self.findChildren(QPushButton):
                if b.text().startswith("Choose data folder"): b.setEnabled(True); b.clearFocus()
        if not ds: return
        if self.stack.currentIndex() != 2: self.go("data")
        errs = []
        for i, d in enumerate(ds):
            d = str(Path(d).expanduser()); more = (add or i > 0) and bool(self.folders)
            if more and d in self.folders: errs.append(f"{short_path(d)} is already added."); continue
            try: self.scan_into(d, more)
            except Exception as e: errs.append(str(e))
        if errs: self.in_note.setText("\n".join(errs))

    # ---- drag and drop: folders are added like "Choose data folder…"; files add their folder with only those samples ticked
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction(); self._drop_hint(True)
        else: e.ignore()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._drop_hint(False)

    def dropEvent(self, e):
        self._drop_hint(False)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths: e.acceptProposedAction(); QTimer.singleShot(0, lambda: self.add_paths(paths))

    def _drop_hint(self, on):
        if hasattr(self, "drop_lbl"): self.drop_lbl.set_active(on)

    def add_paths(self, paths):
        """Add dropped folders and files. A dropped file adds its folder, with only the samples of the dropped files ticked."""
        import re as _re
        if self.stack.currentIndex() != 0: self.go("data")
        folders, files = [], {}
        for p in map(lambda x: str(Path(x).expanduser()), paths):
            if Path(p).is_dir(): folders.append(p)
            elif Path(p).is_file():
                par = str(Path(p).parent)
                if Path(p).name.lower().endswith((".h5", ".h5ad", ".mtx", ".mtx.gz", ".csv", ".tsv", ".tsv.gz")) and not self.fq():
                    par = str(Path(p).parent.parent) if Path(p).parent.name in ("filtered_feature_bc_matrix", "raw_feature_bc_matrix", "DGE_filtered", "DGE_unfiltered") else par
                files.setdefault(par, []).append(p)
        errs = []
        for d in folders + [f for f in files if f not in folders]:
            more = bool(self.folders)
            if d in self.folders:
                if d not in files: errs.append(f"{short_path(d)} is already added.")
                continue
            try: self.scan_into(d, more)
            except Exception as ex: errs.append(str(ex))
        if files:   # tick only the samples whose files were dropped
            dropped = [f for fs in files.values() for f in fs]; dirs = set(files)
            def picked(r):
                if self.src_of.get(skey(r)) not in dirs: return skey(r) in {skey(x) for x in self.model.rows}
                pre = str(r.get("fastq_prefix") or r.get("sample_id") or "")
                for f in dropped:
                    if r.get("fastq_dir") and str(Path(f).parent) == str(r["fastq_dir"]) and _re.match(_re.escape(pre) + r"(_S\d+)?(_L\d{3})?_[RI]?[12]", Path(f).name): return True
                    if r.get("path") and (f == r["path"] or f.startswith(str(r["path"]).rstrip("/") + "/")): return True
                    for k in ("fastq_1", "fastq_2"):
                        if f in str(r.get(k, "")).split(","): return True
                return False
            self.rebuild_rows(picked); self.render_data()
            n = sum(1 for r in self.scanned if self.src_of.get(skey(r)) in dirs and picked(r))
            if not n: errs.append("None of the dropped files belongs to a sample. Drop the FASTQ files (R1/R2) or the folder instead.")
        if errs: self.in_note.setText("\n".join(errs))

    def _folder_toggled(self, it):
        if self._rendering: return
        f = it.data(Qt.UserRole); on = it.checkState() != Qt.Unchecked; live = {skey(x) for x in self.model.rows}
        # rebuild after Qt has finished with this click: rebuilding clears the list and deletes `it`
        # while Qt is still inside it.setData(), which crashed the app (segfault)
        QTimer.singleShot(0, lambda: self.rebuild_rows(lambda x: on if self.src_of.get(skey(x)) == f else skey(x) in live))

    @staticmethod
    def _guess_kind(d):
        """(assay, start) from what the folder holds (looks 4 levels down); either can be None if unclear.
        FASTQ with a short R1 (≤ 32 bp barcode read) = single-cell; matrix.mtx / .h5 = single-cell output;
        tissue_positions / spatial = spatial; quant.sf / abundance.tsv / ReadsPerGene = bulk output."""
        import gzip
        fq, r1s, names = 0, [], []; sc = sp = bulk = 0; root = Path(d); base = len(root.parts)
        for dp, dns, fns in os.walk(root):
            if len(Path(dp).parts) - base >= 4: dns[:] = []
            dns[:] = [x for x in dns if not x.startswith(".")]
            if Path(dp).name == "spatial": sp += 1
            for f in fns:
                fl = f.lower()
                if fl.endswith((".fastq.gz", ".fq.gz", ".fastq", ".fq")):
                    fq += 1; names.append(os.path.join(Path(dp).name, f)) if len(names) < 200 else None
                    if ("_r1" in fl or "_1." in fl) and len(r1s) < 4 and not any(k in fl for k in ("vdj", "tcr", "bcr")): r1s.append(os.path.join(dp, f))
                elif fl.startswith("tissue_positions"): sp += 1
                elif fl.endswith(("matrix.mtx.gz", "matrix.mtx", ".h5", "quants_mat.mtx", "cells_x_genes.mtx")): sc += 1
                elif fl in ("abundance.tsv", "quant.sf", "readspergene.out.tab"): bulk += 1
            if fq + sc + bulk > 400: break
        if fq and not (sc or bulk or sp):
            # 1) 10x-style library names (GEX / VDJ / TCR / BCR) are single-cell
            import re as _re
            if any(_re.search(r"(^|[_\-.])(gex|vdj|tcr|bcr|vdj-t|vdj-b)([_\-./]|$)", x) for x in (n.lower() for n in names)):
                return "singlecell", "fastq"
            # 2) read the start of a few R1 files: a short R1 (barcode + UMI only), or a long R1 whose barcode + UMI
            #    is followed by a poly-T (3') or template-switch oligo (5') in many reads, is single-cell
            from ..chemistry import cloud_only, TSO
            votes = []
            for r in r1s:
                if cloud_only(r): continue   # not downloaded (iCloud / Dropbox …): reading it would download the whole file
                try:
                    seqs = []
                    with (gzip.open(r, "rt") if r.endswith(".gz") else open(r)) as h:
                        for i, line in enumerate(h):
                            if i % 4 == 1: seqs.append(line.strip())
                            if len(seqs) >= 2000: break
                except Exception: continue
                if not seqs: continue
                L = sorted(len(x) for x in seqs)[len(seqs) // 2]
                if L <= 32: votes.append("singlecell"); continue
                tail = [x[24:70] for x in seqs if len(x) >= 50]
                mark = sum(("TTTTTTTTTTTT" in t) or (TSO in t) for t in tail) / max(1, len(tail))
                votes.append("singlecell" if mark > 0.2 else "bulk")
            if not votes: return None, "fastq"
            return ("singlecell" if votes.count("singlecell") >= votes.count("bulk") else "bulk"), "fastq"
        if fq: return None, None
        if sp: return "spatial", "processed"
        if sc and not bulk: return "singlecell", "processed"
        if bulk and not sc: return "bulk", "processed"
        return None, None

    def scan_into(self, d, add):
        d = str(Path(d).expanduser())
        if add and d in self.folders: raise ValueError("That folder is already added.")
        if not self.folders:   # first folder: set the experiment type and "Start from" to match what is in it
            ga, gs = self._guess_kind(d); ch = False
            if ga and ga != self.assay():
                for b in self.assay_g.buttons(): b.setChecked(b.property("val") == ga)
                ch = True
            if gs and gs != ("fastq" if self.fq() else "processed"):
                for b in self.start_g.buttons(): b.setChecked(b.property("val") == gs)
                ch = True
            if ch: self.refresh_mode()
            if gs == "processed" and ga == "singlecell":   # Parse split-pipe output: pick its reader
                from ..io.parse import is_parse
                dd = Path(d)
                if is_parse(dd) or any(is_parse(x) for x in dd.iterdir() if x.is_dir()):
                    self.source.setCurrentIndex(max(0, self.source.findData("parse")))
            self._auto_note = ("Set from your data: " + " · ".join(x for x in (
                {"singlecell": "Single-cell (GEX / VDJ)", "bulk": "Bulk RNA-seq", "spatial": "Spatial"}.get(ga or "", ""),
                {"fastq": "FASTQ files", "processed": "existing pipeline output"}.get(gs or "", "")) if x) + ". Change it below if that's wrong.") if (ga or gs) else ""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            df = M.scan_folder(self.kind, d)
            rows = [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]
            vdj = M.find_vdj(d, rows) if self.kind == "singlecell_processed" else []
            types = [M.input_type(self.kind, r) for r in rows]
        finally:
            QApplication.restoreOverrideCursor()
        if not rows and not vdj:
            raise ValueError(f"Nothing recognised in {d}. " + ("Pick a folder that contains FASTQ files." if self.fq() else "Pick a folder that contains one sub-folder per sample."))
        spec = self.spec()
        if not add or not self.folders:
            self._reset_data(); cols = list(df.columns) or list(self.model.cols); sheet = []
        else:
            cols = list(self.model.cols); sheet = [dict(r) for r in self.model.rows]
        have = {skey(r) for r in self.scanned}; ids = {r.get("sample_id") for r in sheet} | {r.get("sample_id") for r in self.scanned}
        dup = ren = 0; fresh = []
        for x, t in zip(rows, types):
            row = {c: spec.get(c, {}).get("default", "") for c in cols}; row.update(x)
            if skey(row) in have: dup += 1; continue
            if row.get("sample_id") in ids:
                k = 2
                while f"{row['sample_id']}_{k}" in ids: k += 1
                if "fastq_prefix" in cols and not row.get("fastq_prefix"): row["fastq_prefix"] = x.get("sample_id", "")
                row["sample_id"] = f"{row['sample_id']}_{k}"; ren += 1
            ids.add(row["sample_id"]); have.add(skey(row)); self.src_of[skey(row)] = d
            if t: self.type_of[skey(row)] = t
            fresh.append(row)
        self.scanned += fresh; self.folders.append(d)
        vp = {v["path"] for v in self.vdj}
        for v in vdj:
            if v["path"] not in vp: self.vdj.append(dict(name=v["name"], path=v["path"], chain=v["chain"], target=v.get("match_path") or "", on=False, src=d))
        for v in self.vdj: v["target"] = self.vdj_match(v)
        self.model.set_data(cols, sheet + fresh, spec)
        note = "; ".join(x for x in (f"{ren} sample name{'s were' if ren > 1 else ' was'} already used, so _2, _3… was added (rename them in Sample info)" if ren else "",
                                     f"{dup} already listed" if dup else "") if x)
        self.in_note.setText(("Note: " + note + ".") if note else "")
        self.render_data(); self.update_help(); self.update_about()

    def _reset_data(self):
        self.folders, self.scanned, self.src_of, self.type_of, self.vdj = [], [], {}, {}, []
        if hasattr(self, "in_note"): self.in_note.setText("")

    def _folder_menu(self, pos):
        it = self.folder_list.itemAt(pos)
        if it:
            m = QMenu(self); m.addAction("Remove this folder and its samples", lambda: self.remove_folder(it.data(Qt.UserRole)))
            m.addAction("Show in " + ("Finder" if MAC else "file manager"), lambda: reveal(it.data(Qt.UserRole))); m.exec(self.folder_list.mapToGlobal(pos))

    def _remove_sel_folder(self):
        it = self.folder_list.currentItem()
        if it: self.remove_folder(it.data(Qt.UserRole))

    def remove_folder(self, p):
        gone = {skey(r) for r in self.scanned if self.src_of.get(skey(r)) == p}
        self.vdj = [v for v in self.vdj if v["src"] != p]
        self.scanned = [r for r in self.scanned if skey(r) not in gone]
        rows = [r for r in self.model.rows if skey(r) not in gone]
        self.folders.remove(p)
        for k in gone: self.src_of.pop(k, None); self.type_of.pop(k, None)
        for v in self.vdj:
            if not any(r.get("path") == v["target"] for r in self.scanned):
                v["target"] = self.vdj_match(dict(v, target=""))
                if not v["target"]: v["on"] = False
        if not self.folders: return self.load_template()
        self.model.set_data(self.model.cols, rows); self.in_note.setText(""); self.vdj_apply()

    def rebuild_rows(self, keep):
        sk = {skey(r) for r in self.scanned}; cur = {skey(r): r for r in self.model.rows}
        extra = [r for r in self.model.rows if skey(r) not in sk]
        self.model.set_data(self.model.cols, [cur.get(skey(r), r) for r in self.scanned if keep(r)] + extra)
        self.vdj_apply()

    def set_samples(self, on): self.rebuild_rows(lambda x: on)

    def _sample_toggled(self, it, col):
        if col != 0 or self._rendering: return
        r = it.data(0, Qt.UserRole); on = it.checkState(0) == Qt.Checked; live = {skey(x) for x in self.model.rows}
        QTimer.singleShot(0, lambda: self.rebuild_rows(lambda x: on if skey(x) == skey(r) else skey(x) in live))   # see _folder_toggled

    def vdj_match(self, v):
        if v.get("target") and any(r.get("path") == v["target"] for r in self.scanned): return v["target"]
        b = M._base_name(v["name"]).lower()
        m = next((r for r in self.scanned if r.get("path") and M._base_name(Path(str(r["path"])).name).lower() == b), None)
        return m["path"] if m else ""

    def vdj_apply(self):
        vp = {v["path"] for v in self.vdj}
        for r in self.model.rows:
            for c in ("vdj_bcr", "vdj_tcr"):
                if c in r and r[c] in vp: r[c] = ""
        for v in self.vdj:
            if v["on"] and v["target"]:
                r = next((x for x in self.model.rows if x.get("path") == v["target"]), None)
                if r is not None: r["vdj_" + v["chain"].lower()] = v["path"]
        self.model.set_data(self.model.cols, self.model.rows); self.render_data()

    def _vdj_all(self, on):
        for v in self.vdj: v["on"] = on and bool(v["target"])
        self.vdj_apply()

    def _vdj_toggled(self, it, col):
        if col != 0 or self._rendering: return
        v = it.data(0, Qt.UserRole); on = it.checkState(0) == Qt.Checked
        if on and not v["target"]:
            QMessageBox.information(self, "VDJ", "Choose the sample this VDJ folder belongs to first."); return QTimer.singleShot(0, self.render_data)
        v["on"] = on; QTimer.singleShot(0, self.vdj_apply)   # see _folder_toggled

    _rendering = False

    def _sample_col_fit(self, saved=False):
        """Width of the Sample column: the saved width if the person dragged it, otherwise wide enough for the longest name."""
        w = QSettings("ursoSOFT", "ursoDATA").value("sample_col_w") if saved else None
        if not w:
            fm = self.sample_tree.fontMetrics(); n = self.sample_tree.topLevelItemCount()
            names = [self.sample_tree.topLevelItem(i).text(0) for i in range(n)] or ["Sample"]
            w = max(fm.horizontalAdvance(s) for s in names) + 34 + max(28, fm.height() + 12)   # text + padding + tick box
            w = min(w, max(160, self.sample_tree.viewport().width() // 2))
        self._fitting = True; self.sample_tree.header().resizeSection(0, int(w)); self._fitting = False

    def _sample_col_resized(self, col, old, new):
        if col == 0 and not self._fitting:
            QSettings("ursoSOFT", "ursoDATA").setValue("sample_col_w", int(new))

    def _sample_col_autofit(self, col):
        if col == 0:
            QSettings("ursoSOFT", "ursoDATA").remove("sample_col_w"); self._sample_col_fit()

    def _sample_tree_fit(self, rows=8):
        """Sample list tall enough for up to 8 rows (scrolls beyond that)."""
        t = self.sample_tree; n = t.topLevelItemCount()
        if not n: return
        rh = max(t.sizeHintForRow(0), t.visualItemRect(t.topLevelItem(0)).height(), 24)
        t.setFixedHeight(t.header().sizeHint().height() + min(rows, n) * rh + 2 * t.frameWidth() + 6)

    def render_data(self):
        if not hasattr(self, "sample_tree"): return
        self._rendering = True
        try:
            src = self.source.currentData() or ""
            more = " Samples spread over several folders? Pick several at once (" + ("Cmd" if MAC else "Ctrl") + "-click), or click Choose data folder… again to add more. Untick a folder to leave its samples out."
            self.in_desc.setText(("Pick the folder with your FASTQ files, or with existing pipeline output (Cell Ranger, STARsolo, …). ursoDATA sees which it is and sets the experiment below. " if not self.folders else "")
                                 + ("FASTQ files are grouped by sample name, one row per sample." if self.fq()
                                  else f"Results: one sub-folder per sample. Each sample's folder can be {SRC_HINT.get(src, 'the output folder.')}") + more)
            QTimer.singleShot(0, self.update_about)
            self.folder_list.clear(); live0 = {skey(r) for r in self.model.rows}
            for f in self.folders:
                ss = [r for r in self.scanned if self.src_of.get(skey(r)) == f]; k = sum(1 for r in ss if skey(r) in live0)
                it = QListWidgetItem(self.style().standardIcon(self.style().StandardPixmap.SP_DirIcon), f"{short_path(f)}    {k}/{len(ss)}" if ss else f"{short_path(f)}    VDJ")
                it.setData(Qt.UserRole, f); it.setToolTip(f)
                if ss:
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(Qt.Unchecked if k == 0 else (Qt.Checked if k == len(ss) else Qt.PartiallyChecked))
                    if k == 0: it.setForeground(self.palette().color(QPalette.PlaceholderText))
                self.folder_list.addItem(it)
            self.folder_list.setFixedHeight(min(6, max(1, len(self.folders))) * ((self.folder_list.sizeHintForRow(0) if self.folders else 24) + 4) + 12)
            has = bool(self.folders)
            for w in (self.folder_list, self.rm_folder, self.clear_btn): w.setVisible(has)
            live = {skey(r) for r in self.model.rows}; n = len(self.scanned); on = sum(1 for r in self.scanned if skey(r) in live)
            self.sample_tree.clear()
            show = has and n > 0
            for w in (self.sample_tree, self.sel_all, self.sel_none): w.setVisible(show)
            if not show:
                QTimer.singleShot(0, self._chem_maybe_detect)
                self.in_sum.setText("Only VDJ folders here. Add the gene-expression (GEX) folder too." if has and self.vdj else "No data chosen yet.")
            else:
                nf = len(self.folders)
                self.in_sum.setText(f"<b>{on} of {n} sample{'s' if n > 1 else ''}</b> selected from {nf} folder{'s' if nf > 1 else ''}. Untick any you don't want; add details (condition, batch, …) in Sample info.")
                pc = next((c for c in ("path", "fastq_dir", "fastq_1") if c in self.model.cols), None)
                for r in self.scanned:
                    it = QTreeWidgetItem([str(r.get("sample_id") or "(no id)"), "", ""])
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(0, Qt.Checked if skey(r) in live else Qt.Unchecked)
                    it.setData(0, Qt.UserRole, r)
                    val = str(r.get(pc, "")) if pc else ""; f0 = self.src_of.get(skey(r))
                    if val:   # show the sample's folder and up to 4 folders above it
                        parts = Path(val).parts; val = ("…/" if len(parts) > 5 else "") + "/".join(parts[-5:]).replace("//", "/")
                    it.setText(2, val); it.setToolTip(2, str(r.get(pc, "")) if pc else "")
                    self.sample_tree.addTopLevelItem(it)
                    t = self.type_of.get(skey(r))
                    if t: self.sample_tree.setItemWidget(it, 1, Badge(t))
                self._sample_col_fit(saved=True); QTimer.singleShot(0, self._sample_tree_fit)
                QTimer.singleShot(400, self._chem_maybe_detect)
            # VDJ
            self.vdj_box.setVisible(bool(self.vdj)); self.vdj_tree.clear()
            if self.vdj:
                samp = [r for r in self.scanned if r.get("path")]
                self.vdj_title.setText(f"VDJ folders (BCR / TCR)  ·  {len(self.vdj)} found, {sum(v['on'] for v in self.vdj)} attached")
                for v in self.vdj:
                    it = QTreeWidgetItem([v["name"], "", ""]); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(0, Qt.Checked if v["on"] else Qt.Unchecked); it.setData(0, Qt.UserRole, v); self.vdj_tree.addTopLevelItem(it)
                    self.vdj_tree.setItemWidget(it, 1, Badge(v["chain"]))
                    cb = QComboBox(); cb.addItem("(choose sample)", "")
                    for r in samp: cb.addItem(str(r.get("sample_id")), r["path"])
                    i = cb.findData(v["target"]); cb.setCurrentIndex(i if i >= 0 else 0)
                    cb.currentIndexChanged.connect(lambda _i, v=v, cb=cb: (v.__setitem__("target", cb.currentData()), v.__setitem__("on", bool(cb.currentData())), QTimer.singleShot(0, self.vdj_apply)))
                    self.vdj_tree.setItemWidget(it, 2, cb)
        finally:
            self._rendering = False
        self.update_nav()

    # ------------------------------------------------------------ page 2: reference
    def _page_refs(self, title, sub):
        p = self.page(title, sub); v = p.body
        # Pipeline output (Cell Ranger, STARsolo, ...): the genome is optional, it only adds gene annotation
        self.ref_opt = QFrame(); self.ref_opt.setObjectName("refopt")
        self.ref_opt.setStyleSheet(f"QFrame#refopt {{ border: 1px solid palette(mid); border-left: 4px solid {ACCENT}; border-radius: 8px; }}"); ov = QVBoxLayout(self.ref_opt); ov.setContentsMargins(14, 10, 14, 10)
        lab = QLabel("<b>Optional for pipeline output.</b> Cell Ranger and the other pipelines already stored each gene's symbol and ID, "
                     "and mitochondrial / ribosomal flags (for % mt) come from the gene names. A genome's annotation (GTF) adds gene types "
                     "(protein-coding, lncRNA …) and chromosomes. Nothing is aligned, so no index is needed.")
        lab.setWordWrap(True); lab.setTextFormat(Qt.RichText); ov.addWidget(lab)
        self.ref_skip = QCheckBox("Skip the reference genome (use the gene names already in the output)"); ov.addWidget(self.ref_skip)
        self.ref_skip.toggled.connect(self._ref_skip_changed); v.addWidget(self.ref_opt); self.ref_opt.hide()
        box, b = card("Reference genome & annotation", "Tick one species, or two or more if one sample has cells from several species (xenograft / barnyard). "
                      "Built-in genomes download on demand (FASTA + GTF); the GTF also supplies gene symbols, biotypes and mitochondrial / ribosomal flags.")
        self.ref_card = box
        uh = QHBoxLayout(); uh.addWidget(QLabel("Using")); self.ref_using = h2("–"); uh.addWidget(self.ref_using); uh.addStretch(1); b.addLayout(uh)
        gh = QHBoxLayout(); gh.addWidget(QLabel("Genome folder"))
        self.ref_dir_lbl = QLabel(""); self.ref_dir_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse); gh.addWidget(self.ref_dir_lbl, 1)
        for lbl, fn in (("Change…", self.change_ref_dir), ("Open", lambda: reveal(R.ref_root(), folder=True))):
            x = QPushButton(lbl); x.clicked.connect(fn); gh.addWidget(x)
        self.ref_dir_reset = QPushButton("Use default"); self.ref_dir_reset.clicked.connect(lambda: self.change_ref_dir(reset=True)); gh.addWidget(self.ref_dir_reset)
        b.addLayout(gh); self._show_ref_dir()
        hh = QHBoxLayout(); self.ref_hint = QLabel(""); self.ref_hint.setWordWrap(True); hh.addWidget(self.ref_hint, 1)
        self.mix_btn = QPushButton("Build combined reference"); self.mix_btn.setObjectName("primary"); self.mix_btn.clicked.connect(self.build_mix); hh.addWidget(self.mix_btn)
        b.addLayout(hh)
        self.ref_tree = QTreeWidget(); self.ref_tree.setHeaderLabels(["Use", "Genome", "Release", "Status", "", "Indexes"]); self.ref_tree.setRootIsDecorated(False)
        self.ref_tree.setMinimumHeight(190); self.ref_tree.header().setSectionResizeMode(1, QHeaderView.Stretch); self.ref_tree.setAlternatingRowColors(True)
        self.ref_tree.itemChanged.connect(self._ref_toggled); b.addWidget(self.ref_tree)
        # Aligner indexes of one genome: a small table with a status and a Build button per tool
        self.idx_tool = QComboBox(); self.idx_tool.addItems(["star", "kb", "simpleaf", "salmon", "kallisto", "hisat2"]); self.idx_tool.hide()
        self.idx_title = QLabel(""); self.idx_title.setTextFormat(Qt.RichText); b.addWidget(self.idx_title)
        self.idx_table = QTreeWidget(); self.idx_table.setRootIsDecorated(False); self.idx_table.setAlternatingRowColors(True)
        self.idx_table.setHeaderLabels(["Index", "Used for", "Status", "Human genome: time · memory", ""])
        self.idx_table.setSelectionMode(QAbstractItemView.NoSelection); self.idx_table.setFocusPolicy(Qt.NoFocus)
        b.addWidget(self.idx_table)
        self.ref_tree.currentItemChanged.connect(lambda *_: self.refresh_idx_table())
        self.idx_tool.currentTextChanged.connect(lambda *_: self.refresh_idx_table())
        self.idx_help = QLabel(""); self.idx_help.setObjectName("help"); self.idx_help.setWordWrap(True); self.idx_help.setTextFormat(Qt.RichText); b.addWidget(self.idx_help)
        self.idx_tool.currentTextChanged.connect(lambda *_: self._idx_explain()); self._idx_explain()
        b.addWidget(dim("Download fetches the genome from Ensembl / GENCODE. Upload files installs it from a FASTA + GTF you already have."))
        v.addWidget(box)
        box, b = card("Add your own genome", H.CARDS["own_genome"] + " (.gz accepted; chromosome names must match between the two files.)")
        fl = FormLayout(); b.addLayout(fl)
        self.cr_name = QLineEdit(); self.cr_name.setPlaceholderText("e.g. pig_custom"); fl.addRow("Name", self.cr_name)
        self.cr_species = QLineEdit("other"); fl.addRow("Species label", self.cr_species)
        w, self.cr_fasta = path_row(".fa / .fa.gz", folder=False, parent=self, caption="Genome FASTA"); fl.addRow("Genome FASTA", w)
        w, self.cr_gtf = path_row(".gtf / .gtf.gz", folder=False, parent=self, caption="Annotation GTF"); fl.addRow("Annotation GTF", w)
        x = QPushButton("Register reference"); x.setObjectName("primary"); x.clicked.connect(self.add_ref); h = QHBoxLayout(); h.addWidget(x); h.addStretch(1); b.addLayout(h)
        v.addWidget(box)
        self.nav_row(v, "data", "samples")
        return p

    def _show_ref_dir(self):
        d = str(R.ref_root()); home = str(Path.home())
        self.ref_dir_lbl.setText("~" + d[len(home):] if d.startswith(home) else d); self.ref_dir_lbl.setToolTip(d)
        self.ref_dir_reset.setVisible(bool(QSettings("ursoSOFT", "ursoDATA").value("ref_dir")))

    def change_ref_dir(self, reset=False):
        """Where genomes are downloaded and indexed (several GB each; an external drive is fine). Remembered."""
        s = QSettings("ursoSOFT", "ursoDATA")
        if reset:
            s.remove("ref_dir"); os.environ.pop("URSO_REF_DIR", None)
        else:
            d = QFileDialog.getExistingDirectory(self, "Folder for genome files (FASTA, GTF and indexes)", str(R.ref_root()))
            if not d: return
            s.setValue("ref_dir", d); os.environ["URSO_REF_DIR"] = d
        self._show_ref_dir(); self.refresh_refs()

    def _ref_skip_changed(self, on=None):
        on = self.ref_skip.isChecked() and not self.fq()
        if hasattr(self, "ref_card"): self.ref_card.setEnabled(not on)
        if hasattr(self, "annotate_genes") and on != getattr(self, "_skip_prev", False):   # only when skipping is switched
            self.annotate_genes.setChecked(not on); self.annotate_genes.setEnabled(not on)
        self._skip_prev = on
        if hasattr(self, "threads"): self.update_nav()

    def ref_skipped(self):
        return hasattr(self, "ref_skip") and self.ref_skip.isChecked() and not self.fq()

    def reference(self):
        if len(self.pick) == 1: return self.pick[0]
        c = self.combo_of(self.pick); return c["name"] if c else ""

    def combo_of(self, p):
        return next((r for r in self.refs if r.get("combined") and len(r.get("parts") or []) == len(p) and all(x in r["parts"] for x in p)), None)

    def refresh_refs(self, first=False):
        self.refs = R.list_refs(); singles = [r for r in self.refs if not r.get("combined")]
        if first and not self.pick:
            r0 = next((r for r in singles if r["ready"]), None); self.pick = [r0["name"] if r0 else "human"]
        sel = self.ref_tree.currentItem().data(1, Qt.UserRole) if self.ref_tree.currentItem() else None
        self._rendering = True; self.ref_tree.clear(); actw = acth = 0
        if not hasattr(self, "_ref_actw"):   # widest button cell (Download + Upload files), measured once
            probe = QWidget(); ph = QHBoxLayout(probe); ph.setContentsMargins(4, 2, 4, 2); ph.setSpacing(6)
            for lbl in ("Download", "Upload files"): ph.addWidget(QPushButton(lbl))
            self._ref_actw = probe.sizeHint().width(); probe.deleteLater()
        for r in singles:
            idx = R.built_indexes(r["dir"]) if r["ready"] else []
            it = QTreeWidgetItem(["", r["label"], str(r["release"]), "✓ installed" if r["ready"] else "not downloaded", "", ", ".join(idx) or ("none yet" if r["ready"] else "")])
            it.setToolTip(5, ("Built indexes (reused by every run): " + ", ".join(idx)) if idx else "No aligner index built yet. Run builds the one it needs, or use Build below.")
            it.setForeground(5, QColor("#3fb950" if idx else "#8b949e"))
            it.setToolTip(1, f"name: {r['name']}   species: {r['species']}")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(0, Qt.Checked if r["name"] in self.pick else Qt.Unchecked)
            it.setData(1, Qt.UserRole, r["name"]); it.setForeground(3, QColor("#3fb950" if r["ready"] else "#e2b34d"))
            self.ref_tree.addTopLevelItem(it)
            # every row gets a button cell, so the table keeps the same columns before and after a download
            cell = QWidget(); ch = QHBoxLayout(cell); ch.setContentsMargins(4, 2, 4, 2); ch.setSpacing(6)
            acts = ((("Download", self.fetch_ref), ("Upload files", self.upload_ref)) if not r["ready"]
                    else (("Open folder", lambda n, d=r["dir"]: reveal(d)),))
            for lbl, fn in acts:
                x = QPushButton(lbl); x.setCursor(Qt.PointingHandCursor); x.clicked.connect(lambda _=False, fn=fn, n=r["name"]: fn(n)); ch.addWidget(x)
            ch.addStretch(1); self.ref_tree.setItemWidget(it, 4, cell)
            actw = max(actw, cell.sizeHint().width()); acth = max(acth, cell.sizeHint().height())
            if r["name"] == sel: self.ref_tree.setCurrentItem(it)
        self._rendering = False
        hd = self.ref_tree.header(); hd.setStretchLastSection(False)
        fm = self.ref_tree.fontMetrics(); pad = 28
        widths = {0: max(hd.sectionSizeHint(0), self.ref_tree.sizeHintForColumn(0)) + 8,
                  2: max(fm.horizontalAdvance("Release"), fm.horizontalAdvance("M38"), self.ref_tree.sizeHintForColumn(2)) + pad,
                  3: max(fm.horizontalAdvance("not downloaded"), fm.horizontalAdvance("✓ installed")) + pad,
                  4: max(actw, self._ref_actw) + 8}
        self._ref_actw = widths[4] - 8           # never shrinks, so the table doesn't jump after a download
        for c, w in widths.items(): hd.setSectionResizeMode(c, QHeaderView.Fixed); self.ref_tree.setColumnWidth(c, w)
        if hd.visualIndex(5) != 4: hd.moveSection(hd.visualIndex(5), 4)   # Indexes before the buttons
        hd.setSectionResizeMode(5, QHeaderView.Fixed)
        self.ref_tree.setColumnWidth(5, max(fm.horizontalAdvance("Indexes"), fm.horizontalAdvance("star, kb, simpleaf"), self.ref_tree.sizeHintForColumn(5)) + pad)
        hd.setSectionResizeMode(1, QHeaderView.Stretch)
        self._ref_acth = acth
        QTimer.singleShot(0, self._ref_fit)
        self.apply_pick(); self.refresh_idx_table()

    def _ref_fit(self):
        """Show every genome without an inner scrollbar, using the real row heights."""
        t = self.ref_tree; n = t.topLevelItemCount()
        rows = sum(max(t.visualItemRect(t.topLevelItem(i)).height(), self._ref_acth + 2, 30) for i in range(n))
        t.setFixedHeight(t.header().sizeHint().height() + rows + 2 * t.frameWidth() + 6)

    def _ref_toggled(self, it, col):
        if col != 0 or self._rendering: return
        n = it.data(1, Qt.UserRole); singles = [r["name"] for r in self.refs if not r.get("combined")]
        if it.checkState(0) == Qt.Checked: self.pick = [x for x in singles if x == n or x in self.pick]
        elif len(self.pick) > 1: self.pick = [x for x in self.pick if x != n]
        QTimer.singleShot(0, self.refresh_refs)

    def apply_pick(self):
        p = self.pick; self.ref_using.setText(" + ".join(p) or "–")
        miss = [n for n in p if not next((r for r in self.refs if r["name"] == n), {}).get("ready")]
        self.mix_btn.hide(); obj = ""
        if len(p) == 1:
            txt, obj = ("Not installed yet. Download it, or install it from your own files with Upload files, before running a FASTQ job.", "warn") if miss else ("✓  Installed and ready.", "ok")
        else:
            c = self.combo_of(p)
            if c: txt, obj = f"✓  Combined reference {c['name']} is ready. Chromosomes and genes carry a species prefix; each cell gets a species label (or mixed for doublets) plus frac_<genome> columns.", "ok"
            elif miss: txt, obj = f"Install {', '.join(miss)} first (Download or Upload files), then build the combined reference.", "warn"
            else:
                txt = f"These {len(p)} genomes need to be combined into one reference once (a few minutes; aligning to it needs more memory, about 64 GB for human + mouse with Cell Ranger)."
                self.mix_btn.setText("Building…" if self.mix_busy else f"Build {' + '.join(p)}"); self.mix_btn.setEnabled(not self.mix_busy); self.mix_btn.show()
        self.ref_hint.setText(txt); self.ref_hint.setObjectName(obj); self.ref_hint.style().unpolish(self.ref_hint); self.ref_hint.style().polish(self.ref_hint)
        if hasattr(self, "threads"): self.update_nav()

    def set_ref(self, name):
        r = next((x for x in R.list_refs() if x["name"] == name), None)
        self.pick = (list(r.get("parts") or []) if r and r.get("combined") else [name]); self.refresh_refs()

    def _sel_ref(self):
        it = self.ref_tree.currentItem()
        if not it: QMessageBox.information(self, "Reference", "Select a genome in the table first."); return None
        return it.data(1, Qt.UserRole)

    def fetch_ref(self, n=None):
        n = n or self._sel_ref()
        if n: self.bg(f"Download {n}", lambda log: R.fetch(n, log=log), after=self.refresh_refs)

    def upload_ref(self, n=None):
        n = n or self._sel_ref()
        if not n: return
        r = next(x for x in self.refs if x["name"] == n)
        if not r.get("builtin"):
            return QMessageBox.information(self, "Upload files", "Upload files is for the built-in species. For your own genome use Add your own genome below.")
        d = QDialog(self); d.setWindowTitle(f"Install {r['label']} from your files"); d.resize(640, 220); v = QVBoxLayout(d)
        v.addWidget(dim("Use genome files you already have instead of downloading. They are installed as this built-in reference (.gz is fine)."))
        fl = FormLayout(); v.addLayout(fl)
        w1, fa = path_row(folder=False, parent=d, caption="Genome FASTA"); w2, gt = path_row(folder=False, parent=d, caption="Annotation GTF")
        fl.addRow("Genome FASTA", w1); fl.addRow("Annotation GTF", w2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.button(QDialogButtonBox.Ok).setText("Install"); v.addWidget(bb)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        if d.exec() != QDialog.Accepted: return
        if not (fa.text() and gt.text()): return QMessageBox.warning(self, "Upload files", "Choose both a FASTA and a GTF file.")
        f, g = fa.text(), gt.text()
        self.bg(f"Install {n} from your files", lambda log: R.install_builtin(n, f, g, log=log), after=lambda: self.set_ref(n))

    IDX_NEEDS = {"star": ["STAR"], "hisat2": ["hisat2-build"], "salmon": ["salmon", "gffread"],
                 "kallisto": ["kallisto", "gffread"], "kb": ["kb"], "simpleaf": ["simpleaf"]}

    IDX_FOR_ASSAY = {"singlecell": ["star", "kb", "simpleaf"], "bulk": ["star", "salmon", "kallisto", "hisat2"], "spatial": []}
    IDX_USE = {"star": "STARsolo (single-cell), STAR (bulk)", "kb": "kallisto | bustools (single-cell)",
               "simpleaf": "alevin-fry (single-cell)", "salmon": "Salmon (bulk)", "kallisto": "Kallisto (bulk)", "hisat2": "HISAT2 (bulk)"}

    def _idx_genome(self):
        """The genome the index table is about: the highlighted row, else the first ticked genome."""
        p = getattr(self, "pick", None) or []
        if len(p) > 1:   # several species: the run aligns to their combined reference, which has its own indexes
            c = self.combo_of(p); return c["name"] if c else "__combo_missing__"
        it = self.ref_tree.currentItem() if hasattr(self, "ref_tree") else None
        return it.data(1, Qt.UserRole) if it else (p[0] if p else None)

    def refresh_idx_table(self):
        if not hasattr(self, "idx_table"): return
        n = self._idx_genome(); r = next((x for x in getattr(self, "refs", []) if x["name"] == n), None)
        t = self.idx_table; t.clear()
        a = self.assay() if hasattr(self, "assay_g") else "singlecell"
        kinds = self.IDX_FOR_ASSAY.get(a, [])
        need = bool(kinds) and (self.fq() if hasattr(self, "assay_g") else True)
        for w in (self.idx_title, self.idx_help): w.setVisible(need)
        self.ref_tree.setColumnHidden(5, not need)
        if not need:   # pipeline output or spatial data: nothing is aligned, so no index section at all
            t.hide(); return
        if n == "__combo_missing__":
            self.idx_title.setText(f"<b>Aligner indexes for {' + '.join(self.pick)}</b>  <span style='color:#e2b34d'>"
                                   "(build the combined reference above first; its indexes are listed here after that)</span>"); t.hide(); return
        if not r:
            self.idx_title.setText("<b>Aligner indexes</b>"); t.hide(); return
        t.show(); label = r.get("label", n)
        self.idx_title.setText(f"<b>Aligner indexes for {label}</b>" + ("" if r.get("ready") else "  <span style='color:#e2b34d'>(download the genome first)</span>"))
        built = set(R.built_indexes(r["dir"])) if r.get("ready") else set()
        building = {k[k.rfind("(") + 1:-1] for k in getattr(self, "tasks", {}) if f"ndex {n} (" in k}
        want = self.idx_tool.currentText() if self.fq() else ""
        bw = bh = 0
        for k in kinds:
            name, tm, mem, disk = self.IDX_INFO.get(k, (k, "", "", ""))
            miss = [x for x in self.IDX_NEEDS.get(k, []) if not shutil.which(x)]
            if k in built: st, col = "✓ built", "#3fb950"
            elif k in building: st, col = "building…", ACCENT
            elif miss: st, col = "not built (" + " + ".join(miss) + " not installed)", "#e2b34d"
            else: st, col = "not built", "#8b949e"
            use = {"singlecell": "STARsolo (single-cell)", "bulk": "STAR (bulk)"}.get(a) if k == "star" else self.IDX_USE.get(k, "")
            if k == "star" and a == "bulk": name = "STAR"
            it = QTreeWidgetItem([("▶ " if k == want else "") + name, use, st, f"{tm} · {mem.replace(' of memory', '')}"])
            it.setForeground(2, QColor(col)); it.setToolTip(1, use); it.setToolTip(2, st)
            if k == want:
                f = it.font(0); f.setBold(True); it.setFont(0, f); it.setForeground(0, QColor(ACCENT)); it.setToolTip(0, "Your run uses this index")
            t.addTopLevelItem(it)
            cell = QWidget(); ch = QHBoxLayout(cell); ch.setContentsMargins(4, 2, 4, 2)
            if k in built:
                x = QPushButton("Open folder"); x.clicked.connect(lambda _=False, d=Path(r["dir"]) / "index" / k: reveal(d))
            else:
                x = QPushButton("Install + build" if miss else "Build"); x.setEnabled(bool(r.get("ready")) and k not in building)
                x.clicked.connect(lambda _=False, k=k, n=n: self.build_idx(k, n))
            x.setCursor(Qt.PointingHandCursor); ch.addWidget(x); ch.addStretch(1); t.setItemWidget(it, 4, cell)
            bw = max(bw, cell.sizeHint().width()); bh = max(bh, cell.sizeHint().height())
        hd = t.header(); hd.setStretchLastSection(False)
        for c in (0, 2, 3): t.resizeColumnToContents(c); t.setColumnWidth(c, t.columnWidth(c) + 16)
        hd.setSectionResizeMode(1, QHeaderView.Stretch)
        probe = QPushButton("Install + build"); t.setColumnWidth(4, max(bw, probe.sizeHint().width() + 16) + 8); probe.deleteLater()
        rh = max(t.sizeHintForRow(0), bh + 2, 30)
        t.setFixedHeight(hd.sizeHint().height() + t.topLevelItemCount() * rh + 2 * t.frameWidth() + 6)

    def build_idx(self, t=None, n=None):
        t = t or self.idx_tool.currentText(); n = n or self._sel_ref(); th = self.threads.value()
        if not n: return
        self.tools = detect_tools()
        miss = [x for x in self.IDX_NEEDS.get(t, []) if not shutil.which(x)]
        if miss:
            info = install_info()
            if not info["available"]:
                QMessageBox.warning(self, "Build index", f"Building a {t} index needs {' and '.join(miss)}, which {'is' if len(miss) == 1 else 'are'} not installed.\n\n{info['reason']}"); return
            if QMessageBox.question(self, "Build index", f"Building a {t} index needs {' and '.join(miss)}, which {'is' if len(miss) == 1 else 'are'} not installed yet.\n\n"
                                    "Install it now (a few minutes) and then build the index?") != QMessageBox.Yes: return
            def fn(log):
                install_tools(miss, log=log); R.build_index(n, t, th, log=log)
            def after():
                self.tools = detect_tools(); self.refresh_tools(); self.refresh_refs()
            self.bg(f"Install {', '.join(miss)} + index {n} ({t})", fn, after=after); self.refresh_idx_table(); return
        self.bg(f"Index {n} ({t})", lambda log: R.build_index(n, t, th, log=log), after=self.refresh_refs); self.refresh_idx_table()

    def build_mix(self):
        parts = list(self.pick); self.mix_busy = True; self.apply_pick()
        def fn(log):
            try: R.build_combined(parts, log=log)
            finally: self.mix_busy = False
        self.bg("Combine references " + " + ".join(parts), fn, after=self.refresh_refs)

    def add_ref(self):
        try: R.add_custom(self.cr_name.text().strip(), self.cr_fasta.text(), self.cr_gtf.text(), self.cr_species.text() or "other", log=self.log)
        except Exception as e: return QMessageBox.warning(self, "Add reference", str(e))
        self.set_ref(self.cr_name.text().strip()); self.status.showMessage("Reference registered", 5000)

    # ------------------------------------------------------------ page 3: sample info
    def _page_samples(self, title, sub):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(36, 24, 36, 16); v.setSpacing(10)
        v.addWidget(h1(title)); v.addWidget(dim(sub))
        t = dim("Every column is copied to each cell's metadata, so you can colour and split by condition, batch, donor and so on later." + " Double-click a cell to edit, paste from Excel with Cmd/Ctrl+V, right-click for more (fill down, add / rename columns). Columns marked * are required; problems show in red and are listed under the table (double-click one to jump to its cell).")
        v.addWidget(self.abouts["samples"])
        tb = QHBoxLayout()
        for lbl, fn, tip in (("+ Row", lambda: self.model.add_row(), "Add a row at the end"),
                        ("− Row", lambda: self.sheet.delete_selected_rows(), "Delete the selected row(s)"),
                        ("+ Column", lambda: self.sheet.add_column(), "Add a column (e.g. donor, age, treatment)"),
                        ("− Column", lambda: self.sheet.delete_selected_columns(), "Delete the selected column(s)"),
                        ("Fill from folder…", lambda: self.choose_data(False), ""), ("Reset", self.load_template, ""), ("Import…", self.import_sheet, "")):
            b = QPushButton(lbl); b.clicked.connect(fn); b.setToolTip(tip); tb.addWidget(b)
        ex = QPushButton("Export ▾"); m = QMenu(ex)
        for e, lbl in (("csv", "CSV"), ("tsv", "TSV"), ("xlsx", "Excel (.xlsx)")): m.addAction(lbl, lambda e=e: self.export_sheet(e))
        ex.setMenu(m); tb.addWidget(ex); tb.addStretch(1); v.addLayout(tb)
        self.sheet = SheetView(self.model); v.addWidget(self.sheet, 1)
        v.addWidget(self.problems)
        ft = QHBoxLayout(); ft.addWidget(dim("Double-click or type to edit · ⌘/Ctrl+V pastes a block from Excel · ⌘/Ctrl+D fills down · right-click for more"), 1)
        b = QPushButton("←  Reference genome"); b.clicked.connect(lambda: self.go("refs")); ft.addWidget(b)
        b = QPushButton("Next: Options  →"); b.setObjectName("primary"); b.clicked.connect(lambda: self.go("options")); ft.addWidget(b)
        v.addLayout(ft)
        return w

    def spec(self): return {c["name"]: c for c in M.TEMPLATES[self.kind]}

    def load_template(self):
        self._reset_data(); df = M.blank(self.kind, 4)
        self.model.set_data(list(df.columns), df.to_dict("records"), self.spec()); self.render_data()

    def validate_soon(self): self.vtimer.start()

    def validate(self):
        iss = M.validate(pd.DataFrame(self.model.rows, columns=self.model.cols), self.kind) if self.model.rows else []
        self.issues = iss; self.model.mark(iss); self.problems.clear()
        for x in iss:
            it = QListWidgetItem(f"{'⛔' if x['level'] == 'error' else '⚠'}  row {x['row'] + 1 if x['row'] is not None else '-'} · {x['column']}: {x['message']}")
            it.setForeground(QColor("#f0716b" if x["level"] == "error" else "#e2b34d")); it.setData(Qt.UserRole, (x["row"], x["column"])); self.problems.addItem(it)
        self.problems.setVisible(bool(iss)); self.update_nav()

    def _jump_problem(self, it):
        row, col = it.data(Qt.UserRole) or (None, None)
        if row is None: return
        self.go("samples"); c = self.model.cols.index(col) if col in self.model.cols else 0
        ix = self.model.index(row, c); self.sheet.setCurrentIndex(ix); self.sheet.scrollTo(ix); self.sheet.setFocus()

    def import_sheet(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import sample sheet", str(Path.home()), "Sheets (*.csv *.tsv *.txt *.xlsx);;All files (*)")
        if not p: return
        try: df = M.read_sheet(p)
        except Exception as e: return QMessageBox.warning(self, "Import", str(e))
        self.model.set_data(list(df.columns), [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")], self.spec()); self.go("samples")

    def export_sheet(self, ext):
        p, _ = QFileDialog.getSaveFileName(self, "Export sample sheet", str(Path.home() / f"sample_metadata.{ext}"))
        if p: M.write_sheet(pd.DataFrame(self.model.rows, columns=self.model.cols), p); self.status.showMessage(f"Saved {p}", 5000)

    # ------------------------------------------------------------ page 4: options
    def _page_options(self, title, sub):
        p = self.page(title, sub); v = p.body
        box, b = card("Quantification", H.CARDS["quant"]); self.quant_card = box; self.qform = fl = FormLayout(); b.addLayout(fl); self.opt_rows = {}
        def row(key, label, w, hint=None):
            box = with_hint(w, hint) if hint else w
            fl.addRow(label, box); self.opt_rows[key] = box; return w
        self.include_unspliced = row("unspl", "Velocity layers", QCheckBox("Include spliced, unspliced and ambiguous layers"), "include_unspliced"); self.include_unspliced.setChecked(True)
        self.unspl_note = QLabel("⚠  " + 'Velocity layers (spliced / unspliced) are not available when you start from existing pipeline output such as Cell Ranger: those files only hold total counts. To get them, choose <b>Start from: FASTQ files</b> and quantify with STARsolo, Kallisto | bustools (nac or lamanno) or Alevin-fry. If your output already contains them (STARsolo with a Velocyto folder, kb nac / lamanno output), they are kept automatically.'); self.unspl_note.setWordWrap(True); self.unspl_note.setTextFormat(Qt.RichText)
        self.unspl_note.setObjectName("help"); self.unspl_note.setStyleSheet(f"QLabel#help {{ border-left: 3px solid #e2b34d; }}"); row("unsplnote", "Velocity layers", self.unspl_note)
        self.kb_workflow = row("kb", "Kallisto workflow", QComboBox(), "kb_workflow"); self.kb_workflow.addItems(["nac", "lamanno", "standard"])
        self.kb_filter = row("kbf", "bustools filtering", QCheckBox("Remove empty droplets"), "kb_filter"); self.kb_filter.setChecked(True)
        self.alevin_resolution = row("af1", "Alevin-fry resolution", QComboBox(), "alevin_resolution"); self.alevin_resolution.addItems(["cr-like", "cr-like-em", "parsimony", "trivial"])
        self.alevin_cells = row("af2", "Alevin-fry cell calling", QComboBox(), "alevin_cells"); self.alevin_cells.addItems(["unfiltered-pl", "knee", "expect-cells", "forced-cells"])
        self.alevin_cells.currentIndexChanged.connect(lambda *_: self._wl_refresh())
        self.star_bam = row("star1", "STARsolo BAM", QCheckBox("Write sorted BAM (slower, larger)"), "star_bam")
        self.expect_cells = row("exp", "Expected cells", QSpinBox(), "expect_cells"); self.expect_cells.setRange(0, 1_000_000); self.expect_cells.setSpecialValueText("automatic")
        self.matrix = row("matrix", "Matrix to load", QComboBox(), "matrix"); self.matrix.addItem("filtered (cells called by the pipeline)", "filtered"); self.matrix.addItem("raw (all barcodes)", "raw")
        self.hd_bin = row("hd", "Visium HD bin", QComboBox(), "hd_bin")
        for val, lbl in (("0", "standard Visium"), ("2", "2 µm"), ("8", "8 µm"), ("16", "16 µm")): self.hd_bin.addItem(lbl, val)
        self.bulk_strand = row("strand", "Bulk strandedness", QComboBox(), "bulk_strand"); self.bulk_strand.addItems(["unstranded", "forward", "reverse"])
        self.fastqc = row("fq", "Quality reports", QCheckBox("FastQC + MultiQC"), "fastqc"); self.fastqc.setChecked(True)
        v.addWidget(box)
        box, b = card("Objects & annotation", H.CARDS["objects"]); fl = FormLayout(); b.addLayout(fl)
        self.split_layers = QCheckBox("Split layers per sample (counts.<sample>, …)"); self.split_layers.setChecked(True); fl.addRow("Seurat layers", with_hint(self.split_layers, "split_layers"))
        self.normalize = QCheckBox("Add normalized data layers"); self.normalize.setChecked(True); fl.addRow("", with_hint(self.normalize, "normalize"))
        def _seurat_opts(*_):
            on = self.f_rds.isChecked()
            for x in (self.split_layers, self.normalize):
                x.setEnabled(on); x.setToolTip("" if on else "Only for the Seurat .rds output: tick Seurat v5 (.rds) under Project & outputs to use it.")
        self.f_rds.toggled.connect(_seurat_opts); _seurat_opts()
        self.annotate_genes = QCheckBox("Annotate genes from the GTF"); self.annotate_genes.setToolTip("Gene symbols, biotype, MT / ribosomal flags, percent.mt"); self.annotate_genes.setChecked(True); fl.addRow("Annotation", with_hint(self.annotate_genes, "annotate_genes"))
        gn = QHBoxLayout(); self.gn_sym = QCheckBox("Gene symbol"); self.gn_ens = QCheckBox("Ensembl ID"); self.gn_oth = QCheckBox("Other GTF IDs:")
        self.gn_sym.setChecked(True); self.gn_ens.setChecked(True)
        self.gene_attr = QLineEdit(); self.gene_attr.setPlaceholderText("e.g. entrez_id, gene_type"); self.gene_attr.setEnabled(False)
        gv = QVBoxLayout(); gv.setSpacing(8); gn.setSpacing(24); gn.addWidget(self.gn_sym); gn.addWidget(self.gn_ens); gn.addStretch(1); gv.addLayout(gn)
        g2 = QHBoxLayout(); g2.addWidget(self.gn_oth); g2.addWidget(self.gene_attr, 1); gv.addLayout(g2); fl.addRow("Gene IDs", with_hint(gv, "gene_names"))
        rh_ = QHBoxLayout(); self.gene_rows = QComboBox(); self.gene_rows.setMinimumWidth(220); rh_.addWidget(self.gene_rows); rh_.addStretch(1); fl.addRow("Row names", rh_)
        for x in (self.gn_sym, self.gn_ens, self.gn_oth): x.toggled.connect(lambda *_: self._gene_opts())
        self.gene_attr.editingFinished.connect(self._gene_opts); self._gene_opts()
        w, self.celltype_reference = path_row(".h5ad, optional", False, self); fl.addRow("Cell-type reference", with_hint(w, "celltype_reference"))
        self.celltype_label_key = QLineEdit("cell_type"); fl.addRow("Label column", with_hint(self.celltype_label_key, "celltype_label_key"))
        w, self.celltype_markers = path_row(".json, optional", False, self); fl.addRow("Marker genes", with_hint(w, "celltype_markers"))
        w, self.cell_metadata = path_row(".csv / .tsv, first column = barcode", False, self); fl.addRow("Per-cell metadata", with_hint(w, "cell_metadata"))
        v.addWidget(box)
        box, b = card("Compute", H.CARDS["compute"]); self.compute_card = box; fl = FormLayout(); b.addLayout(fl)
        from .. import sysinfo; si = sysinfo.summary(); rows0 = fl.rowCount()
        self.threads = QSpinBox(); self.threads.setRange(1, 256); self.threads.setValue(si["threads"]); fl.addRow("Threads", with_hint(self.threads, "threads"))
        self.mem = QSpinBox(); self.mem.setRange(4, 2048); self.mem.setValue(si["mem"]); self.mem.setSuffix(" GB"); fl.addRow("Memory", with_hint(self.mem, "mem"))
        det = QLabel(f"✓ Detected on this computer: <b>{si['cores']} CPU cores</b>, <b>{si['mem_gb'] or '?'} GB memory</b>. "
                     f"Recommended: {si['threads']} threads, {si['mem']} GB. <a href='reset' style='color:{ACCENT};'>Use recommended</a>")
        det.setObjectName("ok"); det.setWordWrap(True); det.setTextFormat(Qt.RichText)
        det.linkActivated.connect(lambda *_: (self.threads.setValue(si["threads"]), self.mem.setValue(si["mem"]))); fl.insertRow(rows0, det)
        for s in (self.threads, self.mem): s.valueChanged.connect(lambda *_: self.update_nav())
        v.addWidget(box)
        self.nav_row(v, "samples", "run")
        return p

    def _fit_lbl(self, *lbls):
        for l in lbls:
            wd = l.width() if l.width() > 50 else 640
            l.setMinimumHeight(l.heightForWidth(wd))
        QTimer.singleShot(0, lambda: [l.setMinimumHeight(l.heightForWidth(l.width())) for l in lbls if l.width() > 50])

    def _wl_needed(self):
        if not (self.assay() == "singlecell" and self.fq()): return False
        b = self.backend.currentData()
        return b == "starsolo" or (b == "alevin" and hasattr(self, "alevin_cells") and self.alevin_cells.currentText() == "unfiltered-pl")

    def _wl_changed(self, txt):
        if txt.strip(): QSettings("ursoSOFT", "ursoDATA").setValue("whitelist_dir", txt.strip())
        self._wl_refresh()

    def _wl_name(self):
        """Whitelist the detected chemistry needs (most common over the samples); 10x 3' v3 until detected."""
        from collections import Counter
        ws = [r["whitelist"] for r in self.chem_res.values() if isinstance(r, dict) and r.get("whitelist")]
        return Counter(ws).most_common(1)[0][0] if ws else "3M-february-2018.txt"

    def _wl_refresh(self):
        if not hasattr(self, "wl_box"): return
        sc_fq = self.assay() == "singlecell" and self.fq() and bool(self._chem_samples())
        self.chem_card.setVisible(sc_fq); self._chem_show()
        need = sc_fq and self._wl_needed(); self.dform.setRowVisible(self.wl_box, need)
        if not need: return
        QTimer.singleShot(0, self._wl_refresh_fit)
        if not self.chem_res:   # still detecting: no guess, no button yet
            self.wl_dl.setVisible(False); self.wl_status.setText("<span style='color:gray'>Waiting for the chemistry, then the matching list is picked for you…</span>"); return
        from .. import chemistry as C
        txt = self.whitelist_dir.text().strip(); d = Path(txt).expanduser() if txt else None
        name = self._wl_name(); p = C.find_whitelist(name, txt or None)
        tool = "STARsolo" if self.backend.currentData() == "starsolo" else "alevin-fry (unfiltered-pl)"
        why = f"({C.WHITELISTS.get(name, (0, ''))[1]}, matches the chemistry)"
        self.wl_dl.setText(f"Download {name.replace('.txt', '')} ({C.WHITELISTS.get(name, (0,))[0]} MB)"); self.wl_dl.setVisible(p is None)
        if p:
            self.wl_status.setText(f"<span style='color:#3fb950'>✓ {name} {why}</span><br><span style='color:gray'>{p}</span>")
        elif d and not d.is_dir():
            self.wl_status.setText("<span style='color:#e2b34d'>This folder doesn't exist.</span>")
        else:
            self.wl_status.setText(f"<span style='color:#e2b34d'>{tool} needs <b>{name}</b> {why}. Not on this computer yet.</span>")

    def _wl_refresh_fit(self):
        self._fit_lbl(self.wl_status)

    def _wl_download(self, name=None):
        from .. import chemistry as C
        names = [name] if name else list(C.WHITELISTS)
        dest = self.whitelist_dir.text().strip() or None
        def job(log):
            for n in names: log(f"Whitelist {n}: {C.download_whitelist(n, dest, log=log)}")
        self.bg("Download barcode whitelist" + ("" if name else "s"), job, after=lambda: (self._wl_refresh(), self._chem_maybe_detect(force=True)))

    def _chem_samples(self):
        return [r for r in self.model.rows if r.get("fastq_dir")]

    def _chem_maybe_detect(self, force=False):
        """Detect the chemistry of the chosen FASTQ samples in the background (reads ~20,000 reads each)."""
        if not hasattr(self, "chem_box") or not (self.assay() == "singlecell" and self.fq()): return
        ss = self._chem_samples(); key = tuple((r.get("sample_id"), r.get("fastq_dir"), r.get("chemistry")) for r in ss)
        if not ss: self.chem_res = {}; self._chem_key = None; self._wl_refresh(); return
        if key == self._chem_key and not force: return
        self._chem_key = key; wl = self.whitelist_dir.text().strip() or None
        from .. import chemistry as C
        res = {}
        libs = {}
        def job(log):
            from .. import libtype as LT
            for r in ss:
                sid = r.get("sample_id")
                try: libs[sid] = LT.detect(r["fastq_dir"], r.get("fastq_prefix") or sid)["lib"]
                except Exception: libs[sid] = "GEX"
                if libs[sid] != "GEX": res[sid] = {"vdj": libs[sid]}; continue
                c = str(r.get("chemistry") or "").strip()
                if c and c.lower() not in ("auto", "detect"):
                    res[sid] = {"fixed": c}; continue
                try: res[sid] = C.detect(r["fastq_dir"], r.get("fastq_prefix") or sid, wl)
                except Exception as e: res[sid] = {"error": str(e)}
        def after():
            if key == self._chem_key: self.chem_res = {k: v for k, v in res.items() if "vdj" not in v}
            self._vdj_fastq(libs)
            self._wl_refresh()
        self.chem_lbl.setText("Detecting chemistry from the FASTQ files…")
        self.bg("Detect chemistry", job, after=after)

    def _vdj_fastq(self, libs):
        """TCR / BCR FASTQ found among the samples: badge them and untick them once (ursoDATA reads VDJ results, not VDJ FASTQ)."""
        done = getattr(self, "_vdj_seen", set()); self._vdj_seen = done; newly = []
        for r in self.scanned:
            lib = libs.get(r.get("sample_id"))
            if lib and lib != "GEX":
                self.type_of[skey(r)] = lib if lib in ("TCR", "BCR") else "VDJ"
                if skey(r) not in done: done.add(skey(r)); newly.append(r)
        if not newly: return
        drop = {skey(r) for r in newly}; live = {skey(x) for x in self.model.rows}
        self.rebuild_rows(lambda x: skey(x) in live and skey(x) not in drop); self.render_data()
        names = ", ".join(f"{r.get('sample_id')} ({self.type_of[skey(r)]})" for r in newly)
        self.in_note.setText(f"Found TCR / BCR (VDJ) FASTQ: {names}. They were unticked: ursoDATA builds the objects from gene-expression (GEX) reads. "
                             "Run cellranger vdj on them, then add its output folder to attach the clonotypes to the cells.")

    def _chem_show(self):
        res = self.chem_res
        if not res:
            self.chem_lbl.setText("Detecting chemistry from the FASTQ files…" if self._chem_samples() else "")
            self.chem_again.setVisible(False); self.chem_dl_all.setVisible(False); return
        groups = {}
        for sid, r in res.items():
            if "fixed" in r: k = f"{r['fixed']} (set in Sample info)"
            elif "error" in r: k = f"<span style='color:#e2b34d'>not detected: {r['error']}</span>"
            else: k = (f"<b>{r['label']}</b> ({r['chem']})" + ("" if r["sure"] else " <span style='color:#e2b34d'>(best guess)</span>")
                       + f"<br><span style='color:gray'>R1 {r['r1_len']} bp{', ' + r['end'] if r['end'] else ''}"
                       + (f"; {r['note']}" if r["note"] else "") + "</span>")
            groups.setdefault(k, []).append(sid)
        lines = []
        for k, sids in groups.items():
            who = "all samples" if len(groups) == 1 else ", ".join(sids)
            lines.append(f"{k}{'' if len(groups) == 1 else '  ← ' + who}")
        self.chem_lbl.setText("<br>".join(lines)); self._fit_lbl(self.chem_lbl)
        unsure = any(isinstance(r, dict) and r.get("chem") and not r.get("sure") for r in res.values())
        self.chem_again.setVisible(True); self.chem_dl_all.setVisible(unsure and not self._wl_needed())

    IDX_INFO = {   # rough figures for a human genome
        "star": ("STAR / STARsolo", "about 1 hour", "about 32 GB of memory", "about 30 GB"),
        "hisat2": ("HISAT2", "1 to 2 hours", "about 8 GB of memory", "about 4 GB"),
        "salmon": ("Salmon", "20 to 40 minutes", "about 16 GB of memory", "about 2 GB"),
        "kallisto": ("Kallisto (bulk)", "about 10 minutes", "about 8 GB of memory", "about 4 GB"),
        "kb": ("Kallisto | bustools (kb)", "30 to 60 minutes", "about 16 GB of memory", "about 10 GB"),
        "simpleaf": ("Alevin-fry (simpleaf)", "30 to 60 minutes", "about 16 GB of memory", "about 10 GB"),
    }
    IDX_FOR = {"starsolo": "star", "star": "star", "hisat2": "hisat2", "salmon": "salmon", "alevin": "simpleaf"}

    def _idx_explain(self):
        if not hasattr(self, "idx_help"): return
        t = self.idx_tool.currentText(); name, tm, mem, disk = self.IDX_INFO.get(t, (t, "", "", ""))
        self.idx_help.setText(
            "<b>Why an index?</b> An aligner can't search a 3-billion-letter genome letter by letter for every read. "
            "It first builds an <b>index</b>, a lookup table of the genome (and its genes) made for that one tool, much like the index at the back of a book. "
            "It is built <b>once per genome and tool</b>, saved next to the genome, and reused by every later run.<br>"
            f"<b>You don't have to click Build:</b> Run builds it the first time it is needed. Building it here first just gets the long wait out of the way. "
            f"For a human genome, {name} takes {tm}, needs {mem} and {disk} of disk. "
            "Starting from existing pipeline output (Cell Ranger, …) needs no index.")

    def refresh_opts(self):
        if not hasattr(self, "opt_rows"): return
        if hasattr(self, "idx_tool") and self.fq():   # pick the index that matches the chosen quantification tool
            b0 = self.backend.currentData(); t0 = "kb" if (b0 == "kallisto" and self.assay() == "singlecell") else self.IDX_FOR.get(b0, b0)
            if t0 and self.idx_tool.findText(t0) >= 0: self.idx_tool.setCurrentText(t0)
        if hasattr(self, "idx_table"): self.refresh_idx_table()   # the index list follows the experiment type
        if hasattr(self, "ref_opt"): self.ref_opt.setVisible(not self.fq()); self._ref_skip_changed()
        a, fq, b = self.assay(), self.fq(), self.backend.currentData()
        sc = a == "singlecell"
        src = self.source.currentData() or ""
        # Pipeline output: only the options that apply to the detected output type are shown
        vis = {"unspl": sc and fq, "unsplnote": False, "kb": sc and fq and b == "kallisto", "kbf": sc and fq and b == "kallisto", "af1": sc and fq and b == "alevin", "af2": sc and fq and b == "alevin",
               "star1": sc and fq and b == "starsolo", "star2": sc and fq and b == "starsolo", "exp": fq and b == "alevin",
               "matrix": not fq and a != "bulk" and src in ("cellranger", "starsolo", "kallisto", "parse", "spaceranger"),
               "hd": a == "spatial" and src == "spaceranger", "strand": a == "bulk" and fq, "fq": fq}
        for k, w in self.opt_rows.items():
            self.qform.setRowVisible(w, vis.get(k, True))
        self.quant_card.setVisible(any(vis.get(k, True) for k in self.opt_rows))   # nothing to set: hide the whole card
        self.compute_card.setVisible(fq)   # threads / memory only matter when FASTQ files are aligned
        self._wl_refresh()
        self.backend_lbl.setVisible(fq); self.backend.setVisible(fq); self.source_lbl.setVisible(not fq); self.source.setVisible(not fq)
        self.update_nav() if hasattr(self, "threads") else None

    # ------------------------------------------------------------ page 5: run
    def _page_run(self, title, sub):
        p = self.page(title, sub); v = p.body
        box, b = card("Summary", H.CARDS["summary"]); self.summary = QLabel(""); self.summary.setTextFormat(Qt.RichText); self.summary.setWordWrap(True); b.addWidget(self.summary)
        self.summary_w = QLabel(""); self.summary_w.setObjectName("warn"); self.summary_w.setWordWrap(True); b.addWidget(self.summary_w)
        bh = QHBoxLayout(); self.run_btn = QPushButton("▶  Run"); self.run_btn.setObjectName("primary"); self.run_btn.setMinimumHeight(34)
        self.run_btn.clicked.connect(lambda: self.run_job(False)); bh.addWidget(self.run_btn)
        x = QPushButton("Preview commands (dry run)"); x.clicked.connect(lambda: self.run_job(True)); bh.addWidget(x)
        x = QPushButton("Open output folder"); x.clicked.connect(lambda: reveal(self.outdir.text(), folder=True)); bh.addWidget(x); bh.addStretch(1); b.addLayout(bh)
        v.addWidget(box)
        box, b = card("Results", H.CARDS["results"]); self.res = QLabel("Nothing run yet. Progress and the log show here."); self.res.setWordWrap(True)
        self.res.setTextFormat(Qt.RichText); self.res.setOpenExternalLinks(False); self.res.linkActivated.connect(lambda u: self.go("plots") if u == "plots:" else self._open_link(u))
        from PySide6.QtWidgets import QProgressBar
        self.run_step = QLabel(""); scaled(self.run_step, 1.1, True); self.run_step.setVisible(False)
        self.run_bar = QProgressBar(); self.run_bar.setRange(0, 1000); self.run_bar.setTextVisible(False); self.run_bar.setVisible(False)
        b.addWidget(self.run_step); b.addWidget(self.run_bar)
        b.addWidget(self.res); v.addWidget(box)
        box, b = card("Log", "Everything the run prints: tool commands, progress and any error messages. Tool installs from This machine are logged here too.")
        b.addWidget(self.out); v.addWidget(box)
        self.nav_row(v, "options", "plots")
        return p

    def build_job(self, dry=False) -> Job:
        a, fq = self.assay(), self.fq()
        return Job(name=self.name.text() or "project", file_name=self.file_name.text().strip(), outdir=self.outdir.text(), assay=a, source="fastq" if fq else self.source.currentData(),
                   backend=self.backend.currentData() if fq else (self.source.currentData() if a == "bulk" else "cellranger"),
                   samples=[dict(r) for r in self.model.rows], reference=self.reference(), threads=self.threads.value(), mem_gb=self.mem.value(), dry_run=dry,
                   fastqc=self.fastqc.isChecked(), matrix=self.matrix.currentData(), hd_bin=int(self.hd_bin.currentData()),
                   include_unspliced=self.include_unspliced.isChecked() if self.fq() else True, kb_workflow=self.kb_workflow.currentText(), kb_filter=self.kb_filter.isChecked(),
                   alevin_resolution=self.alevin_resolution.currentText(), alevin_cells=self.alevin_cells.currentText(), expect_cells=self.expect_cells.value(),
                   whitelist_dir=self.whitelist_dir.text(), star_bam=self.star_bam.isChecked(), bulk_strand=self.bulk_strand.currentText(), formats=self.formats(),
                   split_layers=self.split_layers.isChecked(), normalize=self.normalize.isChecked(), annotate_genes=self.annotate_genes.isChecked(), gene_names=self._gene_names(), celltype_reference=self.celltype_reference.text(),
                   celltype_label_key=self.celltype_label_key.text(), celltype_markers=self.celltype_markers.text(), cell_metadata=self.cell_metadata.text())

    def apply_job(self, j: Job):
        for b in self.assay_g.buttons(): b.setChecked(b.property("val") == j.assay)
        for b in self.start_g.buttons(): b.setChecked(b.property("val") == ("fastq" if j.source == "fastq" else "processed"))
        self.refresh_mode()
        setc = lambda cb, val: cb.setCurrentIndex(max(0, cb.findData(val) if cb.findData(val) >= 0 else cb.findText(str(val))))
        if j.source != "fastq": setc(self.source, j.source)
        else: setc(self.backend, j.backend)
        self.name.setText(j.name); self.file_name.setText(getattr(j, "file_name", "")); self.outdir.setText(j.outdir); self.f_rds.setChecked("rds" in j.formats); self.f_h5ad.setChecked("h5ad" in j.formats)
        self.threads.setValue(j.threads); self.mem.setValue(j.mem_gb); self.fastqc.setChecked(j.fastqc); setc(self.matrix, j.matrix); setc(self.hd_bin, str(j.hd_bin))
        self.include_unspliced.setChecked(j.include_unspliced); setc(self.kb_workflow, j.kb_workflow); self.kb_filter.setChecked(j.kb_filter)
        setc(self.alevin_resolution, j.alevin_resolution); setc(self.alevin_cells, j.alevin_cells); self.expect_cells.setValue(j.expect_cells)
        self.whitelist_dir.setText(j.whitelist_dir) if j.whitelist_dir else None; self.star_bam.setChecked(j.star_bam); setc(self.bulk_strand, j.bulk_strand)
        self.split_layers.setChecked(j.split_layers); self.normalize.setChecked(j.normalize)
        gl = [x.strip() for x in (j.gene_names or "symbol").split(",") if x.strip()]; oth = [x for x in gl if x not in ("symbol", "ensembl")]
        self.gn_sym.setChecked("symbol" in gl or len(gl) == 1); self.gn_ens.setChecked("ensembl" in gl); self.gn_oth.setChecked(bool(oth)); self.gene_attr.setText(", ".join(oth))
        self._gene_opts(); self.gene_rows.setCurrentIndex(max(0, self.gene_rows.findData(gl[0] if gl else "symbol")))
        self.annotate_genes.setChecked(j.annotate_genes); self.celltype_reference.setText(j.celltype_reference); self.celltype_label_key.setText(j.celltype_label_key)
        self.celltype_markers.setText(j.celltype_markers); self.cell_metadata.setText(j.cell_metadata)
        if j.reference: self.set_ref(j.reference)
        if j.samples: self.model.set_data(list(pd.DataFrame(j.samples).columns), j.samples, self.spec())

    def open_job(self):
        p, _ = QFileDialog.getOpenFileName(self, "Open job", str(Path.home()), "Job files (*.json *.yaml *.yml)")
        if p:
            try: self.apply_job(Job.load(p))
            except Exception as e: QMessageBox.warning(self, "Open job", str(e))

    def save_job(self):
        p, _ = QFileDialog.getSaveFileName(self, "Save job", str(Path.home() / "job.json"), "Job (*.json)")
        if p: self.build_job().save(p); self.status.showMessage(f"Saved {p}", 5000)

    def update_summary(self):
        j = self.build_job(); n = sum(1 for x in self.issues if x["level"] == "error")
        src = f"FASTQ via {j.backend}" if j.source == "fastq" else f"{j.source} output"
        self.summary.setText(f"<table cellspacing=6><tr><td><b>Data</b></td><td>{j.assay} · {src}</td></tr>"
                             f"<tr><td><b>Reference</b></td><td>{j.reference or ' + '.join(self.pick) + ' (not built yet)'}</td></tr>"
                             f"<tr><td><b>Samples</b></td><td>{len(j.samples)}</td></tr>"
                             f"<tr><td><b>Outputs</b></td><td>{' + '.join('.' + f for f in j.formats) or 'none'} → {j.outdir}</td></tr>" + "</table>")
        w = []
        if n: w.append(f"⚠  {n} error(s) in the sample sheet (listed under the sheet)")
        if not j.reference and len(self.pick) > 1: w.append("⚠  Build the combined reference first (Reference genome step)")
        if "rds" in j.formats and not self.seurat: w.append("⚠  Seurat v5 not detected: the .rds step will be skipped and staged files kept")
        self.summary_w.setText("\n".join(w)); self.summary_w.setVisible(bool(w))

    def _gene_ids(self):
        out = (["symbol"] if self.gn_sym.isChecked() else []) + (["ensembl"] if self.gn_ens.isChecked() else [])
        if self.gn_oth.isChecked(): out += [x.strip() for x in self.gene_attr.text().replace(";", ",").split(",") if x.strip()]
        return list(dict.fromkeys(out)) or ["symbol"]

    def _gene_opts(self):
        self.gene_attr.setEnabled(self.gn_oth.isChecked()); cur = self.gene_rows.currentData()
        self.gene_rows.blockSignals(True); self.gene_rows.clear()
        for k in self._gene_ids(): self.gene_rows.addItem({"symbol": "Gene symbol", "ensembl": "Ensembl ID"}.get(k, k), k)
        i = self.gene_rows.findData(cur); self.gene_rows.setCurrentIndex(i if i >= 0 else 0); self.gene_rows.blockSignals(False)

    def _gene_names(self):
        ids = self._gene_ids(); r = self.gene_rows.currentData() or ids[0]
        return ",".join([r] + [k for k in ids if k != r])

    def run_job(self, dry=False):
        if self.job_rec and self.job_rec.status == "running": return QMessageBox.information(self, "Run", "A job is already running.")
        j = self.build_job(dry)
        if not j.formats: return QMessageBox.warning(self, "Run", "Select at least one output (.rds / .h5ad).")
        if not dry and j.source == "fastq" and j.fastqc and not (self._have("fastqc") and self.tools.get("multiqc")):
            # Quality reports ticked but FastQC missing: offer to install it first instead of silently skipping it
            mb = QMessageBox(self); mb.setWindowTitle("Quality reports"); mb.setIcon(QMessageBox.Question)
            mb.setText(("FastQC is" if not self._have("fastqc") else "MultiQC is") + " not installed, so the quality reports (FastQC + MultiQC) can't be made.")
            mb.setInformativeText("Install FastQC and MultiQC now and then run (about a minute), or run without the quality reports.")
            b_inst = mb.addButton("Install and run", QMessageBox.AcceptRole)
            b_skip = mb.addButton("Run without reports", QMessageBox.DestructiveRole)
            mb.addButton(QMessageBox.Cancel); mb.setDefaultButton(b_inst); mb.exec()
            if mb.clickedButton() is b_inst:
                return self.install(["fastqc"], then=lambda: self.run_job(False) if (self._have("fastqc") and self.tools.get("multiqc")) else
                                    QMessageBox.warning(self, "Quality reports", "FastQC could not be installed: see the Log. Untick Quality reports to run without them."))
            if mb.clickedButton() is not b_skip: return
            self.fastqc.setChecked(False); j = self.build_job(dry)
        if not j.reference and len(self.pick) > 1:
            self.go("refs"); return QMessageBox.warning(self, "Run", "Build the combined reference first: click Build in the Reference genome step.")
        self.go("run"); self.out.clear(); self.res.setText("Running…")
        for b in (self.run_btn, self.run_side): b.setEnabled(False)
        self.job_rec = J.start(j); self.seen = 0; self.t0 = time.time(); self.run_prog = (0, 1, "Starting", 0.0)
        self.run_bar.setValue(0); self.run_bar.setVisible(True); self.run_step.setVisible(True); self._run_bar_style(None)
        self._busy_start("Run")
        def _show():
            sa = self.run_bar.parent()
            while sa is not None and not hasattr(sa, "ensureWidgetVisible"): sa = sa.parent()
            if sa is not None: sa.ensureWidgetVisible(self.res, 0, 40)
        QTimer.singleShot(150, _show)
        self.poll_t = QTimer(self, interval=400); self.poll_t.timeout.connect(self.poll); self.poll_t.start()

    def poll(self):
        r = self.job_rec.summary(self.seen); self.seen = r["n"]
        import re as _re
        for l in r["log"]:
            self.log(l)
            m = _re.match(r"▶ Step (\d+)/(\d+): (.*)", str(l))
            if m: self.run_prog = (int(m[1]), int(m[2]), m[3], 0.0)
            m = _re.search(r"\[(\d+)/(\d+)\]", str(l))
            if m and self.run_prog[0]: self.run_prog = (*self.run_prog[:3], (int(m[1]) - 1) / max(1, int(m[2])))
        k, n, name, frac = self.run_prog; e = int(time.time() - self.t0)
        self.run_bar.setValue(int(1000 * ((k - 1 + frac) / n if k else 0.02)))
        self.run_step.setText(f"Step {k} of {n}:  {name}    ·    {e // 60}:{e % 60:02d}" if k else f"Starting…    ·    {e // 60}:{e % 60:02d}")
        if hasattr(self, "busy_bar") and "Run" in self.busy_t0:   # the bottom progress bar follows the run steps
            self.busy_bar.setRange(0, 1000); self.busy_bar.setValue(self.run_bar.value())
            self.busy_lbl.setText((f"Run · step {k} of {n}: {name}" if k else "Run · starting") + f"  ·  {e // 60}:{e % 60:02d}")
        if r["status"] in ("done", "failed"):
            self.poll_t.stop()
            if hasattr(self, "busy_t0"): self.busy_t0.pop("Run", None); self._busy_tick()
            ok = r["status"] == "done"
            self.run_bar.setValue(1000 if ok else self.run_bar.value()); self._run_bar_style(ok)
            self.run_step.setText(("✓ Finished" if ok else "✗ Failed") + f"  in {e // 60}:{e % 60:02d}")
            for b in (self.run_btn, self.run_side): b.setEnabled(True)
            if r["status"] == "done":
                out = "".join(f"<p>✓ <b>.{k}</b>: <a href='{v}'>{v}</a></p>" for k, v in r["outputs"].items()) or "<p>✓ Finished (dry run: the commands are in the log below).</p>"
                out += "".join(f"<p style='color:#e2b34d'>⚠ {w}</p>" for w in r["warnings"])
                if any(r["outputs"].values()):
                    out += f"<p><a href='plots:'>Make figures and a report →</a>" + (f" &nbsp;·&nbsp; <a href='{Path(self.outdir.text()) / 'qc' / 'multiqc_report.html'}'>Open QC report (MultiQC)</a>" if (Path(self.outdir.text()) / 'qc' / 'multiqc_report.html').exists() else "") + "</p>"
                    QTimer.singleShot(0, lambda: self.load_results(self.outdir.text(), quiet=True))
                self.res.setText(out); self.status.showMessage("Finished", 8000); notify("ursoDATA", "Job finished")
            else:
                self.res.setText(f"<p style='color:#f0716b'>✗ {r['error']}</p>"); self.status.showMessage("Failed", 8000)

    def _run_bar_style(self, ok):
        c = ACCENT if ok is None else ("#3fb950" if ok else "#f0716b"); h = max(18, int(QApplication.font().pointSizeF() * 1.2))
        self.run_bar.setFixedHeight(h)
        self.run_bar.setStyleSheet(f"QProgressBar {{ border: 1px solid palette(mid); border-radius: {h // 2}px; background: palette(base); }}"
                                   f" QProgressBar::chunk {{ background: {c}; border-radius: {h // 2 - 1}px; }}")

    # ------------------------------------------------------------ background tasks / tools
    def log(self, m):
        self.out.appendPlainText(str(m))

    def bg(self, title, fn, after=None):
        if title in self.tasks:     # already running (double-click): don't start it twice
            self.status.showMessage(f"{title} is already running…", 4000); return
        self.log(f"▸ {title}"); self.status.showMessage(f"{title}…")
        self.tasks[title] = after; self._busy_start(title)
        def t():
            try: fn(lambda m: self.bridge.line.emit(str(m))); self.bridge.done.emit(title, True, "")
            except BaseException as e: self.bridge.done.emit(title, False, str(e))
        threading.Thread(target=t, daemon=True).start()

    def _busy_start(self, title):
        """Moving progress bar + elapsed time in the status bar while a background task runs."""
        if not hasattr(self, "busy_bar"):
            from PySide6.QtWidgets import QProgressBar
            self.busy_lbl = QLabel(""); self.busy_bar = QProgressBar(); self.busy_bar.setRange(0, 0); self.busy_bar.setTextVisible(False)
            self.busy_bar.setFixedWidth(260); self.busy_bar.setFixedHeight(14)
            self.busy_bar.setStyleSheet(f"QProgressBar {{ border: 1px solid palette(mid); border-radius: 7px; background: palette(base); }} QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}")
            self.status.addPermanentWidget(self.busy_lbl); self.status.addPermanentWidget(self.busy_bar)
            self.busy_timer = QTimer(self); self.busy_timer.timeout.connect(self._busy_tick); self.busy_t0 = {}
        self.busy_t0[title] = time.time(); self.busy_bar.setRange(0, 1000 if title == "Run" else 0); self.busy_bar.setValue(0)
        self._busy_tick(); self.busy_lbl.show(); self.busy_bar.show(); self.busy_timer.start(1000)

    def _busy_tick(self):
        if not self.busy_t0:
            self.busy_timer.stop(); self.busy_lbl.hide(); self.busy_bar.hide(); return
        if "Run" in self.busy_t0: return   # poll() keeps the bar and its text up to date during a run
        self.busy_bar.setRange(0, 0)       # other tasks (installs, downloads): moving bar
        title, t0 = next(iter(self.busy_t0.items())); e = int(time.time() - t0)
        more = f" (+{len(self.busy_t0) - 1} more)" if len(self.busy_t0) > 1 else ""
        self.busy_lbl.setText(f"{title}{more}  ·  {e // 60}:{e % 60:02d}")

    def _task_done(self, title, ok, err):
        if hasattr(self, "busy_t0"): self.busy_t0.pop(title, None); self._busy_tick()
        self.log(f"✓ done: {title}" if ok else f"✗ {title}: {err}"); self.status.showMessage(("✓ " if ok else "✗ ") + title, 8000)
        after = self.tasks.pop(title, None)
        if after: after()
        if not ok: QMessageBox.warning(self, title, err)

    def _check_seurat(self, refresh=False):
        """Runs in a worker thread. The result goes back to the GUI thread through a Qt signal
        (a QTimer started from a worker thread never fires, which left the Seurat row red)."""
        from ..tools import _SEURAT_WHY
        ok = r_has_seurat(refresh=refresh)
        self.bridge.seurat.emit(ok, "" if ok else _SEURAT_WHY.get("msg", ""))

    def _seurat_checked(self, ok, why):
        self.seurat = ok
        if why: self.log("Seurat check: " + why)
        self.refresh_tools()

    def _missing(self):
        info = install_info(); return [k for k in self._shown_tools() if not self._have(k) and k in info.get("packages", {})]

    def _shown_tools(self): return ["STAR", "kb", "salmon", "simpleaf", "fastqc", "Rscript", "Seurat"]

    def _have(self, k): return self.seurat if k == "Seurat" else bool(self.tools.get(k))

    def refresh_tools(self):
        while self.tool_box.count():
            it = self.tool_box.takeAt(0); w = it.widget() or (it.layout() and None)
            if it.widget(): it.widget().deleteLater()
        info = install_info()
        for k in self._shown_tools():
            w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(2, 0, 0, 0); w.setProperty("toolrow", True)
            w.setFixedHeight(int(QApplication.font().pointSizeF() * 2.2))      # same height with or without an Install button
            dot = QLabel("●"); dot.setStyleSheet(f"color:{'#3fb950' if self._have(k) else '#f0716b'}"); scaled(dot, 0.95); h.addWidget(dot)
            nm = QLabel({"Seurat": "Seurat v5 (R)"}.get(k, k)); have = self._have(k)
            nm.setStyleSheet("font-weight:600" if have else "color:gray"); h.addWidget(nm, 1)
            w.setToolTip(TOOLS.get(k, ""))
            if not self._have(k) and info["available"] and k in info["packages"]:
                busy = any(k in t for t in getattr(self, "busy_t0", {}))
                b = QPushButton("Installing…" if busy else "Install"); b.setObjectName("small"); b.setEnabled(not busy)
                b.clicked.connect(lambda _=False, k=k: self.install([k])); h.addWidget(b)
            self.tool_box.addWidget(w)
        miss = self._missing(); self.inst_all.setVisible(info["available"] and len(miss) > 1)
        self.inst_why.setText(info["reason"] if not info["available"] and any(not self._have(k) for k in self._shown_tools()) else "")
        self.inst_why.setVisible(bool(self.inst_why.text()))

    def install(self, names, then=None):
        if not names: return
        def after():
            self.tools = detect_tools()
            if "Seurat" in names or "Rscript" in names: threading.Thread(target=self._check_seurat, args=(True,), daemon=True).start()
            self.refresh_tools()
            if then: then()
        self.bg("Install " + ", ".join(names), lambda log: install_tools(names, log=log), after=after)
        self.refresh_tools()

    def open_web(self):
        from ..web.server import create_app
        from werkzeug.serving import make_server
        if not hasattr(self, "_web"):
            import socket
            with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
            self._web = make_server("127.0.0.1", port, create_app(None), threaded=True); threading.Thread(target=self._web.serve_forever, daemon=True).start()
        QDesktopServices.openUrl(QUrl(f"http://127.0.0.1:{self._web.server_port}/"))

    def about(self):
        from .. import __version__ as v
        QMessageBox.about(self, "About ursoDATA", f"<b>ursoDATA</b> {v}<br>FASTQ / pipeline output → Seurat v5 .rds + AnnData .h5ad<br><br>© 2026 Ursus (@ursomics)")


def reveal(path, folder=False):
    p = Path(path).expanduser()
    if folder: p.mkdir(parents=True, exist_ok=True)
    if MAC: subprocess.Popen(["open", str(p)] if folder or p.is_dir() else ["open", "-R", str(p)])
    elif WIN: subprocess.Popen(["explorer", str(p)] if folder or p.is_dir() else ["explorer", "/select,", str(p)])
    else: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p if folder or p.is_dir() else p.parent)))


def notify(title, msg):
    if MAC:
        try: subprocess.Popen(["osascript", "-e", f'display notification "{msg}" with title "{title}"'])
        except OSError: pass
    QApplication.alert(QApplication.activeWindow() or QWidget(), 0) if QApplication.activeWindow() else None


def _login_path():
    """Apps started from Finder / a desktop launcher get a bare PATH; borrow the login shell's so STAR, Rscript, conda … are found."""
    if WIN: return
    extra = []
    try:
        sh = os.environ.get("SHELL") or ("/bin/zsh" if MAC else "/bin/bash")
        r = subprocess.run([sh, "-ilc", 'printf "%s" "$PATH"'], capture_output=True, text=True, timeout=15)
        if r.stdout.strip(): extra += [p for p in r.stdout.strip().splitlines()[-1].split(":") if p]
    except Exception:
        pass
    h = Path.home()
    extra += [str(h / d / "bin") for d in ("miniforge3/envs/ursodata", "mambaforge/envs/ursodata", "miniconda3/envs/ursodata", "anaconda3/envs/ursodata", "miniforge3/envs/ursoobject", "miniconda3/envs/ursoobject",
                                           "miniforge3", "mambaforge", "miniconda3")]
    extra += ["/opt/homebrew/bin", "/usr/local/bin", "/Library/Frameworks/R.framework/Resources/bin"]
    cur = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys([p for p in cur if p] + [p for p in extra if Path(p).is_dir()]))


def default_font_size():
    """Default text size: a little larger than the system's (macOS 13 pt -> 15 pt), like ursoUMAP."""
    sys_pt = QFontDatabase.systemFont(QFontDatabase.GeneralFont).pointSizeF()
    if sys_pt <= 0: sys_pt = 13.0
    return round(sys_pt + 2, 1)


def _mac_menu_name(name="ursoDATA"):
    """When started from Terminal (`ud desktop`) macOS names the app menu after the process ("python").
    Set the bundle name before Qt starts so the menu bar says ursoDATA. The packaged .app already does."""
    if sys.platform != "darwin" or getattr(sys, "frozen", False): return
    try:
        import ctypes, ctypes.util
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc")); ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
        objc.objc_getClass.restype = ctypes.c_void_p; objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p; objc.sel_registerName.argtypes = [ctypes.c_char_p]
        P = ctypes.c_void_p; send = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
        call0 = ctypes.CFUNCTYPE(P, P, P)(send); calls = ctypes.CFUNCTYPE(P, P, P, ctypes.c_char_p)(send)
        call2 = ctypes.CFUNCTYPE(None, P, P, P, P)(send); sel = objc.sel_registerName
        info = call0(call0(objc.objc_getClass(b"NSBundle"), sel(b"mainBundle")), sel(b"infoDictionary"))
        nsstr = lambda t: calls(objc.objc_getClass(b"NSString"), sel(b"stringWithUTF8String:"), t.encode())
        if info: call2(info, sel(b"setObject:forKey:"), nsstr(name), nsstr("CFBundleName"))
    except Exception:
        pass


def _mac_bundle_relaunch(argv):
    """`ud desktop` from Terminal: macOS labels the Dock icon with the program name ("python3.12").
    Start again from a tiny ~/.ursodata/ursoDATA.app (its program is a link to this Python), so the Dock and the
    menu bar say ursoDATA. The packaged .app does not need this. Turn it off with URSO_NO_BUNDLE=1."""
    if sys.platform != "darwin" or getattr(sys, "frozen", False) or os.environ.get("URSO_BUNDLED") or os.environ.get("URSO_NO_BUNDLE"):
        return
    try:
        app = Path(os.environ.get("URSO_HOME") or (Path.home() / ".ursodata")) / "ursoDATA.app"
        macos = app / "Contents" / "MacOS"; macos.mkdir(parents=True, exist_ok=True)
        exe = macos / "ursoDATA"; real = os.path.realpath(sys.executable)
        if not (exe.is_symlink() and os.readlink(exe) == real):
            if exe.is_symlink() or exe.exists(): exe.unlink()
            exe.symlink_to(real)
        (app / "Contents" / "Info.plist").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            '<plist version="1.0"><dict>'
            '<key>CFBundleName</key><string>ursoDATA</string><key>CFBundleDisplayName</key><string>ursoDATA</string>'
            '<key>CFBundleIdentifier</key><string>com.ursosoft.ursodata.dev</string><key>CFBundleExecutable</key><string>ursoDATA</string>'
            '<key>CFBundlePackageType</key><string>APPL</string><key>NSHighResolutionCapable</key><true/>'
            '</dict></plist>\n')
        env = dict(os.environ, URSO_BUNDLED="1")
        code = "import sys; from ursodata.qt.app import main; sys.exit(main(sys.argv[1:]))"
        sys.stdout.flush(); sys.stderr.flush()
        os.execve(str(exe), [str(exe), "-c", code, *(argv or [])], env)
    except Exception:
        return


def main(argv=None):
    if getattr(sys, "frozen", False): _login_path()
    _mac_bundle_relaunch(argv)
    _mac_menu_name()
    QApplication.setApplicationName("ursoDATA"); QApplication.setOrganizationName("ursoSOFT")
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    ic = STATIC / "app-icon.png"   # the app icon (dock / taskbar); the bear mark logo.png sits in the sidebar
    if not ic.exists(): ic = STATIC / "logo.png"
    if ic.exists(): app.setWindowIcon(QIcon(str(ic)))
    s = QSettings("ursoSOFT", "ursoDATA")
    if s.value("ref_dir") and not os.environ.get("URSO_REF_DIR"):
        os.environ["URSO_REF_DIR"] = str(s.value("ref_dir"))   # genome folder chosen on the Reference genome page
    f = app.font(); f.setPointSizeF(float(s.value("font_size_v3", default_font_size()))); app.setFont(f)
    apply_appearance(app, s.value("appearance", "dark"))
    w = Main(); w.apply_scale(); app.installEventFilter(w); w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
