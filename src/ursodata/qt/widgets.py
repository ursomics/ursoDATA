"""The building blocks of the desktop app: switches, segmented buttons, picture cards, folding sections, thumbnails."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QFontMetricsF, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QButtonGroup, QCheckBox, QComboBox, QCompleter, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPushButton, QScrollArea, QSizePolicy, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from . import theme as T
from .theme import C, col, scol, u


# ---------------------------------------------------------------- text
def scaled(w, k, bold=None):
    """Font k times the app font; set again when the text size changes (see Main.apply_scale)."""
    w.setProperty("fscale", k)
    if bold is not None: w.setProperty("fbold", bold)
    w.setFont(T.font(k, QFont.DemiBold if bold else None)); return w


def h1(text): return scaled(QLabel(text), 1.38, True)
def h2(text): return scaled(QLabel(text), 1.06, True)


def dim(text="", wrap=True, k=.95):
    l = QLabel(text); l.setObjectName("muted"); l.setWordWrap(wrap); return scaled(l, k)


def hline():
    f = QFrame(); f.setObjectName("hline"); f.setFixedHeight(1); return f


def button(text, fn=None, name=None, tip=""):
    b = QPushButton(text); b.setCursor(Qt.PointingHandCursor); b.setFocusPolicy(Qt.TabFocus)
    if name: b.setObjectName(name)
    if tip: b.setToolTip(tip)
    if fn: b.clicked.connect(lambda *_: fn())
    return b


class Elide(QLabel):
    """One line that is shortened with … when there is no room (the full text is in the tooltip)."""
    def __init__(self, text="", mode=Qt.ElideRight, name=None):
        super().__init__(); self._full = ""; self._mode = mode; self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        if name: self.setObjectName(name)
        self.set(text)

    def on_click(self, fn, tip=""): self._go, self._tip = fn, tip; self.setCursor(Qt.PointingHandCursor if fn else Qt.ArrowCursor); self._fit()
    def mouseReleaseEvent(self, e):
        if getattr(self, "_go", None) and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()): self._go()
        else: super().mouseReleaseEvent(e)
    def set(self, text): self._full = text; self._fit(); self.updateGeometry()
    def full(self): return self._full
    def sizeHint(self): return QSize(self.fontMetrics().horizontalAdvance(self._full) + 4, super().sizeHint().height())
    def minimumSizeHint(self): return QSize(20, self.fontMetrics().height())
    def resizeEvent(self, e): super().resizeEvent(e); self._fit()

    def _fit(self):
        t = self.fontMetrics().elidedText(self._full, self._mode, max(10, self.width())); super().setText(t); self.setToolTip(self._full if t != self._full else getattr(self, "_tip", ""))


# ---------------------------------------------------------------- switches and choices
class Switch(QCheckBox):
    """An on / off switch (a check box in every other respect)."""
    def __init__(self, tip=""):
        super().__init__(); self.setCursor(Qt.PointingHandCursor); self.setToolTip(tip); self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(46), u(28))
    def minimumSizeHint(self): return self.sizeHint()
    def hitButton(self, p): return self.rect().contains(p)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = u(46), u(27); on = self.isChecked(); r = QRectF(0, (self.height() - h) / 2, w, h)
        c = col("accent") if on else col("off")
        if not self.isEnabled(): c.setAlphaF(.35)
        p.setPen(Qt.NoPen); p.setBrush(c); p.drawRoundedRect(r, h / 2, h / 2); d = h - u(6); k = col("knob"); k.setAlphaF(1 if self.isEnabled() else .45)
        p.setBrush(k); p.drawEllipse(QRectF(r.right() - d - u(3) if on else r.left() + u(3), r.top() + u(3), d, d))
        if self.hasFocus() and self.focusReason_tab(): p.setBrush(Qt.NoBrush); p.setPen(QPen(col("accent"), 1.5)); p.drawRoundedRect(r.adjusted(1, 1, -1, -1), h / 2, h / 2)
    def focusReason_tab(self): return getattr(self, "_tab", False)
    def focusInEvent(self, e): self._tab = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason); super().focusInEvent(e)


class Segmented(QFrame):
    """Buttons in one box; one is on. items = [(label or icon name, key), ...]; icons=True for icon names."""
    picked = Signal(object)

    def __init__(self, items, current=None, icons=False, tight=False, fill=False, tips=None, side=False):
        super().__init__(); self.side = side; self.setObjectName("seg"); self.setProperty("tight", tight); self._icons = icons; h = QHBoxLayout(self); h.setContentsMargins(3, 3, 3, 3); h.setSpacing(2)
        self.g = QButtonGroup(self); self.g.setExclusive(True); self.btns = {}
        for i, (lbl, key) in enumerate(items):
            is_icon = (icons is True) or (isinstance(icons, (set, tuple)) and lbl in icons)
            b = QPushButton("" if is_icon else lbl); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setFocusPolicy(Qt.TabFocus); b.setProperty("ic", lbl if is_icon else None); b.setChecked(key == current)
            if tips: b.setToolTip(tips[i])
            b.clicked.connect(lambda _=False, k=key: self.picked.emit(k)); self.g.addButton(b); h.addWidget(b, 1 if fill else 0); self.btns[key] = b
        self.setSizePolicy(QSizePolicy.Expanding if fill else QSizePolicy.Maximum, QSizePolicy.Fixed); self._paint(); T.BUS.changed.connect(self._paint)

    def _paint(self):
        for b in self.btns.values():
            if b.property("ic"): b.setIcon(T.icon(b.property("ic"), T.S["text"] if self.side else "text", 22)); b.setIconSize(QSize(u(19), u(19)))
    def set(self, key):
        if key in self.btns: self.btns[key].setChecked(True)
        else:
            self.g.setExclusive(False); [b.setChecked(False) for b in self.btns.values()]; self.g.setExclusive(True)
    def key(self): return next((k for k, b in self.btns.items() if b.isChecked()), None)
    def label(self, key, text): self.btns[key].setText(text)


class Chips(QWidget):
    """Buttons that can be on together; at least one stays on. items = [(label, key), ...]"""
    changed = Signal()

    def __init__(self, items=()):
        super().__init__(); self.h = QHBoxLayout(self); self.h.setContentsMargins(0, 0, 0, 0); self.h.setSpacing(u(6)); self.h.addStretch(1); self.btns = {}; self.set_items(items); T.BUS.changed.connect(self._paint)

    def set_items(self, items):
        on = self.keys()
        for b in self.btns.values(): self.h.removeWidget(b); b.hide(); b.deleteLater()
        self.btns = {}
        for lbl, key in items:
            b = QPushButton(lbl); b.setObjectName("chip"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setToolTip(self.toolTip()); b.clicked.connect(lambda _=False, k=key: self._click(k)); self.h.addWidget(b); self.btns[key] = b
        self.set(on)

    def _click(self, k):
        if not self.keys(): self.btns[k].setChecked(True); return
        self._paint(); self.changed.emit()

    def _paint(self):
        for b in self.btns.values(): b.setIcon(T.icon("check", "accent", 18) if b.isChecked() else QIcon()); b.setIconSize(QSize(u(14), u(14)))

    def items(self): return [(b.text(), k) for k, b in self.btns.items()]
    def keys(self): return [k for k, b in self.btns.items() if b.isChecked()]
    def set(self, keys, quiet=False):
        """Turns on these keys; the first item when none of them is there."""
        was = self.keys(); keys = [k for k in keys if k in self.btns] or list(self.btns)[:1]
        for k, b in self.btns.items(): b.setChecked(k in keys)
        self._paint()
        if was != self.keys() and not quiet: self.changed.emit()


class Tabs(QWidget):
    """Text tabs with a line under the current one."""
    picked = Signal(object)

    def __init__(self, items, current=None):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(24)); self.g = QButtonGroup(self); self.btns = {}
        for lbl, key in items:
            b = QPushButton(lbl); b.setObjectName("tab"); b.setCheckable(True); b.setChecked(key == current); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.picked.emit(k)); self.g.addButton(b); h.addWidget(b); self.btns[key] = b
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    def set(self, key): self.btns[key].setChecked(True)
    def key(self): return next((k for k, b in self.btns.items() if b.isChecked()), None)


class Combo(QComboBox):
    """A drop-down list that never grows wider than its place."""
    def __init__(self, items=(), fn=None):
        super().__init__(); self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); self.setMinimumContentsLength(4); self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        for lbl, k in items: self.addItem(lbl, k)
        if fn: self.activated.connect(lambda *_: fn(self.currentData()))
    def set(self, key):
        i = self.findData(key); self.setCurrentIndex(i if i >= 0 else 0)
    def refill(self, items, key):
        self.clear()
        for lbl, k in items: self.addItem(lbl, k)
        self.set(key)
    def showPopup(self):
        fm = self.fontMetrics(); self.view().setMinimumWidth(max(self.width(), max([fm.horizontalAdvance(self.itemText(i)) for i in range(self.count())] or [0]) + u(60) + (self.iconSize().width() if self.count() and not self.itemIcon(0).isNull() else 0))); super().showPopup()


def swatch(colors, w=46, h=14):
    """The colors of a palette as a small bar."""
    pm = QPixmap(w * 2, h * 2); pm.setDevicePixelRatio(2); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, w, h), 3, 3); p.setClipPath(path); k = w / max(1, len(colors))
    for i, c in enumerate(colors): p.fillRect(QRectF(i * k, 0, k + .5, h), QColor(c))
    p.end(); return QIcon(pm)


# ---------------------------------------------------------------- picture cards on the Data page
class ChoiceCard(QAbstractButton):
    """A big choice with a small drawing, a title and a line of text."""
    def __init__(self, kind, title, sub):
        super().__init__(); self.kind, self.title, self.sub = kind, title, sub; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setAccessibleName(title); self.setToolTip(sub)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setAttribute(Qt.WA_Hover); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(330), u(112))
    def minimumSizeHint(self): return QSize(u(260), u(112))

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); on = self.isChecked(); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(col("card")); p.setPen(QPen(col("accent") if on or self.hasFocus() else col("faint") if self.underMouse() else col("border"), 2 if on else 1)); p.drawRoundedRect(r, u(10), u(10))
        s = u(100) / 100; p.save(); p.translate(u(24), self.height() / 2 - 30 * s); p.scale(s, s); self._art(p); p.restore()
        x = u(126); w = self.width() - x - u(on and 44 or 14); f = T.font(1.02, QFont.DemiBold); g = T.font(.95); a, b = QFontMetrics(f), QFontMetrics(g); y = (self.height() - a.height() - b.height() - u(4)) / 2
        p.setFont(f); p.setPen(col("text")); p.drawText(QRectF(x, y, w, a.height()), Qt.AlignLeft | Qt.AlignVCenter, a.elidedText(self.title, Qt.ElideRight, w))
        p.setFont(g); p.setPen(col("muted")); p.drawText(QRectF(x, y + a.height() + u(4), w, b.height()), Qt.AlignLeft | Qt.AlignVCenter, b.elidedText(self.sub, Qt.ElideRight, w))
        if on: T.draw_icon(p, "check", QRectF(self.width() - u(42), self.height() / 2 - u(10), u(20), u(20)), col("accent"), 2.2)

    def _art(self, p):
        A, B = QColor("#d39a55"), QColor("#3fada5"); low = col("text", .10); p.setPen(Qt.NoPen)
        if self.kind == "fastq":
            for i, (x, w) in enumerate(((2, 38), (14, 56), (6, 44), (18, 62), (2, 50), (10, 40))): p.setBrush(B if i % 2 else A); p.drawRoundedRect(QRectF(x, 5 + i * 9, w, 4), 2, 2)
        elif self.kind == "processed":
            on = {(0, 4): 1, (1, 5): 1, (1, 6): .7, (1, 7): .5, (2, 5): 1, (2, 8): .7, (3, 0): 1, (3, 2): .7, (3, 6): .6, (3, 8): 1, (4, 0): .5, (4, 2): .7, (4, 7): .8, (5, 0): .6, (5, 1): .8, (5, 5): .7, (5, 8): .9}
            for i in range(6):
                for j in range(9):
                    c = QColor(A) if (i, j) in on else low
                    if (i, j) in on: c.setAlphaF(on[(i, j)])
                    p.setBrush(c); p.drawRoundedRect(QRectF(1 + j * 9, 3 + i * 9, 7, 7), 1.5, 1.5)
        elif self.kind == "spatial":
            for i in range(7):
                for j in range(9 if i % 2 == 0 else 8):
                    x, y = 6 + j * 9 + (4.5 if i % 2 else 0), 4 + i * 8.5; d = ((x - 42) / 30) ** 2 + ((y - 30) / 25) ** 2
                    c = B if d < .45 else A if d < 1.05 else low; p.setBrush(c); p.drawEllipse(QPointF(x, y), 3.2, 3.2)
        else:
            for i, row in enumerate(("...###...", "..#...#..", "......#..", "....##...", "....#....", ".........", "....o....")):      # a question mark
                for j, k in enumerate(row): p.setBrush({"#": A, "o": B}.get(k, low)); p.drawEllipse(QPointF(6 + j * 9, 4 + i * 8.5), 3.2, 3.2)


# ---------------------------------------------------------------- figure looks
class Tile(QAbstractButton):
    """A small picture with a name under it; the chosen one has an amber frame."""
    H = 58
    def __init__(self, kind, label):
        super().__init__(); self.kind, self.label = kind, label; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setAccessibleName(label)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setAttribute(Qt.WA_Hover); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(80), u(self.H) + u(6) + QFontMetrics(T.font(.92)).height())
    def minimumSizeHint(self): return QSize(u(44), self.sizeHint().height())

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); on = self.isChecked(); r = QRectF(1, 1, self.width() - 2, u(self.H) - 2)
        p.setBrush(col("card")); p.setPen(QPen(col("accent") if on or self.hasFocus() else col("faint") if self.underMouse() else col("border"), 2 if on else 1)); p.drawRoundedRect(r, u(8), u(8))
        self.art(p, r, on); f = T.font(.92 if self.width() > u(62) else .8); p.setFont(f); p.setPen(col("text") if on else col("muted"))
        p.drawText(QRect(0, u(self.H) + u(4), self.width(), QFontMetrics(f).height()), Qt.AlignCenter, QFontMetrics(f).elidedText(self.label, Qt.ElideRight, self.width()))


class LookTile(Tile):
    def art(self, p, r, on):
        w, h = min(r.width() - u(16), u(60)), r.height() - u(14); b = QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h)
        A, B, line = {"ursodata": ("#d39a55", "#3fada5", None), "scanpy": ("#3274a1", "#e1812c", "#3b3b3b"), "seurat": ("#F8766D", "#00BFC4", "#333333")}[self.kind]
        p.setPen(Qt.NoPen); axis = col("muted")
        if self.kind != "ursodata" and T.is_dark(): p.setBrush(QColor("white")); p.drawRect(b)
        if self.kind != "ursodata": axis = QColor("#222222")
        q = b.adjusted(u(4), u(3), -u(3), -u(3)); p.setPen(QPen(axis, 1)); p.drawLine(q.topLeft(), q.bottomLeft()); p.drawLine(q.bottomLeft(), q.bottomRight())
        for k, c in ((.32, A), (.72, B)):
            x = q.left() + q.width() * k; t, m, d, s = q.top() + u(3), q.top() + q.height() * .62, q.bottom() - u(4), q.width() * .15; v = QPainterPath(); v.moveTo(x, t)
            v.cubicTo(x + s * .3, t + (m - t) * .5, x + s, m - (m - t) * .35, x + s, m); v.cubicTo(x + s, m + (d - m) * .5, x + s * .3, d - (d - m) * .3, x, d)
            v.cubicTo(x - s * .3, d - (d - m) * .3, x - s, m + (d - m) * .5, x - s, m); v.cubicTo(x - s, m - (m - t) * .35, x - s * .3, t + (m - t) * .5, x, t)
            p.setBrush(QColor(c)); p.setPen(QPen(QColor(line), 1) if line else Qt.NoPen); p.drawPath(v)


class ArrangeTile(Tile):
    H = 42
    BOX = {"grid": [(0, 0, .48, .45), (.52, 0, .48, .45), (0, .55, .48, .45), (.52, .55, .48, .45)], "custom": [(0, 0, .6, .45), (.64, 0, .36, .45), (0, .55, .3, .45), (.34, .55, .66, .45)],
           "left": [(0, 0, .6, 1), (.64, 0, .36, .28), (.64, .36, .36, .28), (.64, .72, .36, .28)], "top": [(0, 0, 1, .55), (0, .65, .3, .35), (.35, .65, .3, .35), (.7, .65, .3, .35)],
           "row": [(0, .2, .22, .6), (.26, .2, .22, .6), (.52, .2, .22, .6), (.78, .2, .22, .6)]}

    def art(self, p, r, on):
        b = r.adjusted(u(8), u(8), -u(8), -u(8)); p.setPen(Qt.NoPen); p.setBrush(col("accent") if on else col("faint"))
        for x, y, w, h in self.BOX[self.kind]: p.drawRoundedRect(QRectF(b.x() + x * b.width(), b.y() + y * b.height(), w * b.width(), h * b.height()), 1.5, 1.5)


class Tiles(QWidget):
    picked = Signal(object)
    def __init__(self, cls, items, current=None):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(8)); self.g = QButtonGroup(self); self.btns = {}
        for k, lbl in items:
            b = cls(k, lbl); b.setChecked(k == current); b.clicked.connect(lambda _=False, k=k: self.picked.emit(k)); self.g.addButton(b); h.addWidget(b); self.btns[k] = b
    def set(self, key):
        if key in self.btns: self.btns[key].setChecked(True)
        else:
            self.g.setExclusive(False); [b.setChecked(False) for b in self.btns.values()]; self.g.setExclusive(True)
    def key(self): return next((k for k, b in self.btns.items() if b.isChecked()), None)


# ---------------------------------------------------------------- rows and sections
def row(label, *widgets, stretch=True, gap=12):
    """Muted label on the left, the control on the right."""
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(8)); l = dim(label, wrap=False, k=1.0); h.addWidget(l); w.lbl = l
    if stretch: h.addStretch(1)
    for x in widgets: h.addWidget(x)
    return w


class Form(QGridLayout):
    """Label | control rows in a narrow column: the labels share one width."""
    def __init__(self, parent=None, gap=8):
        super().__init__(parent); self.setContentsMargins(0, 0, 0, 0); self.setHorizontalSpacing(u(12)); self.setVerticalSpacing(u(gap)); self.setColumnStretch(1, 1); self._n = 0; self._rows = {}
    def add(self, label, w, help=None, wide=False):
        n = self._n; items = []
        if wide: self.addWidget(w, n, 0, 1, 2); items = [w]
        else: l = dim(label, wrap=False, k=1.0); self.addWidget(l, n, 0, Qt.AlignVCenter); self.addWidget(w, n, 1); items = [l, w]
        self._n += 1
        if help: t = dim(help, k=.85); self.addWidget(t, self._n, 0, 1, 2); self._n += 1; items.append(t)
        self._rows[w] = items; return w
    def show_row(self, w, on):
        for x in self._rows.get(w, ()): x.setVisible(on)
    def clear(self):
        for its in self._rows.values():
            for x in its: self.removeWidget(x); x.hide(); x.deleteLater()
        self._rows, self._n = {}, 0


class Fold(QWidget):
    """A section with its title and a short summary on one line; a click opens it."""
    opened = Signal(bool)
    def __init__(self, title, summary="", open=False):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); v.addWidget(hline()); self.head = QPushButton(); self.head.setObjectName("fold"); self.head.setCursor(Qt.PointingHandCursor); v.addWidget(self.head)
        h = QHBoxLayout(self.head); h.setContentsMargins(0, 0, 0, 0); self.title = QLabel(title); self.sum = Elide(summary, name="muted"); scaled(self.sum, .92); self.sum.setAlignment(Qt.AlignRight | Qt.AlignVCenter); self.arr = QLabel()
        for x in (self.title, self.sum, self.arr): x.setAttribute(Qt.WA_TransparentForMouseEvents)
        h.addWidget(self.title); h.addWidget(self.sum, 1); h.addWidget(self.arr); self.body = QWidget(); self.v = QVBoxLayout(self.body); self.v.setContentsMargins(0, u(4), 0, u(14)); self.v.setSpacing(u(8)); v.addWidget(self.body)
        self.head.clicked.connect(lambda: self.open(self.body.isHidden())); self.open(open); T.BUS.changed.connect(self._size)
    def _size(self): self.head.setFixedHeight(u(44)); self.arr.setPixmap(T.pixmap("chevron" if self.body.isHidden() else "down", C["muted"], u(16)))
    def open(self, on): self.body.setVisible(on); self._size(); self.opened.emit(on)
    def summary(self, t): self.sum.set(t)


class OptionRow(QWidget):
    """Title, a short explanation and a switch."""
    def __init__(self, title, sub, sw, tip=""):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); h = QHBoxLayout(); h.setContentsMargins(0, u(8), 0, u(8)); t = QVBoxLayout(); t.setSpacing(1)
        self.t, self.s, self.sw = QLabel(title), dim(sub, k=.9), sw; t.addWidget(self.t); t.addWidget(self.s); h.addLayout(t, 1); h.addWidget(sw); v.addLayout(h); v.addWidget(hline()); self.setToolTip(tip)
        sw.setAccessibleName(title); sw.installEventFilter(self); self._look()
    def eventFilter(self, o, e):
        if e.type() == QEvent.EnabledChange: self._look()
        return False
    def _look(self): self.t.setObjectName("" if self.sw.isEnabled() else "muted"); self.t.style().unpolish(self.t); self.t.style().polish(self.t)
    def mouseReleaseEvent(self, e):
        if self.sw.isEnabled() and e.button() == Qt.LeftButton: self.sw.click()


class StepField(QWidget):
    """A number box with small up and down arrows inside it."""
    def __init__(self, sb):
        super().__init__(); self.sb = sb; h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0); h.addWidget(sb); sb.setButtonSymbols(QAbstractSpinBox.NoButtons); sb.setProperty("stepped", True); self.b = []
        sb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); sb.setMinimumWidth(u(58))
        for d in (1, -1):
            b = QToolButton(self); b.setObjectName("step"); b.setAutoRepeat(True); b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _=False, d=d: sb.stepBy(d)); self.b.append(b)
        T.BUS.changed.connect(self._place); sb.installEventFilter(self); self._place()
    def eventFilter(self, o, e):
        if e.type() == QEvent.EnabledChange: [b.setEnabled(o.isEnabled()) for b in self.b]
        if e.type() in (QEvent.Resize, QEvent.Move): QTimer.singleShot(0, self._place)
        return False
    def resizeEvent(self, e): self._place()
    def _place(self):
        w, h, y = u(20), max(8, self.sb.height() // 2 - 3), self.sb.y()
        for b, up in zip(self.b, (True, False)):
            b.setGeometry(self.width() - w - u(5), y + (3 if up else 3 + h), w, h); pm = T.pixmap("down", C["muted"], u(13))
            if up:
                from PySide6.QtGui import QTransform
                pm = pm.transformed(QTransform().rotate(180))
            b.setIcon(QIcon(pm)); b.setIconSize(QSize(u(13), u(13))); b.raise_()


# ---------------------------------------------------------------- side bar
SIDE_IN = 9          # the left panel's contents start and end this far inside its rows


class SideGrip(QWidget):
    """The right edge of the left panel: drag it to make the panel wider or narrower, double-click for the normal width."""
    dragged = Signal(int); reset = Signal(); done = Signal()
    def __init__(self, parent): super().__init__(parent); self.setCursor(Qt.SplitHCursor); self.setToolTip("Drag to change the width, double-click to reset"); self.setAttribute(Qt.WA_Hover); self.x0 = None
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton: self.x0 = e.globalPosition().x(); self.w0 = self.x() + self.width() // 2; self.update()
    def mouseMoveEvent(self, e):
        if self.x0 is not None: self.dragged.emit(int(self.w0 + e.globalPosition().x() - self.x0))
    def mouseReleaseEvent(self, e):
        if self.x0 is not None: self.x0 = None; self.update(); self.done.emit()
    def mouseDoubleClickEvent(self, e): self.x0 = None; self.reset.emit()
    def paintEvent(self, e):
        if self.underMouse() or self.x0 is not None: p = QPainter(self); p.fillRect(QRectF(self.width() // 2 - 1, 0, 2, self.height()), col("accent"))


class StepItem(QAbstractButton):
    """A step of the set-up: number or check mark, name and what was chosen."""
    def __init__(self, n, title):
        super().__init__(); self.n, self.title, self.sub, self.state = n, title, "", ""; self.setCursor(Qt.PointingHandCursor); self.setCheckable(True); self.setAccessibleName(title); self.setAttribute(Qt.WA_Hover); self.setFocusPolicy(Qt.TabFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(200), u(50))
    def set(self, sub, state): self.sub, self.state = sub, state; self.setToolTip(sub); self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); on = self.isChecked()
        if on or self.underMouse(): p.setPen(Qt.NoPen); p.setBrush(scol("sel", 1 if on else .5)); p.drawRoundedRect(self.rect(), u(9), u(9))
        d = u(23); r = QRectF(u(16), (self.height() - d) / 2, d, d); f = T.font(.82, QFont.DemiBold); p.setFont(f)
        if on: p.setPen(Qt.NoPen); p.setBrush(scol("accent")); p.drawEllipse(r); p.setPen(scol("on")); p.drawText(r, Qt.AlignCenter, str(self.n))
        elif self.state == "done": p.setPen(Qt.NoPen); p.setBrush(scol("sel")); p.drawEllipse(r); T.draw_icon(p, "check", r.adjusted(u(5), u(5), -u(5), -u(5)), scol("text"), 2.4)
        elif self.state == "warn": p.setPen(QPen(scol("warn"), 1.4)); p.setBrush(Qt.NoBrush); p.drawEllipse(r); p.drawText(r, Qt.AlignCenter, "!")
        else: p.setPen(QPen(scol("faint"), 1.4)); p.setBrush(Qt.NoBrush); p.drawEllipse(r); p.setPen(scol("muted")); p.drawText(r, Qt.AlignCenter, str(self.n))
        x = u(50); w = self.width() - x - u(8); a, b = T.font(1.0), T.font(.88); A, B = QFontMetrics(a), QFontMetrics(b); y = (self.height() - A.height() - B.height()) / 2
        p.setFont(a); p.setPen(scol("text")); p.drawText(QRectF(x, y, w, A.height()), Qt.AlignVCenter, A.elidedText(self.title, Qt.ElideRight, w)); p.setFont(b); p.setPen(scol("muted")); p.drawText(QRectF(x, y + A.height(), w, B.height()), Qt.AlignVCenter, B.elidedText(self.sub, Qt.ElideRight, w))


class NavItem(QAbstractButton):
    """A page in the left panel: icon and name. here = one of the steps under it is open."""
    def __init__(self, icon, title):
        super().__init__(); self.icon_, self.title, self.here, self.keyed = icon, title, False, False; self.setCursor(Qt.PointingHandCursor); self.setCheckable(True); self.setAccessibleName(title); self.setAttribute(Qt.WA_Hover); self.setFocusPolicy(Qt.TabFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(200), u(38))
    def focusInEvent(self, e): self.keyed = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason); super().focusInEvent(e)
    def set(self, on, here=False): self.setChecked(on); self.here = here; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); on = self.isChecked()
        if on or self.underMouse(): p.setPen(Qt.NoPen); p.setBrush(scol("sel", 1 if on else .5)); p.drawRoundedRect(self.rect(), u(9), u(9))
        if self.hasFocus() and self.keyed: p.setPen(QPen(scol("faint"), 1.4)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), u(9), u(9))
        s = u(20); T.draw_icon(p, self.icon_, QRectF(u(9), (self.height() - s) / 2, s, s), scol("accent" if on or self.here else "text"), 1.6); p.setFont(T.font(1.0, QFont.DemiBold if on or self.here else None)); p.setPen(scol("text")); x = u(40)
        w = self.width() - x - u(8); p.drawText(QRectF(x, 0, w, self.height()), Qt.AlignVCenter, p.fontMetrics().elidedText(self.title, Qt.ElideRight, w))


class SideIcon(QAbstractButton):
    """A small icon button in the left panel."""
    def __init__(self, icon, tip): super().__init__(); self.icon_ = icon; self.setToolTip(tip); self.setAccessibleName(tip); self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.TabFocus); self.setAttribute(Qt.WA_Hover); self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(30), u(36))
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); s = u(20)
        if self.underMouse() or self.hasFocus(): p.setPen(Qt.NoPen); p.setBrush(scol("sel", .8)); p.drawRoundedRect(self.rect(), u(8), u(8))
        T.draw_icon(p, self.icon_, QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s), scol("accent"), 1.6)


class SideRow(QAbstractButton):
    """Packages row: icon, name, state, arrow."""
    def __init__(self, icon, title): super().__init__(); self.icon_, self.title, self.sub, self.kind = icon, title, "", "ok"; self.open_ = False; self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.TabFocus); self.setAttribute(Qt.WA_Hover); self.setAccessibleName(title); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(200), u(38))
    def set(self, sub, kind): self.sub, self.kind = sub, kind; self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse() or self.hasFocus(): p.setPen(Qt.NoPen); p.setBrush(scol("sel", .6)); p.drawRoundedRect(self.rect(), u(8), u(8))
        s = u(19); y = (self.height() - s) / 2; T.draw_icon(p, self.icon_, QRectF(u(9), y, s, s), scol("text"), 1.5); a = u(16); T.draw_icon(p, "down" if self.open_ else "chevron", QRectF(self.width() - u(SIDE_IN) - a * (.86 if self.open_ else .73), (self.height() - a) / 2, a, a), scol("muted")); p.setFont(T.font()); fm = p.fontMetrics(); p.setPen(scol("text"))
        x = u(38); p.drawText(QRectF(x, 0, u(140), self.height()), Qt.AlignVCenter, self.title); x += fm.horizontalAdvance(self.title) + u(10); p.setPen(scol(self.kind)); p.setFont(T.font(.92)); p.drawText(QRectF(x, 0, self.width() - x - u(24), self.height()), Qt.AlignVCenter, self.sub)


class PackageRow(QAbstractButton):
    """One program in the left panel: a green, red or amber dot, its name, and what a click does: Install when it is
    missing, Remove (under the mouse) when it is there. Without a dot: the Install all line."""
    def __init__(self, title): super().__init__(); self.title, self.sub, self.dot, self.act, self.hit = title, "", "faint", "", False; self.setMouseTracking(True); self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.TabFocus); self.setAttribute(Qt.WA_Hover); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(200), u(27))
    def on_action(self, x): return bool(self.act) and x >= self.width() - u(SIDE_IN + 10) - QFontMetricsF(T.font(.92)).horizontalAdvance(self.act)
    def mouseMoveEvent(self, e): self.update(); super().mouseMoveEvent(e)
    def mouseReleaseEvent(self, e): self.hit = self.on_action(e.position().x()); super().mouseReleaseEvent(e); self.hit = False
    def set(self, dot, sub, tip, state, act=""): self.dot, self.sub, self.act = dot, sub, act; self.setToolTip(tip); self.setAccessibleName(f"{self.title}: {state}"); self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); h = self.height()
        if self.underMouse() or self.hasFocus(): p.setPen(Qt.NoPen); p.setBrush(scol("sel", .6)); p.drawRoundedRect(self.rect(), u(6), u(6))
        d = u(9); sub = self.act if self.act and (self.underMouse() or self.hasFocus()) else self.sub
        if self.dot: p.setPen(Qt.NoPen); p.setBrush(scol(self.dot)); p.drawEllipse(QRectF(u(14), (h - d) / 2, d, d))
        p.setFont(T.font(.92)); p.setPen(scol("text" if self.dot else "muted")); fm = p.fontMetrics(); w = self.width() - u(38 + SIDE_IN); p.drawText(QRectF(u(38), 0, w, h), Qt.AlignVCenter, fm.elidedText(self.title, Qt.ElideRight, int(w - (fm.horizontalAdvance(sub) + u(8) if sub else 0))))
        if sub: p.setPen(scol("accent" if sub.startswith("Install") and sub != "Installing" else "text" if sub == self.act and self.on_action(self.mapFromGlobal(QCursor.pos()).x()) else "muted")); p.drawText(QRectF(u(38), 0, self.width() - u(38 + SIDE_IN), h), Qt.AlignVCenter | Qt.AlignRight, sub)


class StatusBar(QFrame):
    """The row at the bottom of the window: what is running, how far it is and for how long, or a short message. It never covers anything."""
    def __init__(self):
        super().__init__(); self.setObjectName("status"); self.msg = self.busy = self.clock = ""; self.frac = None; self.at = 0.0
        self.t = QTimer(self, singleShot=True); self.t.timeout.connect(self.clearMessage); self.move_t = QTimer(self, interval=33); self.move_t.timeout.connect(self._step); T.BUS.changed.connect(self._size); self._size()
    def _size(self): self.setFixedHeight(u(38)); self.update()
    def showMessage(self, m, ms=0): self.msg = m[:140]; self.t.start(ms or 6000); self._show()
    def clearMessage(self): self.t.stop(); self.msg = ""; self._show()
    def currentMessage(self): return self.msg
    def set_busy(self, text, clock="", frac=None):
        """frac: 0 to 1, or None when nobody knows how long it takes (the bar then moves)."""
        self.busy, self.clock, self.frac = text or "", clock, None if frac is None else min(1.0, max(0.0, frac)); self._show()
    def _show(self):
        on = bool(self.busy) and self.frac is None
        if on != self.move_t.isActive(): self.move_t.start() if on else self.move_t.stop()
        t = self.msg or self.busy or "Ready"; self.setAccessibleName(t); self.setToolTip(t if t != "Ready" else ""); self.update()
    def _step(self):
        self.at = (self.at + .008) % 1
        if self.isVisible(): self.update()
    def track(self):
        """Where the text, the bar and the time go."""
        f = QFontMetrics(T.font(.95)); a, b = u(40), self.width() - u(40); w = b - a
        if not self.busy: return QRectF(a, 0, w, self.height()), None, None
        c = max(f.horizontalAdvance("00:00"), f.horizontalAdvance(self.clock)) + u(4); n = min(f.horizontalAdvance(self.msg or self.busy) + u(2), int(w * .5)); x = a + n + u(20)
        return QRectF(a, 0, n, self.height()), QRectF(x, self.height() / 2 - u(3), b - c - u(16) - x, u(6)), QRectF(b - c, 0, c, self.height())
    def paintEvent(self, e):
        super().paintEvent(e); p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); text, bar, clock = self.track(); f = T.font(.95); p.setFont(f); t = self.msg or self.busy
        p.setPen(col("text" if t else "muted")); p.drawText(text, Qt.AlignLeft | Qt.AlignVCenter, QFontMetrics(f).elidedText(t or "Ready", Qt.ElideRight, int(text.width())))
        if bar is None: return
        p.setPen(col("muted")); p.drawText(clock, Qt.AlignRight | Qt.AlignVCenter, self.clock); r = bar.height() / 2; way = QPainterPath(); way.addRoundedRect(bar, r, r); p.setPen(Qt.NoPen); p.fillPath(way, col("btn")); w = bar.width()
        if self.frac is None: n = w * .25; q = QRectF(bar.x() - n + (w + n) * self.at, bar.y(), n, bar.height())
        else: q = QRectF(bar.x(), bar.y(), max(bar.height(), w * self.frac), bar.height())
        p.setClipPath(way); p.setBrush(col("accent")); p.drawRoundedRect(q, r, r)


# ---------------------------------------------------------------- pictures
class Picture(QWidget):
    """A figure on white paper with round corners, scaled to fit."""
    def __init__(self, msg="", paper=True):
        super().__init__(); self._pm = None; self.msg = msg; self.paper = paper; self.frame = False; self.on_click = None; self.on_box = self.on_drag = self.on_out = self._part_at = self._down = self._rub = None; self._by = QPointF(); self._at = None; self.setMinimumSize(200, 160); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); self.on_resize = None
    def set_png(self, data): pm = QPixmap(); pm.loadFromData(data); self._pm = pm; self._by = QPointF(); self.update()
    def set_msg(self, t): self._pm = None; self.msg = t; self._by = QPointF(); self.update()
    def set_paper(self, on): self.paper = on; self.update()
    def set_click(self, fn, tip=""): self.on_click = fn; self.setToolTip(tip if fn else ""); self.setCursor(Qt.CrossCursor if fn else Qt.ArrowCursor)
    def set_map(self, on_click=None, on_box=None, on_drag=None, on_out=None, part=None, tip=""):
        """The mouse on a map: a click, a box (its corners), a drag (dx, dy) and a right-click, in parts of the figure. on_drag set: dragging moves the map; else it draws a box.
        part() = where the map lies in the figure (left, right, top, bottom)."""
        self.set_click(on_click, tip); self.on_box, self.on_drag, self.on_out, self._part_at = on_box, on_drag, on_out, part
        if on_drag: self.setCursor(Qt.OpenHandCursor)
    def _part(self):
        b, x = self._at, self._part_at() if self._part_at else None
        return QRectF(b.x() + x[0] * b.width(), b.y() + x[2] * b.height(), (x[1] - x[0]) * b.width(), (x[3] - x[2]) * b.height()) if b is not None and x else None
    def _frac(self, q): b = self._at; return (q.x() - b.x()) / b.width(), (q.y() - b.y()) / b.height()
    def mousePressEvent(self, e):
        r = self._part() if (self.on_drag or self.on_box) and self._pm is not None else None; self._rub = None
        self._down = e.position() if e.button() == Qt.LeftButton and r is not None and r.contains(e.position()) else None
        if self._down is not None: self._by = QPointF(); e.accept()
        elif e.button() == Qt.RightButton and r is not None and self.on_out: e.accept()
        else: super().mousePressEvent(e)
    def mouseMoveEvent(self, e):
        if self._down is None: return super().mouseMoveEvent(e)
        d = e.position() - self._down
        if self._by.isNull() and self._rub is None and d.manhattanLength() <= u(5): return
        if self.on_drag: self._by = d; self.setCursor(Qt.ClosedHandCursor)
        else: self._rub = QRectF(self._down, e.position()).normalized() & self._part()
        self.update()
    def mouseReleaseEvent(self, e):
        b, q, down, rub = self._at, e.position(), self._down, self._rub; self._down = self._rub = None
        if e.button() == Qt.RightButton and self.on_out and self._pm is not None and b is not None and b.contains(q): self.on_out(); return e.accept()
        if down is not None and rub is not None:
            self.update()
            if min(rub.width(), rub.height()) >= u(5): self.on_box(*self._frac(rub.topLeft()), *self._frac(rub.bottomRight()))
            return e.accept()
        if down is not None and not self._by.isNull():          # the moved picture stays until the new one is drawn
            r = self._part(); self.setCursor(Qt.OpenHandCursor); self.on_drag(self._by.x() / r.width(), self._by.y() / r.height()); return e.accept()
        if self.on_click and self._pm is not None and b is not None and e.button() == Qt.LeftButton and b.contains(q): self.on_click(*self._frac(q))
        super().mouseReleaseEvent(e)
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.on_resize and (abs(e.size().width() - e.oldSize().width()) > 10 or abs(e.size().height() - e.oldSize().height()) > 10): self.on_resize()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform); r = QRectF(self.rect())
        if self._pm is None:
            p.setPen(QPen(col("border"), 1)); p.setBrush(col("card")); p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), u(9), u(9)); p.setPen(col("muted")); p.drawText(r.adjusted(u(30), 0, -u(30), 0), Qt.AlignCenter | Qt.TextWordWrap, self.msg); return
        pad = 0
        if self.paper: p.setPen(QPen(col("border"), 1) if not T.is_dark() else Qt.NoPen); p.setBrush(QColor("white")); p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), u(9), u(9)); pad = u(18)
        s = self._pm.size(); a = r.adjusted(pad, pad, -pad, -pad); k = min(a.width() / max(1, s.width()), a.height() / max(1, s.height())); w, h = s.width() * k, s.height() * k
        b = QRectF(a.center().x() - w / 2, a.center().y() - h / 2, w, h); self._at = b; p.drawPixmap(b, self._pm, QRectF(self._pm.rect()))
        if not self._by.isNull() and self._part_at:
            m = self._part(); f = self._pm.width() / b.width(); p.save(); p.setClipRect(m); p.fillRect(m, QColor("white") if self.paper else col("bg")); p.drawPixmap(m.translated(self._by), self._pm, QRectF((m.x() - b.x()) * f, (m.y() - b.y()) * f, m.width() * f, m.height() * f)); p.restore()
        if self._rub is not None:
            o = QPainterPath(); o.addRect(self._part()); q = QPainterPath(); q.addRect(self._rub); p.fillPath(o - q, QColor(0, 0, 0, 60)); p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor("white"), 3)); p.drawRect(self._rub); p.setPen(QPen(QColor("#1c1c1e"), 1.4)); p.drawRect(self._rub)
        if self.frame and not T.is_dark(): p.setPen(QPen(col("border"), 1)); p.setBrush(Qt.NoBrush); p.drawRect(b)


class ZoomField(QWidget):
    """The zoom list between a minus and a plus button."""
    def __init__(self, combo, step):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(4)); self.b = {}
        for d, sign, tip in ((-1, "\u2212", "Zoom out (or right-click on the map)"), (1, "+", "Zoom in (or draw a box on the map)")):
            b = QPushButton(sign); b.setObjectName("zoom"); b.setToolTip(tip); b.setAccessibleName(tip[:8].strip()); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _=False, d=d: step(d)); self.b[d] = b
        h.addWidget(self.b[-1]); h.addWidget(combo, 1); h.addWidget(self.b[1]); self._size(); T.BUS.changed.connect(self._size)
    def _size(self): [b.setFixedWidth(u(30)) for b in self.b.values()]
    def show_zoom(self, z): self.b[-1].setEnabled(z > 1); self.b[1].setEnabled(z < 32)


class MiniMap(QWidget):
    """The whole tissue, small, with a frame around the field that is shown. A click or a drag puts the frame somewhere else."""
    def __init__(self, on_pick):
        super().__init__(); self.on_pick = on_pick; self._pm = self._f = None; self._r = QRectF(); self.setCursor(Qt.PointingHandCursor); self.setToolTip("Click or drag to look at another place"); self.setAccessibleName("Place on the tissue"); self.setFixedHeight(u(120))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.setFocusPolicy(Qt.TabFocus); T.BUS.changed.connect(lambda: self.setFixedHeight(u(120)))
    def show_field(self, im, at, field):
        """im = height x width x 3 bytes; at and field = left, right, top, bottom in the units of the tissue."""
        self._pm = QPixmap.fromImage(QImage(im.data, im.shape[1], im.shape[0], 3 * im.shape[1], QImage.Format_RGB888).copy()); w, h = at[1] - at[0], at[3] - at[2]; self._at = at
        self._f = QRectF((field[0] - at[0]) / w, (field[2] - at[2]) / h, (field[1] - field[0]) / w, (field[3] - field[2]) / h); self.update()
    def _to(self, x, y): f, r = self._f, self._r; f.moveCenter(QPointF(min(1, max(0, (x - r.x()) / r.width())), min(1, max(0, (y - r.y()) / r.height())))); self.update()
    def _done(self): a, c = self._at, self._f.center(); self.on_pick(f"{a[0] + c.x() * (a[1] - a[0]):.1f},{a[2] + c.y() * (a[3] - a[2]):.1f}")
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._f is not None: self._to(e.position().x(), e.position().y())
    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton and self._f is not None: self._to(e.position().x(), e.position().y())
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._f is not None: self._done()
    def keyPressEvent(self, e):
        """The arrow keys move the frame by half its size."""
        d = {Qt.Key_Left: (-.5, 0), Qt.Key_Right: (.5, 0), Qt.Key_Up: (0, -.5), Qt.Key_Down: (0, .5)}.get(e.key())
        if not d or self._f is None: return super().keyPressEvent(e)
        c = self._f.center(); self._f.moveCenter(QPointF(min(1, max(0, c.x() + d[0] * self._f.width())), min(1, max(0, c.y() + d[1] * self._f.height())))); self.update(); self._done()
    def paintEvent(self, e):
        if self._pm is None: return
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform); s = self._pm.size(); k = min((self.width() - 2) / s.width(), (self.height() - 2) / s.height()); w, h = s.width() * k, s.height() * k
        r = self._r = QRectF(1, (self.height() - h) / 2, w, h); c = QPainterPath(); c.addRoundedRect(r, u(5), u(5)); p.setClipPath(c); p.drawPixmap(r, self._pm, QRectF(self._pm.rect())); f = self._f
        b = QRectF(r.x() + f.x() * w, r.y() + f.y() * h, f.width() * w, f.height() * h); m = u(8); b = b.adjusted(-max(0, m - b.width()) / 2, -max(0, m - b.height()) / 2, max(0, m - b.width()) / 2, max(0, m - b.height()) / 2) & r
        o = QPainterPath(); o.addRect(r); q = QPainterPath(); q.addRect(b); p.fillPath(o - q, QColor(0, 0, 0, 70)); p.setPen(QPen(QColor("white"), 3.5)); p.setBrush(Qt.NoBrush); p.drawRect(b); p.setPen(QPen(QColor("#1c1c1e"), 1.5)); p.drawRect(b)
        p.setClipping(False); p.setPen(QPen(col("accent" if self.hasFocus() else "border"), 1)); p.drawPath(c)


class GeneField(QLineEdit):
    """The name of a gene, with suggestions from this dataset."""
    def __init__(self, names, value, on_pick):
        super().__init__(value); c = QCompleter(names, self); c.setCaseSensitivity(Qt.CaseInsensitive); c.setFilterMode(Qt.MatchStartsWith); c.setMaxVisibleItems(12); self.setCompleter(c); self.setPlaceholderText("Gene name"); self._was = value; self.on_pick = on_pick
        self.editingFinished.connect(self._go); c.activated.connect(lambda t: (self.setText(t), self._go()))
    def _go(self):
        t = self.text().strip()
        if t != self._was: self._was = t; self.on_pick(t)


class Thumb(QAbstractButton):
    """A saved figure: picture, name, and its panel letter when it is used."""
    double = Signal()
    def __init__(self, fid, png, title):
        super().__init__(); self.fid, self.title, self.badge = fid, title, ""; pm = QPixmap(png); self._pm = pm.scaled(QSize(480, 360), Qt.KeepAspectRatio, Qt.SmoothTransformation) if not pm.isNull() else pm; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setToolTip(title); self.setAccessibleName(title); self.setFixedSize(self.sizeHint())
    def sizeHint(self): return QSize(u(176), u(104) + u(6) + QFontMetrics(T.font(.92)).height() + u(2))
    def mouseDoubleClickEvent(self, e): self.double.emit()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform); on = self.isChecked() or bool(self.badge); r = QRectF(2, 2, self.width() - 4, u(104) - 4); p.setBrush(QColor("white")); p.setPen(QPen(col("accent"), 2.4) if on or self.hasFocus() else QPen(col("border"), 1)); p.drawRoundedRect(r, u(8), u(8))
        if not self._pm.isNull():
            a = r.adjusted(u(8), u(6), -u(8), -u(6)); s = self._pm.size(); k = min(a.width() / s.width(), a.height() / s.height()); w, h = s.width() * k, s.height() * k; p.drawPixmap(QRectF(a.center().x() - w / 2, a.center().y() - h / 2, w, h), self._pm, QRectF(self._pm.rect()))
        if self.badge: d = u(25); b = QRectF(u(8), u(8), d, d); p.setPen(Qt.NoPen); p.setBrush(col("accent")); p.drawEllipse(b); p.setPen(col("on")); p.setFont(T.font(.88, QFont.DemiBold)); p.drawText(b, Qt.AlignCenter, self.badge)
        f = T.font(.92); p.setFont(f); p.setPen(col("text") if on else col("muted")); m = QFontMetrics(f); p.drawText(QRect(0, u(108), self.width(), m.height()), Qt.AlignCenter, m.elidedText(self.title, Qt.ElideRight, self.width() - 4))


class Strip(QScrollArea):
    """The saved figures in one row."""
    clicked = Signal(str); double = Signal(str)
    def __init__(self, empty):
        super().__init__(); self.setWidgetResizable(True); self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.empty = dim(empty, wrap=False); self.th = {}; w = QWidget(); w.setObjectName("pagein"); self.setWidget(w); self.h = QHBoxLayout(w); self.h.setContentsMargins(0, 0, 0, 0); self.h.setSpacing(u(12)); self.h.addWidget(self.empty); self.h.addStretch(1); T.BUS.changed.connect(self._size); self._size()
    def _size(self):
        for t in self.th.values(): t.setFixedSize(t.sizeHint())
        self.setFixedHeight(u(104) + u(8) + QFontMetrics(T.font(.92)).height() + u(14))
    def fill(self, recs):
        """recs = [(id, png, title), ...]"""
        for t in self.th.values(): self.h.removeWidget(t); t.hide(); t.deleteLater()
        self.th = {}; self.empty.setVisible(not recs)
        for i, (fid, png, title) in enumerate(recs):
            t = Thumb(fid, png, title); t.clicked.connect(lambda _=False, f=fid: self.clicked.emit(f)); t.double.connect(lambda f=fid: self.double.emit(f)); self.h.insertWidget(i, t); self.th[fid] = t
    def select(self, fid): [t.setChecked(k == fid) for k, t in self.th.items()]
    def badges(self, m):
        for k, t in self.th.items(): t.badge = m.get(k, ""); t.setChecked(False); t.update()
    def wheelEvent(self, e):
        b = self.horizontalScrollBar(); d = e.angleDelta()
        if b.maximum() and not (e.modifiers() & Qt.ControlModifier): b.setValue(b.value() - (d.x() or d.y())); e.accept()
        else: super().wheelEvent(e)


class FigTabs(QWidget):
    """Figure 1, Figure 2, Figure 3 ... and a button for a new one. A dot tells whether a figure is saved as it is now."""
    picked = Signal(int); added = Signal(); menu = Signal(int, object)

    def __init__(self):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(14)); self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        w = QWidget(); w.setObjectName("pagein"); self.sc.setWidget(w); self.h = QHBoxLayout(w); self.h.setContentsMargins(0, 0, 0, 0); self.h.setSpacing(u(20)); self.h.addStretch(1); self.btns = []; self.items = []; h.addWidget(self.sc, 1)
        self.new = button("New figure", self.added.emit, "link", "Start the next figure"); h.addWidget(self.new); self.more = button("More", None, "menu", "Duplicate, move or delete this figure"); self.more.setMenu(QMenu(self.more)); h.addWidget(self.more); self.at = 0
        self._paint(); T.BUS.changed.connect(self._paint)

    def _paint(self): self.new.setIcon(T.icon("plus", "text", 22)); self.new.setIconSize(QSize(u(16), u(16))); self.setFixedHeight(u(36)); self.fill(self.items, self.at, True)

    def fill(self, items, at, again=False):
        """items = [(text, "saved" / "changed" / ""), ...]"""
        if len(items) != len(self.btns):
            for b in self.btns: self.h.removeWidget(b); b.hide(); b.deleteLater()
            self.btns = []
            for i in range(len(items)):
                b = QPushButton(); b.setObjectName("tab"); b.setProperty("strong", True); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setFocusPolicy(Qt.TabFocus); b.setContextMenuPolicy(Qt.CustomContextMenu); b.clicked.connect(lambda _=False, i=i: self.picked.emit(i)); b.customContextMenuRequested.connect(lambda p, i=i, b=b: self.menu.emit(i, b.mapToGlobal(p))); self.h.insertWidget(i, b); self.btns.append(b)
        elif items == self.items and at == self.at and not again: return
        moved = at != self.at or len(items) != len(self.items); self.items, self.at = list(items), at
        for i, (b, (text, state)) in enumerate(zip(self.btns, items)):
            b.setText(text); b.setChecked(i == at); b.setIcon(self._dot(state)); b.setIconSize(QSize(u(14), u(8))); b.setToolTip({"saved": "Saved", "changed": "Not saved as it is now: click Make figure"}.get(state, "Empty")); b.setAccessibleName(f"{text}, {b.toolTip()}")
        if moved and self.btns: self.sc.widget().adjustSize(); QTimer.singleShot(60, self._show_at)

    def _show_at(self):
        if self.at < len(self.btns): self.sc.ensureWidgetVisible(self.btns[self.at], u(30), 0)

    def _dot(self, state):
        n = 32; p = QPixmap(n * 14 // 8, n); p.fill(Qt.transparent); q = QPainter(p); q.setRenderHint(QPainter.Antialiasing)
        if state == "saved": q.setPen(Qt.NoPen); q.setBrush(T.col("ok")); q.drawEllipse(3, 3, n - 6, n - 6)
        else: q.setPen(QPen(T.col("accent" if state else "muted"), 5)); q.drawEllipse(5, 5, n - 10, n - 10)
        q.end(); return QIcon(p)

    def wheelEvent(self, e):
        b = self.sc.horizontalScrollBar(); d = e.angleDelta(); b.setValue(b.value() - (d.x() or d.y())); e.accept()


class HintText(QTextEdit):
    """A text box that shows its whole hint, over several lines, while it is empty."""
    def __init__(self): super().__init__(); self.hint = ""; self.setAcceptRichText(False)
    def set_hint(self, t): self.hint = t; self.viewport().update()
    def paintEvent(self, e):
        super().paintEvent(e)
        if self.toPlainText() or not self.hint: return
        p = QPainter(self.viewport()); p.setFont(self.font()); p.setPen(col("muted")); m = int(self.document().documentMargin()); p.drawText(self.viewport().rect().adjusted(m, m, -m, -m), int(Qt.AlignLeft | Qt.AlignTop) | int(Qt.TextWordWrap), self.hint)
