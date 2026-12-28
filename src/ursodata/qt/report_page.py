"""The Report page of the desktop app: reports of single and panel figures with a real preview, and the methods and packages report."""
from __future__ import annotations
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap, QTextOption
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QButtonGroup, QCheckBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QScrollArea, QStackedWidget, QStyle, QStyledItemDelegate, QTextBrowser, QVBoxLayout, QWidget)

from .common import start_dir
from . import theme as T
from .studio import side_column
from .theme import col, u
from .toolbar import Field, Tool
from .widgets import Elide, OptionRow, Picture, Segmented, Switch, button, dim, h2, hline, row, scaled

FORMATS = [("Word", "docx"), ("PowerPoint", "pptx"), ("PDF", "pdf")]


class FigureRow(QStyledItemDelegate):
    """A figure in the list: tick box, small picture, name and a grip for dragging."""
    def sizeHint(self, o, ix): return QSize(u(200), u(60))
    def editorEvent(self, *_): return False          # the list ticks a figure itself: ticking here as well would undo it

    def paint(self, p, o, ix):
        p.save(); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform); r = QRectF(o.rect); on = ix.data(Qt.CheckStateRole) in (Qt.Checked, Qt.Checked.value)
        if o.state & QStyle.State_MouseOver: p.setPen(Qt.NoPen); p.setBrush(col("sel", .45)); p.drawRoundedRect(r.adjusted(0, 1, 0, -2), u(6), u(6))
        d = u(20); b = QRectF(r.x() + u(4), r.center().y() - d / 2, d, d); p.setPen(Qt.NoPen if on else QPen(col("faint"), 1.8)); p.setBrush(col("accent") if on else Qt.NoBrush); p.drawRoundedRect(b, u(5), u(5))
        if on: T.draw_icon(p, "check", b.adjusted(u(3), u(3), -u(3), -u(3)), col("on"), 2.6)
        t = QRectF(b.right() + u(10), r.y() + u(9), u(56), r.height() - u(18)); p.setOpacity(1 if on else .5); p.setPen(Qt.NoPen if T.is_dark() else QPen(col("border"), 1)); p.setBrush(QColor("white")); p.drawRoundedRect(t, u(4), u(4)); pm = ix.data(Qt.UserRole + 1)
        if pm is not None and not pm.isNull(): a = t.adjusted(3, 3, -3, -3); k = min(a.width() / pm.width(), a.height() / pm.height()); w, h = pm.width() * k, pm.height() * k; p.drawPixmap(QRectF(a.center().x() - w / 2, a.center().y() - h / 2, w, h), pm, QRectF(pm.rect()))
        p.setOpacity(1); p.setPen(col("text" if on else "muted")); p.setFont(T.font(.95)); x = t.right() + u(10); p.drawText(QRectF(x, r.y(), r.right() - x - u(24), r.height() - 1), Qt.AlignVCenter | Qt.TextWordWrap, ix.data(Qt.DisplayRole)); T.draw_icon(p, "grip", QRectF(r.right() - u(20), r.center().y() - u(8), u(16), u(16)), col("faint")); p.fillRect(QRectF(r.x(), r.bottom(), r.width(), 1), col("line")); p.restore()


class FigureList(QListWidget):
    """A click anywhere on a figure ticks it; dragging changes the order."""
    def __init__(self, changed):
        super().__init__(); self.setItemDelegate(FigureRow(self)); self.setDragDropMode(QAbstractItemView.InternalMove); self.setMouseTracking(True); self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel); self.setSelectionMode(QAbstractItemView.SingleSelection); self._down = None
        self.model().rowsMoved.connect(lambda *_: changed(True)); self.itemChanged.connect(lambda *_: changed(False)); self.setAccessibleName("Figures in the report"); T.BUS.changed.connect(self.scheduleDelayedItemsLayout)

    def mousePressEvent(self, e): self._down = (self.itemAt(e.position().toPoint()), e.position().toPoint()); super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e); it, at = self._down or (None, None); self._down = None
        if it is not None and e.button() == Qt.LeftButton and self.itemAt(e.position().toPoint()) is it and (e.position().toPoint() - at).manhattanLength() < 6: self.flip(it)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space and self.currentItem(): self.flip(self.currentItem())
        else: super().keyPressEvent(e)

    @staticmethod
    def flip(it): it.setCheckState(Qt.Unchecked if it.checkState() == Qt.Checked else Qt.Checked)

    def ids(self, ticked=True): return [self.item(i).data(Qt.UserRole) for i in range(self.count()) if not ticked or self.item(i).checkState() == Qt.Checked]


