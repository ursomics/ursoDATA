"""The small window where the accent, left panel and window colors are chosen."""
from __future__ import annotations
from PySide6.QtCore import QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QColorDialog, QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout

from . import palette as P, theme as T
from .theme import col, u
from .widgets import button, dim, h2


class Swatch(QAbstractButton):
    """One color as a circle; a ring marks the one in use. key "" = choose a color of your own."""
    def __init__(self, kind, key):
        super().__init__(); self.kind, self.key, self.own = kind, key, None; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.TabFocus); self.setAttribute(Qt.WA_Hover); self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setToolTip(P.label(kind, key) if key else "Choose another color"); self.setAccessibleName(self.toolTip()); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(32), u(32))

    def color(self):
        if not self.key: return QColor(self.own) if self.own else None
        if self.kind == "accent": return QColor(P.ACCENTS[self.key][1 if T.is_dark() else 2])
        if self.key == "same": return col("side")
        c, s = P.colors(T.DARK, T.LIGHT, T.is_dark(), window=self.key if self.kind == "window" else "gray", side=self.key if self.kind == "side" else "gray")
        q = QColor(s["side"] if self.kind == "side" else c["bg"])
        if self.key in P.TONES and self.key != "gray": h, x, l, _ = q.getHslF(); q.setHslF(h, min(1, x * 1.7), min(.86, l + .07) if l < .5 else l - .06)      # a little stronger, so the circles can be told apart
        return q

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()); d = u(20); b = QRectF((r.width() - d) / 2, (r.height() - d) / 2, d, d); c = self.color()
        if self.isChecked() or self.underMouse() or self.hasFocus(): m = u(4); p.setPen(QPen(col("text" if self.isChecked() else "faint"), 1.6)); p.setBrush(Qt.NoBrush); p.drawEllipse(b.adjusted(-m, -m, m, m))
        p.setPen(QPen(col("border") if T.is_dark() else col("faint"), 1)); p.setBrush(c if c else Qt.NoBrush); p.drawEllipse(b)
        if self.key == "same": T.draw_icon(p, "window", b.adjusted(u(3), u(3), -u(3), -u(3)), col("text"), 2)
        if not self.key and not c: T.draw_icon(p, "plus", b.adjusted(u(2), u(2), -u(2), -u(2)), col("muted"), 2)


class ColorPopup(QFrame):
    """Accent, left panel and window. A click changes the app at once; the choice is remembered."""
    ROWS = [("accent", "Accent", P.ACCENTS), ("side", "Left menu", P.SIDES), ("window", "Window", P.WINDOWS)]

    def __init__(self, win):
        super().__init__(win, Qt.Popup); self.win = win; self.setObjectName("popup"); self.setAccessibleName("Theme colors"); v = QVBoxLayout(self); v.setContentsMargins(u(18), u(16), u(18), u(14)); v.setSpacing(u(4)); v.addWidget(h2("Theme colors")); self.sw, self.names = {}, {}
        for kind, title, items in self.ROWS:
            v.addSpacing(u(8)); h = QHBoxLayout(); h.addWidget(dim(title, wrap=False)); h.addStretch(1); n = self.names[kind] = dim("", wrap=False); h.addWidget(n); v.addLayout(h); h = QHBoxLayout(); h.setSpacing(u(2)); h.setContentsMargins(-u(4), 0, 0, 0)
            for k in [*items, ""]: s = Swatch(kind, k); s.clicked.connect(lambda _=False, kind=kind, k=k: self.pick(kind, k)); h.addWidget(s); self.sw[kind, k] = s
            h.addStretch(1); v.addLayout(h)
        v.addSpacing(u(8)); h = QHBoxLayout(); self.reset = button("Back to the original colors", lambda: self.win.set_colors(**P.DEFAULT), "link"); h.addWidget(self.reset); h.addStretch(1); v.addLayout(h); self.show_state()

    def show_state(self):
        for kind, _, items in self.ROWS:
            now = T.PICK[kind]; own = now not in items; self.names[kind].setText(P.label(kind, now))
            for k in [*items, ""]: s = self.sw[kind, k]; s.setChecked(k == now or (own and not k)); s.own = now if own and not k else None; s.update()
        self.reset.setEnabled(T.PICK != P.DEFAULT)

    def pick(self, kind, key):
        if key: self.win.set_colors(**{kind: key}); return
        now = self.sw[kind, ""].own or {"accent": T.C["accent"], "side": T.S["side"], "window": T.C["bg"]}[kind]; self.hide()
        q = QColorDialog.getColor(QColor(now), self.win, {"accent": "Accent color", "side": "Color of the left menu", "window": "Color of the window"}[kind])
        if q.isValid(): self.win.set_colors(**{kind: q.name()})
        self.show_state()

    def open_at(self, w):
        """Above the button in the left panel."""
        self.show_state(); self.adjustSize(); p = w.mapToGlobal(QPoint(0, 0)); self.move(p.x(), max(self.win.mapToGlobal(QPoint(0, 0)).y() + 8, p.y() - self.height() - u(8))); self.show()
