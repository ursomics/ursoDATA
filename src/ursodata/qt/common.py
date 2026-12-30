"""Shared parts of the desktop app: names, file helpers, the sample table."""
from __future__ import annotations
import re, subprocess, sys
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QStandardPaths, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QApplication, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLineEdit, QMenu,
                               QMessageBox, QStyledItemDelegate, QTableView, QWidget)

from . import theme as T
from .widgets import button

MAC, WIN = sys.platform == "darwin", sys.platform.startswith("win")
STATIC = Path(__file__).resolve().parents[1] / "web" / "static"

BACKENDS = {
    "singlecell": [("starsolo", "STARsolo"), ("kallisto", "Kallisto | bustools"), ("alevin", "Alevin-fry (simpleaf)")],
    "spatial": [],
    "bulk": [("star", "STAR (GeneCounts)"), ("hisat2", "HISAT2 + featureCounts"), ("salmon", "Salmon"), ("kallisto", "Kallisto")],
}
if WIN: BACKENDS["singlecell"] = [("kallisto", "Kallisto | bustools")]     # the other programs are only made for Mac and Linux
SOURCES = {
    "singlecell": [("cellranger", "Cell Ranger"), ("starsolo", "STARsolo"), ("kallisto", "Kallisto | bustools"), ("alevin", "Alevin-fry (simpleaf)"), ("parse", "Parse Biosciences")],
    "spatial": [("spaceranger", "Space Ranger (Visium, Visium HD)"), ("xenium", "Xenium, Xenium Ranger"), ("atera", "Atera"), ("cosmx", "AtoMx (CosMx)"), ("stereoseq", "SAW (Stereo-seq)")],
    "bulk": [("counts", "Counts table (genes × samples)"), ("star", "STAR ReadsPerGene.out.tab"), ("salmon", "Salmon quant.sf"), ("kallisto", "Kallisto abundance.tsv")],
}


def short_path(f, keep=2):
    """'…/parent/folder' for long paths (full path goes in the tooltip)."""
    parts = Path(f).parts
    return f if len(parts) <= keep + 1 else "…/" + "/".join(parts[-keep:])

SRC_HINT = {
    "cellranger": "the Cell Ranger run folder, its outs/ folder, the filtered_feature_bc_matrix/ folder, or filtered_feature_bc_matrix.h5. Any of these works; the filtered matrix is used.",
    "starsolo": "the STARsolo output folder that contains Solo.out/.", "kallisto": "the kb count output folder (with counts_filtered/).",
    "alevin": "the simpleaf / alevin-fry output folder (with af_quant/).", "spaceranger": "the Space Ranger run folder or its outs/ folder.",
    "parse": "the split-pipe output folder (one folder per sample with DGE_filtered/, or all-sample/). Each cell keeps its Parse barcode (bc_wells and the well of each round).",
    "xenium": "the Xenium output bundle folder.", "atera": "the Atera output folder (with cell_feature_matrix.zarr.zip and cells.zarr.zip).", "cosmx": "the CosMx flat-file folder (exprMat + metadata files).", "stereoseq": "the SAW output folder (with .cellbin.gef or .tissue.gef files), or one .gef or .gem.gz file.",
    "counts": "the folder with the counts table.", "star": "the folder with ReadsPerGene.out.tab files.", "salmon": "the folder with one quant.sf per sample.",
}
# the steps on the left, and the pages opened from the top bar
STEPS = [("data", "Data"), ("samples", "Samples"), ("options", "Options"), ("run", "Run")]
TABS = [("setup", "Setup"), ("results", "Results"), ("plots", "Plot studio"), ("report", "Report")]
NAV_ICON = {"setup": "setup", "results": "results", "plots": "image", "report": "report"}
TOOL_NAME = {"starsolo": "STARsolo", "cellranger": "Cell Ranger", "kallisto": "Kallisto | bustools", "alevin": "Alevin-fry", "parse": "Parse split-pipe", "spaceranger": "Space Ranger",
             "star": "STAR", "hisat2": "HISAT2", "salmon": "Salmon", "xenium": "Xenium", "atera": "Atera", "cosmx": "CosMx", "stereoseq": "SAW", "counts": "Counts table"}