class PageThumb(QAbstractButton):
    def __init__(self, png, n): super().__init__(); self.pm = QPixmap(); self.pm.loadFromData(png); self.pm = self.pm.scaledToWidth(u(84) * 3, Qt.SmoothTransformation); self.n = n; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setAccessibleName(f"Page {n}"); self.setFixedSize(self.sizeHint())
    def sizeHint(self): w = u(84); return QSize(w, int((w - 6) * self.pm.height() / max(1, self.pm.width())) + 6 + u(22))
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform); r = QRectF(3, 3, self.width() - 6, self.height() - 6 - u(22)); p.drawPixmap(r, self.pm, QRectF(self.pm.rect())); on = self.isChecked()
        if on or self.hasFocus(): p.setPen(QPen(col("accent"), 2.4)); p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), 3, 3)
        elif not T.is_dark(): p.setPen(QPen(col("border"), 1)); p.drawRect(r)
        p.setPen(col("text" if on else "muted")); p.setFont(T.font(.88)); p.drawText(QRectF(0, r.bottom(), self.width(), u(22)), Qt.AlignCenter, str(self.n))


class ReportMixin:
    def _page_report(self):
        self.rep_mode, self.rep_kind, self.rep_page_n, self._tick = "single", QSettings("ursoSOFT", "ursoDATA").value("report_format", "docx"), 0, {}; self.rep_kind = self.rep_kind if self.rep_kind in dict((b, a) for a, b in FORMATS) else "docx"
        w = QWidget(); w.setObjectName("page"); v = QVBoxLayout(w); v.setContentsMargins(u(40), u(18), u(28), u(18)); v.setSpacing(u(14)); h = QHBoxLayout(); self.rep_seg = Segmented([("Single figures", "single"), ("Panel figures", "panel"), ("Methods and packages", "methods")], "single"); self.rep_seg.picked.connect(self._rep_mode); h.addWidget(self.rep_seg); h.addStretch(1); h.addWidget(dim("Report on", wrap=False, k=1.0)); h.addWidget(self._folder_btn()); v.addLayout(h)
        self.rep_stack = QStackedWidget(); v.addWidget(self.rep_stack, 1); self.rep_stack.addWidget(self._report_view()); self.rep_stack.addWidget(self._methods_view()); self._rep_timer = QTimer(self, singleShot=True, interval=350); self._rep_timer.timeout.connect(self._rep_draw); show = lambda: self.R and self._open_link(f"folder:{self.R.report_dir()}")
        fmt = Segmented(FORMATS, self.rep_kind); fmt.picked.connect(self._rep_format); self.rep_fmts.append(fmt)
        self.rep_on, self.rep_off = Tool("ticks", "Select all", "Put every figure in the report", lambda *_: self._rep_all(True), check=True), Tool("noticks", "Unselect all", "Start from an empty report", lambda *_: self._rep_all(False), check=True)
        self.toolbar.add("report", [[Field(fmt, "Report as")], [self.rep_on, self.rep_off], [Tool("left", tip="Page before", fn=lambda: self._rep_turn(-1)), Tool("chevron", tip="Next page", fn=lambda: self._rep_turn(1))], None, [Tool("folder", "Show folder", "Open the folder with the finished reports", show)]])
        self.toolbar.add("report_methods", [[Tool("copy", "Copy methods", "Copy the methods and their references", self._rep_copy), Tool("book", "Save references", "A file for EndNote or Zotero (.ris)", self._rep_ris)], None, [Tool("folder", "Show folder", "Open the folder with the finished reports", show)]])
        return self._with_empty(w, "Run your data first, or open the output folder of an earlier run.")

    def _report_view(self):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(22)); L = QWidget(); L.setFixedWidth(u(232)); lv = QVBoxLayout(L); lv.setContentsMargins(0, 0, 0, 0); lv.setSpacing(u(8)); T.BUS.changed.connect(lambda: L.setFixedWidth(u(232))); q = QHBoxLayout(); q.addWidget(h2("Figures")); q.addStretch(1); a = button("Unselect all", lambda: self._rep_all(not self.rep_list.ids()), "link"); self.rep_allb = a; self.no_tools.append(a); q.addWidget(a); lv.addLayout(q); lv.addWidget(hline())
        self.rep_list = FigureList(self._rep_ticked); lv.addWidget(self.rep_list, 1); self.rep_none = dim(""); lv.addWidget(self.rep_none); lv.addWidget(dim("Drag to change the order.", wrap=False, k=.9)); lv.addWidget(button("Make more in Plot studio", lambda: (self._studio_mode("panel" if self.rep_mode == "panel" else "single"), self.go("plots")))); h.addWidget(L)
        self.rep_pages = QScrollArea(); self.rep_pages.setWidgetResizable(True); self.rep_pages.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.rep_pages.setFixedWidth(u(100)); T.BUS.changed.connect(lambda: self.rep_pages.setFixedWidth(u(100))); inner = QWidget(); inner.setObjectName("pagein"); self.rep_pv = QVBoxLayout(inner); self.rep_pv.setContentsMargins(0, 0, 0, 0); self.rep_pv.setSpacing(u(10)); self.rep_pv.addStretch(1); self.rep_pages.setWidget(inner); h.addWidget(self.rep_pages); self.rep_pg = QButtonGroup(self); self.rep_th = []
        m = QVBoxLayout(); m.setSpacing(u(8)); self.rep_pic = Picture("", paper=False); self.rep_pic.frame = True; m.addWidget(self.rep_pic, 1); self.rep_count = dim("", wrap=False, k=.92); self.rep_count.setAlignment(Qt.AlignCenter); m.addWidget(self.rep_count); h.addLayout(m, 1)
        R = QVBoxLayout(); R.setSpacing(u(10)); h.addLayout(R); sc, v = side_column(262); R.addWidget(sc, 1); self.rep_fmts = [Segmented(FORMATS, self.rep_kind, fill=True, tight=True)]; f = self.rep_fmts[0]; f.picked.connect(self._rep_format); self.no_tools.append(f); v.addWidget(f); self.rep = {}
        for k, lbl in (("title", "Title"), ("subtitle", "Subtitle"), ("author", "Author"), ("file_name", "File name")): c = QVBoxLayout(); c.setSpacing(u(3)); c.addWidget(dim(lbl, wrap=False, k=.9)); e = QLineEdit(); e.textEdited.connect(self._rep_again); c.addWidget(e); v.addLayout(c); self.rep[k] = e
        self.rep["author"].setPlaceholderText("Optional"); v.addSpacing(u(4)); v.addWidget(hline())
        for k, lbl in (("title_slide", "Title page"), ("summary_slide", "Data summary"), ("captions", "Figure legends"), ("methods_slide", "Methods and references")): s = Switch(); s.setChecked(True); s.setAccessibleName(lbl); s.toggled.connect(self._rep_again); q = row(lbl, s); q.lbl.setObjectName(""); v.addWidget(q); self.rep[k] = s
        v.addWidget(hline()); q = QHBoxLayout(); c = QVBoxLayout(); c.setSpacing(0); self.tpl_name, self.tpl_sub = Elide(), dim("", k=.88); c.addWidget(self.tpl_name); c.addWidget(self.tpl_sub); q.addLayout(c, 1); self.tpl_btn = button("Choose", self._tpl_click); q.addWidget(self.tpl_btn); self.tpl_w = QWidget(); self.tpl_w.setLayout(q); q.setContentsMargins(0, 0, 0, 0); v.addWidget(self.tpl_w); v.addStretch(1)
        q = QHBoxLayout(); q.setContentsMargins(0, 0, u(12), 0); self.rep_btn = button("", self._rep_make, "primary"); q.addWidget(self.rep_btn); R.addLayout(q); self._rep_words(); return w

    def _methods_view(self):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(u(40)); m = QVBoxLayout(); m.setSpacing(u(10)); h.addLayout(m, 1)
        q = QHBoxLayout(); q.addWidget(h2("Methods and packages")); q.addStretch(1); self.pkg_note = dim("", wrap=False); q.addWidget(self.pkg_note); m.addLayout(q)
        self.pkg_view = QTextBrowser(); self.pkg_view.setAccessibleName("Preview of the methods and packages report"); self.pkg_view.setOpenExternalLinks(True); self.pkg_view.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere); self.pkg_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); m.addWidget(self.pkg_view, 1); self._pkg_info, self._pkg_old = {}, True; T.BUS.changed.connect(self._pkg_show)
        b = QWidget(); q = QHBoxLayout(b); q.setContentsMargins(0, 0, 0, 0); q.addWidget(button("Copy methods", self._rep_copy)); q.addWidget(button("Save references for EndNote or Zotero", self._rep_ris)); q.addStretch(1); self.no_tools.append(b); m.addWidget(b)
        sc, v = side_column(330); h.addWidget(sc); v.addWidget(h2("In this report")); v.addWidget(dim("Switch off what you don't need. Click a name to see that part.")); v.addWidget(hline()); self.pkg_tick = {}
        for a, b_, to in (("Methods", "What was done, with settings and versions", "methods"), ("References", "Numbered as in the text", "references"), ("Check before you use the text", "What ursoDATA can't know", "check"), ("Python and R packages", "Versions, and what is installed", "packages"),
                          ("Command-line tools", "STAR, kb, FastQC and others", "tools"), ("Settings of this run", "Taken from the finished run", "settings"), ("This computer", "System, processor, memory", "computer")):
            c = QVBoxLayout(); c.setSpacing(0); t = button(a, lambda to=to: self.pkg_view.scrollToAnchor(to), "link", "Show this part in the preview"); t.setStyleSheet("text-align: left; padding: 0"); c.addWidget(t, 0, Qt.AlignLeft); c.addWidget(dim(b_, k=.88))
            k = Switch("Include this part in the report"); k.setChecked(True); k.setAccessibleName(f"Include {a}"); k.toggled.connect(self._pkg_ticked); self.pkg_tick[to] = k
            q = QHBoxLayout(); q.setSpacing(u(6)); q.addLayout(c, 1); q.addWidget(k, 0, Qt.AlignVCenter); v.addLayout(q)
        v.addWidget(hline())
        self.pkg_all = Switch("Also what this run did not need, installed or not"); self.pkg_all.toggled.connect(lambda *_: self._pkg_read()); v.addWidget(OptionRow("List everything ursoDATA can use", "Off: only what this run used", self.pkg_all)); q = QHBoxLayout(); q.setSpacing(u(8)); self.pkg_make = [button("Make Word", lambda: self._pkg_report("docx"), "primary"), button("Make PDF", lambda: self._pkg_report("pdf"))]; [q.addWidget(x, 1) for x in self.pkg_make]; self._pkg_buttons(); v.addLayout(q); v.addStretch(1); return w

    # ------------------------------------------------------------ what is shown
    def _rep_mode(self, m):
        self.rep_mode = m; self.rep_seg.set(m); self.rep_stack.setCurrentIndex(1 if m == "methods" else 0); self.tool_row()
        if m == "methods": self._pkg_read()
        if m != "methods": self._rep_list_fill(); self._rep_words(); self.rep_page_n = 0; self._rep_again()

    def _rep_format(self, k):
        self.rep_kind = k; QSettings("ursoSOFT", "ursoDATA").setValue("report_format", k); [f.set(k) for f in self.rep_fmts]; self.rep_page_n = 0; self._rep_words(); self._rep_again()

    def _rep_words(self):
        k = self.rep_kind; name = {b: a for a, b in FORMATS}[k]; self.rep_btn.setText(f"Make {name} report"); t = QSettings("ursoSOFT", "ursoDATA").value(f"template_{k}") or ""; self.tpl_w.setVisible(k != "pdf")
        self.tpl_name.set(Path(t).name if t else f"No {name} template"); self.tpl_sub.setText("Your template" if t else "Plain black Arial"); self.tpl_btn.setText("Clear" if t else "Choose"); self.tpl_btn.setToolTip("" if t else "Use the fonts, header and logo of your own file" if k == "docx" else "Use the design of your own slides")
        for x in ("summary_slide", "methods_slide"): self.rep[x].parentWidget().setVisible(self.rep_mode != "panel")
        d = self._rep_dflt() if self.R else {}; [self.rep[x].setPlaceholderText(d.get(x, "")) for x in ("title", "subtitle", "file_name")]

    def _rep_dflt(self):
        from ..report import defaults
        d = dict(defaults(self.R))
        if self.rep_mode == "panel": d["file_name"] += "_panels"
        return d

    def _report_fill(self):
        """After opening other results or saving a figure."""
        if not self.R: return
        self._rep_list_fill(); self._rep_words(); self._drawn.pop("report", None); self._pkg_old = True
        if self.rep_mode == "methods" and self.current == "report": self._pkg_read()

    def _rep_list_fill(self):
        from ..report import plots
        if not self.R: return
        self.rep_list.blockSignals(True); self.rep_list.clear(); pan = self.rep_mode == "panel"; key = str(self.R.outdir)
        for r in plots.figures(self.R):
            if (r.get("kind") == "composite") != pan: continue
            pm = QPixmap(r["files"].get("png", "")); it = QListWidgetItem(r["title"]); it.setData(Qt.UserRole, r["id"]); it.setData(Qt.UserRole + 1, pm.scaled(240, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation) if not pm.isNull() else pm); it.setToolTip(r["title"] if len(r["title"]) > 40 else "")
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if self._tick.get((key, r["id"]), True) else Qt.Unchecked); self.rep_list.addItem(it)
        self.rep_list.blockSignals(False); n = self.rep_list.count(); self.rep_none.setVisible(not n); self.rep_list.setVisible(bool(n)); self.rep_none.setText("No panel figures yet." if pan else "No saved figures yet."); self._rep_lit()

    def _rep_ticked(self, moved):
        from ..report import plots
        key = str(self.R.outdir)
        for i in range(self.rep_list.count()): it = self.rep_list.item(i); self._tick[(key, it.data(Qt.UserRole))] = it.checkState() == Qt.Checked
        if moved:
            ids = self.rep_list.ids(False); rest = [r["id"] for r in plots.figures(self.R) if r["id"] not in ids]; plots.set_order(self.R, rest + ids if self.rep_mode == "panel" else ids + rest); QTimer.singleShot(0, self._gallery_fill)
        self._rep_lit(); self._rep_again()

    def _rep_lit(self):
        """Select all is lit when every figure is ticked, Unselect all when none is."""
        k, n = len(self.rep_list.ids()), self.rep_list.count(); self.rep_allb.setText("Unselect all" if k else "Select all")
        for t, on in ((self.rep_on, k == n), (self.rep_off, not k)): t.setChecked(bool(n) and on); t.setEnabled(bool(n))

    def _rep_all(self, on):
        self.rep_list.blockSignals(True); [self.rep_list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked) for i in range(self.rep_list.count())]; self.rep_list.blockSignals(False); self.rep_list.viewport().repaint()          # the ticks first, then the preview
        self._rep_ticked(False) if self.R else self._rep_lit()

    # ------------------------------------------------------------ the preview
    def _rep_again(self, *_): self._drawn.pop("report", None); self._rep_timer.start()

    def _rep_opts(self):
        o = {k: (w.isChecked() if isinstance(w, QCheckBox) else w.text().strip()) for k, w in self.rep.items()}; s = QSettings("ursoSOFT", "ursoDATA")
        for k in ("docx", "pptx"): o[f"template_{k}"] = s.value(f"template_{k}") or ""
        if self.rep_mode == "panel" and not o["file_name"]: o["file_name"] = self._rep_dflt()["file_name"]
        return o

    def _rep_draw(self):
        if self.R and self.current == "report" and self.rep_mode == "methods" and self._pkg_old: self._pkg_read()
        if not self.R or self.current != "report" or self.rep_mode == "methods" or self._drawn.get("report"): return
        from ..report import doc
        self._drawn["report"] = True; pan = self.rep_mode == "panel"; ids = self.rep_list.ids(); pages = []; msg = ""
        if pan and not ids: msg = "Tick a panel figure on the left." if self.rep_list.count() else "Make a panel figure in Plot studio first. It then shows up here."
        else:
            try: QGuiApplication.setOverrideCursor(Qt.WaitCursor); pages = doc.preview_pages(self.R, ids, dict(self._rep_opts(), template_docx="", template_pptx=""), self.rep_kind, pan, dpi=130)
            except Exception as e: msg = f"The preview can't be drawn: {e}"
            finally: QGuiApplication.restoreOverrideCursor()
        for b in self.rep_th: self.rep_pg.removeButton(b); self.rep_pv.removeWidget(b); b.hide(); b.deleteLater()
        self.rep_th = []
        for i, png in enumerate(pages): b = PageThumb(png, i + 1); b.clicked.connect(lambda _=False, i=i: self._rep_show(i)); self.rep_pg.addButton(b); self.rep_pv.insertWidget(i, b, 0, Qt.AlignHCenter); self.rep_th.append(b)
        self._pages = pages; self._fit_top()
        if pages: self._rep_show(min(self.rep_page_n, len(pages) - 1))
        else: self.rep_pic.set_msg(msg or "Nothing to show."); self.rep_count.setText("")

    def _rep_show(self, i):
        self.rep_page_n = i; self.rep_th[i].setChecked(True); self.rep_pages.ensureWidgetVisible(self.rep_th[i]); self.rep_pic.set_png(self._pages[i]); t = QSettings("ursoSOFT", "ursoDATA").value(f"template_{self.rep_kind}")
        self.rep_count.setText(f"{'Slide' if self.rep_kind == 'pptx' else 'Page'} {i + 1} of {len(self._pages)}" + (", shown without your template" if t and self.rep_kind != "pdf" else ""))

    def _rep_turn(self, d):
        if self.rep_th: self._rep_show(max(0, min(len(self.rep_th) - 1, self.rep_page_n + d)))

    # ------------------------------------------------------------ making files
    def _tpl_click(self):
        k = self.rep_kind; s = QSettings("ursoSOFT", "ursoDATA")
        if s.value(f"template_{k}"): s.setValue(f"template_{k}", "")
        else:
            f, _ = QFileDialog.getOpenFileName(self, "Choose a template", start_dir(), "Word (*.docx *.dotx)" if k == "docx" else "PowerPoint (*.pptx *.potx)")
            if f: s.setValue(f"template_{k}", f)
        self._rep_words(); self._rep_again()

    def _made(self, p):
        """Tell where the finished file is and offer to open it."""
        mb = QMessageBox(self); mb.setWindowTitle("Report"); mb.setText(f"{Path(p).name} is ready."); mb.setInformativeText(str(Path(p).parent)); a = mb.addButton("Open", QMessageBox.AcceptRole); b = mb.addButton("Show in folder", QMessageBox.ActionRole); mb.addButton("Close", QMessageBox.RejectRole); mb.setDefaultButton(a)
        def done(*_):
            if mb.clickedButton() is a: self._open_link(str(p))
            elif mb.clickedButton() is b: self._open_link(f"folder:{Path(p).parent}")
        mb.finished.connect(done); mb.setAttribute(Qt.WA_DeleteOnClose); mb.open()

    def _rep_make(self):
        if not self.R: return
        from .. import report as RP
        pan, kind = self.rep_mode == "panel", self.rep_kind; ids = self.rep_list.ids()
        if pan and not ids: return QMessageBox.information(self, "Report", "Tick at least one panel figure. You can make them in Plot studio.")
        R, o, done = self.R, self._rep_opts(), {}; t = o.get(f"template_{kind}")
        if t and not Path(t).is_file(): QMessageBox.warning(self, "Template", f"The template is not there any more:\n{t}\n\nThe report will use plain black Arial."); o[f"template_{kind}"] = ""
        def job(log): done["p"] = RP.build_panels(R, ids, kind, o, log=log) if pan else {"pptx": RP.build_pptx, "docx": RP.build_docx, "pdf": RP.build_pdf}[kind](R, ids, o, log=log)
        self.bg(self.rep_btn.text(), job, after=lambda: done.get("p") and self._made(done["p"]))

    # ---- the methods and packages report, read in the background: asking R and the tools for their versions takes a few seconds
    PKG_TASK = "Read the package versions"

    def _pkg_key(self): return str(self.R.outdir), self.pkg_all.isChecked()

    def _pkg_read(self):
        """Fill the preview; what was read before shows at once."""
        if not self.R: return
        if self._pkg_old: self._pkg_info, self._pkg_old = {}, False
        self._pkg_show()
        if self._pkg_key() in self._pkg_info or self.PKG_TASK in self.tasks: return
        from ..report import session
        R, key, got = self.R, self._pkg_key(), {}
        def job(log):
            try: got["info"] = session.collect(R, only_used=not key[1])
            except Exception as e: got["info"] = str(e)
        def after():
            self._pkg_info[key] = got["info"]
            if self.rep_mode == "methods": self._pkg_read()          # the folder or the switch may have changed meanwhile
        self.bg(self.PKG_TASK, job, after=after)

    def _pkg_parts(self): return [k for k, t in self.pkg_tick.items() if t.isChecked()]

    def _pkg_buttons(self): [b.setEnabled(bool(self._pkg_parts())) for b in self.pkg_make]

    def _pkg_ticked(self, *_): self._pkg_buttons(); self._pkg_show()

    def _pkg_show(self):
        if not self.R: return
        from ..report import session
        x = self._pkg_info.get(self._pkg_key()); self.pkg_note.setText("Preview" if x else "")
        if x is None: return self.pkg_view.setHtml(f"<p style='color:{T.C['muted']}'>Reading the versions of the packages and tools. This takes a few seconds.</p>")
        if isinstance(x, str): return self.pkg_view.setPlainText(f"The report can't be shown: {x}")
        if not self._pkg_parts(): return self.pkg_view.setHtml(f"<p style='color:{T.C['muted']}'>Switch on at least one part on the right.</p>")
        b = self.pkg_view.verticalScrollBar(); at = b.value(); self.pkg_view.setHtml(session.html(dict(x, parts=self._pkg_parts()), T.C["border"], T.C["btn"], T.C["muted"], "Menlo, Consolas, monospace")); b.setValue(at)

    def _pkg_report(self, fmt):
        from ..report import session
        R, only, parts, done = self.R, not self.pkg_all.isChecked(), self._pkg_parts(), {}
        def job(log): done["p"] = session.build(R, fmt, log=log, only_used=only, parts=parts)
        self.bg("Make the methods and packages report", job, after=lambda: done.get("p") and self._made(done["p"]))

    def _pkg_methods(self):
        """The methods with versions when those are read, without them until then."""
        from ..report import methods
        x = self._pkg_info.get(self._pkg_key())
        return x["project"]["methods"] if isinstance(x, dict) else methods.full(self.R)

    def _rep_copy(self):
        from ..report import methods
        if self.R: QGuiApplication.clipboard().setText(methods.plain(self._pkg_methods())); self.status.showMessage("The methods and references are copied")

    def _rep_ris(self):
        from ..report import methods
        if not self.R: return
        p = self.R.report_dir() / "references.ris"; p.write_text(methods.ris(self._pkg_methods()["refs"]), encoding="utf-8"); self._made(p)
