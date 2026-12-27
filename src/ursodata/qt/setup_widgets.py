"""Painted parts of the set-up pages: the drop area, the preview of the object and the map of a run."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QToolTip, QWidget

from . import theme as T
from .theme import C, col, u


class DropZone(QAbstractButton):
    """Drop folders or files here, or click to choose a folder."""
    def __init__(self):
        super().__init__(); self.hot = False; self.sub = "or click to choose a folder"; self.setCursor(Qt.PointingHandCursor); self.setAttribute(Qt.WA_Hover); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("Choose a data folder"); T.BUS.changed.connect(self.updateGeometry)
    def sizeHint(self): return QSize(u(400), u(150))
    def set_active(self, on): self.hot = on; self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); on = self.hot or self.underMouse() or self.hasFocus(); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(col("accent" if on else "faint"), 1.4, Qt.DashLine)); p.setBrush(col("accent", .08) if self.hot else Qt.NoBrush); p.drawRoundedRect(r, u(10), u(10))
        a, b = T.font(1.02, QFont.DemiBold), T.font(.95); A, B = QFontMetrics(a), QFontMetrics(b); s = u(30); h = s + u(8) + A.height() + u(3) + B.height(); y = (self.height() - h) / 2
        T.draw_icon(p, "folder", QRectF((self.width() - s) / 2, y, s, s), col("accent" if on else "muted"), 1.5); y += s + u(8)
        p.setFont(a); p.setPen(col("text")); p.drawText(QRectF(0, y, self.width(), A.height()), Qt.AlignCenter, "Drop to add" if self.hot else "Drag your folder or files here"); y += A.height() + u(3)
        p.setFont(b); p.setPen(col("muted")); p.drawText(QRectF(0, y, self.width(), B.height()), Qt.AlignCenter, self.sub)


class MatrixPreview(QWidget):
    """Cells × genes of every sample, from the real counts when they can be read."""
    MAX = 6

    def __init__(self):
        super().__init__(); self.rows, self.data, self.sets = [], {}, []; self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)

    def set(self, rows, data=None, sets=()):
        """rows = [(sample, color), ...]; data = {sample: image}"""
        self.rows, self.data, self.sets = rows, data or {}, sets; self.updateGeometry(); self.update()

    def _h(self): return u(82 if len(self.rows) <= 4 else 58)
    def sizeHint(self):
        n = min(len(self.rows), self.MAX); return QSize(u(480), max(1, n) * (self._h() + u(10)) + (u(28) if self.sets else 0) + (u(24) if len(self.rows) > self.MAX else 0))
    def minimumSizeHint(self): return QSize(u(260), self.sizeHint().height())

    def paintEvent(self, e):
        p = QPainter(self); fm = self.fontMetrics(); h = self._h(); g = u(10); y = 0; shown = self.rows[:self.MAX]
        nw = min(u(130), max([fm.horizontalAdvance(s) for s, _ in shown] or [0]) + u(14)); x0 = nw + u(10); W = self.width() - x0
        for s, c in shown:
            p.setPen(col("text")); p.drawText(QRectF(0, y, nw, h), Qt.AlignVCenter | Qt.AlignLeft, fm.elidedText(s, Qt.ElideMiddle, nw - u(8))); p.fillRect(QRectF(nw, y, u(4), h), QColor(c)); p.fillRect(QRectF(x0, y, W, h), col("card" if T.is_dark() else "side"))
            im = self.data.get(s)
            if im is not None:
                nr, nc = im.shape; cw, ch = W / nc, h / nr
                for i in range(nr):
                    for j in range(nc):
                        if im[i, j] > 0: k = QColor(C["accent"]); k.setAlphaF(.2 + .8 * float(im[i, j])); p.fillRect(QRectF(x0 + j * cw + .5, y + i * ch + .5, cw - 1, ch - 1), k)
            y += h + g
        f = T.font(.88); p.setFont(f); fm = QFontMetrics(f); p.setPen(col("muted"))
        if self.sets and self.data:
            n = self.sets[-1][2]
            for name, a, b in self.sets:
                x, w = x0 + W * a / n, W * (b - a) / n; p.setPen(col("faint")); p.drawLine(QPointF(x + 2, y), QPointF(x + w - 2, y)); p.setPen(col("muted")); p.drawText(QRectF(x, y + u(4), w, fm.height()), Qt.AlignCenter, fm.elidedText(name, Qt.ElideRight, int(w)))
            y += u(28)
        if len(self.rows) > self.MAX: p.drawText(QRectF(x0, y, W, u(22)), Qt.AlignVCenter, f"and {len(self.rows) - self.MAX} more samples")


class RunMap(QWidget):
    """Samples on the left, the steps in the middle, the files on the right."""
    MAX = 8
    clicked = Signal(str, int)      # what: sample | step | file, and its number; sample -1 = "and n more"

    def __init__(self):
        super().__init__(); self.hits, self.over, self.tip = [], None, lambda what, i: ""; self.setMouseTracking(True); self.samples, self.stations, self.files = [], [], []; self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); T.BUS.changed.connect(self.updateGeometry)

    def set(self, samples, stations, files):
        """samples = [(name, color, done)], stations = [(name, icon, note, state)], files = [(name, note, state)]; state = "" | now | done | bad"""
        k = (samples, stations, files)
        if k != (self.samples, self.stations, self.files): self.samples, self.stations, self.files = k; self.updateGeometry(); self.update()

    def _at(self, pos): return next((k for r, k in self.hits if r.contains(QPointF(pos))), None)
    def _hover(self, k):
        if k != self.over: self.over = k; self.setCursor(Qt.PointingHandCursor if k else Qt.ArrowCursor); self.update()
    def mouseMoveEvent(self, e): self._hover(self._at(e.position()))
    def leaveEvent(self, e): self._hover(None)
    def mouseReleaseEvent(self, e):
        k = self._at(e.position())
        if k and e.button() == Qt.LeftButton: self.clicked.emit(*k)
    def event(self, e):
        if e.type() == QEvent.ToolTip:
            k = self._at(e.pos()); t = self.tip(*k) if k else ""
            QToolTip.showText(e.globalPos(), t, self) if t else QToolTip.hideText()
            return True
        return super().event(e)

    def _shown(self):
        s = self.samples; return s if len(s) <= self.MAX else s[:self.MAX - 1] + [(f"and {len(s) - self.MAX + 1} more", C["faint"], all(x[2] for x in s[self.MAX - 1:]))]

    def _rows(self):
        """Top of every sample pill, with a gap between conditions."""
        y, out, last = 0, [], None
        for _, c, _ in self._shown():
            if last is not None: y += u(43 if len(self._shown()) <= 5 else 38) + (u(12) if c != last else 0)
            out.append(y); last = c
        return out

    def sizeHint(self):
        r = self._rows(); return QSize(u(760), max((r[-1] if r else 0) + u(38), u(150), len(self.files) * u(72)) + u(6))
    def minimumSizeHint(self): return QSize(u(520), self.sizeHint().height())

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); W, H = self.width(), self.height(); sh = self._shown(); rows = self._rows(); ph = u(36); pw = min(u(210), W * .19); fw = min(u(236), W * .22); d = u(52)
        top = (H - ((rows[-1] if rows else 0) + ph)) / 2; cy = H / 2 - u(16); n = max(1, len(self.stations)); a, b = pw + (W - pw - fw) * .27, W - fw - (W - pw - fw) * .2
        xs = [a + (b - a) * i / (n - 1) for i in range(n)] if n > 1 else [(a + b) / 2]; fm = self.fontMetrics(); m = len(sh)
        started = any(s[3] for s in self.stations); self.hits = []; more = len(self.samples) > self.MAX
        for i, ((name, c, done), y) in enumerate(zip(sh, rows)):
            y += top; r = QRectF(0, y, pw, ph); p.setPen(Qt.NoPen); key = ("sample", -1 if more and i == m - 1 else i); self.hits.append((r, key)); p.setBrush(col("btnh") if self.over == key else col("btn" if T.is_dark() else "side", .8)); p.drawRoundedRect(r, u(7), u(7)); p.setBrush(QColor(c)); q = u(9); p.drawEllipse(QRectF(u(12), y + (ph - q) / 2, q, q))
            p.setPen(col("text")); p.drawText(QRectF(u(30), y, pw - u(62), ph), Qt.AlignVCenter, fm.elidedText(name, Qt.ElideMiddle, int(pw - u(62))))
            if done: T.draw_icon(p, "check", QRectF(pw - u(28), y + (ph - u(16)) / 2, u(16), u(16)), col("text"), 2)
            end = cy + (i - (m - 1) / 2) * min(u(5), u(30) / max(1, m)); path = QPainterPath(QPointF(pw, y + ph / 2)); x1 = xs[0] - d / 2 - u(4); path.cubicTo(QPointF(pw + (x1 - pw) * .55, y + ph / 2), QPointF(pw + (x1 - pw) * .5, end), QPointF(x1, end))
            k = QColor(c); k.setAlphaF(1 if done or started else .35); p.setPen(QPen(k, 2)); p.setBrush(Qt.NoBrush); p.drawPath(path)
            for j in range(n - 1):
                k = QColor(c); k.setAlphaF(1 if self.stations[j][3] == "done" else .3); p.setPen(QPen(k, 2)); p.drawLine(QPointF(xs[j] + d / 2 + u(4), end), QPointF(xs[j + 1] - d / 2 - u(4), end))
        small = T.font(.9); sm = QFontMetrics(small); slot = (xs[1] - xs[0]) if n > 1 else u(180)
        for i, ((name, ic, note, st), x) in enumerate(zip(self.stations, xs)):
            hot = self.over == ("step", i); w = min(slot, u(120)); self.hits.append((QRectF(x - w / 2, cy - d / 2, w, d + u(8) + fm.height() + sm.height()), ("step", i)))
            now, done, bad = st == "now", st == "done", st == "bad"; p.setPen(Qt.NoPen); p.setBrush(col("accent" if now else "err" if bad else "sel" if done else "btn")); p.drawEllipse(QPointF(x, cy), d / 2, d / 2); s = u(24)
            if hot: p.setPen(QPen(col("accent"), 1.6)); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(x, cy), d / 2, d / 2)
            T.draw_icon(p, "check" if done else "cross" if bad else ic, QRectF(x - s / 2, cy - s / 2, s, s), col("on" if now or bad else "text" if done else "muted"), 1.8)
            p.setFont(self.font()); p.setPen(col("text")); p.drawText(QRectF(x - slot / 2, cy + d / 2 + u(6), slot, fm.height()), Qt.AlignCenter, name)
            p.setFont(small); p.setPen(col("accent" if now else "err" if bad else "muted")); p.drawText(QRectF(x - slot / 2, cy + d / 2 + u(6) + fm.height(), slot, sm.height()), Qt.AlignCenter, sm.elidedText(note, Qt.ElideRight, int(slot)))
        fh = u(56); k = len(self.files)
        for i, (name, note, st) in enumerate(self.files):
            y = cy + (i - (k - 1) / 2) * u(84) - fh / 2; y = max(0, y); x = W - fw; x0 = xs[-1] + d / 2 + u(4); path = QPainterPath(QPointF(x0, cy)); path.cubicTo(QPointF(x0 + (x - x0) * .5, cy), QPointF(x0 + (x - x0) * .5, y + fh / 2), QPointF(x, y + fh / 2))
            done = st == "done"; p.setPen(QPen(col("text" if done else "faint"), 2 if done else 1.6)); p.setBrush(Qt.NoBrush); p.drawPath(path); self.hits.append((QRectF(x, y, fw, fh), ("file", i))); hot = self.over == ("file", i); p.setPen(QPen(col("accent") if done or hot else col("err") if st == "bad" else col("border"), 1.2)); p.setBrush(col("btn" if hot else "card")); p.drawRoundedRect(QRectF(x, y, fw - 1, fh), u(8), u(8))
            s = u(20); T.draw_icon(p, "check" if done else "file", QRectF(x + u(13), y + (fh - s) / 2, s, s), col("accent" if done else "muted"), 1.7); tx = x + u(44); tw = int(fw - u(52)); yy = y + (fh - fm.height() - sm.height()) / 2
            p.setFont(self.font()); p.setPen(col("text" if done else "muted")); p.drawText(QRectF(tx, yy, tw, fm.height()), Qt.AlignVCenter, fm.elidedText(name, Qt.ElideMiddle, tw)); p.setFont(small); p.setPen(col("muted")); p.drawText(QRectF(tx, yy + fm.height(), tw, sm.height()), Qt.AlignVCenter, sm.elidedText(note, Qt.ElideRight, tw))
