"""ursoDATA desktop app (PySide6 / Qt) for macOS, Windows and Linux.

Run:  ud desktop      (needs:  pip install PySide6  — bundled in the packaged apps)
Uses the ursoDATA engine directly (no web server). Native file dialogs, automatic / light / dark appearance.

The window lives in this file (top bar, steps, menus, data logic, runs, installs); the pages are mixed in from setup_pages.py
(Data, Genomes, Samples, Options, Run), results_page.py, studio.py (Plot studio) and report_page.py. Colors and sizes: theme.py.
"""
from __future__ import annotations
from html import escape
import json, os, shutil, subprocess, sys, threading, time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QActionGroup, QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QBoxLayout, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
                               QHeaderView, QLabel, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QScrollArea, QSizePolicy, QStackedWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .._lazy import preload
from .. import jobs as J, metadata as M, references as R
from ..config import Job, hd_list
from ..tools import TOOLS, detect_tools, install_info, install_tools, r_has_seurat, removable, removal_plan, remove_tools
from .. import tools as TL
from ..winpkgs import app_id
from . import palette as P, theme as T
from .colors import ColorPopup
from .common import (home_path, BACKENDS, MAC, SOURCES, STATIC, STEPS, NAV_ICON, TABS, TOOL_NAME, WIN, SheetModel, _clean, notify, path_row, reveal, short_path, skey, start_dir, chem_lines, template_kind)
from .report_page import ReportMixin
from .results_page import ResultsMixin
from .setup_pages import SetupMixin
from .studio import StudioMixin
from .theme import C, u
from .toolbar import Tool, ToolBar, undo_keys
from .update_bar import Updates
from .widgets import Form, SIDE_IN, NavItem, PackageRow, Segmented, SideGrip, SideIcon, SideRow, StatusBar, StepItem, button, dim, h2, hline, scaled


class Bridge(QObject):
    line = Signal(str)
    done = Signal(str, bool, str)      # title, ok, error
    seurat = Signal(bool, str)         # Seurat check result from a worker thread: ok, why not


TOOL_ROWS = [("large", "Large icons with names"), ("slim", "Slim row"), ("off", "Hidden")]