def _clean(v):
    return "" if v is None or (isinstance(v, float) and v != v) else v


def skey(r):
    return (str(r.get("path") or r.get("fastq_dir") or r.get("fastq_1") or ""), str(r.get("fastq_prefix") or ""))


def template_kind(assay, fastq):
    return {"singlecell": ("singlecell_fastq", "singlecell_processed"), "spatial": ("spatial", "spatial"), "bulk": ("bulk", "singlecell_processed")}[assay][0 if fastq else 1]


def start_dir():
    """Where Open and Save windows start: the Documents folder (the home folder when there is none)."""
    d = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation); return d if d and Path(d).is_dir() else str(Path.home())


def home_path(p):
    """~/… for paths in the home folder."""
    p, h = str(p), str(Path.home()); return "~" + p[len(h):] if p.startswith(h) else p


def condition_colors(rows, key="condition"):
    """{condition: color} in order of appearance; one color for all when there is no condition."""
    from ..report.looks import URSO
    vals = list(dict.fromkeys(str(r.get(key) or "").strip() for r in rows)); return {v: URSO[i % len(URSO)] for i, v in enumerate(vals)}


def path_row(placeholder="", folder=True, parent=None, caption="Choose"):
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(8)
    e = QLineEdit(); e.setPlaceholderText(placeholder); h.addWidget(e, 1)

    def pick():
        start = e.text() or start_dir()
        p = QFileDialog.getExistingDirectory(parent, caption, start) if folder else QFileDialog.getOpenFileName(parent, caption, start)[0]
        if p: e.setText(p)
    h.addWidget(button("Choose", pick)); return w, e


def reveal(path, folder=False):
    p = Path(path).expanduser()
    if folder: p.mkdir(parents=True, exist_ok=True)
    if not folder and p.suffix == ".zarr": folder, p = not MAC, p if MAC else p.parent      # one output, although it is a folder: show where it is
    if MAC: subprocess.Popen(["open", str(p)] if folder or (p.is_dir() and p.suffix != ".zarr") else ["open", "-R", str(p)])
    elif WIN: subprocess.Popen(["explorer", str(p)] if folder or p.is_dir() else ["explorer", "/select,", str(p)])
    else: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p if folder or p.is_dir() else p.parent)))


def notify(title, msg):
    if MAC:
        try: subprocess.Popen(["osascript", "-e", f'display notification "{msg}" with title "{title}"'])
        except OSError: pass
    QApplication.alert(QApplication.activeWindow() or QWidget(), 0) if QApplication.activeWindow() else None



# --------------------------------------------------------------------------------------------- sample sheet model
PATHS = ("path", "fastq_dir", "fastq_1", "fastq_2", "vdj_bcr", "vdj_tcr")      # shown last in the table, shortened
HEAD = {"sample_id": "Sample", "path": "Folder", "fastq_dir": "Folder", "fastq_1": "Read 1", "fastq_2": "Read 2", "fastq_prefix": "File prefix", "vdj_bcr": "BCR folder", "vdj_tcr": "TCR folder",
        "hd_bin_um": "Bin (µm)"}


