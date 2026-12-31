"""The set-up pages of the desktop app: Data, Genomes, Samples, Options and Run (mixed into Main)."""
from __future__ import annotations
import re, threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (QAbstractItemView, QBoxLayout, QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QRadioButton, QScrollArea, QSizePolicy, QSpinBox,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QWidgetAction)

from ..config import VDJ_STEP, ZARR_STEP, genes_step, hd_label, hd_list
from .. import help as H, metadata as M, references as R
from . import theme as T
from .files import Finished
from .common import (MAC, STEPS, TOOL_NAME, SheetView, SortHeader, condition_colors, home_path, path_row, reveal, short_path, skey, sort_rows, start_dir)
from .setup_widgets import DropZone, MatrixPreview, RunMap
from .theme import u
from .toolbar import History, Tool, UndoButtons
from .widgets import Chips, ChoiceCard, Combo, Elide, Fold, Form, OptionRow, StepField, Switch, button, dim, h1, h2, hline, scaled

ASSAYS = [("Single-cell", "singlecell"), ("Bulk RNA-seq", "bulk"), ("Spatial", "spatial")]


class FoundRow(QWidget):
    """One line of "What ursoDATA found": name, value and buttons, with a thin line under it."""
    def __init__(self, label, *right, value=True):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0); h = QHBoxLayout(); h.setContentsMargins(0, u(9), 0, u(9)); h.setSpacing(u(10)); self.lbl = dim(label, wrap=False, k=1.0); self.lbl.setMinimumWidth(u(150)); h.addWidget(self.lbl)
        if value: self.val = Elide(mode=Qt.ElideMiddle); h.addWidget(self.val, 1)
        for w in right: h.addWidget(w)
        self.h = h; self.box = QVBoxLayout(); self.box.setContentsMargins(0, 0, 0, 0); v.addLayout(h); v.addLayout(self.box); v.addWidget(hline())


class Columns(QWidget):
    """Two columns that stack when the window is narrow."""
    def __init__(self, left, right, at=860, stretch=(10, 13)):
        super().__init__(); self.at = at; self.l = QBoxLayout(QBoxLayout.LeftToRight, self); self.l.setContentsMargins(0, 0, 0, 0); self.l.setSpacing(u(56)); self.l.addWidget(left, stretch[0]); self.l.addWidget(right, stretch[1])
        for w in (left, right): w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    def resizeEvent(self, e):
        super().resizeEvent(e); d = QBoxLayout.LeftToRight if self.width() >= u(self.at) else QBoxLayout.TopToBottom
        if d != self.l.direction(): self.l.setDirection(d); self.l.setSpacing(u(56) if d == QBoxLayout.LeftToRight else u(24))
    def minimumSizeHint(self): s = super().minimumSizeHint(); s.setWidth(min(s.width(), u(420))); return s


class Peeker(QObject):
    ready = Signal(object, object)


