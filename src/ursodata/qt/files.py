"""The finished files of a run: where they are, and the line that opens each one in R or Python."""
from __future__ import annotations
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme as T
from .common import reveal
from .theme import C, u
from .widgets import Elide, button, dim, h2

# output -> what it is, the program that opens it, and the code: {f} is the file
KINDS = {"h5ad": ("AnnData, for Python", "Open in Python", 'import anndata\nadata = anndata.read_h5ad("{f}")'),
         "rds": ("Seurat v5, for R", "Open in R", 'library(Seurat)\nobj <- readRDS("{f}")'),
         "zarr": ("SpatialData", "Open the SpatialData file", 'import spatialdata\nsdata = spatialdata.read_zarr("{f}")'),
         "clones": ("Clone table, one line per clone", "Open the clone table in R", 'clones <- read.csv("{f}")'),
         "cells": ("Cell table, one line per cell", None, None)}


def code(kind, path, short=False):
    """The lines that open a file: with its name only (to read), or with its folder (to paste)."""
    p = Path(path); return KINDS[kind][2].replace("{f}", p.name if short else p.as_posix())


class CodeBox(QWidget):
    """The code that opens one file. A click copies it with the full path."""
    def __init__(self, kind, said, narrow=False):
        super().__init__(); self.kind, self.said, self.path, self.narrow = kind, said, None, narrow; v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(u(6)); h = QHBoxLayout(); h.addWidget(dim(KINDS[kind][1], wrap=False)); h.addStretch(1); h.addWidget(button("Copy", self.copy, "link", "Copy the code, with the folder of the file")); v.addLayout(h)
        self.box = QFrame(); self.box.setObjectName("code"); self.box.setCursor(Qt.PointingHandCursor); self.box.mouseReleaseEvent = lambda e: self.copy(); b = QVBoxLayout(self.box); self.lines = b; self.text = QLabel(); self.text.setTextFormat(Qt.PlainText); self.text.setWordWrap(True); b.addWidget(self.text); v.addWidget(self.box); T.BUS.changed.connect(self._look); self._look()
    def _look(self):
        f = QFontDatabase.systemFont(QFontDatabase.FixedFont); f.setPointSizeF(T.font(.88).pointSizeF()); self.text.setFont(f); self.text.setStyleSheet(f"color:{C['accent'] if T.is_dark() else '#8f5618'}; font-family:'{f.family()}'; font-size:{f.pointSizeF()}pt;"); self.lines.setContentsMargins(u(14), u(11), u(14), u(11))
    def set(self, path):
        self.path = path; self.setVisible(bool(path))
        if path: self.text.setText(self._shown(path).replace("_", "_\u200b").replace("(", "(\u200b")); self.box.setToolTip(code(self.kind, path))
    def _shown(self, path):
        t = code(self.kind, path, True)
        return t.splitlines()[-1].split(" <- ")[-1].split(" = ")[-1].replace("(", "(\n  ", 1) if self.narrow else t      # in a narrow panel only what matters, on two lines
    def copy(self):
        if self.path: QGuiApplication.clipboard().setText(code(self.kind, self.path)); self.said("The code is copied")


class FileRow(QWidget):
    def __init__(self, kind):
        super().__init__(); self.path = None; h = QHBoxLayout(self); h.setContentsMargins(0, u(5), 0, u(5)); h.setSpacing(u(12)); self.ic = QLabel(); h.addWidget(self.ic); v = QVBoxLayout(); v.setSpacing(0); self.name = Elide(mode=Qt.ElideMiddle); v.addWidget(self.name); v.addWidget(dim(KINDS[kind][0], wrap=False, k=.88)); h.addLayout(v, 1)
        self.btn = button("Show", lambda: self.path and reveal(str(self.path)), tip="Show the file in its folder"); h.addWidget(self.btn); T.BUS.changed.connect(self._look); self._look()
    def _look(self): self.ic.setPixmap(T.pixmap("file", C["muted"], u(20)))
    def set(self, path):
        self.path = path; self.setVisible(bool(path))
        if path: self.name.set(Path(path).name)


class Finished(QWidget):
    """On the Run page after a run: the files on the left, the code that opens them on the right."""
    def __init__(self, said):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(0, u(8), 0, u(4)); h.setSpacing(u(40)); a, b = QVBoxLayout(), QVBoxLayout(); a.setSpacing(u(4)); b.setSpacing(u(12)); h.addLayout(a, 1); h.addLayout(b, 1); a.addWidget(h2("Finished files")); self.rows = {k: FileRow(k) for k in KINDS}; self.codes = {k: CodeBox(k, said) for k, x in KINDS.items() if x[2]}
        for x in self.rows.values(): a.addWidget(x)
        for x in self.codes.values(): b.addWidget(x)
        a.addStretch(1); b.addStretch(1); self.left, self.more = a, []; self.set({})
    def set(self, files):
        parts = (files or {}).get("parts") or []; files = {k: p for k, p in (files or {}).items() if k in KINDS and p and Path(p).exists()}; self.setVisible(bool(files))
        for x in (self.rows, self.codes):
            for k, w in x.items(): w.set(files.get(k))
        for w in self.more: self.left.removeWidget(w); w.hide(); w.deleteLater()
        self.more = []
        for p in parts[1:]:                     # Visium HD read in several ways: the files of the others
            for k in ("h5ad", "rds", "zarr"):
                if p.get(k) and Path(p[k]).exists(): w = FileRow(k); w.set(p[k]); self.left.insertWidget(self.left.count() - 1, w); self.more.append(w)
