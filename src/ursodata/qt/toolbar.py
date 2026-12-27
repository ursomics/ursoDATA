"""The tool row under the tabs: a few icons in small groups that change with the page. Also undo and redo."""
from __future__ import annotations
import copy

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QScrollArea, QSizePolicy, QStackedWidget, QTextEdit, QToolButton, QVBoxLayout, QWidget

from . import theme as T
from .theme import C, u


NAMES = {"undo": "Undo", "redo": "Redo", "smaller": "Smaller", "bigger": "Bigger", "bold": "Bold title", "title": "Title", "legend": "Color key", "grid": "Grid", "axes": "Axis lines", "median": "Median", "count": "Counts", "fill": "Fill down", "row_add": "Add row", "row_del": "Delete row",
         "bin_col": "Delete col.", "al_left": "Left", "al_hcenter": "Center", "al_right": "Right", "al_top": "Top", "al_vcenter": "Middle", "al_bottom": "Bottom", "same_w": "Same width", "same_h": "Same height", "spread_h": "Space across", "spread_v": "Space down", "left": "Back", "chevron": "Next"}      # names under the large icons


class Field(QWidget):
    """A box in the tool row, with its name under it while the icons are large."""
    def __init__(self, w, name):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(u(3)); self.w, self.name = w, QLabel(name); self.name.setAlignment(Qt.AlignCenter); self.name.setFont(T.font(.8)); self.name.setProperty("fscale", .8); v.addStretch(1); v.addWidget(w); v.addWidget(self.name); v.addStretch(1); self.name.hide()


class Tool(QToolButton):
    """An icon with its name next to it, or the icon alone (the name is then in the tooltip)."""
    def __init__(self, icon, text="", tip="", fn=None, check=False, menu=None):
        super().__init__(); self.ic, self.label, self.big = icon, text, False; self.setObjectName("tool"); self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.TabFocus); self.setCheckable(check); self.setToolTip(tip or text); self.setAccessibleName(text or tip)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text else Qt.ToolButtonIconOnly); self.setText(text); self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        if menu is not None: self.setMenu(menu); self.setPopupMode(QToolButton.InstantPopup)
        if fn: self.clicked.connect((lambda on: fn(on)) if check else (lambda *_: fn()))
        self._look(); T.BUS.changed.connect(self._look); self.toggled.connect(lambda *_: self._look())

    def set_big(self, on):
        self.big = on; self.setProperty("big", on); self.setText(self.label or (NAMES.get(self.ic, "") if on else "")); self.setProperty("fscale", .8 if on else 1.0); self.setFont(T.font(.8 if on else 1.0)); self.named(True); self.style().unpolish(self); self.style().polish(self); self._look()

    def named(self, on): self.setToolButtonStyle(Qt.ToolButtonIconOnly if not on or not self.text() else Qt.ToolButtonTextUnderIcon if self.big else Qt.ToolButtonTextBesideIcon)

    def _look(self):
        if self.big: self.setIcon(T.color_icon(self.ic, 96)); return self.setIconSize(QSize(u(30), u(30)))
        ic = T.icon(self.ic, "accent" if self.isChecked() and not self.property("quiet") else "text", 40); ic.addPixmap(T.pixmap(self.ic, C["faint"], 40), QIcon.Disabled); self.setIcon(ic); self.setIconSize(QSize(u(20), u(20)))