def dot(color, d=10):
    pm = QPixmap(d * 4, d * 4); pm.setDevicePixelRatio(2); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen); p.setBrush(QColor(color)); p.drawEllipse(d // 2, d // 2, d, d); p.end(); return pm


def chem_lines(res):
    """Detected chemistry as few lines as possible: one when all samples agree, otherwise one per chemistry, the most common first.
    res = {sample: result of chemistry.detect, or {"fixed": name} or {"error": text}}"""
    groups = {}
    for sid, r in res.items():
        note = r.get("note") or ""
        k = ("fixed", r["fixed"]) if "fixed" in r else ("error", r["error"]) if "error" in r else (r["chem"], bool(r["sure"]), re.sub(r"[0-9]+%", "%", note))
        groups.setdefault(k, []).append((sid, r))
    out = []; order = sorted(groups.values(), key=lambda g: -len(g))
    span = lambda v, unit: f"{min(v)}{unit}" if min(v) == max(v) else f"{min(v)} to {max(v)}{unit}"
    for i, g in enumerate(order):
        r = g[0][1]; ids = [str(s) for s, _ in g]; n = len(ids); x = {"bad": "error" in r, "sure": r.get("sure", True), "detail": ""}
        if len(order) == 1: x["who"] = f"All {n} samples" if n > 1 else ""
        elif i == 0 and n > len(order[1]): x["who"] = f"{n} samples"          # the usual one; the others are named
        else: x["who"] = ", ".join(ids[:6]) + (f" and {n - 6} more" if n > 6 else "")
        if "fixed" in r: x["title"] = f"{r['fixed']}, set under Samples"; x["each"] = [(s, r["fixed"]) for s in ids]
        elif "error" in r: x["title"] = f"Not detected: {r['error']}"; x["each"] = [(s, "not detected") for s in ids]
        else:
            x["title"] = f"{r['label']} ({r['chem']})"; pct = [int(p) for _, q in g for p in re.findall(r"([0-9]+)%", q.get("note") or "")[:1]]
            note = re.sub(r"[0-9]+%", span(pct, "%"), r["note"], count=1) if pct else r.get("note") or ""
            x["detail"] = f"R1 {span([q['r1_len'] for _, q in g], ' bp')}" + (f"; {note}" if note else "")
            x["each"] = [(s, f"{q['label']}, R1 {q['r1_len']} bp" + (f"; {q['note']}" if q.get("note") else "")) for s, q in g]
        out.append(x)
    return out


def natural(v):
    """Sort key as people expect it: sample2 before sample10, capitals don't matter, empty values last."""
    v = str(_clean(v)).strip(); return (not v, [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"([0-9]+)", v) if t])


def sort_rows(rows, key, down=False):
    """Rows sorted by key(row); empty values stay at the end in both directions."""
    full = [r for r in rows if not natural(key(r))[0]]; return sorted(full, key=lambda r: natural(key(r)), reverse=down) + [r for r in rows if natural(key(r))[0]]