class Main(SetupMixin, ResultsMixin, StudioMixin, ReportMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ursoDATA"); self.resize(1440, 900); self.setAcceptDrops(True)
        self.settings = QSettings("ursoSOFT", "ursoDATA")
        self.bridge = Bridge(); self.bridge.line.connect(self.log); self.bridge.done.connect(self._task_done)
        self.bridge.seurat.connect(self._seurat_checked)
        self.kind = "singlecell_fastq"; self.job_rec = None; self.seen = 0; self.issues = []; self.tasks = {}; self.busy_t0 = {}
        self.run_state, self.run_prog, self._run_base, self._ran_in = "", (0, 1, "", 0.0), "", ""      # run_state: "" | running | done | failed | stopped | preview
        self.folders, self.scanned, self.src_of, self.type_of, self.vdj = [], [], {}, {}, []; self.R = None; self._hd_want, self.hd_have, self.opt_rows = [], [], {}
        self.pick, self.refs, self.mix_busy = [], [], False
        self.tools, self.seurat = detect_tools(), False; self._seurat_known = False
        self.model = SheetModel(); self.model.changed.connect(self.validate_soon)
        self.vtimer = QTimer(self, singleShot=True, interval=250); self.vtimer.timeout.connect(self.validate)
        self.busy_timer = QTimer(self); self.busy_timer.timeout.connect(self._busy_tick)
        self._build()
        self.refresh_mode(); self.load_template(); self.refresh_refs(first=True); self.go("data")
        self._fresh = self.build_job(); self._run_texts = (self.run_page.title.text(), self.run_page.sub.text())      # what Start over goes back to
        threading.Thread(target=self._check_seurat, daemon=True).start()
        self.refresh_tools()

    # ------------------------------------------------------------ the window
    def _build(self):
        self._style(); self._style_init(); root = QWidget(); g = QGridLayout(root); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(0); g.setColumnStretch(1, 1); g.setRowStretch(2, 1)
        # left: logo, the pages (the four steps under Setup), packages, text size and colors
        self.side = QFrame(); self.side.setObjectName("side"); sv = QVBoxLayout(self.side); sv.setContentsMargins(u(10), u(18), u(10), u(14)); sv.setSpacing(u(2)); br = QHBoxLayout(); br.setContentsMargins(u(9), 0, 0, u(14)); br.setSpacing(u(11)); self.logo = QLabel()
        br.addWidget(self.logo); nm = QHBoxLayout(); nm.setSpacing(0); data = scaled(QLabel("DATA"), 1.06, True); data.setObjectName("brand"); nm.addWidget(scaled(QLabel("urso"), 1.06, True)); nm.addWidget(data); nm.addWidget(scaled(QLabel("™"), 1.06, True), 1); br.addLayout(nm, 1); sv.addLayout(br); self.steps, self.nav = {}, {}
        for key, t in TABS:
            b = NavItem(NAV_ICON[key], t); b.clicked.connect(lambda _=False, k=key: self.go(k)); sv.addWidget(b); self.nav[key] = b
            if key == "setup":
                for i, (k, t) in enumerate(STEPS): b = StepItem(i + 1, t); b.clicked.connect(lambda _=False, k=k: self.go(k)); sv.addWidget(b); self.steps[k] = b
                sv.addSpacing(u(6))
        sv.addStretch(1); self.pkg = SideRow("box", "Packages"); self.pkg.clicked.connect(self._pkg_clicked); self.pkg.setToolTip("Programs ursoDATA can use on this computer"); sv.addWidget(self.pkg); self.pkg_list = QWidget(); pl = QVBoxLayout(self.pkg_list); pl.setContentsMargins(0, 0, 0, 0); pl.setSpacing(0); self.pkg_rows = {}
        for k in self._shown_tools(): r = PackageRow(self.TOOL_LABEL.get(k, k)); r.clicked.connect(lambda _=False, k=k: self._pkg_row(k)); pl.addWidget(r); self.pkg_rows[k] = r
        self.pkg_rest = PackageRow(""); self.pkg_rest.clicked.connect(self._install_all); pl.addWidget(self.pkg_rest); self.pkg_rest.hide()
        sv.addWidget(self.pkg_list); sv.addSpacing(u(10))
        self.seg_size = Segmented([("A", "small"), ("A", "normal"), ("A", "large")], self._text_size_key(), tight=True, fill=True, side=True, tips=["Smaller text", "Normal text", "Larger text"]); self.seg_size.picked.connect(self.set_text_size)
        for k, x in (("small", .8), ("normal", 1.0), ("large", 1.25)): scaled(self.seg_size.btns[k], x)
        self.seg_theme = Segmented([("sun", "light"), ("Auto", "system"), ("moon", "dark")], self.settings.value("appearance", "dark"), icons=("sun", "moon"), tight=True, fill=True, side=True, tips=["Light", "Same as the computer", "Dark"]); self.seg_theme.picked.connect(self.set_appearance)
        self.side_foot = bh = QHBoxLayout(); bh.addWidget(self.seg_size, 2); bh.addWidget(self.seg_theme, 3); self.color_btn = SideIcon("palette", "Theme colors: accent, left menu and window"); self.color_btn.clicked.connect(self.pick_colors); bh.addWidget(self.color_btn); sv.addLayout(bh); g.addWidget(self.side, 0, 0, 4, 1)
        self.grip = SideGrip(root); self.grip.dragged.connect(self._side_drag); self.grip.reset.connect(lambda: (self.settings.remove("side_w"), self._side_fit())); self.grip.done.connect(self._fit_top)
        # top: project, pages, run
        self.top = QFrame(); self.top.setObjectName("top"); tg = QGridLayout(self.top); tg.setContentsMargins(u(40), 0, u(20), 0); tg.setHorizontalSpacing(u(12)); pv = QVBoxLayout(); pv.setSpacing(0); from .widgets import Elide
        self.top_name = scaled(Elide(), 1.0, True); self.top_sub = scaled(Elide(name="muted"), .88); pv.addStretch(1); nh = QHBoxLayout(); nh.setContentsMargins(0, 0, 0, 0); nh.setSpacing(u(6)); self.top_lbl = scaled(QLabel("Project name:"), 1.0); self.top_lbl.setObjectName("muted"); nh.addWidget(self.top_lbl); self.top_name.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred); nh.addWidget(self.top_name); self.top_pen = Tool("pencil", tip="Change the project name", fn=self._top_name_edit); self.top_pen.setStyleSheet("padding: 0; margin: 0; min-height: 0;"); fit = lambda: self.top_pen.setFixedSize(u(24), u(20)); fit(); T.BUS.changed.connect(fit); nh.addWidget(self.top_pen, 0, Qt.AlignVCenter); nh.addStretch(1); pv.addLayout(nh); self.top_edit = QLineEdit(); self.top_edit.setVisible(False); self.top_edit.editingFinished.connect(self._top_name_done); self.top_edit.installEventFilter(self); pv.addWidget(self.top_edit); pv.addWidget(self.top_sub); pv.addStretch(1); pw = QWidget(); pw.setLayout(pv); tg.addWidget(pw, 0, 0)
        self.tabs = Segmented([(t, k) for k, t in TABS], "setup"); self.tabs.picked.connect(self._tab); tg.addWidget(self.tabs, 0, 1); rw = QWidget(); rh = QHBoxLayout(rw); rh.setContentsMargins(0, 0, 0, 0); rh.setSpacing(u(10)); rh.addStretch(1); self.tools_pick = QMenu(self); self.tools_btn = Tool("tools", tip="Toolbar: large icons, slim row or hidden", menu=self.tools_pick); self.tools_acts = {}; tk = QActionGroup(self)
        for k, lbl in TOOL_ROWS: a = self.tools_pick.addAction(lbl, lambda k=k: self.set_tools(k)); a.setCheckable(True); tk.addAction(a); self.tools_acts[k] = a
        rh.addWidget(self.tools_btn)
        self.dry_btn = button("Preview commands", lambda: self.run_job(True), tip="Show every command without running anything"); self.run_btn = button("Run", self._run_clicked, "primary"); rh.addWidget(self.dry_btn); rh.addWidget(self.run_btn); tg.addWidget(rw, 0, 2); tg.setColumnStretch(0, 1); tg.setColumnStretch(2, 1); g.addWidget(self.top, 0, 1)
        # pages
        self.status = StatusBar(); g.addWidget(self.status, 3, 1); self.toolbar = ToolBar(); g.addWidget(self.toolbar, 1, 1); self.stack = QStackedWidget(); g.addWidget(self.stack, 2, 1); self.pages, self.current, self._step = {}, "data", "data"
        for k in ("data", "genomes", "samples", "options", "run", "results", "plots", "report"): self.pages[k] = getattr(self, f"_page_{k}")(); self.stack.addWidget(self.pages[k])
        self._setup_tools(); self._pkg_popup(); self.color_win = ColorPopup(self); self.updates = Updates(self); self.setCentralWidget(self.updates.wrap(root)); self._menus(); self._sizes(); self.set_tools(self.tools_kind())

    def _style(self): self.setStyleSheet(T.sheet())

    def _sizes(self):
        """Sizes that follow the text size (the rest is in the stylesheet or painted)."""
        a = (self.screen() or QApplication.primaryScreen()).availableGeometry(); self.setMinimumSize(min(u(1120), a.width()), min(u(700), a.height() - 40)); QTimer.singleShot(0, self._fit_top); self._side_fit(); self.top.setFixedHeight(u(60)); pm = QPixmap(str(STATIC / "logo.png")); d = self.devicePixelRatioF() or 1.0
        if not pm.isNull(): pm = pm.scaled(int(u(29) * d), int(u(29) * d), Qt.KeepAspectRatio, Qt.SmoothTransformation); pm.setDevicePixelRatio(d); self.logo.setPixmap(pm)
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont); mono.setPointSizeF(QApplication.font().pointSizeF() * .9); self.out.setFont(mono); self._run_look()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "status"): self._side_fit(); self._fit_top()

    def _side_drag(self, w):
        """The width is kept in the units of the design, so it follows the text size."""
        lo, hi = self._side_range(); self.settings.setValue("side_w", round(max(lo, min(hi, w)) * 236 / u(236))); self._side_fit()

    def _side_range(self):
        lo = self.seg_size.minimumSizeHint().width() + self.seg_theme.minimumSizeHint().width() + self.color_btn.sizeHint().width() + u(22) + 2 * u(SIDE_IN) + 2 * u(10); return lo, max(lo, min(u(420), self.width() - u(884)))      # the page keeps its room

    def _side_fit(self):
        """Width of the left panel: as dragged, within what fits the switches at its bottom and the page next to it."""
        if not hasattr(self, "grip"): return
        try: w = u(float(self.settings.value("side_w", 236)))
        except (TypeError, ValueError): w = u(236)
        self.side_foot.setContentsMargins(u(SIDE_IN), 0, u(SIDE_IN), 0); self.side_foot.setSpacing(u(6)); lo, hi = self._side_range(); w = max(lo, min(hi, w)); self.side.setFixedWidth(w); g = u(8); self.grip.setGeometry(w - g // 2, 0, g, max(self.height(), 100)); self.grip.raise_()

    def _fit_top(self):
        """In a narrow window the Preview commands button goes away (it is in the Run menu too)."""
        need = 2 * max(self.dry_btn.sizeHint().width() + self.run_btn.sizeHint().width() + self.tools_btn.sizeHint().width() + u(20), u(130)) + self.tabs.sizeHint().width() + u(90); self.dry_btn.setVisible(self.top.width() >= need)
        self._pkg_fit(); self._res_fit(); narrow = self.width() < u(1260); self.rep_pages.setVisible(bool(self.rep_th) and not narrow); self.names_l.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight); self.names_l.setSpacing(u(6 if narrow else 14))

    def closeEvent(self, e):
        if self.run_state == "running":
            if QMessageBox.question(self, "Quit ursoDATA", "A run is still going. Stop it and quit?") != QMessageBox.Yes: return e.ignore()
            self.job_rec.stop()
        super().closeEvent(e)

    # ---- which page
    def go(self, key):
        key = {"refs": "genomes", "setup": self._step}.get(key, key); self.current = key; steps = dict(STEPS)
        if key in steps: self._step = key
        self.stack.setCurrentWidget(self.pages[key]); self.tabs.set(key if key in dict(TABS) else "setup")
        for k, b in self.steps.items(): b.setChecked(k == ("data" if key == "genomes" else key))
        for k, b in self.nav.items(): b.set(k == key, k == "setup" and key not in self.nav)
        if key == "run": self.update_summary()
        if key == "options": self._preview()
        if key in ("results", "plots", "report"): self._res_shown(key)
        self.tool_row(); self.update_nav()

    def tool_row(self):
        """The tools that belong to the page in view."""
        k = self.current; self.toolbar.show_row({"plots": f"plots_{self.studio_mode}", "report": "report_methods" if self.rep_mode == "methods" else "report"}.get(k, k if k in ("samples", "results") else "setup"))

    def tools_kind(self): k = self.settings.value("toolbar", "slim"); return k if k in dict(TOOL_ROWS) else "slim"

    def tools_on(self): return self.tools_kind() != "off"

    def set_tools(self, kind):
        """The toolbar as large icons, as a slim row, or hidden (remembered). While it is hidden, the pages show the same settings and buttons themselves."""
        on = kind != "off"; self.settings.setValue("toolbar", kind); self.toolbar.setVisible(on); self.tools_acts[kind].setChecked(True)
        if on and self.toolbar.big != (kind == "large"): self.toolbar.set_big(kind == "large")
        for w in self.no_tools: w.setVisible(not on)
        if self._kind: self._fig_uses()

    def _tools_menu(self):
        """Every tool of the page in view is in this menu too, also while the row is hidden."""
        m = self.tools_menu; m.clear(); sc = self.toolbar.stack.currentWidget(); lay = sc.widget().layout()
        for i in range(lay.count()):
            t = lay.itemAt(i).widget()
            if isinstance(t, Tool):
                name = t.label or t.toolTip().split(":")[0]
                if t.menu(): a = m.addMenu(t.menu()); a.setText(name)
                else: a = m.addAction(name, t.click); a.setCheckable(t.isCheckable()); a.setChecked(t.isChecked())
                a.setEnabled(t.isEnabled())
            elif isinstance(t, QFrame) and t.objectName() == "hline": m.addSeparator()

    def _history(self): return {"samples": self.sheet_hist, "plots": self.fig_hist if self.studio_mode == "single" else self.pan_hist}.get(self.current)

    def _tab(self, k): self.go(k)

    def update_nav(self):
        """The line under each step, the check marks, and the project line in the top bar."""
        if not hasattr(self, "pages") or "run" not in self.pages or not hasattr(self, "tabs"): return
        err = sum(1 for x in self.issues if x["level"] == "error"); have = bool(self.folders) or self.sheet_filled(); k = len(self.model.colors); rows = self.model.rowCount()
        src = "BCR and TCR only" if self.vdj_alone() else "FASTQ files" if self.fq() else {"counts": "Counts table"}.get(self.source.currentData(), TOOL_NAME.get(self.source.currentData(), "") + " output"); fm = self.formats(); st = self.run_state; i, m = self.run_prog[0], self.run_prog[1]
        miss = self.fq() and not self.vdj_alone() and not next((r for r in self.refs if r["name"] == self.reference()), {}).get("ready")
        subs = {"data": (("Genome missing" if miss else src) if have else "Not chosen yet", ("warn" if miss else "done") if have else ""),
                "samples": ((f"{err} to fix" if err else f"{rows} in {k} group{'s' if k != 1 else ''}" if k else f"{rows} found") if have else "Waiting for data", ("warn" if err else "done") if have else ""),
                "options": ("3 files" if self.vdj_alone() else f"{len(fm) * len(self.base_names())} file{'s' if len(fm) * len(self.base_names()) != 1 else ''}" if fm else "No file chosen", ("done" if fm else "warn") if have else ""),
                "run": ({"": "Not started", "preview": "Commands shown", "running": f"Step {i} of {m}" if i else "Starting", "done": f"Finished in {self._ran_in}", "failed": "Failed", "stopped": "Stopped"}[st], {"done": "done", "failed": "warn", "stopped": "warn"}.get(st, ""))}
        for key, (a, b) in subs.items(): self.steps[key].set(a, b)
        self.top_name.set(self.name.text().strip() or "project"); cells = self.R.summary.get("n_cells") if self.R else None
        old = self.current in ("results", "plots", "report") and self.R and st != "running"
        if old: self.top_name.set(self.R.name)
        self.top_pen.setVisible(not old and self.top_edit.isHidden())
        self.top_name.on_click(None if old else self._top_name_edit, "The name of the results that are open" if old else "Click to change the project name")
        self.top_sub.set({"running": f"Running, step {i} of {m}" if i else "Starting", "failed": "The run failed", "stopped": "Stopped"}.get(st) or (f"Results of an earlier run, {cells:,} cells" if cells and st != "done" and self.current in ("results", "plots", "report") else f"Finished, {cells:,} cells" if (st == "done" or self.current in ("results", "plots", "report")) and cells else "Finished" if st == "done" else f"{rows} sample{'s' if rows != 1 else ''}, not run yet" if have else "No data yet"))

    def _top_name_edit(self):
        """A click on the project name at the top: type a new one in the same place."""
        self.top_edit.setText(self.name.text()); [x.setVisible(False) for x in (self.top_lbl, self.top_name, self.top_pen, self.top_sub)]; self.top_edit.setVisible(True); self.top_edit.setFocus(Qt.MouseFocusReason); self.top_edit.selectAll()

    def _top_name_done(self, keep=True):
        if self.top_edit.isHidden(): return
        t = self.top_edit.text().strip(); self.top_edit.setVisible(False); [x.setVisible(True) for x in (self.top_lbl, self.top_name, self.top_pen, self.top_sub)]
        if keep and t: self.name.setText(t)

    # ---- menus
    def _menus(self):
        mb = self.menuBar(); undo_keys(self, self._history)
        f = mb.addMenu("&File"); f.addAction("Start over…", self.start_over, QKeySequence.New)
        f.addAction("Choose data folders…", lambda: self.choose_data(True), QKeySequence.Open); f.addAction("Try the demo data", self.load_demo); f.addAction("Open results of an earlier run…", self.pick_results)
        f.addSeparator(); f.addAction("Open settings…", self.open_job); f.addAction("Save settings…", self.save_job, QKeySequence.Save)
        f.addSeparator(); f.addAction("Import sample sheet…", self.import_sheet)
        ex = f.addMenu("Export sample sheet")
        for e in ("csv", "tsv", "xlsx"): ex.addAction(e.upper(), lambda e=e: self.export_sheet(e))
        f.addSeparator(); f.addAction("Quit", self.close, QKeySequence.Quit)
        r = mb.addMenu("&Run")
        a = r.addAction("Run", lambda: self.run_job(False)); a.setShortcut(QKeySequence("Ctrl+Return"))
        r.addAction("Preview commands", lambda: self.run_job(True)); r.addAction("Stop", self.stop_run); r.addSeparator(); r.addAction("Open the results folder", lambda: reveal(self.outdir.text(), folder=True))
        self.tools_menu = mb.addMenu("&Tools"); self._tools_menu(); self.tools_menu.aboutToShow.connect(self._tools_menu); v = mb.addMenu("&View")
        tm = v.addMenu("Toolbar"); tm.addActions(self.tools_pick.actions()); v.addSeparator()
        for i, s in enumerate([*STEPS, *TABS[1:]]):
            a = v.addAction(s[1], lambda k=s[0]: self.go(k)); a.setShortcut(QKeySequence(f"Ctrl+{i + 1}"))
        v.addAction("Genomes", lambda: self.go("genomes")); v.addAction("Packages", self._show_packages)
        v.addSeparator()
        a = v.addAction("Run log", lambda: self.go("run")); a.setShortcut(QKeySequence("Ctrl+J"))
        ap = v.addMenu("Appearance"); self.ap_actions = {}
        cur = self.settings.value("appearance", "dark")
        for m, lbl in (("system", "Match system"), ("light", "Light"), ("dark", "Dark")):
            act = ap.addAction(lbl, lambda m=m: self.set_appearance(m)); act.setCheckable(True); act.setChecked(m == cur); self.ap_actions[m] = act
        v.addAction("Theme colors…", self.pick_colors)
        v.addSeparator()
        zi = v.addAction("Zoom in (bigger text)", lambda: self.zoom(1)); zi.setShortcuts([QKeySequence.ZoomIn, QKeySequence("Ctrl+=")])
        zo = v.addAction("Zoom out (smaller text)", lambda: self.zoom(-1)); zo.setShortcuts([QKeySequence.ZoomOut, QKeySequence("Ctrl+-")])
        v.addAction("Actual size", lambda: self.zoom(0), QKeySequence("Ctrl+0"))
        h = mb.addMenu("&Help"); h.addAction("Open web UI in browser", self.open_web); self.updates.add_menu(h); h.addAction("About ursoDATA", self.about)

    def set_appearance(self, m):
        self.settings.setValue("appearance", m); T.apply(QApplication.instance(), m); self._restyle()
        for k, a in self.ap_actions.items(): a.setChecked(k == m)
        self.seg_theme.set(m)

    def pick_colors(self): self.color_win.open_at(self.color_btn)

    def set_colors(self, **kw):
        """accent, window, side: a name from palette.py or a color like "#5a3fd0". Remembered."""
        for k, v in kw.items(): T.PICK[k] = P.clean(k, v); self.settings.setValue(f"color_{k}", T.PICK[k])
        T.apply(QApplication.instance(), self.settings.value("appearance", "dark")); self._restyle(); self.color_win.show_state()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ThemeChange: QTimer.singleShot(0, self._even_fonts)
        if e.type() == QEvent.ThemeChange and hasattr(self, "ap_actions") and self.settings.value("appearance", "dark") == "system":      # the computer went dark or light
            QTimer.singleShot(0, lambda: (T.apply(QApplication.instance(), "system"), self._restyle()))

    def _even_fonts(self):
        """Widgets that already took the system's smaller font get the size of the app when the stylesheet is set again."""
        T.even_fonts(); k = QApplication.font().pointSizeF()
        if any(abs(w.font().pointSizeF() - k) > .05 for w in (self.change_btn, self.r_folder.val)): self.apply_scale()

    def _restyle(self):
        QTimer.singleShot(0, self._even_fonts)
        if self.styleSheet() == T.sheet(): return
        self._style(); self._sizes(); self.log_redraw(); T.BUS.changed.emit(); self.refresh_refs(); self.render_data(); self.refresh_tools(); self._samples_check(); self._look_changed(); self.draw_run()

    TEXT_SIZES = {"small": 0.9, "normal": 1.0, "large": 1.15}

    def _text_size_key(self):
        cur = float(self.settings.value("font_size_v3", default_font_size())) / default_font_size()
        return min(self.TEXT_SIZES, key=lambda k: abs(self.TEXT_SIZES[k] - cur))

    def set_text_size(self, key):
        self._set_font(round(default_font_size() * self.TEXT_SIZES[key], 1)); self.seg_size.set(key)

    def zoom(self, d):
        """d = +1 / -1 steps of ~10%, 0 = back to the default size. Everything scales."""
        size = default_font_size() if d == 0 else QApplication.font().pointSizeF() * (1.1 if d > 0 else 1 / 1.1); self._set_font(round(max(9.0, min(30.0, size)), 1)); self.seg_size.set(self._text_size_key())
        self.status.showMessage(f"Text size {round(100 * QApplication.font().pointSizeF() / default_font_size())}%", 1800)

    def _set_font(self, size):
        f = QFont(QApplication.font()); f.setPointSizeF(size); QApplication.setFont(f); self.settings.setValue("font_size_v3", size); self.apply_scale()

    def apply_scale(self):
        for w in QApplication.allWidgets():
            k = w.property("fscale")
            if k: w.setFont(T.font(float(k), QFont.DemiBold if w.property("fbold") else None))
        self._style(); self._sizes(); T.BUS.changed.emit(); self.render_data(); self._look_changed()

    def eventFilter(self, obj, e):
        if obj is getattr(self, "top_edit", None) and e.type() == QEvent.KeyPress and e.key() == Qt.Key_Escape: self._top_name_done(False); return True
        if e.type() != QEvent.Wheel: return False
        # Cmd/Ctrl + mouse wheel or trackpad scroll anywhere in the window zooms
        if (e.modifiers() & Qt.ControlModifier) and e.angleDelta().y():
            now = time.monotonic()
            if now - getattr(self, "_last_wheel", 0) > 0.08: self._last_wheel = now; self.zoom(1 if e.angleDelta().y() > 0 else -1)
            return True
        # plain scrolling never changes a number box or a drop-down list: the page scrolls instead
        if isinstance(obj, QWidget):
            w = obj if isinstance(obj, (QAbstractSpinBox, QComboBox)) else obj.parent() if isinstance(obj.parent(), (QAbstractSpinBox, QComboBox)) else None
            if w is not None and not (isinstance(w, QComboBox) and w.view().isVisible()):
                p = w.parent()
                while p is not None and not isinstance(p, QScrollArea): p = p.parent()
                if p is not None: QApplication.sendEvent(p.verticalScrollBar(), e)
                return True
        return False

    # ------------------------------------------------------------ data
    def assay(self): return self.assay_g.checkedButton().property("val")
    def fq(self): return self.start_g.checkedButton().property("val") == "fastq"
    def formats(self): return [x for x, c in (("h5ad", self.f_h5ad), ("rds", self.f_rds), ("zarr", self.f_zarr)) if c.isChecked() and (x != "zarr" or self.assay() == "spatial")]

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
        self.refresh_opts(); self.render_data(); self._species_fill()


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

    def ask_folders(self, title=None):
        """The folder window; one at a time, and a click that was queued while it was open doesn't open a second one."""
        if self._picking or time.time() - self._picked_at < 1.0: return []
        start = self.folders[-1] if self.folders else start_dir(); self._picking = True
        try: return self.pick_folders(start, title or ("Folders with your FASTQ files" if self.fq() else "Folders with your results (one sub-folder per sample)")) or []
        finally: QApplication.processEvents(); self._picking = False; self._picked_at = time.time()

    def choose_data(self, add=True):
        ds = self.ask_folders()
        if not ds: return
        if self.current != "samples": self.go("data")
        self.add_folders(ds, add)

    def add_folders(self, ds, add=True):
        errs = []; self.in_note.setText("")
        for i, d in enumerate(ds):
            d = str(Path(d).expanduser()); more = (add or i > 0) and bool(self.folders)
            if more and d in self.folders: errs.append(f"{short_path(d)} is already added."); continue
            try: self.scan_into(d, more)
            except Exception as e: errs.append(str(e))
        if errs: self.in_note.setText("\n".join(errs)); self.render_data()
        self.render_data()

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
        if self.current not in ("data", "samples"): self.go("data")
        folders, files = [], {}
        for p in map(lambda x: str(Path(x).expanduser()), paths):
            if Path(p).is_dir(): folders.append(p)
            elif Path(p).is_file():
                par = str(Path(p).parent)
                if Path(p).name.lower().endswith((".h5", ".h5ad", ".mtx", ".mtx.gz", ".csv", ".tsv", ".tsv.gz", ".gef", ".gem.gz")) and not self.fq():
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
        if errs: self.in_note.setText("\n".join(errs)); self.render_data()

    def _folder_toggled(self, it):
        if self._rendering: return
        f = it.data(Qt.UserRole); on = it.checkState() != Qt.Unchecked; live = {skey(x) for x in self.model.rows}
        # rebuild after Qt has finished with this click: rebuilding clears the list and deletes `it`
        # while Qt is still inside it.setData(), which crashed the app (segfault)
        QTimer.singleShot(0, lambda: self.rebuild_rows(lambda x: on if self.src_of.get(skey(x)) == f else skey(x) in live))

    @staticmethod
    def _guess_kind(d):
        """(assay, start) from what the folder holds (looks 4 levels down); either can be None if unclear.
        FASTQ with a short R1 (≤ 32 bp barcode read) = single-cell; matrix.mtx / .h5 / BCR and TCR contigs = single-cell output;
        tissue_positions / spatial, Xenium, Atera, CosMx and Stereo-seq files = spatial; quant.sf / abundance.tsv / ReadsPerGene = bulk output."""
        import gzip
        fq, r1s, names = 0, [], []; sc = sp = bulk = 0; root = Path(d); base = len(root.parts)
        for dp, dns, fns in os.walk(root):
            if len(Path(dp).parts) - base >= 4: dns[:] = []
            dns[:] = [x for x in dns if not x.startswith(".")]
            if Path(dp).name in ("spatial", "segmented_outputs", "binned_outputs", "cell_feature_matrix"): sp += 1      # the last one: Xenium
            for f in fns:
                fl = f.lower()
                if fl.endswith((".fastq.gz", ".fq.gz", ".fastq", ".fq")):
                    fq += 1; names.append(os.path.join(Path(dp).name, f)) if len(names) < 200 else None
                    if ("_r1" in fl or "_1." in fl) and len(r1s) < 4 and not any(k in fl for k in ("vdj", "tcr", "bcr")): r1s.append(os.path.join(dp, f))
                elif fl.startswith("tissue_positions") or fl in ("experiment.xenium", "experiment.spatial", "cell_feature_matrix.h5", "cell_feature_matrix.zarr.zip") or "exprmat_file.csv" in fl or fl.endswith((".gef", ".gem", ".gem.gz")): sp += 1
                elif fl.endswith(("matrix.mtx.gz", "matrix.mtx", "dge.mtx", ".h5", "quants_mat.mtx", "cells_x_genes.mtx", "filtered_contig_annotations.csv", "_barcode_report.tsv")): sc += 1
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
        if not self.folders and not getattr(self, "_no_guess", False):   # first folder: the kind of data is set to match what is in it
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
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            df = M.scan_folder(self.kind, d)
            rows = [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]
            vdj = M.find_vdj(d, rows) if self.kind in ("singlecell_processed", "singlecell_fastq") else []
            types = [M.input_type(self.kind, r) for r in rows]
        finally:
            QApplication.restoreOverrideCursor()
        if not rows and not vdj:
            raise ValueError(f"Nothing recognized in {short_path(d)}. " + ("Pick a folder that contains FASTQ files." if self.fq() else "Pick a folder that contains one sub-folder per sample."))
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
            if v["path"] not in vp: self.vdj.append(dict(name=v["name"], path=v["path"], chain=v["chain"], target=v.get("match_path") or "", on=not rows and not self.scanned, src=d, own=self._own_name(v), fastq=False))
        for v in self.vdj:
            v["target"] = self.vdj_match(v)
            if v["path"] not in vp and v["target"] and not any(x is not v and x["on"] and x["target"] == v["target"] and x["chain"] == v["chain"] for x in self.vdj): v["on"] = True     # its sample is known: attached, like FASTQ libraries
        self.model.set_data(cols, sheet + fresh, spec)
        if any(v["on"] for v in self.vdj): self.vdj_apply()
        self._spatial_reader(self.scanned)
        note = "; ".join(x for x in (f"{ren} sample name{'s were' if ren > 1 else ' was'} already used, so _2, _3… was added (rename them under Samples)" if ren else "",
                                     f"{dup} already listed" if dup else "") if x)
        self.in_note.setText(("Note: " + note + ".") if note else "")
        self.render_data(); self._species_fill()

    def _spatial_reader(self, rows):
        """Space Ranger, Xenium, Atera, CosMx or Stereo-seq: the files say which program made spatial data."""
        made = [x for x in (M.spatial_source(r.get("path")) for r in rows) if x] if self.assay() == "spatial" else []
        at = self.source.findData("spaceranger" if "spaceranger" in made else made[0]) if made else -1
        if at >= 0 and at != self.source.currentIndex(): self.source.setCurrentIndex(at)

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
        self.vdj = [v for v in self.vdj if v["src"] != p]; self._chem_key = None
        self.scanned = [r for r in self.scanned if skey(r) not in gone]
        rows = [r for r in self.model.rows if skey(r) not in gone]
        self.folders.remove(p)
        for k in gone: self.src_of.pop(k, None); self.type_of.pop(k, None)
        for v in self.vdj:
            if v["target"] and not any(self.gex_key(r) == v["target"] for r in self.scanned):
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

    def gex_key(self, r):
        """What a BCR / TCR library is tied to: the results folder of its sample, or its folder and file prefix."""
        return M.gex_key(r)

    def vdj_match(self, v):
        keys = [k for k in map(self.gex_key, self.scanned) if k]
        if v.get("target") in keys: return v["target"]
        return M.match_vdj(v["name"], keys) or (keys[0] if len(keys) == 1 and v.get("fastq") else "")

    def _own_name(self, v):
        """The sample a library makes when it is used on its own; the folder names it when the files are just called TCR."""
        n = M.own_name(v["name"]); n = n if n != "sample" else M.own_name(Path(v["path"]).parent.name); k, out = 2, n
        while any(x["own"] == out and x["chain"] == v["chain"] and x["path"] != v["path"] for x in self.vdj): out = f"{n}_{k}"; k += 1      # the same name in another folder can be another donor
        return out

    def has_atac(self):
        """Samples of Cell Ranger ARC: RNA and ATAC from the same nuclei."""
        return any(self.type_of.get(skey(r)) == "RNA, ATAC" for r in self.model.rows)

    def vdj_alone(self):
        """No gene expression sample is ticked, so BCR and TCR libraries make samples of their own."""
        return self.assay() == "singlecell" and (any(map(M.vdj_only, self.model.rows)) or bool(self.vdj)) and not any(self.gex_key(r) for r in self.model.rows)

    def vdj_used(self, v):
        """Whether a library is part of the run: ticked, and on its own or with its gene expression sample ticked too."""
        return v["on"] and (self.vdj_alone() or any(self.gex_key(r) == v["target"] for r in self.model.rows if v["target"]))

    def vdj_apply(self):
        """Write the ticked libraries into the sample table. FASTQ files of the same sample and receptor are one library
        that was sequenced more than once: their reads are put together (a;b)."""
        vp = {v["path"] for v in self.vdj} | getattr(self, "_vdj_seen", set()); self._vdj_seen = vp; mine = lambda x: bool(x) and all(p in vp for p in str(x).split(";")); mades = {}
        for r in self.model.rows:
            if M.vdj_only(r):
                for c in ("vdj_bcr", "vdj_tcr"): mades.update({p: r for p in str(r.get(c) or "").split(";") if p})
        rows = [r for r in self.model.rows if not (M.vdj_only(r) and all(mine(r.get(c)) for c in ("vdj_bcr", "vdj_tcr") if str(r.get(c) or "").strip()))]
        old = {id(r): dict(r) for r in self.model.rows}
        for r in self.model.rows:
            for c in ("vdj_bcr", "vdj_tcr"):
                if c in r and mine(r[c]): r[c] = ""
        self.model.rows = rows; alone = self.vdj_alone(); own = {}; spec = self.spec(); note = ""
        for v in self.vdj:
            if not v["on"]: continue
            if alone:
                r = own.get(v["own"])
                if r is None:      # keep what was typed for this sample before
                    was = next((mades[x["path"]] for x in self.vdj if x["own"] == v["own"] and x["path"] in mades), None); r = dict(old[id(was)]) if was is not None and not any(x is was for x in rows) and not any(x.get("sample_id") == old[id(was)].get("sample_id") for x in own.values()) else {c: spec.get(c, {}).get("default", "") for c in self.model.cols} | {"sample_id": v["own"]}
                    r.update(vdj_bcr="", vdj_tcr=""); own[v["own"]] = r
            else: r = next((x for x in rows if v["target"] and self.gex_key(x) == v["target"]), None)
            if r is None: continue
            c = "vdj_" + v["chain"].lower(); had = str(r.get(c) or "")
            if had and v.get("fastq") and all(x.get("fastq") for x in self.vdj if x["path"] in had.split(";")): r[c] = f"{had};{v['path']}"
            else:
                for x in self.vdj:
                    if had and x["path"] in had.split(";"): x["on"] = False; note = f"{x['name']} was left out: {r['sample_id']} already has {v['chain']} results. Only FASTQ files can be put together."
                r[c] = v["path"]
        if note: self.in_note.setText(note)
        self.model.set_data(self.model.cols, rows + list(own.values())); self.render_data()

    def _vdj_all(self, on):
        for v in self.vdj: v["on"] = on and (self.vdj_alone() or bool(v["target"]))
        self.vdj_apply()

    def _vdj_toggled(self, it, col):
        if col != 0 or self._rendering: return
        v = it.data(0, Qt.UserRole); on = it.checkState(0) == Qt.Checked
        if on and not self.vdj_alone() and not any(self.gex_key(r) == v["target"] for r in self.model.rows if v["target"]):
            QMessageBox.information(self, "BCR and TCR", "Choose the sample it belongs to first. To use BCR or TCR on its own, untick the gene expression samples above."); return QTimer.singleShot(0, self.render_data)
        v["on"] = on; QTimer.singleShot(0, self.vdj_apply)   # see _folder_toggled

    def _vdj_pick(self, v, k):
        """A sample was chosen for a library."""
        if self.vdj_alone(): v["own"] = k; v["on"] = True
        else: v["target"] = k or ""; v["on"] = bool(k)
        QTimer.singleShot(0, self.vdj_apply)

    _rendering = False

    def _sample_col_fit(self, saved=False):
        """Width of the Sample column: wide enough for the longest name, or wider if the person dragged it."""
        kept = int(QSettings("ursoSOFT", "ursoDATA").value("sample_col_w") or 0) if saved else 0
        fm = self.sample_tree.fontMetrics(); n = self.sample_tree.topLevelItemCount()
        names = [self.sample_tree.topLevelItem(i).text(0) for i in range(n)] or ["Sample"]; hd = self.sample_tree.header(); self._fitting = True; hd.resizeSection(1, max(hd.sectionSize(1), hd.title_width(1))); self._fitting = False
        w = max(fm.horizontalAdvance(s) for s in names) + 34 + max(28, fm.height() + 12)   # text + padding + tick box
        w = min(max(w, hd.title_width(0)), max(160, self.sample_tree.viewport().width() // 2)); w = max(w, kept)      # never narrower than the names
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

    # ------------------------------------------------------------ genomes
    def _show_ref_dir(self):
        d = str(R.ref_root()); home = str(Path.home())
        self.ref_dir_lbl.set("~" + d[len(home):] if d.startswith(home) else d); self.ref_dir_lbl.setToolTip(d)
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

    def needs_genome(self):
        """Only reads need a genome: FASTQ files, also of BCR and TCR next to finished results."""
        return self.fq() or any(v.get("fastq") and self.vdj_used(v) for v in self.vdj)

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
        if getattr(self, "_ref_for", None) != u(100):   # widest button cell (Download + Upload files), measured once per text size
            self._ref_for = u(100)
            probe = QWidget(); ph = QHBoxLayout(probe); ph.setContentsMargins(4, 2, 4, 2); ph.setSpacing(6)
            for lbl in ("Download", "Upload files"): ph.addWidget(button(lbl, name="small"))
            self._ref_actw = probe.sizeHint().width(); probe.deleteLater()
        for r in singles:
            idx = R.built_indexes(r["dir"]) if r["ready"] else []
            it = QTreeWidgetItem(["", r["label"], str(r["release"]), "Installed" if r["ready"] else "Not downloaded", "", ", ".join(idx) or ("None yet" if r["ready"] else "")])
            it.setToolTip(5, ("Built indexes (reused by every run): " + ", ".join(idx)) if idx else "No aligner index built yet. Run builds the one it needs, or use Build below.")
            it.setForeground(5, QColor(C["ok"] if idx else C["muted"]))
            it.setToolTip(1, f"name: {r['name']}   species: {r['species']}")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(0, Qt.Checked if r["name"] in self.pick else Qt.Unchecked)
            it.setData(1, Qt.UserRole, r["name"]); it.setForeground(3, QColor(C["ok"] if r["ready"] else C["warn"]))
            self.ref_tree.addTopLevelItem(it)
            # every row gets a button cell, so the table keeps the same columns before and after a download
            cell = QWidget(); ch = QHBoxLayout(cell); ch.setContentsMargins(4, 2, 4, 2); ch.setSpacing(6)
            acts = ((("Download", self.fetch_ref), ("Upload files", self.upload_ref)) if not r["ready"]
                    else (("Open folder", lambda n, d=r["dir"]: reveal(d)),))
            for lbl, fn in acts:
                ch.addWidget(button(lbl, lambda fn=fn, n=r["name"]: fn(n), "small"))
            ch.addStretch(1); self.ref_tree.setItemWidget(it, 4, cell)
            actw = max(actw, cell.sizeHint().width()); acth = max(acth, cell.sizeHint().height())
            if r["name"] == sel: self.ref_tree.setCurrentItem(it)
        self._rendering = False
        hd = self.ref_tree.header(); hd.setStretchLastSection(False)
        fm = self.ref_tree.fontMetrics(); pad = 28
        widths = {0: max(hd.sectionSizeHint(0), self.ref_tree.sizeHintForColumn(0)) + 8,
                  2: max(fm.horizontalAdvance("Release"), fm.horizontalAdvance("M38"), self.ref_tree.sizeHintForColumn(2)) + pad,
                  3: max(fm.horizontalAdvance("Not downloaded"), fm.horizontalAdvance("Installed")) + pad,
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
            txt, obj = ("Not installed yet. " + ("Download it, or upload your own files, before the run." if self.fq() else "Only needed for gene types and chromosomes."), "warn") if miss else ("Installed and ready.", "ok")
        else:
            c = self.combo_of(p)
            if c: txt, obj = f"The combined genome {c['name']} is ready. Chromosomes and genes carry a species prefix; each cell gets a species label (or mixed for doublets) plus frac_<genome> columns.", "ok"
            elif miss: txt, obj = f"Install {', '.join(miss)} first (Download or Upload files), then build the combined genome.", "warn"
            else:
                txt = f"These {len(p)} genomes need to be combined into one genome once (a few minutes; aligning to it needs more memory, about 64 GB for human + mouse with Cell Ranger)."
                self.mix_btn.setText("Building…" if self.mix_busy else f"Build {' + '.join(p)}"); self.mix_btn.setEnabled(not self.mix_busy); self.mix_btn.show()
        self.ref_hint.setText(txt); self.ref_hint.setObjectName(obj); self.ref_hint.style().unpolish(self.ref_hint); self.ref_hint.style().polish(self.ref_hint)
        self._species_fill(); self.update_nav()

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
            return QMessageBox.information(self, "Upload files", "Upload files is for the built-in species. For your own genome use Add your own genome on the Genomes page.")
        d = QDialog(self); d.setWindowTitle(f"Install {r['label']} from your files"); d.resize(640, 220); v = QVBoxLayout(d)
        v.addWidget(dim("Use genome files you already have instead of downloading. They are installed as this built-in reference (.gz is fine)."))
        fw = QWidget(); fl = Form(fw); v.addWidget(fw)
        w1, fa = path_row(folder=False, parent=d, caption="Genome FASTA"); w2, gt = path_row(folder=False, parent=d, caption="Annotation GTF")
        fl.add("Genome FASTA", w1); fl.add("Annotation GTF", w2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.button(QDialogButtonBox.Ok).setText("Install"); v.addWidget(bb)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        if d.exec() != QDialog.Accepted: return
        if not (fa.text() and gt.text()): return QMessageBox.warning(self, "Upload files", "Choose both a FASTA and a GTF file.")
        f, g = fa.text(), gt.text()
        self.bg(f"Install {n} from your files", lambda log: R.install_builtin(n, f, g, log=log), after=lambda: self.set_ref(n))

    IDX_NEEDS = {"star": ["STAR"], "hisat2": ["hisat2-build"], "salmon": ["salmon", "gffread"],
                 "kallisto": ["kallisto", "gffread"], "kb": ["kb"], "simpleaf": ["simpleaf"]}

    IDX_FOR_ASSAY = {"singlecell": ["kb"] if WIN else ["star", "kb", "simpleaf"], "bulk": [] if WIN else ["star", "salmon", "kallisto", "hisat2"], "spatial": []}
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
            self.idx_title.setText(f"<b>Aligner indexes for {' + '.join(self.pick)}</b>  <span style='font-weight:400'>"
                                   "(build the combined genome above first)</span>"); t.hide(); return
        if not r:
            self.idx_title.setText("<b>Aligner indexes</b>"); t.hide(); return
        t.show(); label = r.get("label", n)
        self.idx_title.setText(f"<b>Aligner indexes for {label}</b>" + ("" if r.get("ready") else "  <span style='font-weight:400'>(download the genome first)</span>"))
        built = set(R.built_indexes(r["dir"])) if r.get("ready") else set()
        building = {k[k.rfind("(") + 1:-1] for k in getattr(self, "tasks", {}) if f"ndex {n} (" in k}
        want = self.idx_tool.currentText() if self.fq() else ""
        bw = bh = 0
        for k in kinds:
            name, tm, mem, disk = self.IDX_INFO.get(k, (k, "", "", ""))
            miss = [x for x in self.IDX_NEEDS.get(k, []) if not shutil.which(x)]
            if k in built: st, col = "Built", C["ok"]
            elif k in building: st, col = "Building…", C["accent"]
            elif miss: st, col = "Not built (" + " + ".join(miss) + " not installed)", C["warn"]
            else: st, col = "Not built", C["muted"]
            use = {"singlecell": "STARsolo (single-cell)", "bulk": "STAR (bulk)"}.get(a) if k == "star" else self.IDX_USE.get(k, "")
            if k == "star" and a == "bulk": name = "STAR"
            it = QTreeWidgetItem([name, use, st, f"{tm} · {mem.replace(' of memory', '')}"])
            it.setForeground(2, QColor(col)); it.setToolTip(1, use); it.setToolTip(2, st)
            if k == want:
                f = it.font(0); f.setBold(True); it.setFont(0, f); it.setForeground(0, QColor(C["accent"])); it.setToolTip(0, "Your run uses this index")
            t.addTopLevelItem(it)
            cell = QWidget(); ch = QHBoxLayout(cell); ch.setContentsMargins(4, 2, 4, 2)
            if k in built:
                x = button("Open folder", lambda d=Path(r["dir"]) / "index" / k: reveal(d), "small")
            else:
                x = button("Install and build" if miss else "Build", lambda k=k, n=n: self.build_idx(k, n), "small"); x.setEnabled(bool(r.get("ready")) and k not in building)
            ch.addWidget(x); ch.addStretch(1); t.setItemWidget(it, 4, cell)
            bw = max(bw, cell.sizeHint().width()); bh = max(bh, cell.sizeHint().height())
        hd = t.header(); hd.setStretchLastSection(False)
        for c in (0, 2, 3): t.resizeColumnToContents(c); t.setColumnWidth(c, t.columnWidth(c) + 16)
        hd.setSectionResizeMode(1, QHeaderView.Stretch)
        probe = button("Install and build", name="small"); t.setColumnWidth(4, max(bw, probe.sizeHint().width() + 16) + 8); probe.deleteLater()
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
        self.set_ref(self.cr_name.text().strip()); self.status.showMessage("Genome added", 5000)

    # ------------------------------------------------------------ sample table
    def spec(self): return {c["name"]: c for c in M.TEMPLATES[self.kind]}

    def load_template(self):
        self._reset_data(); rows = M.blank_rows(self.kind, 4)
        self.model.set_data(list(rows[0]), rows, self.spec()); self.render_data()

    def validate_soon(self): self.vtimer.start()

    def validate(self):
        iss = []
        if self.model.rows: import pandas as pd; iss = M.validate(pd.DataFrame(self.model.rows, columns=self.model.cols), self.kind)
        self.issues = iss; self.model.mark(iss); self.problems.clear()
        for x in iss:
            it = QListWidgetItem((f"Line {x['row'] + 1}, " if x["row"] is not None else "") + f"{x['column']}: {x['message']}")
            it.setForeground(QColor(C["err"] if x["level"] == "error" else C["warn"])); it.setData(Qt.UserRole, (x["row"], x["column"])); self.problems.addItem(it)
        self.problems.setVisible(bool(iss) and bool(self.folders or self.sheet_filled())); self._samples_check(); self.update_nav(); self._preview_soon(); self.current == "run" and self.update_summary()

    def _jump_problem(self, it):
        row, col = it.data(Qt.UserRole) or (None, None)
        if row is None: return
        self.go("samples"); c = self.model.cols.index(col) if col in self.model.cols else 0
        ix = self.model.index(row, c); self.sheet.setCurrentIndex(ix); self.sheet.scrollTo(ix); self.sheet.setFocus()

    def import_sheet(self):
        """One or more sample tables. They fill in the samples that are already there; other samples are added (or replace them, when asked)."""
        ps, _ = QFileDialog.getOpenFileNames(self, "Import sample tables", start_dir(), "Sheets (*.csv *.tsv *.txt *.xlsx);;All files (*)")
        if not ps: return
        try: tabs = [self._read_table(p) for p in ps]
        except Exception as e: return QMessageBox.warning(self, "Import", str(e))
        kinds = {self._table_kind(*t) for t in tabs} - {None}
        if len(kinds) > 1: return QMessageBox.information(self, "Import", "These tables hold different kinds of data, for example FASTQ files and finished results. Import one kind at a time.")
        want = next(iter(kinds), None); now = (self.assay(), self.fq() and self.assay() != "spatial")
        old = [r for r in self.model.rows if self._where(r)]; rows = [r for _, rs in tabs for r in rs]
        if want and want != now: old = []                       # another kind of data takes the place of the current one
        if old:
            here, ids = {self._where(r) for r in old}, {r.get("sample_id") for r in old}
            if not any(self._where(r) in here if self._where(r) else r.get("sample_id") in ids for r in rows):
                a = self._ask_add(len(old), len(rows))
                if a is None: return
                if not a: old = []
        if not old:
            self._reset_data(); self._chosen = True
            if want and want != now: self._set_mode(*want)
            if want and not want[1] and self.fq(): self._set_mode(want[0], False)
            self._sync_cards()
        cols = list(self.model.cols) if old else []; sheet = [dict(r) for r in old]; spec = self.spec(); known = {self._where(r): skey(r) for r in self.scanned}
        for (p, rs), tcols in zip([(p, rs) for p, (_, rs) in zip(ps, tabs)], [c for c, _ in tabs]):
            cols += [c for c in tcols if c not in cols]; folder = str(Path(p).parent)
            for r in rs:
                w = self._where(r); hit = next((x for x in sheet if (self._where(x) == w if w else r.get("sample_id") and x.get("sample_id") == r.get("sample_id"))), None)
                ids = {x.get("sample_id") for x in sheet if x is not hit}; name = r.get("sample_id"); k = 2
                while name and name in ids: name = f"{r['sample_id']}_{k}"; k += 1
                if hit is not None:                             # the same sample: the table fills it in, its folder stays as it is
                    hit.update({c: v for c, v in r.items() if str(v).strip() and c not in ("path", "fastq_dir", "fastq_prefix", "fastq_1")}); hit["sample_id"] = name or hit.get("sample_id"); continue
                x = {c: spec.get(c, {}).get("default", "") for c in cols} if old else {}; x.update(r)
                if name: x["sample_id"] = name
                if w in known: x.update({c: v for c, v in next(s for s in self.scanned if self._where(s) == w).items() if c in ("path", "fastq_dir", "fastq_prefix", "fastq_1")})
                elif w and Path(w[0]).exists() and (self.folders or not self.fq()):      # the Data page shows it as if its folder was added
                    self.scanned.append(dict(x)); self.src_of[skey(x)] = folder; ty = M.input_type(self.kind, x); known[w] = skey(x)
                    if ty: self.type_of[skey(x)] = ty
                    if folder not in self.folders: self.folders.append(folder)
                sheet.append(x)
        if any(t == "Parse" for t in self.type_of.values()) and self.assay() == "singlecell" and not self.fq(): self.source.setCurrentIndex(max(0, self.source.findData("parse")))
        self.model.set_data(cols, sheet, spec); self._spatial_reader(sheet); self._hd_items()
        sp = {str(r.get("species") or "").strip().lower() for r in sheet} - {""}      # one species in the table: that genome
        if len(sp) == 1 and sp <= {r["name"] for r in self.refs}: self.set_ref(sp.pop())
        self.render_data(); self.go("samples")

    @staticmethod
    def _where(r):
        """What tells that two rows are the same sample: its folder or files. None for a row without any."""
        d, pre = skey(r); d = d.strip()
        if not d: return None
        return (os.path.realpath(Path(d).expanduser()), (pre or str(r.get("sample_id") or "")) if r.get("fastq_dir") else "")

    @staticmethod
    def _read_table(p):
        df = M.read_sheet(p); here = Path(p).parent; rows = [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]
        for r in rows:          # folders may be written from where the table is
            for k in ("path", "fastq_dir"):
                v = str(r.get(k) or "").strip()
                if v and not Path(v).expanduser().is_absolute() and (here / v).exists(): r[k] = str(here / v)
            for k in ("vdj_bcr", "vdj_tcr"):      # a folder, or a FASTQ folder with the start of the file names; several with ;
                v = [x.strip() for x in str(r.get(k) or "").split(";") if x.strip()]
                if v: r[k] = ";".join(x if Path(x).expanduser().is_absolute() or not ((here / x).exists() or (here / x).parent.is_dir()) else str(here / x) for x in v)
        return list(df.columns), rows

    def _table_kind(self, cols, rows):
        """(experiment, FASTQ or not) of a table; None when it doesn't say, for example a table with only names and conditions."""
        if any(r.get("fastq_dir") for r in rows): return ("singlecell", True)
        if any(r.get("fastq_1") for r in rows): return ("bulk", True)
        if any(M.spatial_source(r.get("path")) for r in rows): return ("spatial", False)
        if any(r.get("path") and Path(str(r["path"])).expanduser().exists() for r in rows): return (self.assay() if self.assay() != "bulk" else "singlecell", False)

    def _ask_add(self, n, m):
        """True: add the samples of the table. False: they replace the current ones. None: cancel."""
        mb = QMessageBox(self); mb.setWindowTitle("Import table"); mb.setIcon(QMessageBox.Question); s = lambda k: f"{k} sample{'s' if k != 1 else ''}"
        mb.setText(f"Add {s(m)} to the {s(n)} you have?"); mb.setInformativeText("Replace removes the current samples from the list. Your files stay.")
        add = mb.addButton("Add", QMessageBox.AcceptRole); rep = mb.addButton("Replace", QMessageBox.DestructiveRole); mb.addButton(QMessageBox.Cancel); mb.setDefaultButton(add); mb.exec()
        return True if mb.clickedButton() is add else False if mb.clickedButton() is rep else None

    def export_sheet(self, ext):
        p, _ = QFileDialog.getSaveFileName(self, "Export sample sheet", str(Path(start_dir()) / f"sample_metadata.{ext}"))
        if p: import pandas as pd; M.write_sheet(pd.DataFrame(self.model.rows, columns=self.model.cols), p); self.status.showMessage(f"Saved {p}", 5000)

    # ------------------------------------------------------------ chemistry and barcode lists
    def _wl_needed(self):
        if not (self.assay() == "singlecell" and self.fq()): return False
        b = self.backend.currentData()
        return b == "starsolo" or (b == "alevin" and hasattr(self, "alevin_cells") and self.alevin_cells.currentText() == "unfiltered-pl")

    def _wl_changed(self, txt):
        if txt.strip(): QSettings("ursoSOFT", "ursoDATA").setValue("whitelist_dir", txt.strip())
        self._wl_refresh()

    def _wl_names(self):
        """Every barcode list the samples need, the most common first; 10x 3' v3 until the chemistry is known."""
        from collections import Counter
        from ..config import CHEMISTRIES, norm_chem
        ws = []
        for r in self.chem_res.values():
            if not isinstance(r, dict): continue
            if r.get("whitelist"): ws.append(r["whitelist"])
            elif r.get("fixed"):
                try: ws.append(CHEMISTRIES[norm_chem(r["fixed"])][2])
                except (KeyError, ValueError): pass
        return [w for w, _ in Counter(ws).most_common()] or ["3M-february-2018.txt"]

    def _wl_here(self, name):
        from ..chemistry import find_whitelist
        return find_whitelist(name, self.whitelist_dir.text().strip() or None)

    def _wl_refresh(self):
        if not hasattr(self, "wl_box"): return
        sc_fq = self.assay() == "singlecell" and self.fq() and bool(self._chem_samples()); self.chem_card.setVisible(sc_fq); self._chem_show()
        need = sc_fq and self._wl_needed(); self.wl_box.setVisible(need)
        if not need: return
        mut, warn, ok = (f"<span style='color:{C[k]}'>" for k in ("muted", "warn", "ok"))
        if not self.chem_res:   # still detecting: no guess, no button yet
            self.wl_dl.setVisible(False); self.wl_status.setText(mut + "Picked for you once the chemistry is known</span>"); return
        from .. import chemistry as CH
        txt = self.whitelist_dir.text().strip(); d = Path(txt).expanduser() if txt else None; names = self._wl_names(); at = {n: CH.find_whitelist(n, txt or None) for n in names}; have = [n for n in names if at[n]]; miss = [n for n in names if not at[n]]
        tool = "STARsolo" if self.backend.currentData() == "starsolo" else "Alevin-fry"; mb = sum(CH.WHITELISTS.get(n, (0,))[0] for n in miss); self.wl_dl.setText(f"Download both ({mb} MB)" if len(miss) == 2 else f"Download all ({mb} MB)" if len(miss) > 2 else f"Download ({mb} MB)")
        self.wl_dl.setVisible(bool(miss)); self.wl_show.setVisible(bool(have)); self.wl_status.setToolTip(str(at[have[0]]) if have else "")
        if d and not d.is_dir() and miss: self.wl_status.setText(warn + "This folder doesn't exist.</span>"); return
        lines = [f"{n}, matches the chemistry" for n in have] + ([warn + f"{tool} needs {' and '.join(miss)}, not on this computer yet</span>"] if miss else []); self.wl_status.setText("<br>".join(lines))

    def _wl_download(self, name=None):
        from .. import chemistry as C
        names = [name] if isinstance(name, str) else list(name or C.WHITELISTS)
        dest = self.whitelist_dir.text().strip() or None
        def job(log):
            for n in names: log(f"Whitelist {n}: {C.download_whitelist(n, dest, log=log)}")
        self.bg("Download barcode whitelist" + ("" if name else "s"), job, after=lambda: (self._wl_refresh(), self._chem_maybe_detect(force=True)))

    def _chem_samples(self):
        return [r for r in self.model.rows if r.get("fastq_dir")]

    def _chem_maybe_detect(self, force=False):
        """Detect the chemistry of the chosen FASTQ samples in the background (reads ~20,000 reads each)."""
        if not hasattr(self, "chem_card") or not (self.assay() == "singlecell" and self.fq()): return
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
        self.chem_lbl.setText("Reading a few thousand reads…")
        self.bg("Detect chemistry", job, after=after)

    def _vdj_fastq(self, libs):
        """BCR / TCR libraries among the FASTQ samples: they move from the samples to the BCR and TCR list, each with the
        gene expression sample it belongs to (the sample with the same name, or the only one)."""
        newly = []
        for r in list(self.scanned):
            lib = libs.get(r.get("sample_id")); path = self.gex_key(r)
            if lib and lib != "GEX" and path and not any(v["path"] == path for v in self.vdj):
                v = dict(name=str(r.get("sample_id")), path=path, chain="BCR" if lib == "BCR" else "TCR", target="", on=False, src=self.src_of.get(skey(r)), fastq=True, own=""); v["own"] = self._own_name(v); newly.append(v); self.vdj.append(v); self.scanned.remove(r); self.type_of.pop(skey(r), None)
        if not newly: return
        gone = {v["path"] for v in newly}
        self.model.set_data(self.model.cols, [r for r in self.model.rows if self.gex_key(r) not in gone])
        for v in newly:
            v["target"] = self.vdj_match(v)
            v["on"] = not self.scanned or self.vdj_alone() or bool(v["target"]) and not any(x is not v and x["on"] and x["target"] == v["target"] and x["chain"] == v["chain"] for x in self.vdj)
        lost = [v["name"] for v in newly if not v["target"]]
        twice = [v["name"] for v in newly if any(x is not v and x["chain"] == v["chain"] and x["name"] == v["name"] for x in self.vdj)]
        self.in_note.setText(f"Choose the sample that {', '.join(lost)} belong{'s' if len(lost) == 1 else ''} to, under BCR and TCR. To use BCR or TCR on its own, untick the gene expression samples." if lost and self.scanned else f"{twice[0]} is in two folders. If it is one library sequenced twice, choose the same sample for both under BCR and TCR." if twice else "")
        self.vdj_apply()

    def _chem_show(self):
        res = self.chem_res
        if not res:
            self.chem_lbl.setText("Reading a few thousand reads…" if self._chem_samples() else ""); self.chem_again.setVisible(False); self.chem_dl_all.setVisible(False); return
        lines = chem_lines(res); mut = f" <span style='color:{C['muted']}'>&nbsp;"; warn = f"<span style='color:{C['warn']}'>"; out = []
        for x in lines:
            t = warn + escape(x["title"]) + "</span>" if x["bad"] else escape(x["title"]) + ("" if x["sure"] else f" {warn}best guess</span>")
            out.append(t + mut + escape(". ".join(p for p in (x["who"], x["detail"]) if p)) + "</span>")
        self.chem_lbl.setText("<br>".join(out)); self.chem_lbl.setToolTip("<br>".join(f"{escape(str(s))}: {escape(t)}" for x in lines for s, t in x["each"]))
        unsure = any(isinstance(r, dict) and r.get("chem") and not r.get("sure") for r in res.values()); self.chem_again.setVisible(True); self.chem_dl_all.setVisible(unsure and not self._wl_needed())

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
        self.idx_help.setText("An index is a lookup table of the genome made for one tool. It is built once, kept next to the genome and used by every later run. "
                              f"You don't have to click Build: the first run that needs it builds it. For a human genome, {name} takes {tm} and needs {mem} and {disk} of disk.")

    def refresh_opts(self):
        if not hasattr(self, "opt_rows"): return
        if hasattr(self, "idx_tool") and self.fq():   # pick the index that matches the chosen quantification tool
            b0 = self.backend.currentData(); t0 = "kb" if (b0 == "kallisto" and self.assay() == "singlecell") else self.IDX_FOR.get(b0, b0)
            if t0 and self.idx_tool.findText(t0) >= 0: self.idx_tool.setCurrentText(t0)
        if hasattr(self, "idx_table"): self.refresh_idx_table()   # the index list follows the experiment type
        self._species_fill()
        a, fq, b = self.assay(), self.fq(), self.backend.currentData()
        sc = a == "singlecell"
        src = self.source.currentData() or ""
        # Pipeline output: only the options that apply to the detected output type are shown
        vis = {"kb": sc and fq and b == "kallisto", "kbf": sc and fq and b == "kallisto", "af1": sc and fq and b == "alevin", "af2": sc and fq and b == "alevin",
               "star1": sc and fq and b == "starsolo", "exp": fq and b == "alevin", "matrix": not fq and a != "bulk" and src in ("cellranger", "starsolo", "kallisto", "parse", "spaceranger"),
               "hd": a == "spatial" and src in ("spaceranger", "stereoseq") and bool(self.hd_have), "strand": a == "bulk" and fq, "fq": fq}
        for k, w in self.opt_rows.items():
            if k == "fq": w.setVisible(vis[k])
            else: self.qform.show_row(w, vis.get(k, True))
        us = self.include_unspliced; can = sc and fq      # existing results keep the layers they already have
        if us.isEnabled() and not can: self._unspl = us.isChecked(); us.setChecked(False)
        elif can and not us.isEnabled(): us.setChecked(getattr(self, "_unspl", True))
        us.setEnabled(can); self.include_unspliced_row.setToolTip("Extra layers for RNA velocity, counted from the FASTQ files." if can else "Only when you start from single-cell FASTQ files. Results that already hold these layers (STARsolo Velocyto, kb nac) keep them.")
        self.more.summary("Names, cell types, " + (dict(BACKENDS[a]).get(b, "") if fq else "matrix")); self._wl_refresh(); self.backend.setVisible(fq); self.source.setVisible(not fq); self.r_tool.lbl.setText("Count with" if fq else "Made by"); self.update_nav(); self._preview_soon()

    # ------------------------------------------------------------ the run
    def build_job(self, dry=False) -> Job:
        a, fq = self.assay(), self.fq()
        return Job(name=self.name.text() or "project", file_name=self.file_name.text().strip(), outdir=self.outdir.text(), assay=a, source="fastq" if fq else self.source.currentData(),
                   backend=self.backend.currentData() if fq else (self.source.currentData() if a == "bulk" else "cellranger"),
                   samples=[dict(r) for r in self.model.rows], reference=self.reference() if self.needs_genome() else "auto", threads=self.threads.value(), mem_gb=self.mem.value(), dry_run=dry,
                   fastqc=self.fastqc.isChecked(), matrix=self.matrix.currentData(), hd_bin=self._hd_choice(),
                   include_unspliced=self.include_unspliced.isChecked() if self.fq() else True, kb_workflow=self.kb_workflow.currentText(), kb_filter=self.kb_filter.isChecked(),
                   alevin_resolution=self.alevin_resolution.currentText(), alevin_cells=self.alevin_cells.currentText(), expect_cells=self.expect_cells.value(),
                   whitelist_dir=self.whitelist_dir.text(), star_bam=self.star_bam.isChecked(), bulk_strand=self.bulk_strand.currentText(), formats=self.formats(),
                   split_layers=self.split_layers.isChecked(), normalize=self.normalize.isChecked(), save_figures=self.save_figures.isChecked(), annotate_genes=self.annotate_genes.isChecked(), gene_names=self._gene_names(), celltype_reference=self.celltype_reference.text(),
                   celltype_label_key=self.celltype_label_key.text(), celltype_markers=self.celltype_markers.text(), cell_metadata=self.cell_metadata.text())

    def _hd_choice(self):
        v = self.hd_data.keys() if getattr(self, "hd_have", None) else []; return 0 if not v else ",".join(v) if len(v) > 1 else int(v[0]) if v[0].isdigit() else v[0]

    def apply_job(self, j: Job):
        for b in self.assay_g.buttons(): b.setChecked(b.property("val") == j.assay)
        for b in self.start_g.buttons(): b.setChecked(b.property("val") == ("fastq" if j.source == "fastq" else "processed"))
        self.refresh_mode()
        setc = lambda cb, val: cb.setCurrentIndex(max(0, cb.findData(val) if cb.findData(val) >= 0 else cb.findText(str(val))))
        if j.source != "fastq": setc(self.source, j.source)
        else: setc(self.backend, j.backend)
        self.name.setText(j.name); self.file_name.setText(getattr(j, "file_name", "") or ""); self.outdir.setText(j.outdir); self.f_rds.setChecked("rds" in j.formats); self.f_h5ad.setChecked("h5ad" in j.formats); self.f_zarr.setChecked("zarr" in j.formats)
        self.threads.setValue(j.threads); self.mem.setValue(j.mem_gb); self.fastqc.setChecked(j.fastqc); setc(self.matrix, j.matrix); self._hd_want = hd_list(j.hd_bin)
        for w in (self.hd_bin, self.hd_data): w.set(self._hd_want or ["8"], quiet=True)
        self.include_unspliced.setChecked(j.include_unspliced); setc(self.kb_workflow, j.kb_workflow); self.kb_filter.setChecked(j.kb_filter)
        setc(self.alevin_resolution, j.alevin_resolution); setc(self.alevin_cells, j.alevin_cells); self.expect_cells.setValue(j.expect_cells)
        self.whitelist_dir.setText(j.whitelist_dir) if j.whitelist_dir else None; self.star_bam.setChecked(j.star_bam); setc(self.bulk_strand, j.bulk_strand)
        self.split_layers.setChecked(j.split_layers); self.normalize.setChecked(j.normalize); self.save_figures.setChecked(j.save_figures)
        gl = [x.strip() for x in (j.gene_names or "symbol").split(",") if x.strip()]; oth = [x for x in gl if x not in ("symbol", "ensembl")]
        self.gn_sym.setChecked("symbol" in gl or len(gl) == 1); self.gn_ens.setChecked("ensembl" in gl); self.gn_oth.setChecked(bool(oth)); self.gene_attr.setText(", ".join(oth))
        self._gene_opts(); self.gene_rows.setCurrentIndex(max(0, self.gene_rows.findData(gl[0] if gl else "symbol")))
        self.annotate_genes.setChecked(j.annotate_genes); self.celltype_reference.setText(j.celltype_reference); self.celltype_label_key.setText(j.celltype_label_key)
        self.celltype_markers.setText(j.celltype_markers); self.cell_metadata.setText(j.cell_metadata)
        if j.reference and j.reference != "auto": self.set_ref(j.reference)
        if j.samples: self._reset_data(); self.model.set_data([c for c in dict.fromkeys(c for r in j.samples for c in r) if c not in M.HIDDEN or any(str(r.get(c) or "").strip() for r in j.samples)], j.samples, self.spec())
        self._chosen = True; self._sync_cards(); self.render_data()

    def open_job(self):
        p, _ = QFileDialog.getOpenFileName(self, "Open settings", start_dir(), "ursoDATA settings (*.json *.yaml *.yml)")
        if p:
            try: self.apply_job(Job.load(p)); self.go("samples")
            except Exception as e: QMessageBox.warning(self, "Open job", str(e))

    def _clear_run(self):
        """Forget the last run in the window. Its files stay on disk."""
        self.R = None; self._drawn = {}; self.job_rec = None; self.run_state, self.run_prog, self._run_base, self._ran_in = "", (0, 1, "", 0.0), "", ""; self._log_all = []; self.out.clear(); self.res.hide(); self._run_look()
        self.run_page.title.setText(self._run_texts[0]); self.run_page.sub.setText(self._run_texts[1])

    def start_over(self):
        """Back to an empty project. Files on disk, genomes, packages, the save folder and the computer use stay as they are."""
        if self.run_state == "running": return QMessageBox.information(self, "Start over", "A run is still going. Stop it first, then start over.")
        now, d = self.build_job(), self._fresh; keep = ("outdir", "threads", "mem_gb", "whitelist_dir", "reference")
        if self.folders or self.sheet_filled() or self.run_state or self.R or any(getattr(now, k) != getattr(d, k) for k in vars(d) if k not in keep + ("samples",)):
            mb = QMessageBox(self); mb.setWindowTitle("Start over"); mb.setIcon(QMessageBox.Question); mb.setText("Start over with an empty project?")
            mb.setInformativeText("This clears the chosen data, the sample table and the options. Your files, finished results, genomes and packages stay on this computer.")
            yes = mb.addButton("Start over", QMessageBox.AcceptRole); mb.setDefaultButton(mb.addButton(QMessageBox.Cancel)); mb.exec()
            if mb.clickedButton() is not yes: return
        for k in keep: setattr(d, k, getattr(now, k))
        self._last_folders, self._tree_sort, self.chem_res, self._chem_key = [], None, {}, None
        self._clear_run()
        self.apply_job(d); self.load_template(); self._chosen = False; self._sync_cards(); self.sheet_hist.reset(); self._run_look(); self.draw_run(); self.update_summary(); self.go("data"); self.pages["data"].scroll.verticalScrollBar().setValue(0)
        self.status.showMessage("Ready for a new project", 3000)

    def save_job(self):
        p, _ = QFileDialog.getSaveFileName(self, "Save settings", str(Path(start_dir()) / "job.json"), "ursoDATA settings (*.json)")
        if p: self.build_job().save(p); self.status.showMessage(f"Saved {p}", 5000)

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

    def _run_clicked(self): self.stop_run() if self.run_state == "running" else self.run_job(False)

    def _run_look(self):
        st = self.run_state; self.done_box.set((self.job_rec.result or {}) if st == "done" and self.job_rec is not None else {}); self.run_btn.setText({"running": "Stop", "done": "Run again", "failed": "Run again", "stopped": "Run again"}.get(st, "Run")); main = st in ("", "preview", "failed", "stopped")
        for b, names in ((self.run_btn, ("primary", "")), (self.run_big, ("bigmain", "big"))):
            n = names[0 if main else 1]; b.setText(self.run_btn.text())
            if b.objectName() != n: b.setObjectName(n); b.style().unpolish(b); b.style().polish(b)
            b.setIcon(T.icon("play", C["on"], 18) if st in ("", "preview") else QIcon()); b.setIconSize(QSize(u(15), u(15)))
        self.dry_btn.setEnabled(st != "running")

    def _multiqc_of(self, d):
        from ..report.results import Results
        try: return Results(d).multiqc
        except Exception: return None

    def stop_run(self):
        if self.run_state != "running": return
        if QMessageBox.question(self, "Stop the run", "Stop this run? Files made so far are kept.") == QMessageBox.Yes and self.run_state == "running":
            self.job_rec.stop(); [(b.setEnabled(False), b.setText("Stopping")) for b in (self.run_btn, self.run_big)]

    def run_job(self, dry=False):
        if self.job_rec and self.job_rec.status == "running": return QMessageBox.information(self, "Run", "A run is already going.")
        j = self.build_job(dry)
        own = bool(j.samples) and all(M.vdj_only(r) for r in j.samples) and j.assay == "singlecell"       # BCR / TCR without gene expression
        if not j.formats and not own: return QMessageBox.warning(self, "Run", "Switch on at least one file under Options.")
        ref = next((r for r in self.refs if r["name"] == j.reference), {})
        if not own and j.source == "fastq" and j.reference and not ref.get("ready") and not (j.fasta and j.gtf):
            self.go("genomes"); return QMessageBox.warning(self, "Run", f"The {ref.get('label') or j.reference} genome is needed to count FASTQ files, and it is not downloaded yet. Click Download in its row, then run again.")
        from ..pipelines import vdj as V
        if not dry and j.assay == "singlecell" and V.wanted(j) and not self._have("run-trust4"):
            if not install_info()["available"] or "run-trust4" not in TL.CONDA_PKGS: return QMessageBox.warning(self, "Run", "BCR and TCR FASTQ files need TRUST4, which is not available on this computer. Untick them under BCR and TCR on the Data page, or attach Cell Ranger VDJ results.")
            mb = QMessageBox(self); mb.setWindowTitle("BCR and TCR"); mb.setIcon(QMessageBox.Question); mb.setText("BCR and TCR FASTQ files need TRUST4, which is not installed yet."); mb.setInformativeText("Install it now and then run? It takes about a minute."); b_inst = mb.addButton("Install and run", QMessageBox.AcceptRole); mb.addButton(QMessageBox.Cancel); mb.setDefaultButton(b_inst); mb.exec()
            if mb.clickedButton() is not b_inst: return
            return self.install(["run-trust4"], then=lambda: self.run_job(False) if self._have("run-trust4") else QMessageBox.warning(self, "BCR and TCR", "TRUST4 could not be installed: see the Log. Untick the BCR and TCR files on the Data page to run without them."))
        if not dry and j.source == "fastq" and (not own or V.wanted(j)) and j.fastqc and not (self._have("fastqc") and self.tools.get("multiqc")):
            # Quality reports ticked but FastQC missing: offer to install it first instead of silently skipping it
            mb = QMessageBox(self); mb.setWindowTitle("Quality reports"); mb.setIcon(QMessageBox.Question)
            mb.setText(("FastQC is" if not self._have("fastqc") else "MultiQC is") + " not installed, so the quality reports (FastQC + MultiQC) can't be made.")
            mb.setInformativeText("Install FastQC and MultiQC now and then run (about a minute), or run without the quality reports.")
            b_inst = mb.addButton("Install and run", QMessageBox.AcceptRole)
            b_skip = mb.addButton("Run without reports", QMessageBox.DestructiveRole)
            mb.addButton(QMessageBox.Cancel); mb.setDefaultButton(b_inst); mb.exec()
            if mb.clickedButton() is b_inst:
                return self.install(["fastqc"], then=lambda: self.run_job(False) if (self._have("fastqc") and self.tools.get("multiqc")) else
                                    QMessageBox.warning(self, "Quality reports", "FastQC could not be installed: see the Log. Switch off Quality reports under Options to run without them."))
            if mb.clickedButton() is not b_skip: return
            self.fastqc.setChecked(False); j = self.build_job(dry)
        if WIN and not dry and not own and j.source == "fastq":
            if j.assay != "singlecell": return QMessageBox.warning(self, "Run", "Bulk FASTQ files can't be counted on Windows: STAR, salmon and HISAT2 are only made for Mac and Linux. A counts table, or the output of these programs, works here.")
            if not self._have("kb"):
                if QMessageBox.question(self, "Run", "Counting FASTQ files needs kallisto | bustools, which is not installed yet. Install it now and then run?") != QMessageBox.Yes: return
                return self.install(["kb"], then=lambda: self.run_job(False) if self._have("kb") else QMessageBox.warning(self, "Run", "kallisto | bustools could not be installed: see the Log."))
        if not own and not j.reference and len(self.pick) > 1:
            self.go("refs"); return QMessageBox.warning(self, "Run", "Build the combined genome first, on the Genomes page.")
        self.go("run"); self.out.clear(); self._log_all = []; self.res.hide(); self._run_base = self.base_name()
        self.job_rec = J.start(j); self.seen = 0; self.t0 = time.time(); self.run_prog = (0, 1, "", 0.0); self.run_state = "running"; self._run_look(); self.run_page.scroll.verticalScrollBar().setValue(0)
        self.poll_t = QTimer(self, interval=300); self.poll_t.timeout.connect(self.poll); self.poll_t.start(); self.poll()

    def poll(self):
        r = self.job_rec.summary(self.seen); self.seen = r["n"]; dry = self.job_rec.job.dry_run
        import re as _re
        for l in r["log"]:
            self.log(l); m = _re.match(r"▶ Step (\d+)/(\d+): (.*)", str(l))
            if m: self.run_prog = (int(m[1]), int(m[2]), m[3], 0.0)
            m = _re.search(r"\[(\d+)/(\d+)\]", str(l))
            if m and self.run_prog[0]: self.run_prog = (*self.run_prog[:3], (int(m[1]) - 1) / max(1, int(m[2])))
        k, n, name, frac = self.run_prog; e = int(time.time() - self.t0); clock = f"{e // 60}:{e % 60:02d}"; T1, T2 = self.run_page.title, self.run_page.sub
        if r["status"] in ("queued", "running"):
            T1.setText("Making the list of commands" if dry else self.TITLES.get(name, name) if k else "Starting"); T2.setText(f"Step {k} of {n}, {clock} so far. You can keep using the app." if k else f"{clock} so far. You can keep using the app."); self.draw_run(); self._busy_tick(); return self.update_nav()
        self.poll_t.stop(); self.run_btn.setEnabled(True); self.run_big.setEnabled(True); st = r["status"]; self._ran_in = clock; ok = st == "done"; self.run_state = "preview" if ok and dry else st; self._busy_tick(); link = lambda u_, t: f"<a href='{u_}' style='color:{C['accent']}'>{t}</a>"; out = ""
        if ok and dry: T1.setText("Commands of this run"); T2.setText("Nothing was run. These are the commands ursoDATA would use." if self.fq() else "Nothing was written: starting from results, ursoDATA reads them itself without other programs.")
        elif ok:
            q = self._multiqc_of(self.job_rec.job.outdir); T1.setText("Finished"); T2.setText(f"Done in {clock}. Files are in {home_path(self.job_rec.job.outdir)}."); out = "<p>" + " &nbsp;&nbsp; ".join([link("go:results", "See the results"), link(f"folder:{self.job_rec.job.outdir}", "Open the folder")] + ([link(str(q), "Open the quality report (MultiQC)")] if q else [])) + "</p>"
            od = self.job_rec.job.outdir
            if any(r["outputs"].values()): QTimer.singleShot(0, lambda figs=self.job_rec.job.save_figures: (self.load_results(od, quiet=True), figs and self._auto_figures(od)))
        elif st == "stopped": T1.setText("Stopped"); T2.setText(f"Stopped after {clock}. Files made so far were kept.")
        else: T1.setText("The run failed"); T2.setText(f"It stopped after {clock}. The log below has the details."); out = f"<p style='color:{C['err']}'>{r['error']}</p>"
        out += "".join(f"<p style='color:{C['warn']}'>{w}</p>" for w in r["warnings"]); self.res.setText(out); self.res.setVisible(bool(out)); self._run_look(); self.draw_run(); self.update_nav()
        if not (ok and dry): notify("ursoDATA", {"done": "Run finished", "failed": "Run failed"}.get(st, "Run stopped"))

    # ------------------------------------------------------------ background tasks / tools
    def log(self, m):
        """Step lines in amber, errors in red, the rest muted."""
        m = str(m); self._log_all = (getattr(self, "_log_all", []) + [m])[-20000:]; self._log_line(m)

    def _log_line(self, m):
        low = m.lower(); c = C["accent"] if m.startswith(("▶", "▸")) else C["err"] if m.startswith(("ERROR", "✗")) or "error:" in low else C["warn"] if low.startswith(("warning", "⚠")) else C["text"] if m.startswith(("$", "✓", "Wrote", "Saved")) else C["muted"]
        for ln in m.replace("▶ ", "").split("\n") or [""]: self.out.appendHtml(f"<span style='color:{c};white-space:pre-wrap'>{escape(ln) or '&nbsp;'}</span>")

    def log_redraw(self):
        self.out.clear()
        for m in getattr(self, "_log_all", [])[-3000:]: self._log_line(m)

    def bg(self, title, fn, after=None):
        if title in self.tasks:     # already running (double-click): don't start it twice
            self.status.showMessage(f"{title} is already running", 4000); return
        self.log(f"▸ {title}"); self.tasks[title] = after; self.busy_t0[title] = time.time(); self._busy_tick(); self.busy_timer.start(1000)
        def t():
            try: fn(lambda m: self.bridge.line.emit(str(m))); self.bridge.done.emit(title, True, "")
            except BaseException as e:
                try: self.bridge.done.emit(title, False, str(e))
                except RuntimeError: pass      # the window was closed meanwhile
        threading.Thread(target=t, daemon=True).start()

    def _busy_tick(self):
        """What is running and for how long, in the row at the bottom: a run first, then installs, downloads and figures."""
        if not self.busy_t0: self.busy_timer.stop()
        if self.run_state == "running":
            k, n, name, frac = self.run_prog; e = int(time.time() - self.t0); dry = self.job_rec is not None and self.job_rec.job.dry_run
            return self.status.set_busy("Making the list of commands" if dry else self.TITLES.get(name, name) if k else "Starting", f"{e // 60}:{e % 60:02d}", (k - 1 + frac) / max(1, n) if k and not dry else None)
        if not self.busy_t0: return self.status.set_busy("")
        title, t0 = next(iter(self.busy_t0.items())); e = int(time.time() - t0); more = f" and {len(self.busy_t0) - 1} more" if len(self.busy_t0) > 1 else ""
        if e >= 1 or self.status.busy: self.status.set_busy(f"{title}{more}", f"{e // 60}:{e % 60:02d}")

    def _task_done(self, title, ok, err):
        took = time.time() - self.busy_t0.pop(title, time.time()); self._busy_tick()
        self.log(f"✓ Done: {title}" if ok else f"✗ {title}: {err}")
        if ok and took > 3: self.status.showMessage(f"Done: {title}", 6000)
        after = self.tasks.pop(title, None)
        if after: after()
        self._species_fill()
        if not ok: QMessageBox.warning(self, title, err)

    def _check_seurat(self, refresh=False):
        """Runs in a worker thread. The result goes back to the GUI thread through a Qt signal
        (a QTimer started from a worker thread never fires, which left the Seurat row red)."""
        from ..tools import _SEURAT_WHY
        ok = r_has_seurat(refresh=refresh)
        self.bridge.seurat.emit(ok, "" if ok else _SEURAT_WHY.get("msg", ""))

    def _seurat_checked(self, ok, why):
        self.seurat = ok; self._seurat_known = True
        if why: self.log("Seurat check: " + why)
        self.refresh_tools()

    def _missing(self):
        info = install_info(); return [k for k in self._shown_tools() if not self._have(k) and k in info.get("packages", {}) and (k != "Seurat" or self._seurat_known) and not self._pkg_busy(k)]

    def _pkg_busy(self, k): return any(k in t.split(" ", 1)[1].split(" + ")[0].split(", ") for t in self.busy_t0 if t.startswith(("Install ", "Remove ")))

    def _only_unix(self, k): return TL.WIN and k not in TL.CONDA_PKGS and not self._have(k)

    def _shown_tools(self):
        if TL.WIN: return ["kb", "fastqc", "Rscript", "Seurat", "STAR", "salmon", "simpleaf", "run-trust4"]
        return ["STAR", "kb", "salmon", "simpleaf", "run-trust4", "fastqc", "Rscript", "Seurat"]

    def _have(self, k): return self.seurat if k == "Seurat" else bool(self.tools.get(k))

    TOOL_LABEL = {"Seurat": "Seurat 5 (R)", "Rscript": "R", "fastqc": "FastQC", "kb": "kallisto | bustools", "run-trust4": "TRUST4"}
    TOOL_FOR = {"STAR": "Counts FASTQ files", "kb": "Counts FASTQ files", "salmon": "Bulk RNA-seq", "simpleaf": "Counts FASTQ files", "run-trust4": "BCR and TCR from FASTQ", "fastqc": "Quality reports", "Rscript": "Writes the .rds file", "Seurat": "Writes the .rds file"}

    def _pkg_popup(self):
        """The list behind the Packages row."""
        self.pkg_win = QFrame(self, Qt.Popup); self.pkg_win.setObjectName("popup"); v = QVBoxLayout(self.pkg_win); v.setContentsMargins(u(18), u(16), u(18), u(16)); v.setSpacing(u(8)); v.addWidget(h2("Packages")); v.addWidget(dim("Programs ursoDATA can use on this computer. You only need the ones for your own data.")); self.tool_box = QVBoxLayout(); self.tool_box.setSpacing(0); v.addLayout(self.tool_box)
        self.inst_all = button("Install all missing", lambda: self._install_all(), "primary"); v.addWidget(self.inst_all); self.inst_why = dim(""); v.addWidget(self.inst_why)

    def _pkg_clicked(self):
        """Open or close the list in the left panel (remembered). Without room for it, the window with the details opens."""
        if not self._pkg_room(): return self._show_packages()
        self.settings.setValue("packages_open", "false" if self.pkg_list.isVisible() else "true"); self._pkg_fit()

    def _pkg_room(self): return self.side.height() >= u(80) + len(self.nav) * u(40) + len(self.steps) * u(52) + u(38) + (len(self.pkg_rows) + (not self.pkg_rest.isHidden())) * u(27) + u(66)

    def _pkg_fit(self): on = str(self.settings.value("packages_open", "true")).lower() != "false" and self._pkg_room(); self.pkg_list.setVisible(on); self.pkg.open_ = on; self.pkg.update()

    def _pkg_row(self, k):
        if self.pkg_rows[k].hit: return self.remove(k)
        info = install_info()
        if not self._have(k) and (k != "Seurat" or self._seurat_known) and info["available"] and k in info["packages"] and not self._pkg_busy(k):
            name = self.TOOL_LABEL.get(k, k)
            if QMessageBox.question(self, "Install", f"Install {name} now? It can take a few minutes, and you can keep using the app.") == QMessageBox.Yes: self.install([k])
        else: self._show_packages()

    def _show_packages(self):
        self.refresh_tools(); self.pkg_win.setFixedWidth(u(480)); self.pkg_win.adjustSize(); p = self.pkg.mapToGlobal(QPoint(self.pkg.width() + u(14), self.pkg.height())); self.pkg_win.move(p.x(), max(self.mapToGlobal(QPoint(0, 0)).y() + 8, p.y() - self.pkg_win.height())); self.pkg_win.show()

    def refresh_tools(self):
        while self.tool_box.count(): w = self.tool_box.takeAt(0).widget(); w.hide(); w.deleteLater()
        info = install_info(); shown = self._shown_tools(); can_rm = removable(); miss = [k for k in shown if not self._have(k) and not self._only_unix(k)]
        for k in shown:
            w = QWidget(); vv = QVBoxLayout(w); vv.setContentsMargins(0, 0, 0, 0); vv.setSpacing(0); vv.addWidget(hline()); h = QHBoxLayout(); h.setContentsMargins(0, u(6), 0, u(6)); h.setSpacing(u(10)); have = self._have(k); w.setToolTip(TOOLS.get(k, "")); w.setMinimumHeight(u(42)); vv.addLayout(h)
            h.addWidget(QLabel(self.TOOL_LABEL.get(k, k))); h.addWidget(dim(self.TOOL_FOR.get(k, ""), wrap=False, k=.9)); h.addStretch(1)
            if not have and info["available"] and k in info["packages"]: busy = self._pkg_busy(k); b = button("Installing" if busy else "Install", lambda k=k: self.install([k]), "small"); b.setEnabled(not busy); h.addWidget(b)
            else: l = QLabel("Ready" if have else "Mac and Linux only" if self._only_unix(k) else "Not installed"); l.setObjectName("ok" if have else "muted"); h.addWidget(l)
            rm = have and k in can_rm and not self._pkg_busy(k)
            if rm: h.addWidget(button("Remove", lambda k=k: self.remove(k), "small"))
            elif have and not self._pkg_busy(k): w.setToolTip(f"{TOOLS.get(k, '')}\nInstalled outside ursoDATA" + (f": {self.tools[k]}" if self.tools.get(k) else ""))
            self.tool_box.addWidget(w)
            wait = k == "Seurat" and not have and not self._seurat_known; can = info["available"] and k in info["packages"]; going = self._pkg_busy(k)
            st = ("accent", "Removing", "being removed") if have and going else ("ok", "", "installed") if have else ("accent", "Installing", "installing") if going else ("faint", "Checking", "checking") if wait else ("err", "Install" if can else "Missing", "not installed")
            if self._only_unix(k): st = ("faint", "Mac, Linux", "only made for Mac and Linux")
            self.pkg_rows[k].set(st[0], st[1], f"{self.TOOL_FOR.get(k, '')}: {st[2]}", st[2], "Remove" if rm else "")
        todo = self._missing() if info["available"] else []; self.pkg_rest.title = f"{len(todo)} not installed"; self.pkg_rest.set("", "Install all", "Install " + ", ".join(self.TOOL_LABEL.get(k, k) for k in todo), "Install all"); self.pkg_rest.setVisible(len(todo) > 1); self._pkg_fit()
        self.inst_all.setVisible(len(todo) > 1); self.inst_why.setText(info["reason"] if not info["available"] and miss else info.get("note", "")); self.inst_why.setVisible(bool(self.inst_why.text()))
        busy = next((x for t in self.busy_t0 for x in ("Install", "Remov") if t.startswith(x)), ""); self.pkg.set(busy + "ing" if busy else "All ready" if not miss else f"{(n := len([k for k in shown if not self._only_unix(k)])) - len(miss)} of {n}", "accent" if busy else "ok" if not miss else "muted")
        if self.pkg_win.isVisible(): QTimer.singleShot(0, self.pkg_win.adjustSize)
        if self.current == "run" and self.run_state == "": self.update_summary()

    def _install_all(self):
        names = self._missing(); T_ = lambda k: self.TOOL_LABEL.get(k, k)
        if names and QMessageBox.question(self, "Install all", f"Install {', '.join(map(T_, names))} now? It can take a while, and you can keep using the app.") == QMessageBox.Yes: self.install(names)

    def remove(self, k):
        """Remove one program that ursoDATA installed, after saying what goes with it."""
        T_ = lambda k: self.TOOL_LABEL.get(k, k); name = T_(k); self.pkg_win.hide()
        if self.run_state == "running" or self.busy_t0: return QMessageBox.information(self, "Remove", f"Something is still running. Remove {name} when it has finished.")
        try: plans = [removal_plan(k, p) for p in removable().get(k, [])]
        except RuntimeError as e: return QMessageBox.warning(self, "Remove", str(e))
        if not plans: return QMessageBox.information(self, "Remove", f"{name} was not installed by ursoDATA, so it cannot be removed here.")
        also = [T_(t) for t in dict.fromkeys(t for p in plans for t in p["tools"]) if t in self._shown_tools() and self._have(t)]
        text = f"Remove {name} from this computer?" + (f"\n\n{' and '.join(also)} cannot work without it and will be removed too." if also else "") + "\n\nYour data and results stay. You can install it again at any time.\n\nFolder: " + ", ".join(p["prefix"] for p in plans)
        if QMessageBox.question(self, "Remove", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return
        def after():
            self.tools = detect_tools()
            if k in ("Rscript", "Seurat"): self.seurat = False; threading.Thread(target=self._check_seurat, args=(True,), daemon=True).start()
            self.refresh_tools()
            if k != "Seurat" and self._have(k): self.status.showMessage(f"{name} is still found at {self.tools[k]}, outside ursoDATA.", 12000)
        self.bg(f"Remove {k}", lambda log: remove_tools(k, log=log), after=after); self.refresh_tools()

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
        QMessageBox.about(self, "About ursoDATA", f"<b>ursoDATA</b> {v}<br>From FASTQ files or pipeline output to Seurat 5 (.rds) and AnnData (.h5ad)<br><br>© 2026 Ursus (@ursomics)")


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


def _app_icon(f):
    """The icon in every size the system asks for. Windows takes the small ones as they are, so they are made here, smoothly."""
    im = QPixmap(str(f)); ic = QIcon()
    for n in (16, 20, 24, 32, 40, 48, 64, 128, 256): ic.addPixmap(im.scaled(n, n, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return ic


def main(argv=None):
    app_id()
    if getattr(sys, "frozen", False): _login_path()
    _mac_bundle_relaunch(argv)
    _mac_menu_name()
    QApplication.setApplicationName("ursoDATA"); QApplication.setOrganizationName("ursoSOFT")
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    ic = STATIC / "app-icon.png"   # the app icon (dock / taskbar); the bear mark logo.png sits in the sidebar
    if not ic.exists(): ic = STATIC / "logo.png"
    if ic.exists(): app.setWindowIcon(_app_icon(ic) if WIN else QIcon(str(ic)))
    s = QSettings("ursoSOFT", "ursoDATA")
    if s.value("ref_dir") and not os.environ.get("URSO_REF_DIR"):
        os.environ["URSO_REF_DIR"] = str(s.value("ref_dir"))   # genome folder chosen on the Genomes page
    f = app.font(); f.setPointSizeF(float(s.value("font_size_v3", default_font_size()))); app.setFont(f)
    for k in T.PICK: T.PICK[k] = P.clean(k, s.value(f"color_{k}"))
    T.apply(app, s.value("appearance", "dark"))
    w = Main(); QTimer.singleShot(0, w._even_fonts); w.apply_scale(); app.installEventFilter(w); w.show()
    QTimer.singleShot(300, lambda: threading.Thread(target=preload, daemon=True).start())          # what the next pages need
    QTimer.singleShot(2000, w.updates.check_on_open)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