class SetupMixin:
    # ------------------------------------------------------------ page frame
    def step_page(self, title, sub, back=None, nxt=None, extra=None, about=None, scroll=True):
        """Title, text, content and the Back / Next line at the bottom. Content goes into .body."""
        w = QWidget(); w.setObjectName("page"); ov = QVBoxLayout(w); ov.setContentsMargins(0, 0, 0, 0); ov.setSpacing(0); inner = QWidget(); inner.setObjectName("pagein"); v = QVBoxLayout(inner); v.setContentsMargins(u(40), u(28), u(40), u(24)); v.setSpacing(u(16))
        hd = QHBoxLayout(); hd.setSpacing(u(12)); tv = QVBoxLayout(); tv.setSpacing(u(2)); w.title, w.sub = h1(title), dim(sub, k=1.0); tv.addWidget(w.title); tv.addWidget(w.sub); hd.addLayout(tv, 1)
        for x in extra or (): hd.addWidget(x, 0, Qt.AlignVCenter)
        v.addLayout(hd); w.body = v
        if scroll: sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(inner); ov.addWidget(sc, 1); w.scroll = sc
        else: ov.addWidget(inner, 1)
        if back or nxt:
            f = QFrame(); f.setObjectName("foot"); h = QHBoxLayout(f); h.setContentsMargins(u(40), u(14), u(40), u(14)); h.setSpacing(u(12)); name = dict(STEPS, genomes="Genomes")
            if back: h.addWidget(button("Back", lambda: self.go(back)))
            h.addStretch(1)
            if about: h.addWidget(button("About this step", lambda: self.about_step(about)))
            if nxt: h.addWidget(button(f"Next: {name[nxt]}", lambda: self.go(nxt)))
            ov.addWidget(f)
        return w

    def about_step(self, key):
        """Why the step is there, what it does and what to check."""
        a = H.ABOUT[key]; d = QDialog(self); d.setWindowTitle("About this step"); v = QVBoxLayout(d); v.setContentsMargins(u(28), u(24), u(28), u(20)); v.setSpacing(u(12)); v.addWidget(h1(dict(STEPS, refs="Genomes")[key]))
        for lbl, k in (("Why", "why"), ("What it does", "does"), ("What to check", "check"), ("More", "more")):
            if a.get(k): v.addWidget(h2(lbl)); t = dim(a[k], k=1.0); v.addWidget(t)
        h = QHBoxLayout(); h.addStretch(1); h.addWidget(button("Close", d.accept)); v.addLayout(h); d.setFixedWidth(u(620)); d.exec()

    # ------------------------------------------------------------ 1: data
    def _page_data(self):
        demo = button("Try the demo data", self.load_demo, tip="Four small blood samples that come with the app (10x Genomics, CC BY 4.0)")
        p = self.step_page("What are you starting with?", "Pick the closest one. ursoDATA checks your files.", None, "samples", [demo], "data"); v = p.body
        # the experiment type and the kind of input: set by the cards and the Experiment list, read by assay() and fq()
        hold = QWidget(p); hold.hide(); self.assay_g, self.start_g = QButtonGroup(self), QButtonGroup(self)
        for g, vals, on in ((self.assay_g, ("bulk", "singlecell", "spatial"), "singlecell"), (self.start_g, ("fastq", "processed"), "fastq")):
            for val in vals: rb = QRadioButton(hold); rb.setProperty("val", val); g.addButton(rb); rb.setChecked(val == on)
        self._chosen = False; self.cards = {}; g = QGridLayout(); g.setSpacing(u(14)); grp = QButtonGroup(self); grp.setExclusive(False)
        for i, (k, t, s) in enumerate((("fastq", "FASTQ files", "Raw reads, ending in .fastq.gz"), ("processed", "A results folder", "Cell Ranger, STARsolo, kb, alevin-fry, Parse"),
                                       ("spatial", "Spatial data", "Space Ranger, Xenium, Atera, CosMx, Stereo-seq"), ("unsure", "I am not sure", "Choose a folder and ursoDATA checks"))):
            c = ChoiceCard(k, t, s); c.clicked.connect(lambda _=False, k=k: self._card(k)); g.addWidget(c, i // 2, i % 2); self.cards[k] = c
        v.addLayout(g); self.drop_lbl = DropZone(); self.drop_lbl.clicked.connect(lambda: self.choose_data(True)); v.addWidget(self.drop_lbl)
        self.in_note = QLabel(""); self.in_note.setObjectName("warn"); self.in_note.setWordWrap(True); v.addWidget(self.in_note)
        self.found = QWidget(); f = QVBoxLayout(self.found); f.setContentsMargins(0, u(8), 0, 0); f.setSpacing(0); f.addWidget(h2("What ursoDATA found")); f.addSpacing(u(10)); f.addWidget(hline())
        # the project name: the same one as on the Options step and at the top of the window
        self.name_data = QLineEdit("project"); self.name_data.setToolTip(H.OPTIONS["project_name"]); self.name_data.setFixedWidth(u(330)); self.r_name = FoundRow("Project name", self.name_data, value=False); self.r_name.h.insertStretch(1, 1); f.addWidget(self.r_name)
        # folder(s)
        self.add_folder = button("Add folder", lambda: self.choose_data(True), tip="Samples in more than one folder? Add each folder here" + (" (Cmd-click picks several at once)" if MAC else " (Ctrl-click picks several at once)")); self.change_btn = button("Change", self.change_data, tip="Start from another folder in place of this one. The card above does the same")
        self.r_folder = FoundRow("Folder", self.add_folder, self.change_btn); f.addWidget(self.r_folder)
        self.folder_list = QListWidget(); self.folder_list.setContextMenuPolicy(Qt.CustomContextMenu); self.folder_list.setTextElideMode(Qt.ElideMiddle); self.folder_list.customContextMenuRequested.connect(self._folder_menu)
        self.folder_list.setToolTip("Untick a folder to leave its samples out. Right-click to remove it."); self.folder_list.itemChanged.connect(self._folder_toggled); self.r_folder.box.addWidget(self.folder_list); self.r_folder.box.setContentsMargins(u(160), 0, 0, u(8))
        # samples
        self.pick_btn = button("Show samples", self._toggle_tree); self.r_cont = FoundRow("Contents", self.pick_btn); f.addWidget(self.r_cont)
        self.tree_box = QWidget(); tb = QVBoxLayout(self.tree_box); tb.setContentsMargins(0, 0, 0, u(10)); th = QHBoxLayout(); th.addWidget(button("Select all", lambda: self.set_samples(True), "link")); th.addWidget(button("Unselect all", lambda: self.set_samples(False), "link")); th.addStretch(1); tb.addLayout(th)
        self.sample_tree = QTreeWidget(); self.sample_tree.setHeader(SortHeader(self.sample_tree)); self.sample_tree.setHeaderLabels(["Sample", "Type", "Folder"]); self.sample_tree.setRootIsDecorated(False); self.sample_tree.setUniformRowHeights(True); hd = self.sample_tree.header(); hd.setSectionResizeMode(QHeaderView.Interactive); hd.setStretchLastSection(True)
        hd.setMinimumSectionSize(60); self.sample_tree.setTextElideMode(Qt.ElideMiddle); self._fitting = False; hd.sectionResized.connect(self._sample_col_resized); hd.sectionHandleDoubleClicked.connect(self._sample_col_autofit)
        self._tree_sort = None; hd.setSectionsClickable(True); hd.setToolTip("Click a title to sort"); hd.sectionClicked.connect(self._tree_sorted); self.sample_tree.itemChanged.connect(self._sample_toggled); tb.addWidget(self.sample_tree); self.r_cont.box.addWidget(self.tree_box); self.tree_box.hide(); self.r_cont.box.setContentsMargins(u(160), 0, 0, 0)
        # tool or kind of output
        self.backend, self.source = Combo(), Combo(); wide = lambda w, n=300: (w.setFixedWidth(u(n)), w)[1]; self.r_tool = FoundRow("Count with", wide(self.backend, 330), wide(self.source, 330)); f.addWidget(self.r_tool)
        self.backend.currentIndexChanged.connect(lambda *_: self.refresh_opts()); self.source.currentIndexChanged.connect(lambda *_: (self.refresh_opts(), self.render_data()))
        self.exp_combo = wide(Combo(ASSAYS, self._set_assay), 190); self.r_exp = FoundRow("Experiment", self.exp_combo); f.addWidget(self.r_exp)
        self.species = wide(Combo((), self._species_picked), 190); self.sp_get = button("Download", lambda: self._species_get()); self.r_species = FoundRow("Species", self.sp_get, button("Genomes", lambda: self.go("genomes"), tip="Downloads, aligner indexes, mixed species and your own genome"), self.species); f.addWidget(self.r_species)
        # Visium HD: cells or bins (the same choice as in More options)
        self.hd_data = Chips(); self.hd_data.setToolTip(H.OPTIONS["hd_bin"]); self.r_hd = FoundRow("Visium HD", self.hd_data, value=False); self.hd_note = dim("", k=.92); self.r_hd.h.insertWidget(1, self.hd_note, 1); self.r_hd.setVisible(False); f.addWidget(self.r_hd)
        # chemistry and barcode list (FASTQ, single-cell)
        self.chem_res, self._chem_key = {}, None
        self.chem_again = button("Detect again", lambda: self._chem_maybe_detect(force=True)); self.chem_dl_all = button("Download all 10x lists (40 MB) to check", lambda: self._wl_download(None))
        self.chem_lbl = QLabel(""); self.chem_lbl.setWordWrap(True); self.chem_lbl.setTextFormat(Qt.RichText); self.chem_card = FoundRow("Chemistry", value=False); self.chem_card.h.addWidget(self.chem_lbl, 1); self.chem_card.h.addWidget(self.chem_dl_all); self.chem_card.h.addWidget(self.chem_again); f.addWidget(self.chem_card)
        self.whitelist_dir = QLineEdit(); self.whitelist_dir.hide(); self.whitelist_dir.setText(str(self.settings.value("whitelist_dir") or "")); self.wl_status = QLabel(""); self.wl_status.setWordWrap(True); self.wl_status.setTextFormat(Qt.RichText)
        self.wl_dl = button("Download", lambda: self._wl_download([n for n in self._wl_names() if not self._wl_here(n)])); self.wl_box = FoundRow("Barcode list", value=False); self.wl_box.h.addWidget(self.wl_status, 1); self.wl_box.h.addWidget(self.whitelist_dir); self.wl_box.h.addWidget(self.wl_dl); self.wl_show = button("Open folder", lambda: reveal(self.wl_status.toolTip()), tip="Open the folder that holds the list"); self.wl_box.h.addWidget(self.wl_show); self.wl_box.h.addWidget(button("Choose folder", self._wl_folder, tip=H.OPTIONS["whitelist_dir"])); f.addWidget(self.wl_box)
        self.whitelist_dir.textChanged.connect(self._wl_changed)
        # VDJ
        self.vdj_box = FoundRow("BCR and TCR", button("Use all", lambda: self._vdj_all(True)), button("None", lambda: self._vdj_all(False))); self.vdj_tree = QTreeWidget(); self.vdj_tree.setHeaderLabels(["Library", "Chain", "Belongs to sample"]); self.vdj_tree.setRootIsDecorated(False); self.vdj_tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.vdj_tree.setToolTip("Ticked libraries are added to the cells of the sample they belong to: clone, clone size, CDR3, V and J genes, antibody class. Without gene expression samples they are used on their own. "
                                 "FASTQ files are assembled with TRUST4. Two libraries of FASTQ files with the same sample and chain are one library sequenced twice: their reads are put together."); self.vdj_tree.itemChanged.connect(self._vdj_toggled); self.vdj_box.box.addWidget(self.vdj_tree); self.vdj_box.box.setContentsMargins(u(160), 0, 0, u(10)); f.addWidget(self.vdj_box)
        v.addWidget(self.found); v.addStretch(1); return p

    def _card(self, k):
        """A click on one of the four cards: set the kind of input, then ask for the folder. The chosen card again starts from another folder."""
        had = list(self.folders); before = self._mode(); old = (self.assay(), self.fq(), self._chosen)
        if k == "unsure": self._sync_cards(); return self._swap_data(had, old, "Folder to check")
        if k == before and self._chosen: self._sync_cards(); return self._swap_data(had, old)
        self._chosen = True; self._set_mode("spatial" if k == "spatial" else self.assay() if self.assay() != "spatial" else "singlecell", k == "fastq"); self._swap_data(had, old)

    def _mode(self): return "spatial" if self.assay() == "spatial" else "fastq" if self.fq() else "processed"

    def _set_mode(self, assay, fastq):
        for b in self.assay_g.buttons(): b.setChecked(b.property("val") == assay)
        for b in self.start_g.buttons(): b.setChecked(b.property("val") == ("fastq" if fastq and assay != "spatial" else "processed"))
        self.refresh_mode()

    def _swap_data(self, had, old, title=None):
        """Ask for a folder in place of the current ones; cancelling keeps what was there."""
        ds = self.ask_folders(title)
        if ds:
            if had and self.run_state != "running": self._clear_run()      # the last run belongs to the data that was replaced; its files stay
            self.load_template(); return self.add_folders(ds)
        if had: self._set_mode(*old[:2]); self._chosen = old[2]; self.load_template() if self.folders != had else None; [self._add_quiet(d) for d in had if d not in self.folders]
        self._sync_cards()

    def _add_quiet(self, d):
        try: self.scan_into(d, True)
        except Exception as e: self.in_note.setText(str(e))

    def change_data(self): self._swap_data(list(self.folders), (self.assay(), self.fq(), self._chosen))
    def _set_assay(self, a): self._set_mode(a, self.fq()); self._chosen = True; self._sync_cards(); self._rescan()

    def _rescan(self):
        """The kind of data changed: read the same folders again the new way."""
        had = getattr(self, "_last_folders", []) if not self.folders else []
        for d in had: self._add_quiet_as_is(d)

    def _add_quiet_as_is(self, d):
        self._no_guess = True
        try: self._add_quiet(d)
        finally: self._no_guess = False

    def _sync_cards(self):
        m = self._mode()
        for k, c in self.cards.items(): c.setChecked(self._chosen and k == m); c.setToolTip("Click to open another folder in place of this one" if self.folders and c.isChecked() else ""); c.update()
        self.exp_combo.set(self.assay())
        self.drop_lbl.sub = "or click to choose " + {"fastq": "the folder with your FASTQ files", "processed": "the folder with your results", "spatial": "the output folder"}[m] if self._chosen else "or click to choose a folder"

    def load_demo(self):
        from .. import demo
        try: d = demo.unpack()
        except Exception as e: return QMessageBox.warning(self, "Demo data", f"The demo data could not be written.\n\n{e}")
        self._chosen = True; self._set_mode("singlecell", False); self.load_template(); self.scan_into(str(d), False); info = {n: (c, b, r) for n, c, b, r in demo.SAMPLES}
        for r in self.model.rows:
            if r.get("sample_id") in info:
                for k, val in zip(("condition", "batch", "replicate"), info[r["sample_id"]]): r[k] = val
                r["tissue"] = "PBMC"
        self.model.set_data(self.model.cols, self.model.rows)
        if self.name.text() in ("", "project"): self.name.setText("demo_pbmc")
        self.set_ref("human"); self.go("data"); self.status.showMessage(demo.SOURCE, 9000)

    def _toggle_tree(self, on=None):
        """Show or hide the list of samples: open unless the person closed it (remembered)."""
        if on is None: on = self.tree_box.isHidden(); self.settings.setValue("samples_open", "true" if on else "false")
        self.tree_box.setVisible(on); self.pick_btn.setText("Hide samples" if on else "Show samples")
        if on: QTimer.singleShot(0, self._sample_tree_fit); QTimer.singleShot(0, lambda: self._sample_col_fit(saved=True))

    def _tree_sorted(self, j): self._tree_sort = (j, self._tree_sort == (j, False)); self.render_data()

    def _samples_note(self):
        """The text above the sample table: which columns must be filled in."""
        m = self.model; need = [m.headerData(i, Qt.Horizontal) for i in range(len(m.cols)) if m.headerData(i, Qt.Horizontal, Qt.UserRole)]
        self.samples_sub.setText("Double-click a cell to change it. The colors follow the condition." + (f"<br><b style='color:{T.C['accent']}'>*</b> Required: {', '.join(need[:-1])}{' and ' if len(need) > 1 else ''}{need[-1]}, filled in from your files. All other columns are optional." if need else ""))

    def _hd_picked(self, a, b):
        """A click in one of the two places (Data, More options): the other one follows."""
        b.set(a.keys(), quiet=True); self._hd_want = a.keys(); self._hd_note(); self._preview_soon()

    def _hd_note(self): n = len(self.hd_data.keys()); self.hd_note.setText(f"{n} sets of files, one for each" if n > 1 else "Shown: what all samples have" if getattr(self, "_hd_less", False) else "No cell segmentation in these files" if self.hd_have and "cells" not in self.hd_have else ""); self.hd_note.setToolTip("Space Ranger 4 and later finds the cells and saves them in the folder segmented_outputs. Files from older versions have bins only.")

    def _hd_items(self):
        """Offers what is really in the chosen Visium HD or Stereo-seq folders: cells and every bin size."""
        sets = []
        if self.source.currentData() in ("spaceranger", "stereoseq") and any(r.get("path") for r in self.model.rows):
            from ..io.spatial import hd_choices
            from ..io.stereoseq import default as stereo_default
            for r in self.model.rows:
                try: sets.append(set(hd_choices(str(Path(r["path"]).expanduser()))) if r.get("path") else set())
                except OSError: pass
        sets = [s for s in sets if s]; every = set.union(*sets) if sets else set(); have = (set.intersection(*sets) if sets else set()) or every; self._hd_less = have != every      # one run makes the same kind for all samples
        self.hd_have = sorted((x for x in have if x != "cells"), key=int); self.hd_have = ["cells"] * ("cells" in have) + self.hd_have; items = [(hd_label(x), x) for x in self.hd_have]
        if have and items != self.hd_data.items():
            want = [x for x in self._hd_want if x in have] or (["8"] if "8" in have else [stereo_default(have)] if self.source.currentData() == "stereoseq" else self.hd_have[-1:])
            for w in (self.hd_bin, self.hd_data): w.set_items(items); w.set(want, quiet=True)
        self.r_hd.lbl.setText("Stereo-seq" if self.source.currentData() == "stereoseq" else "Visium HD"); self._hd_note(); self.opt_rows and self.qform.show_row(self.opt_rows["hd"], bool(have))
        self.r_hd.setVisible(bool(have))

    def render_data(self):
        if not hasattr(self, "vdj_tree"): return
        self._rendering = True
        try:
            has = bool(self.folders); live = {skey(r) for r in self.model.rows}; n = len(self.scanned); on = sum(1 for r in self.scanned if skey(r) in live)
            if has: self._last_folders = list(self.folders); self._chosen = True
            self._sync_cards(); self.drop_lbl.setVisible(not has); self.found.setVisible(has); self.in_note.setVisible(bool(self.in_note.text()))
            many = len(self.folders) > 1; self.r_folder.val.set(f"{len(self.folders)} folders" if many else short_path(self.folders[0]) if has else ""); self.r_folder.val.setToolTip("\n".join(self.folders)); self.folder_list.setVisible(many); self.folder_list.clear()
            for f in self.folders if many else ():
                ss = [r for r in self.scanned if self.src_of.get(skey(r)) == f]; k = sum(1 for r in ss if skey(r) in live); it = QListWidgetItem(f"{short_path(f)}    " + (f"{k} of {len(ss)} samples" if ss else "BCR or TCR")); it.setData(Qt.UserRole, f); it.setToolTip(f)
                if ss: it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Unchecked if k == 0 else (Qt.Checked if k == len(ss) else Qt.PartiallyChecked))
                self.folder_list.addItem(it)
            if many: self.folder_list.setFixedHeight(min(6, len(self.folders)) * (self.folder_list.sizeHintForRow(0) + 2) + 6)
            src = self.source.currentData() or ""; what = "FASTQ files" if self.fq() else {"parse": "Parse output", "counts": "counts table", **({"cellranger": "Cell Ranger ARC output, RNA and ATAC together"} if self.has_atac() else {})}.get(src, f"{TOOL_NAME.get(src, src)} output")
            self.r_cont.val.set((f"{on} of {n} samples" if on != n else f"{n} sample{'s' if n != 1 else ''}") + f", {what}" if n else "BCR and TCR, without gene expression"); self.pick_btn.setVisible(n > 0)
            self._hd_items(); self.sample_tree.clear(); pc = next((c for c in ("path", "fastq_dir", "fastq_1") if c in self.model.cols), None)
            order = self._tree_sort; hd = self.sample_tree.header(); hd.setSortIndicatorShown(bool(order)); shown = self.scanned
            if order: hd.setSortIndicator(order[0], Qt.DescendingOrder if order[1] else Qt.AscendingOrder); shown = sort_rows(sort_rows(shown, lambda r: r.get("sample_id")), [lambda r: r.get("sample_id"), lambda r: self.type_of.get(skey(r)), lambda r: r.get(pc) if pc else ""][order[0]], order[1])
            for r in shown:
                val = str(r.get(pc, "")) if pc else ""; parts = Path(val).parts; it = QTreeWidgetItem([str(r.get("sample_id") or "(no name)"), self.type_of.get(skey(r)) or "", ("…/" if len(parts) > 5 else "") + "/".join(parts[-5:]).replace("//", "/")]); it.setToolTip(2, val)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(0, Qt.Checked if skey(r) in live else Qt.Unchecked); it.setData(0, Qt.UserRole, r)
                for c in (1, 2): it.setForeground(c, T.col("muted"))
                self.sample_tree.addTopLevelItem(it)
            self._toggle_tree(n > 0 and str(self.settings.value("samples_open", "true")).lower() != "false")
            self._sample_col_fit(saved=True); QTimer.singleShot(0, self._sample_tree_fit); QTimer.singleShot(400 if n else 0, self._chem_maybe_detect)
            alone = self.vdj_alone(); self.r_tool.setVisible(not alone); self.r_species.val.setVisible(not alone); self.r_species.setVisible(self.needs_genome())
            self.vdj_box.setVisible(bool(self.vdj)); self.vdj_tree.clear()
            if self.vdj:
                own = self.vdj_alone(); ticked = {self.gex_key(r) for r in self.model.rows}; samp = [] if own else [r for r in self.scanned if self.gex_key(r) in ticked]; k = sum(map(self.vdj_used, self.vdj)); nf = sum(1 for v in self.vdj if v.get("fastq")); self.vdj_box.val.set(f"{len(self.vdj)} librar{'ies' if len(self.vdj) > 1 else 'y'} found, {k} " + ("used on their own" if own and k > 1 else "used on its own" if own else "attached") + (", assembled with TRUST4" if nf else ""))
                for v in self.vdj:
                    it = QTreeWidgetItem([v["name"], v["chain"], ""]); it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(0, Qt.Checked if self.vdj_used(v) else Qt.Unchecked); it.setData(0, Qt.UserRole, v); it.setForeground(1, T.col("muted")); self.vdj_tree.addTopLevelItem(it)
                    cb = QComboBox()
                    if own: [cb.addItem(x, x) for x in dict.fromkeys(x["own"] for x in self.vdj)]
                    else: cb.addItem("(choose sample)", "")
                    for r in samp: cb.addItem(str(r.get("sample_id")), self.gex_key(r))
                    cb.setCurrentIndex(max(0, cb.findData(v["own"] if own else v["target"]))); cb.currentIndexChanged.connect(lambda _i, v=v, cb=cb: self._vdj_pick(v, cb.currentData())); self.vdj_tree.setItemWidget(it, 2, cb)
                self.vdj_tree.setColumnWidth(2, u(220)); self.vdj_tree.header().setStretchLastSection(False); self.vdj_tree.setFixedHeight(self.vdj_tree.header().sizeHint().height() + min(6, len(self.vdj)) * u(42) + 6)
        finally: self._rendering = False
        self.update_nav(); self._preview_soon()

    # ---- species
    def _species_fill(self):
        if not hasattr(self, "species") or not self.refs: return
        cb = self.species; cb.clear(); base = lambda r: re.sub(r"\s*\(.*", "", r["label"]) or r["name"]
        for r in self.refs: cb.addItem(base(r) if not r.get("combined") else " + ".join(r.get("parts") or [r["name"]]), r["name"]); cb.setItemData(cb.count() - 1, r["label"], Qt.ToolTipRole)
        if len(self.pick) > 1 and not self.combo_of(self.pick): cb.addItem(" + ".join(self.pick), "__mix__")
        cb.set("__mix__" if len(self.pick) > 1 and not self.combo_of(self.pick) else self.reference())
        miss = [n for n in self.pick if not next((r for r in self.refs if r["name"] == n), {}).get("ready")]; mix = len(self.pick) > 1 and not self.combo_of(self.pick)
        busy = any(t.startswith("Download ") and t[9:] in self.pick for t in self.tasks); txt = "Downloading the genome" if busy else (("Genome needed for counting, not downloaded yet" if self.fq() else "Not downloaded. Only needed for extra gene annotation") if miss else "The two genomes still need to be combined: see Genomes" if mix else "")
        self.r_species.val.set(txt); self.r_species.val.setObjectName("warn" if self.fq() and (miss or mix) and not busy else "muted"); self.r_species.val.style().unpolish(self.r_species.val); self.r_species.val.style().polish(self.r_species.val); self.sp_get.setVisible(bool(miss) and not busy); self.r_species.setVisible(self.needs_genome())

    def _species_picked(self, k):
        if k != "__mix__": self.set_ref(k)
        self._species_fill()

    def _species_get(self):
        for n in [n for n in self.pick if not next((r for r in self.refs if r["name"] == n), {}).get("ready")]: self.fetch_ref(n)
        self._species_fill()

    def _wl_folder(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "Folder with the 10x barcode lists", self.whitelist_dir.text() or start_dir())
        if d: self.whitelist_dir.setText(d)

    # ------------------------------------------------------------ genomes
    def _page_genomes(self):
        p = self.step_page("Genomes", "Only FASTQ files need a genome, to align and count the reads. For finished results a downloaded genome adds gene types and chromosomes by itself.", "data", "samples", None, "refs"); v = p.body
        self.ref_card = QWidget(); b = QVBoxLayout(self.ref_card); b.setContentsMargins(0, 0, 0, 0); b.setSpacing(u(12))
        uh = QHBoxLayout(); uh.addWidget(dim("Using", wrap=False, k=1.0)); self.ref_using = h2("–"); uh.addWidget(self.ref_using); uh.addSpacing(u(14)); self.ref_hint = QLabel(""); self.ref_hint.setWordWrap(True); uh.addWidget(self.ref_hint, 1); self.mix_btn = button("Build combined genome", self.build_mix, "primary"); uh.addWidget(self.mix_btn); b.addLayout(uh)
        self.ref_tree = QTreeWidget(); self.ref_tree.setHeaderLabels(["Use", "Genome", "Release", "Status", "", "Indexes"]); self.ref_tree.setRootIsDecorated(False); self.ref_tree.header().setSectionResizeMode(1, QHeaderView.Stretch); self.ref_tree.itemChanged.connect(self._ref_toggled); b.addWidget(self.ref_tree)
        b.addWidget(dim("Tick two or more if one sample has cells from several species (xenograft, barnyard). Download gets the genome from Ensembl or GENCODE; Upload files installs it from a FASTA and GTF you already have."))
        gh = QHBoxLayout(); gh.setSpacing(u(10)); gh.addWidget(dim("Kept in", wrap=False, k=1.0)); self.ref_dir_lbl = Elide(mode=Qt.ElideMiddle); gh.addWidget(self.ref_dir_lbl, 1); self.ref_dir_reset = button("Use default", lambda: self.change_ref_dir(reset=True)); gh.addWidget(self.ref_dir_reset); gh.addWidget(button("Change", self.change_ref_dir)); gh.addWidget(button("Open", lambda: reveal(R.ref_root(), folder=True))); b.addLayout(gh); self._show_ref_dir()
        self.idx_tool = QComboBox(self.ref_card); self.idx_tool.addItems(["star", "kb", "simpleaf", "salmon", "kallisto", "hisat2"]); self.idx_tool.hide(); self.idx_title = scaled(QLabel(""), 1.06, True); self.idx_title.setTextFormat(Qt.RichText); b.addSpacing(u(8)); b.addWidget(self.idx_title)
        self.idx_table = QTreeWidget(); self.idx_table.setRootIsDecorated(False); self.idx_table.setHeaderLabels(["Index", "Used for", "Status", "Human genome: time, memory", ""]); self.idx_table.setSelectionMode(QAbstractItemView.NoSelection); self.idx_table.setFocusPolicy(Qt.NoFocus); b.addWidget(self.idx_table)
        self.ref_tree.currentItemChanged.connect(lambda *_: self.refresh_idx_table()); self.idx_tool.currentTextChanged.connect(lambda *_: self.refresh_idx_table()); self.idx_help = dim(""); self.idx_help.setTextFormat(Qt.RichText); b.addWidget(self.idx_help); self.idx_tool.currentTextChanged.connect(lambda *_: self._idx_explain()); self._idx_explain()
        own = self.own_fold = Fold("Add your own genome", "A FASTA and its GTF", open=str(self.settings.value("own_genome_open", "true")).lower() != "false"); own.opened.connect(lambda on: self.settings.setValue("own_genome_open", "true" if on else "false")); own.v.addWidget(dim(H.CARDS["own_genome"] + " Files may be .gz; chromosome names must match between the two files.")); fw = QWidget(); fw.setMaximumWidth(u(760)); fl = Form(fw)
        self.cr_name = QLineEdit(); self.cr_name.setPlaceholderText("e.g. pig_custom"); fl.add("Name", self.cr_name); self.cr_species = QLineEdit("other"); fl.add("Species", self.cr_species); w, self.cr_fasta = path_row(".fa or .fa.gz", False, self, "Genome FASTA"); fl.add("Genome FASTA", w); w, self.cr_gtf = path_row(".gtf or .gtf.gz", False, self, "Annotation GTF"); fl.add("Annotation GTF", w)
        own.v.addWidget(fw); h = QHBoxLayout(); h.addWidget(button("Add genome", self.add_ref)); h.addStretch(1); own.v.addLayout(h); b.addWidget(own); v.addWidget(self.ref_card); v.addStretch(1); return p

    # ------------------------------------------------------------ 2: samples
    def _page_samples(self):
        p = self.step_page("Your samples", "Double-click a cell to change it. The colors follow the condition.", "data", "options", None, "samples", scroll=False); v = p.body; p.sub.setTextFormat(Qt.RichText); self.samples_sub = p.sub; self.model.modelReset.connect(self._samples_note); T.BUS.changed.connect(self._samples_note); self._samples_note()
        self.sheet = SheetView(self.model); v.addWidget(self.sheet, 1)
        tb = QWidget(); th = QHBoxLayout(tb); th.setContentsMargins(0, 0, 0, 0); th.setSpacing(u(10)); m = button("More", None, "menu"); mn = QMenu(m); m.setMenu(mn); self.no_tools.append(tb)          # only while the tool row is hidden
        for lbl, fn in (("Undo", lambda: self.sheet_hist.undo()), ("Redo", lambda: self.sheet_hist.redo()), ("Add an empty row", lambda: self.model.add_row()), ("Delete selected rows", self.sheet.delete_selected_rows), ("Delete selected columns", self.sheet.delete_selected_columns), ("Fill down", self.sheet.fill_down)): mn.addAction(lbl, fn)
        mn.addSeparator(); ex = mn.addMenu("Export table")
        for e, lbl in (("csv", "CSV"), ("tsv", "TSV"), ("xlsx", "Excel (.xlsx)")): ex.addAction(lbl, lambda e=e: self.export_sheet(e))
        mn.addSeparator(); mn.addAction("Start over…", self.start_over)
        for b in (button("Add data", lambda: self.choose_data(True), tip="Choose more folders"), button("Add column", self.sheet.add_column, tip="For example donor, age or treatment"), button("Import table", self.import_sheet, tip="CSV, TSV or Excel"), m): th.addWidget(b)
        th.addStretch(1); v.addWidget(tb)
        self.problems = QListWidget(); self.problems.setMaximumHeight(u(120)); self.problems.setVisible(False); self.problems.itemDoubleClicked.connect(self._jump_problem); v.addWidget(self.problems)
        ch = QHBoxLayout(); self.chk_ic = QLabel(); self.chk = dim("", k=1.0); ch.addWidget(self.chk_ic); ch.addWidget(self.chk, 1); ch.addWidget(dim("Paste from Excel with " + ("⌘V" if MAC else "Ctrl+V") + ", right-click for more", wrap=False)); v.addLayout(ch); return p

    def _setup_tools(self):
        """The tool row of the setup steps; the Samples step adds the tools for its table."""
        def settings(): return [Tool("reset", "Start over", "Clear the data, the sample table and the options for a new project. Your files stay", self.start_over), Tool("open", "Open settings", "Open the settings of an earlier run (job.json)", self.open_job), Tool("save", "Save settings", "Save these settings to a file", self.save_job)]
        def add(): return Tool("folder_add", "Add data", "Choose more folders", lambda: self.choose_data(True))
        self.toolbar.add("setup", [[add(), Tool("table", "Import table", "Use your own sample table (CSV, TSV or Excel)", self.import_sheet)], None, settings()])
        def state(): return (self.kind, tuple(self.folders), list(self.model.cols), [dict(r) for r in self.model.rows])
        self.sheet_hist = History(state, lambda s: self.model.set_data(s[2], s[3])); ub = UndoButtons(self.sheet_hist)
        def changed():          # other folders or another kind of data: a new table, so nothing to undo
            n = self.sheet_hist.now; self.sheet_hist.reset() if n is None or n[:2] != (self.kind, tuple(self.folders)) else self.sheet_hist.soon()
        self.model.changed.connect(changed); self._undo_sheet = ub; ex = QMenu(self)
        for e, lbl in (("csv", "CSV"), ("tsv", "TSV"), ("xlsx", "Excel (.xlsx)")): ex.addAction(lbl, lambda e=e: self.export_sheet(e))
        self.toolbar.add("samples", [[add(), Tool("column", "Add column", "For example donor, age or treatment", self.sheet.add_column), Tool("table", "Import table", "CSV, TSV or Excel", self.import_sheet)], ub.pair(),
                                     [Tool("fill", tip="Fill down: copy the first selected cell to the cells under it", fn=self.sheet.fill_down), Tool("row_add", tip="Add an empty row", fn=lambda: self.model.add_row()), Tool("row_del", tip="Delete the selected rows", fn=self.sheet.delete_selected_rows), Tool("bin_col", tip="Delete the selected columns", fn=self.sheet.delete_selected_columns)],
                                     [Tool("share", "Export", "Save this table", menu=ex)], None, settings()])

    def _samples_check(self):
        n = self.model.rowCount(); k = len(self.model.colors); err = sum(x["level"] == "error" for x in self.issues); w = len(self.issues) - err
        a = f"{n} sample{'s' if n != 1 else ''}" + (f" in {k} condition{'s' if k != 1 else ''}" if k else "") + "."
        t = " No problems found." if not self.issues else " " + " and ".join(x for x in (f"{err} to fix" if err else "", f"{w} to check" if w else "") if x) + ". Double-click a line above to go to its cell."
        self.chk.setText(("Choose your data first, or type your samples here." if not self.folders and err else a + t)); self.chk_ic.setPixmap(T.pixmap("cross" if err else "check", T.C["warn"] if self.issues else T.C["text"], u(18), 2))

    # ------------------------------------------------------------ 3: options
    def _page_options(self):
        p = self.step_page("Options", "These already fit your data. The preview changes as you switch things.", "samples", "run", None, "options"); v = p.body
        L, Rw = QWidget(), QWidget(); lv, rv = QVBoxLayout(L), QVBoxLayout(Rw); [x.setContentsMargins(0, 0, 0, 0) for x in (lv, rv)]; [x.setSpacing(0) for x in (lv, rv)]; self.opt_rows = {}
        lv.addWidget(h2("What goes in")); lv.addSpacing(u(12)); lv.addWidget(hline()); O = H.OPTIONS
        self.alone_lbl = dim("BCR and TCR without gene expression. There are no genes, so there is no Seurat file and there are no gene options. You always get the three files on the right.", k=1.0); self.alone_lbl.setContentsMargins(0, u(12), 0, u(4)); lv.addWidget(self.alone_lbl); self.alone_lbl.hide()

        def sw(attr, title, sub, tip, on=True, key=None):
            s = Switch(); s.setChecked(on); setattr(self, attr, s); r = OptionRow(title, sub, s, O.get(tip, tip)); lv.addWidget(r); setattr(self, attr + "_row", r); s.toggled.connect(lambda *_: self._preview_soon())
            if key: self.opt_rows[key] = r
            return s
        sw("f_h5ad", "AnnData file", "For Python, .h5ad", "formats"); sw("f_rds", "Seurat file", "For R, .rds", "formats"); sw("f_zarr", "SpatialData file", "For spatial analysis, .zarr", "zarr", False); sw("annotate_genes", "Gene annotation", "Gene type and chromosome", "annotate_genes"); sw("normalize", "Normalized layers", "Ready for plots, in the Seurat file", "normalize"); sw("split_layers", "Split by sample", "For Seurat 5 integration", "split_layers")
        sw("include_unspliced", "Spliced and unspliced", "Only from FASTQ files", "include_unspliced"); sw("fastqc", "Quality reports", "FastQC and MultiQC on your FASTQ files", "fastqc", key="fq"); sw("save_figures", "Save default figures", "After the run, without gene maps and panel figures", "save_figures")
        lv.addSpacing(u(16)); sf = QWidget(); fl = Form(sf); lv.addWidget(sf); self.name = QLineEdit("project"); self.name.setToolTip(O["project_name"]); fl.add("Project name", self.name)
        self.outdir = QLineEdit(str(Path.home() / "ursodata_out")); self.outdir.setParent(p); self.outdir.hide(); self.out_btn = button("", self._pick_out, tip=O["outdir"]); self.out_btn.setIcon(T.icon("folder")); ow = QWidget(); oh = QHBoxLayout(ow); oh.setContentsMargins(0, 0, 0, 0); self.out_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); oh.addWidget(self.out_btn, 1); oh.addWidget(button("Open", lambda: reveal(self.outdir.text(), folder=True))); fl.add("Save in", ow)
        self.outdir.textChanged.connect(self._show_out); self._show_out()
        from .. import sysinfo; si = sysinfo.summary(); self.threads = QSpinBox(); self.threads.setRange(1, 256); self.threads.setValue(si["threads"]); self.mem = QSpinBox(); self.mem.setRange(4, 2048); self.mem.setValue(si["mem"]); self.mem.setSuffix(" GB"); self.cpu_btn = button("", None, "menu"); mn = QMenu(self.cpu_btn); self.cpu_btn.setMenu(mn)
        cw = QWidget(); cw.setMinimumWidth(u(330)); cv = QVBoxLayout(cw); cv.setContentsMargins(u(14), u(12), u(14), u(12)); cf = QWidget(); cl = Form(cf); cl.add("Threads", StepField(self.threads)); cl.add("Memory", StepField(self.mem)); cv.addWidget(cf); cv.addWidget(dim(f"This computer has {si['cores']} CPU cores and {si['mem_gb'] or '?'} GB of memory. STAR needs about 32 GB for a human genome."))
        cv.addWidget(button("Use the recommended values", lambda: (self.threads.setValue(si["threads"]), self.mem.setValue(si["mem"])))); act = QWidgetAction(mn); act.setDefaultWidget(cw); mn.addAction(act); fl.add("Computer use", self.cpu_btn)
        for s in (self.threads, self.mem): s.valueChanged.connect(self._cpu_text)
        self._cpu_text(); lv.addSpacing(u(16)); self.more = Fold("More options", ""); lv.addWidget(self.more); mw = QWidget(); fm = Form(mw, gap=10); self.more.v.addWidget(mw); self.qform = fm
        self.file_name = QLineEdit(); self.file_name.setPlaceholderText("same as the project name"); self.file_name.setToolTip(O["file_name"]); fm.add("File name", self.file_name)

        def opt(key, label, w, hint, items=()):
            for x in items: w.addItem(*x) if isinstance(x, tuple) else w.addItem(x)
            box = StepField(w) if isinstance(w, QSpinBox) else w; w.setToolTip(O[hint]); fm.add(label, box, O[hint]); self.opt_rows[key] = box; return w

        def tick(key, label, hint, on):      # a switch at the right end of its line
            s = Switch(); s.setChecked(on); w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.addStretch(1); h.addWidget(s); s.setAccessibleName(label); fm.add(label, w, O[hint]); self.opt_rows[key] = w; return s
        self.kb_workflow = opt("kb", "Kallisto workflow", Combo(), "kb_workflow", ["nac", "lamanno", "standard"]); self.kb_filter = tick("kbf", "Remove empty droplets", "kb_filter", True)
        self.alevin_resolution = opt("af1", "Alevin-fry resolution", Combo(), "alevin_resolution", ["cr-like", "cr-like-em", "parsimony", "trivial"]); self.alevin_cells = opt("af2", "Alevin-fry cell calling", Combo(), "alevin_cells", ["unfiltered-pl", "knee", "expect-cells", "forced-cells"]); self.alevin_cells.currentIndexChanged.connect(lambda *_: self._wl_refresh())
        self.star_bam = tick("star1", "Write a sorted BAM", "star_bam", False); sb = QSpinBox(); sb.setRange(0, 1_000_000); sb.setSpecialValueText("automatic"); self.expect_cells = opt("exp", "Expected cells", sb, "expect_cells")
        self.matrix = opt("matrix", "Matrix to load", Combo(), "matrix", [("Filtered: cells only", "filtered"), ("Raw: all barcodes", "raw")]); self.hd_bin = opt("hd", "Cells or bins", Chips(), "hd_bin"); self.bulk_strand = opt("strand", "Strandedness", Combo(), "bulk_strand", ["unstranded", "forward", "reverse"])
        self.gn_sym = QCheckBox("Gene symbol"); self.gn_sym.setChecked(True); fm.add("Gene names", self.gn_sym); self.gn_ens = QCheckBox("Ensembl ID"); self.gn_ens.setChecked(True); fm.add("", self.gn_ens); self.gn_ens.toggled.connect(lambda *_: self._preview_soon()); self.gn_oth = QCheckBox("Other IDs"); self.gene_attr = QLineEdit(); self.gene_attr.setPlaceholderText("e.g. entrez_id, gene_type"); g2 = QWidget(); gh = QHBoxLayout(g2); gh.setContentsMargins(0, 0, 0, 0); gh.addWidget(self.gn_oth); gh.addWidget(self.gene_attr, 1); fm.add("", g2)
        self.gene_rows = Combo(); fm.add("Row names", self.gene_rows, O["gene_names"])
        for x in (self.gn_sym, self.gn_ens, self.gn_oth): x.toggled.connect(lambda *_: self._gene_opts())
        self.gene_attr.editingFinished.connect(self._gene_opts); self._gene_opts(); w, self.celltype_reference = path_row(".h5ad, optional", False, self); fm.add("Cell type reference", w, O["celltype_reference"]); self.celltype_label_key = QLineEdit("cell_type"); fm.add("Label column", self.celltype_label_key, O["celltype_label_key"])
        w, self.celltype_markers = path_row(".json, optional", False, self); fm.add("Marker genes", w, O["celltype_markers"]); w, self.cell_metadata = path_row(".csv or .tsv, optional", False, self); fm.add("Cell table", w, O["cell_metadata"]); lv.addStretch(1)
        self.f_rds.toggled.connect(lambda *_: self._seurat_opts()); self._seurat_opts()
        # right: the object
        rv.addWidget(h2("What comes out")); rv.addSpacing(u(2)); self.pv_sub = dim("", k=1.0); rv.addWidget(self.pv_sub); rv.addSpacing(u(16)); self.matrix_pv = MatrixPreview(); rv.addWidget(self.matrix_pv); rv.addSpacing(u(12)); rv.addWidget(hline()); of = QWidget(); ol = QGridLayout(of); ol.setContentsMargins(0, 0, 0, 0); ol.setHorizontalSpacing(u(16)); ol.setVerticalSpacing(u(12)); ol.setColumnStretch(1, 1); self.pv_txt = {}
        for i, (k, lbl) in enumerate((("cell", "Each cell"), ("gene", "Each gene"), ("files", "Files"))): a, b = dim(lbl, wrap=False, k=1.0), QLabel(); b.setWordWrap(True); b.setTextInteractionFlags(Qt.TextSelectableByMouse); ol.addWidget(a, i, 0, Qt.AlignTop); ol.addWidget(b, i, 1); self.pv_txt[k] = b
        rv.addSpacing(u(12)); rv.addWidget(of); rv.addStretch(1); v.addWidget(Columns(L, Rw)); v.addStretch(1)
        for a, b in ((self.hd_bin, self.hd_data), (self.hd_data, self.hd_bin)): a.changed.connect(lambda a=a, b=b: self._hd_picked(a, b))
        self.name_data.setText(self.name.text())                       # one project name in three places: Data, Options and the top of the window
        for a, b in ((self.name, self.name_data), (self.name_data, self.name)): a.textChanged.connect(lambda t, b=b: b.setText(t) if b.text() != t else None)
        self.name.textChanged.connect(lambda *_: self.update_nav())
        for x in (self.name, self.file_name): x.textChanged.connect(lambda *_: self._preview_soon())
        self.peeker = Peeker(); self.peeker.ready.connect(self._peeked); self._peek_key, self._peek = None, dict(samples={}, sets=[]); self.pv_timer = QTimer(self, singleShot=True, interval=150); self.pv_timer.timeout.connect(self._preview); return p

    def _seurat_opts(self):
        on = self.f_rds.isChecked()
        for x in (self.split_layers, self.normalize): x.setEnabled(on); x.setToolTip("" if on else "Only for the Seurat file: switch that on to use it.")

    def _show_out(self, *_): self.out_btn.setText(self.out_btn.fontMetrics().elidedText(home_path(self.outdir.text()), Qt.ElideMiddle, u(230))); self.out_btn.setToolTip(self.outdir.text())

    def _pick_out(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "Folder for the results", self.outdir.text() if Path(self.outdir.text()).is_dir() else start_dir())
        if d: self.outdir.setText(d)

    def _cpu_text(self, *_): self.cpu_btn.setText(f"{self.threads.value()} threads, {self.mem.value()} GB")

    def base_name(self):
        """Name of the output files, as build.py makes it."""
        cl = lambda t: re.sub(r"[^A-Za-z0-9_.-]", "_", t); return re.sub(r"\.(rds|h5ad|zarr)$", "", cl(self.file_name.text().strip()) or cl(self.name.text() or "project"), flags=re.I)

    def _preview_soon(self):
        if hasattr(self, "pv_timer"): self.pv_timer.start()

    def _preview(self):
        rows = [r for r in self.model.rows if str(r.get("sample_id") or "").strip()] if self.folders or any(r.get("path") for r in self.model.rows) else []; src = "" if self.fq() else self.source.currentData() or ""
        hd = (self.hd_data.keys() or [None])[0] if self.hd_have else None; key = (src, hd, tuple((r.get("sample_id"), r.get("path")) for r in rows))
        if key != self._peek_key:      # another set of samples: read a few cells of each in the background
            self._peek_key, self._peek = key, dict(samples={}, sets=[])
            if rows and src and self.assay() != "bulk":
                from ..peek import peek
                rs = [dict(r, hd_bin_um=hd) for r in rows]
                def work():
                    try: d = peek(rs[:200], src)
                    except Exception: d = dict(samples={}, sets=[])
                    try: self.peeker.ready.emit(key, d)
                    except RuntimeError: pass
                threading.Thread(target=work, daemon=True).start()
        alone = self.vdj_alone()
        for x in ("f_rds", "f_h5ad", "annotate_genes", "normalize", "split_layers", "include_unspliced"): getattr(self, x + "_row").setVisible(not alone)
        self.f_zarr_row.setVisible(self.assay() == "spatial")
        self.alone_lbl.setVisible(alone); self.more.setVisible(not alone); self.matrix_pv.setVisible(not alone)
        if alone:
            b = self.base_name(); skip = {"path", "fastq_dir", "fastq_prefix", "vdj_bcr", "vdj_tcr", "chemistry"}; cols = [c for c in self.model.cols if c not in skip and any(str(r.get(c) or "").strip() for r in self.model.rows)] or ["sample_id"]
            self.pv_sub.setText("One row per cell with a receptor, and one row per clone."); self.pv_txt["cell"].setText(", ".join(cols + ["clone", "clone size", "chains", "V and J genes", "CDR3 (protein and DNA)", "antibody class"])); self.pv_txt["gene"].setText("None"); self.pv_txt["files"].setText(f"{b}.h5ad, {b}_clones.csv, {b}_cells.csv" + (", figures" if self.save_figures.isChecked() else "")); return self.update_nav()
        cc = condition_colors(rows); d = self._peek["samples"]; self.matrix_pv.set([(str(r["sample_id"]), cc[str(r.get("condition") or "").strip()]) for r in rows] or [("sample 1", T.C["faint"]), ("sample 2", T.C["faint"])], {k: x["image"] for k, x in d.items()}, self._peek["sets"])
        if d and len(d) == len(rows): im = next(iter(d.values())); more = len(self.hd_data.keys()) > 1 and self.hd_have; self.pv_sub.setText((hd_label(hd) + ": " if more and hd != "cells" else "") + f"{sum(x['cells'] for x in d.values()):,} {'cells' if hd in (None, 'cells') else 'bins'} and {im['genes']:,} genes. Preview: {im['image'].shape[0]} cells per sample, {im['image'].shape[1]} genes.")
        else: self.pv_sub.setText("One row per sample, one column per gene." if self.assay() == "bulk" else "One row per cell, one column per gene, sample by sample." + (" Counted from your FASTQ files." if self.fq() else ""))
        skip = {"path", "fastq_dir", "fastq_1", "fastq_2", "fastq_prefix", "vdj_bcr", "vdj_tcr", "hd_bin_um"}; cols = [c for c in self.model.cols if c not in skip and any(str(r.get(c) or "").strip() for r in rows)] or ["sample_id"]
        for c, x in (("vdj_bcr", "bcr_*"), ("vdj_tcr", "tcr_*")): cols += [x] if any(str(r.get(c) or "").strip() for r in rows) else []
        if self.assay() != "bulk": cols += ["nCount_RNA", "nFeature_RNA", "percent.mt"]
        if self.has_atac(): cols += ["nCount_ATAC", "nFeature_ATAC", "percent.in_peaks", "percent.TSS"]; self.pv_sub.setText(self.pv_sub.text() + " The ATAC peaks of the same cells go into the same files.")
        g = ["gene_name"] + (["gene_ids"] if self.gn_ens.isChecked() else []) + (["gene_biotype", "chrom"] if self.annotate_genes.isChecked() else []) + ["mt", "ribo"]; self.pv_txt["cell"].setText(", ".join(cols)); self.pv_txt["gene"].setText(", ".join(g))
        bs = self.base_names(); self.pv_txt["files"].setText(", ".join([f"{b}.{x}" for b in bs for x in self.formats()] + (["figures"] if self.save_figures.isChecked() and self.formats() else [])) or "None: switch on a file on the left"); self.update_nav()

    def _peeked(self, key, d):
        if key == self._peek_key: self._peek = d; self._preview()

    # ------------------------------------------------------------ 4: run
    def _page_run(self):
        p = self.step_page("Ready to run", "", None, None); v = p.body; self.run_page = p; self.run_map = RunMap(); self.run_map.clicked.connect(self._map_click); self.run_map.tip = self._map_tip; v.addSpacing(u(6)); v.addWidget(self.run_map)
        self.run_big = button("Run", self._run_clicked, "big"); v.addSpacing(u(6)); v.addWidget(self.run_big); v.addSpacing(u(6))      # as wide as the page, does the same as Run at the top
        self.res = QLabel(""); self.res.setWordWrap(True); self.res.setTextFormat(Qt.RichText); self.res.setOpenExternalLinks(False); self.res.linkActivated.connect(lambda x: self.go(x[3:]) if x.startswith("go:") else self._open_link(x)); v.addWidget(self.res); self.res.hide(); self.done_box = Finished(lambda t: self.status.showMessage(t, 3000)); v.addWidget(self.done_box)
        lh = QHBoxLayout(); lh.addWidget(h2("Log")); lh.addStretch(1); lh.addWidget(button("Copy", self._copy_log, "link")); v.addSpacing(u(8)); v.addLayout(lh); self.out = QPlainTextEdit(readOnly=True); self.out.setObjectName("log"); self.out.setMaximumBlockCount(20000); self.out.setMinimumHeight(u(260)); self.out.setPlaceholderText("The log of the run appears here."); v.addWidget(self.out, 1); return p

    def base_names(self):
        """The names of the files: one, or one for each kind of Visium HD cells and bins."""
        v = self._hd_choice(); b = self.base_name(); return [f"{b}_{x if x == 'cells' else x + 'um'}" for x in hd_list(v)] if "," in str(v) else [b]

    def _copy_log(self):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(self.out.toPlainText()); self.status.showMessage("Log copied", 3000)

    STATIONS = {"Quantifying FASTQ": ("Count", "bars"), "Reading samples": ("Read", "read"), VDJ_STEP: ("BCR, TCR", "receptor"), "Annotating": ("Annotate", "dna"), "Genes and QC": ("Genes and QC", "dna"), "Writing": ("Build", "box")}
    TITLES = {"Quantifying FASTQ": "Counting reads", "Reading samples": "Reading samples", VDJ_STEP: "Assembling BCR and TCR", "Annotating": "Annotating genes", "Genes and QC": "Adding genes and QC", "Writing .h5ad": "Writing the AnnData file", "Writing .rds (Seurat)": "Writing the Seurat file", ZARR_STEP: "Writing the SpatialData file"}

    def _map_steps(self): return [k for k in self.STATIONS if self.STATIONS[k][0] in [x[0] for x in self.run_map.stations]]

    def _log_step(self, key):
        """The line of the log where a step starts, or None before it was reached."""
        b = self.out.document().begin()
        while b.isValid():
            if re.match(rf"\W*Step \d+/\d+: {key}", b.text()): return b
            b = b.next()

    def _map_file(self, i):
        """The finished file behind a card of the run map, or None."""
        r = self.job_rec; name = self.run_map.files[i][0]; parts = (r.result or {}).get("parts") if r is not None and self.run_state == "done" else None
        if parts: p = next((parts[i][f] for f in ("h5ad", "rds", "zarr") if parts[i].get(f)), None) if i < len(parts) else None; return p if p and Path(p).exists() else None
        p = (r.result or {}).get(re.search(r"(clones|cells)\.csv$|(\w+)$", name).group(0).split(".")[0]) if r is not None and self.run_state == "done" else None
        return p if p and Path(p).exists() else None

    def _map_tip(self, what, i):
        if what == "sample": return "Show in the sample table"
        if what == "file": return "Show the file in " + ("Finder" if MAC else "its folder") if self._map_file(i) else "Open Options: files, name and folder"
        k = self._map_steps()[i]; return "Show this step in the log" if self._log_step(k) else {"Annotating": "Open Options: gene annotation", "Genes and QC": "Open Options: gene annotation", "Writing": "Open Options: files and layers"}.get(k, "Open Data")

    def _map_click(self, what, i):
        """A click on the run map: a sample opens its row, a step its part of the log (before a run: its settings), a file its folder."""
        if what == "sample":
            self.go("samples"); name = self.run_map.samples[i][0] if i >= 0 else None; row = next((n for n, r in enumerate(self.model.rows) if str(r.get("sample_id")) == name), None)
            if row is not None: self.sheet.selectRow(row); self.sheet.scrollTo(self.model.index(row, 0)); self.sheet.setFocus()
        elif what == "file": p = self._map_file(i); reveal(p) if p else self.go("options")
        else:
            k = self._map_steps()[i]; b = self._log_step(k)
            if not b: return self.go("options" if k in ("Annotating", "Genes and QC", "Writing") else "data")
            c = QTextCursor(b); self.out.moveCursor(QTextCursor.End); self.out.setTextCursor(c); self.out.ensureCursorVisible(); c.select(QTextCursor.LineUnderCursor); self.out.setTextCursor(c); self.run_page.scroll.ensureWidgetVisible(self.out)

    def _vdj_step(self, rows):
        """Whether the run assembles BCR / TCR reads (looked up once for the same files)."""
        from ..pipelines.vdj import fastqs
        k = tuple(str(r.get(c) or "") for r in rows for c in ("vdj_bcr", "vdj_tcr"))
        if k != getattr(self, "_vdj_key", None): self._vdj_key, self._vdj_yes = k, self.assay() == "singlecell" and any(fastqs(x) for x in k if x)
        return self._vdj_yes

    def draw_run(self):
        """The map of the run, from its settings and how far it is."""
        r = self.job_rec; live = r is not None and self.run_state in ("running", "done", "failed", "stopped") and not r.job.dry_run; k, n, name, frac = self.run_prog if live else (0, 1, "", 0.0); fq = self.fq() if not live else r.job.source == "fastq"; rows = r.job.samples if live else self.model.rows if self.folders or self.sheet_filled() else []; cc = condition_colors(rows)
        fm = self.formats() if not live else r.job.formats; order = (["Quantifying FASTQ"] if fq else []) + ["Reading samples"] + ([VDJ_STEP] if self._vdj_step(rows) else []) + [genes_step("fastq" if fq else "")] + (["Writing .h5ad"] if "h5ad" in fm else []) + (["Writing .rds (Seurat)"] if "rds" in fm else []) + ([ZARR_STEP] if "zarr" in fm else []); own = bool(rows) and self.assay() == "singlecell" and all(M.vdj_only(x) for x in rows)
        if own: order = ([VDJ_STEP] if self._vdj_step(rows) else []) + ["Reading samples", "Writing .h5ad"]; fm = ["h5ad", "clones", "cells"]
        at = order.index(name) if name in order else -1; st = self.run_state if live else ""; fin = st == "done"
        nread = 0 if at < 0 else (int(round(frac * len(rows))) if at == 0 else len(rows)); samples = [(str(x.get("sample_id") or f"sample {i + 1}"), cc[str(x.get("condition") or "").strip()], fin or i < nread) for i, x in enumerate(rows)] or [("Your samples", T.C["faint"], False)]
        stations = []
        for key in [o for o in order if not o.startswith("Writing")] + ["Writing"]:
            i = next((j for j, o in enumerate(order) if o.startswith(key)), len(order)); last = max([j for j, o in enumerate(order) if o.startswith(key)] or [i]); lbl, ic = self.STATIONS[key]; s = "done" if fin or at > last else "" if at < i or not st else {"running": "now"}.get(st, "bad")
            note = {"done": f"{len(rows)} sample{'s' if len(rows) != 1 else ''}" if key == "Reading samples" else "Done", "now": f"{nread} of {len(rows)}" if at == 0 and frac else "Running now", "bad": "Stopped" if st == "stopped" else "Failed"}.get(s, "Waiting" if live else ""); stations.append((lbl, ic, note, s))
        files = []; b = self.base_name() if not live else self._run_base; got = getattr(r, "result", {}) if live else {}
        many = hd_list(r.job.hd_bin if live else self._hd_choice()) if self.assay() == "spatial" else []; many = many if len(many) > 1 else []
        for i, x in enumerate(many):            # one card for each: its files have the same name
            here = i < len(got.get("parts") or []) or (live and k > (i + 1) * len(order)); files.append((f"{b}_{x if x == 'cells' else x + 'um'}", (" and " if len(fm) < 3 else ", ").join({"h5ad": "AnnData", "rds": "Seurat", "zarr": "SpatialData"}[f] for f in fm), "done" if here else "bad" if fin else ""))
        for f, lbl in (("h5ad", "AnnData, for Python"), ("rds", "Seurat, for R"), ("zarr", "SpatialData")) if not many else ():
            if f in fm: ok = bool(got.get(f)) or (live and at >= 0 and any(o.startswith(f"Writing .{f}") for o in order[:at])); files.append((f"{b}.{f}", lbl if not (fin and not got.get(f)) else "Not written, see below", "done" if ok and not (fin and not got.get(f)) else "bad" if fin else ""))
        for f, lbl in (("clones", "Clone table"), ("cells", "Cell table")):
            if f in fm: files.append((f"{b}_{f}.csv", lbl, "done" if got.get(f) else "bad" if fin else ""))
        self.run_map.set(samples, stations, files)

    def sheet_filled(self): return any(str(r.get(c) or "").strip() for r in self.model.rows for c in ("path", "fastq_dir", "fastq_1", "vdj_bcr", "vdj_tcr"))

    def update_summary(self):
        """The Run page before a run: what will happen, and what is still missing."""
        if self.run_state != "": return self.draw_run()
        j = self.build_job(); err = sum(1 for x in self.issues if x["level"] == "error"); w = []; have = self.folders or self.sheet_filled(); n = len(j.samples)
        self.run_page.title.setText("Ready to run" if have else "Choose your data first"); own = have and self.vdj_alone(); src = ("BCR and TCR FASTQ files, assembled with TRUST4" if self._vdj_step(j.samples) else "BCR and TCR results") + ", without gene expression" if own else f"FASTQ files, counted with {TOOL_NAME.get(j.backend, j.backend)}" if j.source == "fastq" else f"{TOOL_NAME.get(j.source, j.source)} output"
        self.run_page.sub.setText(f"{n} sample{'s' if n != 1 else ''} from {src}. Files go to {home_path(j.outdir)}." if have else "Start on the Data page, or try the demo data there.")
        if err and have: w.append(f"{err} problem{'s' if err > 1 else ''} in the sample table. <a href='go:samples' style='color:{T.C['accent']}'>Open Samples</a>")
        if not j.formats and not own: w.append(f"No file is switched on. <a href='go:options' style='color:{T.C['accent']}'>Open Options</a>")
        if not j.reference and len(self.pick) > 1 and not own: w.append(f"Build the combined genome first. <a href='go:genomes' style='color:{T.C['accent']}'>Open Genomes</a>")
        if "rds" in j.formats and not self.seurat and not own: w.append("Seurat 5 was not found on this computer, so the .rds file can't be written yet. Install it under Packages, at the bottom left.")
        self.res.setText("".join(f"<p style='color:{T.C['warn']}'>{x}</p>" for x in w)); self.res.setVisible(bool(w)); self.draw_run()