class ToolBar(QFrame):
    """One row per page; show(key) changes it. add(key, groups): groups = [[widget, ...], ...], None = push the rest to the right."""
    def __init__(self):
        super().__init__(); self.setObjectName("tools"); h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); self.stack = QStackedWidget(); h.addWidget(self.stack); self.rows = {}; self.big = False; T.BUS.changed.connect(self._size); self._size()

    def _size(self):
        self.setFixedHeight(u(86 if self.big else 48))
        for s in self.findChildren(QFrame, "hline"): s.setFixedSize(1, u(52 if self.big else 22))
        QTimer.singleShot(0, self._fit)

    def set_big(self, on):
        """Large color icons with their names under them, or the slim row."""
        self.big = on
        for w in (self, *[sc.widget() for sc in self.rows.values()]): w.setProperty("big", on); w.style().unpolish(w); w.style().polish(w)
        for t in self.findChildren(Tool): t.set_big(on)
        for f in self.findChildren(Field): f.name.setVisible(on)
        self._size()

    def add(self, key, groups):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(u(32), 0, u(20), 0); h.setSpacing(u(4)); first = True; pushed = False
        for g in groups:
            if g is None: h.addStretch(1); first = pushed = True; continue
            if not first: s = QFrame(); s.setObjectName("hline"); s.setFixedSize(1, u(22)); h.addSpacing(u(8)); h.addWidget(s); h.addSpacing(u(8))
            if first and not isinstance(g[0], Tool): h.addSpacing(u(8))
            for x in g: h.addWidget(x)
            first = False
        if not pushed: h.addStretch(1)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(w); sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); w.setObjectName("toolsin"); w.setMinimumHeight(1); self.rows[key] = sc; self.stack.addWidget(sc)

    def show_row(self, key): self.stack.setCurrentWidget(self.rows[key]); self._fit()

    def resizeEvent(self, e): super().resizeEvent(e); self._fit()

    def _fit(self):
        """In a narrow window the names go away, from the right, and the icons stay (the names are in the tooltips)."""
        sc = self.stack.currentWidget()
        if sc is None: return
        w = sc.widget(); ts = [t for t in w.findChildren(Tool) if t.text()]
        for t in ts: t.named(True)
        need = w.layout().sizeHint().width()
        for t in reversed(ts):
            if need <= self.width(): break
            a = t.sizeHint().width(); t.named(False); need -= a - t.sizeHint().width()


class History:
    """Undo and redo by remembering whole states: read() gives the state now, write(state) puts one back."""
    def __init__(self, read, write, wait=250, keep=100):
        self.read, self.write, self.keep = read, write, keep; self.past, self.next, self.now = [], [], None; self.on_change = None; self._busy = False
        self.t = QTimer(singleShot=True, interval=wait); self.t.timeout.connect(self.note)

    def soon(self):
        """Something changed: remember it once the change has settled."""
        if not self._busy: self.t.start()

    def note(self):
        self.t.stop(); s = copy.deepcopy(self.read())
        if self.now is not None and s != self.now: self.past = (self.past + [self.now])[-self.keep:]; self.next = []
        self.now = s; self._tell()

    def reset(self): self.t.stop(); self.past, self.next, self.now = [], [], copy.deepcopy(self.read()); self._tell()

    def _go(self, back):
        if self.t.isActive(): self.note()          # a change just made is the first one to undo
        a, b = (self.past, self.next) if back else (self.next, self.past)
        if not a: return
        b.append(self.now); self.now = a.pop(); self._busy = True
        try: self.write(copy.deepcopy(self.now))
        finally: self._busy = False
        self._tell()

    def undo(self): self._go(True)
    def redo(self): self._go(False)
    def _tell(self): self.on_change and self.on_change()


class UndoButtons:
    """The undo and redo tools of one history."""
    def __init__(self, hist):
        self.hist = hist; self.undo = Tool("undo", tip="Undo (" + QKeySequence(QKeySequence.Undo).toString(QKeySequence.NativeText) + ")", fn=hist.undo); self.redo = Tool("redo", tip="Redo (" + QKeySequence(QKeySequence.Redo).toString(QKeySequence.NativeText) + ")", fn=hist.redo); hist.on_change = self.sync; self.sync()
    def sync(self): self.undo.setEnabled(bool(self.hist.past)); self.redo.setEnabled(bool(self.hist.next))
    def pair(self): return [self.undo, self.redo]


def undo_keys(win, which):
    """Cmd/Ctrl+Z for the page in view (text boxes keep their own undo). which() gives the page's History or None."""
    def go(name):
        f = QApplication.focusWidget()
        if isinstance(f, (QLineEdit, QTextEdit, QPlainTextEdit)) and not f.isReadOnly(): return getattr(f, name)()
        h = which()
        if h: getattr(h, name)()
    for k, name in ((QKeySequence.Undo, "undo"), (QKeySequence.Redo, "redo")): QShortcut(QKeySequence(k), win, activated=lambda n=name: go(n))