class SheetModel(QAbstractTableModel):
    changed = Signal()

    def __init__(self):
        super().__init__(); self.cols, self.rows, self.spec = [], [], {}; self.err, self.warn = {}, {}; self.cell = {}; self.colors = {}
        self.changed.connect(self._recolor)

    def _recolor(self): self.colors = condition_colors([r for r in self.rows if str(r.get("condition") or "").strip()])

    def set_data(self, cols, rows, spec=None):
        self.beginResetModel(); self.cols = list(cols); self.rows = [dict(r) for r in rows]
        if spec is not None: self.spec = spec
        self.endResetModel(); self.changed.emit()

    def rowCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.rows)
    def columnCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.cols)

    def data(self, ix, role=Qt.DisplayRole):
        if not ix.isValid(): return None
        r, c = self.rows[ix.row()], self.cols[ix.column()]
        if role == Qt.EditRole: return str(_clean(r.get(c, "")))
        if role == Qt.DisplayRole:
            v = str(_clean(r.get(c, ""))); return short_path(v) if c in PATHS and "," not in v else v
        if role == Qt.DecorationRole and c == "condition" and str(_clean(r.get(c, ""))).strip(): return dot(self.colors.get(str(r[c]).strip(), "#8b8b8b"))
        if role == Qt.ForegroundRole and c in PATHS: return T.col("muted")
        if role == Qt.BackgroundRole:
            lvl = getattr(self, "cell", {}).get((ix.row(), c))   # only the cell that has the problem is tinted
            if lvl == "error": return QColor(220, 70, 70, 60)
            if lvl == "warning": return QColor(220, 170, 40, 50)
        if role == Qt.ToolTipRole:
            m = self.err.get(ix.row()) or self.warn.get(ix.row())
            return "\n".join(m) if m else str(_clean(r.get(c, ""))) if c in PATHS else self.spec.get(c, {}).get("desc") or None
        return None

    def headerData(self, s, o, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            if o == Qt.Horizontal: return HEAD.get(self.cols[s]) or self.cols[s][:1].upper() + self.cols[s][1:].replace("_", " ")
            return str(s + 1)
        if role == Qt.UserRole and o == Qt.Horizontal: return bool(self.spec.get(self.cols[s], {}).get("required"))
        if role == Qt.TextAlignmentRole and o == Qt.Horizontal: return int(Qt.AlignLeft | Qt.AlignVCenter)
        if role == Qt.ToolTipRole and o == Qt.Horizontal:
            sp = self.spec.get(self.cols[s], {}); return self.cols[s] + (" (required)" if sp.get("required") else " (optional)") + (": " + sp["desc"] if sp.get("desc") else "")
        return None

    def flags(self, ix): return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable

    def setData(self, ix, v, role=Qt.EditRole):
        if role != Qt.EditRole: return False
        self.rows[ix.row()][self.cols[ix.column()]] = v; self.changed.emit(); self.dataChanged.emit(ix, ix); return True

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


class SortHeader(QHeaderView):
    """Column titles with a small sort button beside each: up and down arrows, or one colored arrow on the sorted column."""
    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent); self.setSectionsClickable(True); self.setHighlightSections(False); self.setCursor(Qt.PointingHandCursor); self.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    def title_width(self, j):
        """Room a title needs together with its button."""
        return self.fontMetrics().horizontalAdvance(str(self.model().headerData(j, Qt.Horizontal) or "")) + T.u(8 + 4 + 16 + 8) + self._star(j)

    def _star(self, j): return T.u(11) if self.model().headerData(j, Qt.Horizontal, Qt.UserRole) is True else 0

    def paintSection(self, p, rect, j):
        p.save(); super().paintSection(p, rect, j); p.restore()
        on = self.isSortIndicatorShown() and self.sortIndicatorSection() == j; s = T.u(16); x = min(rect.left() + self.title_width(j) - s - T.u(8), rect.right() - s)
        if self._star(j):           # a required column
            p.save(); f = p.font(); f.setBold(True); p.setFont(f); p.setPen(T.col("accent")); p.drawText(int(x) - T.u(11), rect.top(), T.u(11), rect.height(), int(Qt.AlignLeft | Qt.AlignVCenter), "*"); p.restore()
        name = ("down" if self.sortIndicatorOrder() == Qt.DescendingOrder else "up") if on else "updown"
        p.drawPixmap(int(x), int(rect.center().y() - s / 2 + 1), T.pixmap(name, T.C["accent" if on else "muted"], s, 2.2 if on else 1.8))


