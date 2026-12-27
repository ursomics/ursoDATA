"""The page of a panel figure on screen: rulers in mm, the drawn figure, and panels that can be moved and resized."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme as T
from .theme import col, u

HANDLES = {(0, 0): Qt.SizeFDiagCursor, (.5, 0): Qt.SizeVerCursor, (1, 0): Qt.SizeBDiagCursor, (0, .5): Qt.SizeHorCursor, (1, .5): Qt.SizeHorCursor, (0, 1): Qt.SizeBDiagCursor, (.5, 1): Qt.SizeVerCursor, (1, 1): Qt.SizeFDiagCursor}


class PanelCanvas(QWidget):
    picked = Signal(object)              # panel index or None
    placed = Signal(int, object)         # panel index, new place (x, y, w, h) in mm
    removed = Signal(object)
    double = Signal(int)

    def __init__(self):
        super().__init__(); self.W, self.H, self.edge, self.places, self.sel, self.names = 183.0, 130.0, 3.0, [], None, []; self.pm, self.msg, self.drawn = None, "", []; self.drag = None; self.live, self.guides = None, []
        self.setMouseTracking(True); self.setFocusPolicy(Qt.ClickFocus); self.setMinimumSize(320, 220); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); T.BUS.changed.connect(self.update)

    def set_state(self, W, H, edge, places, sel, names): self.W, self.H, self.edge, self.places, self.sel, self.names = W, H, edge, places, sel, names; self.update()
    def set_png(self, data, msg=""):
        self.pm = None; self.msg = msg; self.drawn = list(self.places)
        if data: self.pm = QPixmap(); self.pm.loadFromData(data)
        self.update()
    def busy(self): return self.drag is not None
    def dpi(self): return max(90, min(300, int(self._page()[2] * 25.4 * max(1.5, self.devicePixelRatioF() or 1.0))))

    def _page(self):
        """Left and top of the page on screen, and pixels per mm."""
        m, t = u(34), u(24); k = min((self.width() - m - u(8)) / self.W, (self.height() - t - u(8)) / self.H); return m, t, max(.2, k)

    def _rect(self, p): x0, y0, k = self._page(); return QRectF(x0 + p[0] * k, y0 + p[1] * k, p[2] * k, p[3] * k)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform); x0, y0, k = self._page(); page = QRectF(x0, y0, self.W * k, self.H * k); f = T.font(.8); p.setFont(f); fm = p.fontMetrics()
        step = next(s for s in (10, 20, 50, 100) if s * k > u(60) or s == 100); p.setPen(QPen(col("faint"), 1))
        for mm in range(0, int(max(self.W, self.H)) + 1, 10):
            big = mm % step == 0; n = u(6) if big else u(3)
            if mm <= self.W: x = x0 + mm * k; p.drawLine(QPointF(x, y0 - n), QPointF(x, y0 - 1))
            if mm <= self.H: y = y0 + mm * k; p.drawLine(QPointF(x0 - n, y), QPointF(x0 - 1, y))
        p.setPen(col("muted"))
        for mm in range(0, int(max(self.W, self.H)) + 1, step):
            if mm <= self.W - 4: p.drawText(QRectF(x0 + mm * k - u(30), 0, u(60), y0 - u(7)), Qt.AlignHCenter | Qt.AlignBottom, str(mm))
            if 0 < mm <= self.H - 2: p.drawText(QRectF(0, y0 + mm * k - fm.height() / 2, x0 - u(9), fm.height()), Qt.AlignRight | Qt.AlignVCenter, str(mm))
        p.fillRect(page, QColor("white"))
        if not T.is_dark(): p.setPen(QPen(col("border"), 1)); p.setBrush(Qt.NoBrush); p.drawRect(page)
        if self.pm is None or not self.places:
            p.setFont(T.font()); p.setPen(QColor("#6b6b6b")); p.drawText(page.adjusted(u(30), 0, -u(30), 0), Qt.AlignCenter | Qt.TextWordWrap, self.msg); return
        now = list(self.places)
        if self.drag and self.live: now[self.drag["i"]] = self.live
        if now == self.drawn or len(now) != len(self.drawn): p.drawPixmap(page, self.pm, QRectF(self.pm.rect()))
        else:                       # while something moves: the last picture, cut into its panels
            s = self.pm.width() / self.W; top = self.drag["i"] if self.drag else self.sel
            for i in sorted(range(len(now)), key=lambda i: i == top):
                q = self.drawn[i]; p.fillRect(self._rect(now[i]), QColor("white")); p.drawPixmap(self._rect(now[i]), self.pm, QRectF(q[0] * s, q[1] * s, q[2] * s, q[3] * s))
        p.setBrush(Qt.NoBrush)
        if self.guides:
            p.setPen(QPen(QColor("#e0439a"), 1.2, Qt.DashLine))
            for how, v in self.guides: a = (x0 if how == "v" else y0) + v * k; p.drawLine(*((QPointF(a, page.top()), QPointF(a, page.bottom())) if how == "v" else (QPointF(page.left(), a), QPointF(page.right(), a))))
        if self.sel is not None and self.sel < len(now):
            r = self._rect(now[self.sel]); A = col("accent"); p.setPen(QPen(A, 1.8)); p.drawRect(r); d = u(10)
            for a, b in HANDLES: p.setBrush(QColor("white")); p.setPen(QPen(A, 1.8)); p.drawRoundedRect(QRectF(r.x() + a * r.width() - d / 2, r.y() + b * r.height() - d / 2, d, d), 3, 3)
            if self.drag and self.live:
                t = f"{self.live[2]:.0f} × {self.live[3]:.0f} mm"; p.setFont(T.font(.88)); w = p.fontMetrics().horizontalAdvance(t) + u(16); hh = u(24); b = QRectF(r.right() - w - u(10), r.bottom() - hh - u(10), w, hh); p.setPen(Qt.NoPen); p.setBrush(A); p.drawRoundedRect(b, u(6), u(6)); p.setPen(col("on")); p.drawText(b, Qt.AlignCenter, t)

    # ---- mouse and keys
    def _at(self, pos):
        """(panel, handle) under the mouse; handle None = the panel itself."""
        if self.sel is not None and self.sel < len(self.places):
            r = self._rect(self.places[self.sel]); d = u(11)
            for a, b in HANDLES:
                if abs(pos.x() - r.x() - a * r.width()) < d and abs(pos.y() - r.y() - b * r.height()) < d: return self.sel, (a, b)
            if r.contains(pos): return self.sel, None
        for i in reversed(range(len(self.places))):
            if self._rect(self.places[i]).contains(pos): return i, None
        return None, None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or self.pm is None: return
        i, h = self._at(e.position()); self.picked.emit(i)
        if i is not None: self.drag = dict(i=i, h=h, at=e.position(), from_=self.places[i], moved=False)

    def mouseMoveEvent(self, e):
        if not self.drag:
            i, h = self._at(e.position()) if self.pm is not None else (None, None); self.setCursor(HANDLES[h] if h else Qt.SizeAllCursor if i is not None else Qt.ArrowCursor); return
        from ..report import panels as PN
        D = self.drag; k = self._page()[2]; dx, dy = (e.position().x() - D["at"].x()) / k, (e.position().y() - D["at"].y()) / k; x, y, w, h = D["from_"]
        if not D["moved"] and abs(dx) * k < 4 and abs(dy) * k < 4: return
        D["moved"] = True; tol = 0 if e.modifiers() & Qt.AltModifier else 5 / k
        if D["h"] is None: q, self.guides = PN.snap(self.places, D["i"], (min(max(0, x + dx), self.W - w), min(max(0, y + dy), self.H - h), w, h), self.W, self.H, self.edge, tol)
        else:
            a, b = D["h"]; l, r, t, o = x, x + w, y, y + h; m = PN.MIN_MM; sides = []
            if a == 0: l = min(max(0, l + dx), r - m); sides.append("left")
            if a == 1: r = max(min(self.W, r + dx), l + m); sides.append("right")
            if b == 0: t = min(max(0, t + dy), o - m); sides.append("top")
            if b == 1: o = max(min(self.H, o + dy), t + m); sides.append("bottom")
            q, self.guides = PN.snap(self.places, D["i"], (l, t, r - l, o - t), self.W, self.H, self.edge, tol, sides, move=False)
        self.live = q; self.update()

    def mouseReleaseEvent(self, e):
        D, q = self.drag, self.live; self.drag, self.live, self.guides = None, None, []; self.update()
        if D and D["moved"] and q: self.placed.emit(D["i"], q)

    def mouseDoubleClickEvent(self, e):
        i, _ = self._at(e.position())
        if i is not None: self.drag = None; self.picked.emit(i); self.double.emit(i)

    def keyPressEvent(self, e):
        d = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(e.key()); i = self.sel
        if i is None or i >= len(self.places): return super().keyPressEvent(e)
        if d: s = 5 if e.modifiers() & Qt.ShiftModifier else 1; x, y, w, h = self.places[i]; self.placed.emit(i, (x + d[0] * s, y + d[1] * s, w, h))
        elif e.key() in (Qt.Key_Delete, Qt.Key_Backspace): self.removed.emit(i)
        elif e.key() == Qt.Key_Escape: self.picked.emit(None)
        else: super().keyPressEvent(e)