class SheetView(QTableView):
    """Excel-like: type to edit, Enter moves down, Cmd/Ctrl+V pastes a block from Excel, Cmd/Ctrl+D fills down, Delete clears."""
    def __init__(self, model):
        super().__init__(); self.m = model; self.setHorizontalHeader(SortHeader(self)); self.setModel(model); self.setItemDelegate(ChoiceDelegate(model, self))
        self.setShowGrid(False); self.setWordWrap(False); self.verticalHeader().hide(); self.setTextElideMode(Qt.ElideMiddle); self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel); self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed | QAbstractItemView.AnyKeyPressed)
        self.horizontalHeader().setDefaultSectionSize(150); self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setHighlightSections(False); self.horizontalHeader().setSectionsMovable(True); self.fit_rows(); T.BUS.changed.connect(self.fit_rows)
        self.setContextMenuPolicy(Qt.CustomContextMenu); self.customContextMenuRequested.connect(self._menu)
        model.modelReset.connect(self._hide_unused); self._hide_unused(); self._sorted = None
        self.horizontalHeader().sectionClicked.connect(self.sort_by); self.horizontalHeader().setToolTip("Click a column title to sort"); model.changed.connect(self._still_sorted)

    def sort_by(self, j):
        """A click on a column title sorts the rows by it, a second click the other way round. The files keep this order of samples."""
        c = self.m.cols[j]; down = self._sorted == (c, False); rows = sort_rows(self.m.rows, lambda r: r.get(c, ""), down)
        if rows != self.m.rows: self.m.set_data(self.m.cols, rows)
        self._sorted = (c, down); self._still_sorted(); self.selectColumn(j)

    def _still_sorted(self):
        """The arrow goes away once the rows are no longer in that order."""
        h = self.horizontalHeader(); s = self._sorted; ok = bool(s) and s[0] in self.m.cols and [r.get(s[0], "") for r in sort_rows(self.m.rows, lambda r: r.get(s[0], ""), s[1])] == [r.get(s[0], "") for r in self.m.rows]
        if not ok: self._sorted = None
        else: h.setSortIndicator(self.m.cols.index(s[0]), Qt.DescendingOrder if s[1] else Qt.AscendingOrder)
        h.setSortIndicatorShown(ok)

    def fit_rows(self):
        self.verticalHeader().setDefaultSectionSize(T.u(46)); self.fit_cols()

    def fit_cols(self):
        """Every column as wide as its longest value, within limits."""
        fm = self.fontMetrics()
        for j, c in enumerate(self.m.cols): self.setColumnWidth(j, min(T.u(320), max(T.u(110), max([fm.horizontalAdvance(str(self.m.index(i, j).data() or "")) for i in range(min(60, len(self.m.rows)))] or [0]) + T.u(68 if c == "condition" else 28), self.horizontalHeader().title_width(j))))

    def shown(self):
        """Columns from left to right as shown, without the hidden ones."""
        h = self.horizontalHeader(); return [c for c in (h.logicalIndex(v) for v in range(self.m.columnCount())) if not self.isColumnHidden(c)]

    def _hide_unused(self):
        if getattr(self, "_cols", None) != self.m.cols:      # folders go to the right end, where there is room for them
            self._cols = list(self.m.cols); h = self.horizontalHeader(); n = len(self._cols)
            for v in range(n): h.moveSection(h.visualIndex(v), v)
            for c in PATHS:
                if c in self._cols: h.moveSection(h.visualIndex(self._cols.index(c)), n - 1)
        """vdj_bcr / vdj_tcr columns only when a BCR / TCR folder is attached."""
        for j, c in enumerate(self.m.cols):
            self.setColumnHidden(j, c.startswith("vdj_") and not any(str(r.get(c) or "").strip() for r in self.m.rows))
        self.fit_cols()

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
            r, c, n, sh = ix.row(), ix.column(), self.m.rowCount(), self.shown(); k = sh.index(c) if c in sh else 0
            if action == QAbstractItemView.MoveNext: r, c = (r + 1, c) if r + 1 < n else (0, sh[(k + 1) % len(sh)])
            else: r, c = (r - 1, c) if r > 0 else (n - 1, sh[(k - 1) % len(sh)])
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
        ix = self.currentIndex(); sh = self.shown(); r0, c0 = (ix.row(), sh.index(ix.column()) if ix.column() in sh else 0) if ix.isValid() else (0, 0)
        for dr, line in enumerate(txt.replace("\r", "").rstrip("\n").split("\n")):
            while r0 + dr >= self.m.rowCount(): self.m.add_row()
            for dc, v in enumerate(line.split("\t")):
                if c0 + dc < len(sh): self.m.rows[r0 + dr][self.m.cols[sh[c0 + dc]]] = v.strip()
        self.m.set_data(self.m.cols, self.m.rows)

    def copy(self):
        h = self.horizontalHeader(); ix = sorted(self.selectedIndexes(), key=lambda i: (i.row(), h.visualIndex(i.column())))
        if not ix: return
        rows = {}
        for i in ix: rows.setdefault(i.row(), []).append(i.data(Qt.EditRole) or "")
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
            m.addAction("Fill whole column with this value", lambda: [self.m.setData(self.m.index(r, ix.column()), ix.data(Qt.EditRole)) for r in range(self.m.rowCount())])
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
            QMessageBox.information(self, "Delete column", "Click a cell or a column header first, then delete it."); return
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

