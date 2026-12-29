"""The desktop window without a screen, on the built-in demo data: every page opens, a run finishes, figures and reports are made."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
try:
    from PySide6.QtWidgets import QApplication
except ImportError as e:            # Qt's system libraries are missing on this machine
    pytest.skip(f"Qt can't start here: {e}", allow_module_level=True)

PAGES = ("data", "genomes", "samples", "options", "run", "results", "plots", "report")


@pytest.fixture(scope="module")
def win(tmp_path_factory):
    d = tmp_path_factory.mktemp("home"); old = {k: os.environ.get(k) for k in ("URSO_HOME", "XDG_CONFIG_HOME")}
    os.environ["URSO_HOME"] = str(d / "ursodata"); os.environ["XDG_CONFIG_HOME"] = str(d / "cfg")
    from PySide6.QtCore import QSettings
    QSettings.setDefaultFormat(QSettings.IniFormat)
    for f in (QSettings.NativeFormat, QSettings.IniFormat): QSettings.setPath(f, QSettings.UserScope, str(d / "cfg"))
    app = QApplication.instance() or QApplication([])
    from ursodata.qt import app as A, theme as T
    T.apply(app, "dark"); w = A.Main(); w.settings.setValue("check_updates", "false"); w.outdir.setText(str(d / "out")); w.show(); w._dir = d; yield w
    w.run_state = ""; w.close()
    for k, v in old.items(): os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def pump(s=.2, until=None, limit=90):
    t = time.time()
    while time.time() - t < (limit if until else s):
        QApplication.processEvents(); time.sleep(.01)
        if until and until(): return
    assert not until, "timed out"


def test_demo_run_to_report(win):
    from PySide6.QtWidgets import QPushButton as A_BTN
    w = win; w.load_demo(); pump(.5); w.outdir.setText(str(w._dir / "out")); w.f_rds.setChecked(False); assert w.model.rowCount() == 4
    w.run_job(True); pump(until=lambda: w.run_state != "running"); assert w.run_state == "preview" and not list((w._dir / "out").glob("*.h5ad"))
    w.run_job(False); pump(until=lambda: w.run_state != "running"); assert w.run_state == "done", w._log_all[-5:]
    pump(until=lambda: w.R is not None); assert (w._dir / "out" / "demo_pbmc.h5ad").exists()
    for k in PAGES: w.go(k); pump(.2); assert w.current == k
    w.go("plots"); b = next(b for b in w.findChildren(A_BTN) if b.text() == "Save all figures"); assert b.isVisible(); b.click(); pump(until=lambda: not w.tasks and len(w.recs) >= 6)
    w._studio_mode("panel"); ids = list(w.recs)[:3]; [w._strip_click(i) for i in ids]; w._pan_make(); pump(until=lambda: not w.tasks and any(k.startswith("Figure") for k in w.recs))
    made = []; w._made = lambda p: made.append(str(p)); w.go("report")
    w._rep_mode("methods"); assert "takes a few seconds" in w.pkg_view.toPlainText(); pump(until=lambda: not w.tasks); s = w.pkg_view.toPlainText(); assert "anndata" in s and "Session info" in s and "Settings" in s and "flask" not in s
    assert s.index("Count matrices") < s.index("References") < s.index("Python packages used"); w._rep_copy(); from PySide6.QtGui import QGuiApplication; t = QGuiApplication.clipboard().text(); assert "Software and versions" in t and "anndata " in t and "10.21105/joss.04371" in t
    import re; box = w.pkg_tick; assert re.search(r"\[\d", s) and all(b.isChecked() for b in box.values()); [box[k].click() for k in ("references", "check", "computer")]; t = w.pkg_view.toPlainText(); assert "Software and versions" in t and "Python packages used" in t and "joss" not in t and "Session info" not in t and not re.search(r"\[\d", t)
    [box[k].click() for k in ("methods", "packages", "tools", "settings")]; assert "at least one" in w.pkg_view.toPlainText() and not any(b.isEnabled() for b in w.pkg_make); [b.click() for b in box.values()]; assert w.pkg_view.toPlainText() == s and all(b.isEnabled() for b in w.pkg_make)
    w.pkg_all.setChecked(True); pump(until=lambda: not w.tasks); assert "flask" in w.pkg_view.toPlainText() and "Used here" in w.pkg_view.toPlainText(); w.pkg_all.setChecked(False); assert not w.tasks and "flask" not in w.pkg_view.toPlainText()          # read before: shows at once
    w.go("results"); w._report_fill(); w.go("report"); pump(until=lambda: w.tasks); pump(until=lambda: not w.tasks); assert "anndata" in w.pkg_view.toPlainText()
    from PySide6.QtTest import QTest; from PySide6.QtCore import Qt, QPoint
    w._rep_mode("single"); pump(.5); L = w.rep_list; n = len(L.ids()); r = L.visualItemRect(L.item(1)); first = len(w._pages)
    for x in (14, 60, 140):          # on the tick box, the picture and the name: one click unticks, the next ticks again
        for left in (n - 1, n): QTest.mouseClick(L.viewport(), Qt.LeftButton, pos=QPoint(r.x() + x, r.center().y())); pump(.05); assert len(L.ids()) == left, x
    QTest.mouseClick(L.viewport(), Qt.LeftButton, pos=QPoint(r.x() + 14, r.center().y())); pump(until=lambda: w._drawn.get("report") and len(w._pages) < first); assert L.item(1).data(Qt.UserRole) not in L.ids()
    from ursodata.qt.toolbar import Tool
    for size in ("large", "slim"):
        w.set_tools(size); pump(.1); tool = {t.label: t for t in w.findChildren(Tool) if t.isVisible() and t.label in ("Select all", "Unselect all")}
        QTest.mouseClick(tool["Unselect all"], Qt.LeftButton); assert not L.ids() and w.rep_off.isChecked() and not w.rep_on.isChecked(); pump(until=lambda: w._drawn.get("report")); few = len(w._pages); QTest.mouseClick(tool["Select all"], Qt.LeftButton); assert len(L.ids()) == n and w.rep_on.isChecked() and not w.rep_off.isChecked(); QTest.mouseClick(tool["Select all"], Qt.LeftButton); assert w.rep_on.isChecked(); pump(until=lambda: w._drawn.get("report")); assert len(w._pages) > few; L.flip(L.item(0)); assert not w.rep_on.isChecked() and not w.rep_off.isChecked(); L.flip(L.item(0))
    w._rep_format("pptx"); w._rep_make(); pump(until=lambda: made); assert os.path.getsize(made[0]) > 10000


def test_toolbar_choices(win):
    w = win; w.go("samples"); tall = {}
    for k in ("large", "slim", "off"):
        w.set_tools(k); pump(.05); assert w.settings.value("toolbar") == k and w.toolbar.isVisible() == (k != "off"); tall[k] = w.toolbar.height()
        assert all(x.isHidden() == (k != "off") for x in w.no_tools if hasattr(x, "isHidden"))
    assert tall["large"] > tall["slim"]; w._tools_menu(); names = [a.text() for a in w.tools_menu.actions()]; assert "Undo" in " ".join(names) and "Export" in names       # still there while the row is hidden
    w.set_tools("slim")


def test_sheet_undo(win):
    w = win; w.load_demo(); pump(.5); w.go("samples"); m = w.model; c = m.cols.index("condition"); was = m.rows[0]["condition"]
    m.setData(m.index(0, c), "ctrl"); pump(.4); w.sheet_hist.undo(); assert m.rows[0]["condition"] == was; w.sheet_hist.redo(); assert m.rows[0]["condition"] == "ctrl"


def test_fastq_needs_a_genome(win, tmp_path, monkeypatch):
    from ursodata.qt import app as A
    said = []; monkeypatch.setattr(A.QMessageBox, "warning", lambda *a: said.append(a[2])); w = win; f = tmp_path / "s1"; f.mkdir()
    import gzip
    for r in ("R1", "R2"):
        with gzip.open(f / f"s1_S1_L001_{r}_001.fastq.gz", "wt") as h: h.write("@a\n" + "ACGT" * 7 + "\n+\n" + "I" * 28 + "\n")
    w._chosen = True; w._set_mode("singlecell", True); w.load_template(); w.add_paths([str(tmp_path)]); pump(until=lambda: w.chem_res); assert w.fq() and not w.chem_card.isHidden() and w.chem_lbl.text()
    w.run_job(True); assert said and "genome is needed" in said[0] and w.current == "genomes"


def test_looks_and_sizes(win):
    for m in ("light", "dark"): win.set_appearance(m); pump(.1)
    for s in ("large", "small", "normal"): win.set_text_size(s); pump(.1)


def test_left_menu(win):
    w = win; w.go("data")
    for k in ("results", "plots", "report"):
        w.nav[k].click(); pump(.1); assert w.current == k and w.nav[k].isChecked() and w.tabs.key() == k and not any(b.isChecked() for b in w.steps.values())
    w.steps["samples"].click(); assert w.current == "samples" and w.nav["setup"].here and not w.nav["setup"].isChecked()
    w.go("plots"); w.nav["setup"].click(); assert w.current == "samples" and w.tabs.key() == "setup"           # back to the step that was open


def test_theme_colors(win):
    from ursodata.qt import palette as P, theme as T
    w = win; was = dict(T.C), dict(T.S)
    for mode in ("light", "dark"):
        w.set_appearance(mode); w.set_colors(**P.DEFAULT); assert T.C == (T.DARK if mode == "dark" else T.LIGHT) and T.S == T.DARK       # the usual colors are untouched
        for a in [*P.ACCENTS, "#ffff00", "#000080"]:
            for x in [*P.WINDOWS, "#406080"]:
                for s in [*P.SIDES, "#5a3fd0", "#fff2a0"]:
                    c, d = P.colors(T.DARK, T.LIGHT, mode == "dark", a, x, s)
                    assert P.contrast(c["text"], c["bg"]) > 9 and P.contrast(c["muted"], c["bg"]) > 4.4 and P.contrast(d["text"], d["side"]) > 4.5 and P.contrast(d["muted"], d["side"]) > 2.9, (mode, a, x, s)
                    assert P.contrast(c["accent"], c["bg"]) > 2.4 and P.contrast(d["accent"], d["side"]) > 2.2 and P.contrast(c["on"], c["accent"]) > 3.4, (mode, a, x, s, c["accent"], d["accent"])
    w.color_win.sw["accent", "blue"].click(); w.color_win.sw["side", "same"].click(); w.color_win.sw["window", "green"].click(); pump(.1)
    assert T.PICK == dict(accent="blue", side="same", window="green") and w.settings.value("color_accent") == "blue" and T.S["side"] == T.C["side"] and T.is_dark()
    assert P.clean("side", "no such color") == "gray" and P.clean("accent", None) == "amber"
    w.color_win.reset.click(); assert T.PICK == P.DEFAULT and T.C == T.DARK and was[1] == T.S


def test_package_list(win):
    w = win; w.resize(1440, 900); w.settings.setValue("packages_open", "true"); w._pkg_fit(); had = dict(w.tools), w.seurat, w._seurat_known
    w.tools.update(STAR="/x", salmon=None); w.seurat, w._seurat_known = False, True; w.refresh_tools(); pump(.1)
    assert w.pkg_rows["STAR"].dot == "ok" and w.pkg_rows["salmon"].dot == "err" and w.pkg_rows["Seurat"].dot == "err"
    if w._pkg_room(): was = w.pkg_list.isVisible(); w.pkg.click(); assert was and not w.pkg_list.isVisible(); w.pkg.click(); assert w.pkg_list.isVisible()
    w.tools, w.seurat, w._seurat_known = had; w.refresh_tools()


def test_install_all_and_remove(win, monkeypatch):
    import ursodata.qt.app as A
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    w = win; w.resize(1440, 1000); w.settings.setValue("packages_open", "true"); had = dict(w.tools), w.seurat, w._seurat_known; asked, did = [], []
    monkeypatch.setattr(A, "install_info", lambda: dict(available=True, reason="", conda="conda", prefix="/t", packages={k: [k] for k in w._shown_tools()}))
    monkeypatch.setattr(A, "removable", lambda: {"salmon": ["/t"], "Rscript": ["/t"]})
    monkeypatch.setattr(A, "removal_plan", lambda k, p: dict(packages=[k], tools=["Seurat"] if k == "Rscript" else [], prefix=p))
    monkeypatch.setattr(A, "remove_tools", lambda k, log=None: did.append(k)); monkeypatch.setattr(A, "detect_tools", lambda: dict(w.tools, **{k: None for k in did}))
    monkeypatch.setattr(A.QMessageBox, "question", staticmethod(lambda *a, **k: (asked.append(a[2]), A.QMessageBox.Yes)[1])); monkeypatch.setattr(w, "install", lambda names, then=None: did.append(names))
    w.tools = {k: "/x/" + k for k in w._shown_tools()}; w.tools.update({"simpleaf": None, "run-trust4": None}); w.seurat = w._seurat_known = True; w.refresh_tools(); w._pkg_fit(); pump(.1)
    assert not w.pkg_rest.isHidden() and w.pkg_rest.title == "2 not installed" and w.pkg_rows["salmon"].act == "Remove" and w.pkg_rows["STAR"].act == ""
    w.pkg_rest.click(); assert did.pop() == ["simpleaf", "run-trust4"] and "TRUST4" in asked[-1]
    w.tools["simpleaf"] = "/x"; w.refresh_tools(); assert w.pkg_rest.isHidden()          # one missing: its own Install is enough
    r = w.pkg_rows["salmon"]; QTest.mouseClick(r, Qt.LeftButton, Qt.NoModifier, QPoint(30, 10)); w.pkg_win.hide(); assert not did       # the name shows the details
    QTest.mouseClick(r, Qt.LeftButton, Qt.NoModifier, QPoint(r.width() - 20, 10)); pump(.5); assert did == ["salmon"] and r.dot == "err" and "Seurat" not in asked[-1]
    w.remove("Rscript"); pump(.5); assert did[-1] == "Rscript" and "Seurat 5 (R) cannot work without it" in asked[-1]
    n = len(did); w.busy_t0["x"] = 0; monkeypatch.setattr(A.QMessageBox, "information", staticmethod(lambda *a, **k: None)); w.remove("salmon"); w.busy_t0.pop("x"); assert len(did) == n
    monkeypatch.undo(); w.tools, w.seurat, w._seurat_known = had; w.refresh_tools()


def test_packages_on_windows(win, monkeypatch):
    import ursodata.tools as T
    from ursodata import winpkgs as W
    w = win; had = dict(w.tools), w.seurat, w._seurat_known; monkeypatch.setattr(T, "WIN", True); monkeypatch.setattr(T, "CONDA_PKGS", W.PKGS); w.tools = {}; w.seurat, w._seurat_known = False, True; w.refresh_tools()
    assert w._missing() == ["kb", "fastqc", "Rscript", "Seurat"] and w.pkg.sub == "0 of 4" and w.pkg_rows["kb"].sub == "Install" and w.pkg_rows["STAR"].dot == "faint" and w.pkg_rows["STAR"].sub == "Mac, Linux" and "Mac and Linux" in w.inst_why.text()
    w.tools = {k: "x" for k in ("kb", "fastqc", "Rscript")}; w.seurat = True; w.refresh_tools(); assert w.pkg.sub == "All ready"
    monkeypatch.undo(); w.tools, w.seurat, w._seurat_known = had; w.refresh_tools()


def test_own_genome_is_open(win):
    f = win.own_fold; assert not f.body.isHidden()
    f.head.click(); assert f.body.isHidden() and win.settings.value("own_genome_open") == "false"      # closing it is remembered
    f.head.click(); assert not f.body.isHidden() and win.settings.value("own_genome_open") == "true"


def test_windows_start_in_documents(win, monkeypatch, tmp_path):
    import ursodata.qt.app as A
    from PySide6.QtCore import QStandardPaths
    monkeypatch.setattr(QStandardPaths, "writableLocation", staticmethod(lambda k: str(tmp_path))); seen = []
    monkeypatch.setattr(A.QFileDialog, "getOpenFileName", staticmethod(lambda p, t, d="", *a: (seen.append(d), ("", ""))[1])); monkeypatch.setattr(A.QFileDialog, "getSaveFileName", staticmethod(lambda p, t, d="", *a: (seen.append(d), ("", ""))[1]))
    win.open_job(); win.save_job(); assert seen == [str(tmp_path), str(tmp_path / "job.json")]
    monkeypatch.setattr(QStandardPaths, "writableLocation", staticmethod(lambda k: str(tmp_path / "none"))); seen.clear(); win.open_job(); assert seen == [str(A.Path.home())]


def test_sorting(win):
    from ursodata.qt.common import sort_rows
    assert [r["a"] for r in sort_rows([{"a": x} for x in ("s10", "", "S2", "s1")], lambda r: r["a"])] == ["s1", "S2", "s10", ""] and [r["a"] for r in sort_rows([{"a": x} for x in ("s1", "", "s2")], lambda r: r["a"], True)] == ["s2", "s1", ""]
    w = win; w.load_demo(); pump(.5); w._toggle_tree(True); t = w.sample_tree; names = lambda: [t.topLevelItem(i).text(0) for i in range(t.topLevelItemCount())]; up = names()
    t.header().sectionClicked.emit(0); assert names() == sorted(up); t.header().sectionClicked.emit(0); assert names() == sorted(up)[::-1]
    from PySide6.QtCore import Qt
    t.topLevelItem(0).setCheckState(0, Qt.Unchecked); pump(.3); assert names() == sorted(up)[::-1] and w.model.rowCount() == 3; t.topLevelItem(0).setCheckState(0, Qt.Checked); pump(.4)
    w.go("samples"); h = w.sheet.horizontalHeader(); j = w.model.cols.index("sample_id"); ids = lambda: [r["sample_id"] for r in w.model.rows]; w.sheet_hist.reset()
    h.sectionClicked.emit(j); h.sectionClicked.emit(j); pump(.4); assert ids() == sorted(up)[::-1] and h.isSortIndicatorShown(); w.sheet_hist.undo(); assert ids() != sorted(up)[::-1] and not h.isSortIndicatorShown()


def test_chemistry_lines():
    from ursodata.qt.common import chem_lines
    r = lambda p, chem="SC5P-PE-v3", label="10x 5' v3": dict(chem=chem, label=label, r1_len=101, end="5'", sure=True, note=f"{p}% of barcodes are in list.txt")
    one = chem_lines({f"s{i}": r(83 + i) for i in range(5)})
    assert len(one) == 1 and one[0]["who"] == "All 5 samples" and one[0]["detail"] == "R1 101 bp; 83 to 87% of barcodes are in list.txt" and len(one[0]["each"]) == 5
    two = chem_lines({"odd": r(90, "SC3Pv3", "10x 3' v3"), "a": r(83), "b": r(84), "bad": {"error": "no reads"}})
    assert [x["who"] for x in two] == ["2 samples", "odd", "bad"] and two[2]["bad"]
    assert chem_lines({"a": r(83)})[0]["who"] == ""


def test_start_over(win, tmp_path, monkeypatch):
    from ursodata.qt import app as A
    w = win; w.load_demo(); w.outdir.setText(str(tmp_path / "out")); w.normalize.setChecked(not w.normalize.isChecked()); fresh = w._fresh.normalize; w.f_rds.setChecked(False); w.run_job(False); t = time.time()
    while w.run_state == "running" and time.time() - t < 60: pump(.1)
    pump(.5); assert w.run_state == "done" and w.R
    pick = {"yes": False}; monkeypatch.setattr(A.QMessageBox, "exec", lambda self: None); monkeypatch.setattr(A.QMessageBox, "clickedButton", lambda self: next(b for b in self.buttons() if (b.text() == "Start over") == pick["yes"]))
    w.start_over(); assert w.folders and w.R                        # Cancel keeps everything
    pick["yes"] = True; w.start_over(); pump(.6)
    assert not w.folders and not w.scanned and not w.sheet_filled() and w.R is None and w.run_state == "" and w.current == "data" and not w._chosen and w.name.text() == "project"
    assert w.normalize.isChecked() == fresh and w.f_rds.isChecked() and w.outdir.text() == str(tmp_path / "out") and list((tmp_path / "out").glob("*.h5ad")) and not w.sheet_hist.past
    for k in ("samples", "options", "run", "results", "plots", "report"): w.go(k); pump(.1)
    w.load_demo(); pump(.4); assert w.model.rowCount() == 4


def test_side_width(win):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    w = win; w.resize(1440, 900); w.settings.remove("side_w"); w._side_fit(); pump(.2); a = w.side.width(); g = w.grip; c = QPoint(g.width() // 2, 300)
    QTest.mousePress(g, Qt.LeftButton, Qt.NoModifier, c); w._side_drag(a + 60); QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, c); pump(.1); assert abs(w.side.width() - a - 60) <= 1 and w.settings.value("side_w")
    w._side_drag(5000); assert w.side.width() <= 2 * a and w.width() == 1440
    w._side_drag(10); pump(.1); assert w.side.width() >= a * .8 and w.seg_theme.geometry().right() <= w.side.width() and w.seg_size.width() >= w.seg_size.minimumSizeHint().width()
    QTest.mouseDClick(g, Qt.LeftButton); pump(.1); assert w.side.width() == a


def test_run_map_clicks(win, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from ursodata.qt import setup_pages as S
    seen = []; monkeypatch.setattr(S, "reveal", lambda p, folder=False: seen.append(str(p)))
    w = win; w.run_state = ""; w.job_rec = None; w.out.clear(); w._log_all = []; w.load_demo(); w.outdir.setText(str(tmp_path / "out")); w.f_rds.setChecked(False); w.f_h5ad.setChecked(True); m = w.run_map
    def click(what, i): w.go("run"); pump(.3); QTest.mouseClick(m, Qt.LeftButton, Qt.NoModifier, next(r for r, k in m.hits if k == (what, i)).center().toPoint()); pump(.05)
    click("sample", 2); assert w.current == "samples" and {x.row() for x in w.sheet.selectedIndexes()} == {2}
    for i, page in enumerate(("data", "options", "options")): click("step", i); assert w.current == page
    click("file", 0); assert w.current == "options" and not seen
    w.run_job(False); pump(until=lambda: w.run_state == "done", limit=60); pump(.4); click("step", 1)
    assert w.current == "run" and "Annotating" in w.out.textCursor().selectedText(); click("file", 0); assert seen and seen[0].endswith(".h5ad") and "Show" in m.tip("file", 0)


def test_sample_list_stays_open(win):
    w = win; w.load_demo(); pump(.4); assert not w.tree_box.isHidden() and w.sample_tree.topLevelItemCount() == 4
    w.pick_btn.click(); assert w.tree_box.isHidden(); w.load_demo(); pump(.3); assert w.tree_box.isHidden(); w.pick_btn.click(); w.load_demo(); pump(.3); assert not w.tree_box.isHidden()


def test_one_text_size(win):
    """macOS puts its own small fonts back on buttons and labels when the colors change."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QFont
    w = win; app = QApplication.instance(); big = app.font().pointSizeF(); small = QFont(app.font()); small.setPointSizeF(big * .7)
    for k in ("QPushButton", "QLabel"): app.setFont(small, k)
    pump(.1); assert w.change_btn.font().pointSizeF() < big and w.r_folder.val.font().pointSizeF() < big
    QApplication.sendEvent(w, QEvent(QEvent.ThemeChange)); pump(.2)
    assert w.change_btn.font().pointSizeF() == big and w.r_folder.val.font().pointSizeF() == big


def test_vdj_fastq_go_to_their_sample(win, tmp_path):
    from test_vdj import fastq
    w = win
    for x in ("p1_GEX", "p1_BCR", "p1_TCR"): fastq(tmp_path, x, r1=28 if "GEX" in x else 26)
    for d in list(w.folders): w.remove_folder(d)
    w._chosen = True; w._set_mode("singlecell", True); w.load_template(); w.add_paths([str(tmp_path)]); pump(until=lambda: len(w.vdj) == 2, limit=20)
    r = next(r for r in w.model.rows if r["sample_id"] == "p1_GEX"); assert r["vdj_bcr"].endswith("p1_BCR") and r["vdj_tcr"].endswith("p1_TCR") and not any("BCR" in str(x["sample_id"]) for x in w.model.rows)
    w.go("run"); pump(.2)
    w.remove_folder(str(tmp_path)); assert not w.vdj


def test_vdj_without_gene_expression(win, tmp_path):
    from test_vdj import fastq
    w = win
    for x in ("p1_GEX", "p1_BCR", "p1_TCR"): fastq(tmp_path / "all", x, r1=28 if "GEX" in x else 26)
    fastq(tmp_path / "again", "p1_TCR")
    for d in list(w.folders): w.remove_folder(d)
    w._chosen = True; w._set_mode("singlecell", True); w.load_template(); w.add_paths([str(tmp_path / "all")]); pump(until=lambda: len(w.vdj) == 2, limit=20)
    w.set_samples(False); w._vdj_all(True); pump(.2); r, = w.model.rows      # gene expression unticked: the libraries make their own sample
    assert w.vdj_alone() and r["sample_id"] == "p1" and r["vdj_bcr"].endswith("p1_BCR") and r["vdj_tcr"].endswith("p1_TCR") and not r.get("fastq_dir")
    r["condition"] = "ctrl"
    for on in (False, True): w.vdj[0]["on"] = on; w.vdj_apply()
    assert w.model.rows[0]["condition"] == "ctrl"                             # typed values stay
    w.add_folders([str(tmp_path / "again")], True); pump(until=lambda: len(w.vdj) == 3, limit=20)
    assert "sequenced twice" in w.in_note.text() and len(w.model.rows) == 2
    w._vdj_pick(w.vdj[2], "p1"); pump(.2); assert len(w.model.rows) == 1 and w.model.rows[0]["vdj_tcr"].count(";") == 1
    for x in ("samples", "options", "run"): w.go(x); pump(.2)
    w.set_samples(True); pump(.2); assert not w.vdj_alone()
    for d in list(w.folders): w.remove_folder(d)


def test_finished_files_and_code(win, tmp_path):
    from PySide6.QtGui import QGuiApplication
    from ursodata.qt.files import code
    w = win; f = tmp_path / "a b.rds"; f.write_text("x"); w.done_box.set(dict(rds=str(f), h5ad=str(tmp_path / "gone.h5ad"), adata=1))
    assert not w.done_box.rows["rds"].isHidden() and w.done_box.rows["h5ad"].isHidden() and w.done_box.codes["h5ad"].isHidden() and not w.done_box.isHidden()
    w.done_box.codes["rds"].copy(); assert QGuiApplication.clipboard().text() == code("rds", f) and f'readRDS("{f.as_posix()}")' in code("rds", f) and "/" not in code("rds", f, short=True)
    w.done_box.set({}); assert w.done_box.isHidden()


def test_ensembl_ids_are_on(win):
    w = win; assert w.gn_ens.isChecked() and w._gene_names() == "symbol,ensembl"
    w.gn_ens.setChecked(False); assert w._gene_names() == "symbol" and w.gene_rows.findData("ensembl") < 0
    w.gn_ens.setChecked(True); assert w.gene_rows.findData("ensembl") >= 0


def test_look_and_its_labels(win):
    """Scanpy violins start without median and counts, as Scanpy draws them; the ursoDATA look gets its own settings back."""
    win.go("plots") if hasattr(win, "go") else None; win._style_reset(); s = win.fig_style; win._style_pick("show_n", False); win._style_pick("look", "scanpy"); assert (s["shape"], s["show_median"], s["show_n"]) == ("violin", False, False)
    win._style_pick("show_median", True); win._style_pick("frame", "x"); assert win.menu_acts["frame"]["x"].isChecked() and s["show_median"]
    win._style_pick("look", "ursodata"); assert (s["shape"], s["show_median"], s["show_n"], s["frame"]) == ("curves", True, False, "x"); win._style_reset()


def test_every_figure_on_results(win, tmp_path):
    """The Results page lists the same figures as Plot studio, draws each of them, and hands its settings over."""
    from test_figures import _fake_fastqc
    from ursodata.report import plots as P
    w = win; w.resize(1440, 900); w.load_demo(); pump(.5); w.outdir.setText(str(tmp_path / "out")); w.f_rds.setChecked(False); w.annotate_genes.setChecked(False); w.run_job(False); pump(until=lambda: w.run_state != "running", s=60); w.f_rds.setChecked(True); w.annotate_genes.setChecked(True); assert w.run_state == "done"
    for s in ("A_rep1", "B_rep1"): _fake_fastqc(tmp_path / "out" / "qc" / s, f"{s}_S1_L001_R2_001", "pass")
    w.load_results(str(tmp_path / "out")); w.go("results"); pump(.3); assert w.res_files["h5ad"].isVisible() and w.res_files["h5ad"].path == w.R.h5ad and not w.res_files["rds"].isVisible() and w.res_codes["h5ad"].isVisible(); assert list(w.res_kinds) == list(w.kinds) and "fastqc" in w.res_kinds and w.res_kind == "qc_violin"
    for look in ("ursodata", "scanpy"):
        w._style_pick("look", look)
        for k, b in w.res_kinds.items():
            b.click(); pump(.25); assert w.current == "results" and w.res_kind == k and w.res_pic._pm, (look, k, w.res_pic.msg)
            assert w.res_tabs.isVisible() == (k == "qc_violin") and w.res_table.isVisible() == (k not in ("reads", "fastqc", "fastqc_table", "alignment", "qc_table"))
    w._style_pick("look", "ursodata"); w._res_show("top_genes"); w._res_arg("n", 12); w._res_show("cells_per_sample"); pump(.2); assert w.res_key.items; w._res_show("top_genes"); assert w._res_fig() == ("top_genes", {"n": 12})      # every figure keeps its own settings
    w._res_save(); assert any(r["kind"] == "top_genes" for r in P.figures(w.R)); w._res_edit(); assert w.current == "plots" and w._kind == "top_genes" and w._fig_args()["n"] == 12
    from ursodata.qt.theme import u; w.go("results"); w.resize(u(1200), u(720)); pump(.2); assert not w.res_list.isVisible() and w.res_pick.isVisible() and w.res_pick.currentData() == "top_genes"; w.resize(u(1440), u(900)); pump(.2); assert w.res_list.isVisible() and not w.res_pick.isVisible()

def test_several_panel_figures(win, monkeypatch):
    from ursodata.qt import studio as ST
    from ursodata.report import plots
    w = win; w.load_demo(); pump(.5); w.outdir.setText(str(w._dir / "figs")); w.f_rds.setChecked(False); w.run_job(False); pump(until=lambda: w.run_state != "running" and w.R is not None and w.R.outdir.name == "figs")
    w.go("plots"); w._fig_standard(); pump(until=lambda: not w.tasks and len(w.recs) >= 6); w._studio_mode("panel"); ids = list(w.recs)[:5]; names = lambda: [b.text() for b in w.fig_tabs.btns]; state = lambda: [s for _, s in w.fig_tabs.items]; pump(.5)
    assert names() == ["Figure 1"] and state() == [""]; w._strip_click(ids[0]); w._strip_click(ids[1]); w._lay_set("width", 120.0)
    w._pan_add(); assert names() == ["Figure 1", "Figure 2"] and w.pan_i == 1 and not w.pan["panels"] and w.pan["lay"]["width"] == 120.0; [w._strip_click(i) for i in ids[2:5]]; pump(.4)
    w._pan_go(0); assert [p["id"] for p in w.pan["panels"]] == ids[:2]; w._pan_twin(); assert names() == ["Figure 1", "Figure 2", "Figure 3"] and w.pan_i == 2
    w._pan_make_all(); pump(until=lambda: not w.tasks and state() == ["saved"] * 3); order = lambda: [r["id"] for r in plots.figures(w.R) if r["kind"] == "composite"]; assert order() == ["Figure_1", "Figure_2", "Figure_3"]
    w._pan_go(0); w._pan_word("title", "Cells"); assert state() == ["changed", "saved", "saved"]; w._pan_make(); pump(until=lambda: not w.tasks and state() == ["saved"] * 3); assert order() == ["Figure_1", "Figure_2", "Figure_3"]          # made again: same place
    pump(.4); w._pan_renumber(2); assert w.pan_i == 1 and w.pan["title"] == "Cells" and state() == ["changed", "changed", "saved"]; pump(.4); w.pan_hist.undo(); assert w.pan_i == 0 and w.pan["title"] == "Cells" and state() == ["saved"] * 3
    monkeypatch.setattr(ST.QMessageBox, "question", lambda *a: ST.QMessageBox.Yes); w._pan_go(2); w._pan_renumber(5); w._pan_make(); pump(until=lambda: not w.tasks and state() == ["saved"] * 3); assert order() == ["Figure_1", "Figure_2", "Figure_5"] and names()[-1] == "Figure 5"
    w._pan_delete(); assert order() == ["Figure_1", "Figure_2"] and names() == ["Figure 1", "Figure 2"]
    w._pan_add(); w._strip_click(ids[3]); assert names()[-1] == "Figure 3" and state()[-1] == "changed"; w._pan_open(); w._gallery_fill(); assert names() == ["Figure 1", "Figure 2", "Figure 3"] and w.pan["panels"][0]["id"] == ids[3]          # not saved yet, still there
    ST.QSettings("ursoSOFT", "ursoDATA").remove("panel_figures"); w._pan_open(); w._gallery_fill(); assert names() == ["Figure 1", "Figure 2"] and state() == ["saved"] * 2
    del w.recs; w.load_results(str(w.R.outdir)); pump(.3); assert names() == ["Figure 1", "Figure 2"] and state() == ["saved"] * 2 and w.recs; w._studio_mode("panel")          # opened first thing after a start
    w._strip_click("Figure_2"); assert w.pan_i == 1
    w.fig_tabs.more.menu().aboutToShow.emit(); assert [a.text() for a in w.fig_tabs.more.menu().actions() if a.text()] == ["Duplicate", "Move left (swap with Figure 1)", "Delete Figure 2"]
    w._pan_add(); w._pan_open(); assert names() == ["Figure 1", "Figure 2"]          # an empty one is not kept


def test_project_name_in_three_places(win):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    old = win.name.text(); win.go("data"); pump(.1); win.name_data.setText("liver"); assert win.name.text() == win.top_name.full() == "liver"
    win.name.setText("liver 2"); assert win.name_data.text() == "liver 2"
    QTest.mouseClick(win.top_name, Qt.LeftButton); pump(.05); assert win.top_edit.isVisible() and win.top_edit.text() == "liver 2"
    win.top_edit.setText("kidney"); QTest.keyClick(win.top_edit, Qt.Key_Return); assert win.name.text() == win.name_data.text() == win.build_job().name == "kidney" and win.top_name.isVisible()
    win.top_pen.click(); assert win.top_edit.isVisible() and not win.top_pen.isVisible(); QTest.keyClick(win.top_edit, Qt.Key_Escape); assert win.top_pen.isVisible() and win.name.text() == "kidney"
    QTest.mouseClick(win.top_name, Qt.LeftButton); win.top_edit.setText("no"); QTest.keyClick(win.top_edit, Qt.Key_Escape); assert win.name.text() == "kidney" and not win.top_edit.isVisible()
    win.name.setText(old)


def test_visium_hd_choice_and_map(win, tmp_path):
    from test_spatial import QUIET, build_objects, hd_dir
    from ursodata.report import tissue
    d = tmp_path / "brain"; hd_dir(d); win._set_mode("spatial", False); win.load_template(); win.add_paths([str(d)]); pump(until=lambda: "8" in win.hd_data.btns and len(win.model.rows) == 1); pump(.2); assert win.source.currentData() == "spaceranger" and list(win.hd_data.btns) == ["cells", "8"] and win.hd_data.keys() == ["8"] and not win.r_hd.isHidden()
    c = win.hd_data.btns; c["cells"].click(); assert win.hd_bin.keys() == ["cells", "8"] and win.build_job().hd_bin == "cells,8" and "2 sets" in win.hd_note.text() and "_8um.h5ad" in win.pv_txt["files"].text() + "".join(f"{b}.h5ad" for b in win.base_names())
    both = win.build_job(); c["8"].click(); c["cells"].click(); assert win.hd_data.keys() == ["cells"]      # one always stays on
    j = win.build_job(); assert j.hd_bin == "cells"
    win.hd_data.set(["8"]); assert win.build_job().hd_bin == 8; win.apply_job(both); assert win.hd_data.keys() == win.hd_bin.keys() == ["cells", "8"]; win.apply_job(j); assert win.hd_data.keys() == win.hd_bin.keys() == ["cells"]
    j.outdir, j.formats, j.annotate_genes, j.reference = str(tmp_path / "out"), ["h5ad"], False, ""; build_objects(j, **QUIET)
    win.load_results(str(tmp_path / "out")); win.go("results"); pump(until=lambda: win.res_kind == "tissue" and win.res_pic._pm is not None and win.res_pic._at is not None)
    win._res_arg("color", "gene"); pump(.3); assert not win.res_gene.isHidden() and win.res_gene.text()
    b = tissue.VIEW["at"]; win._res_click((b[0] + b[1]) / 2, (b[2] + b[3]) / 2); pump(.3); assert win._res_vals["tissue"]["zoom"] == "2"
    win.go("plots"); win._tissue_click(0, 0); pump(.3); assert "tissue" in win.res_kinds


def test_every_barcode_list_is_named(win, tmp_path, monkeypatch):
    from ursodata import chemistry as CH
    v3, v2 = "3M-february-2018.txt", "737K-august-2016.txt"; got = []; here = set()
    monkeypatch.setattr(CH, "find_whitelist", lambda n, d=None: tmp_path / n if n in here else None); monkeypatch.setattr(win, "_chem_samples", lambda: [1]); monkeypatch.setattr(win, "_chem_show", lambda: None); monkeypatch.setattr(win, "_wl_needed", lambda: True); monkeypatch.setattr(win, "_wl_download", got.append)
    win._set_mode("singlecell", True); r = lambda w: dict(whitelist=w); win.chem_res = {"a": r(v3), "b": r(v3), "c": r(v2), "d": dict(fixed="SC3Pv2")}
    win._wl_refresh(); t = win.wl_status.text(); assert v3 in t and v2 in t and win.wl_dl.text() == "Download both (20 MB)"; win.wl_dl.click(); assert set(got[0]) == {v2, v3}
    here.add(v3); win._wl_refresh(); assert win.wl_dl.text() == "Download (2 MB)" and not win.wl_show.isHidden(); win.wl_dl.click(); assert got[1] == [v2]
    here.add(v2); win._wl_refresh(); assert win.wl_dl.isHidden() and "needs" not in win.wl_status.text(); win.chem_res = {}


def test_required_columns_are_marked(win):
    from PySide6.QtCore import Qt
    for fastq, need in ((True, "Sample, Folder and Species"), (False, "Sample and Folder")):
        win._set_mode("singlecell", fastq); win.load_template(); assert f"Required: {need}," in win.samples_sub.text()
        m = win.model; assert m.headerData(m.cols.index("sample_id"), Qt.Horizontal, Qt.UserRole) and not m.headerData(m.cols.index("batch"), Qt.Horizontal, Qt.UserRole)


def test_cells_and_bins_in_one_run(win, tmp_path):
    from test_spatial import hd_dir
    d = tmp_path / "brain"; hd_dir(d); win._set_mode("spatial", False); win.load_template(); win.add_paths([str(d)]); pump(until=lambda: "8" in win.hd_data.btns and len(win.model.rows) == 1); pump(.2)
    win.hd_data.set(["cells", "8"]); old = win.outdir.text(), win.f_rds.isChecked(), win.name.text(); win.outdir.setText(str(tmp_path / "out")); win.f_rds.setChecked(False); win.name.setText("b"); assert win.steps["options"] is not None
    win.run_job(); pump(until=lambda: win.run_state in ("done", "failed")); assert win.run_state == "done", win.out.toPlainText()
    pump(until=lambda: win.R is not None and win.R.part == "Cells"); assert win.run_prog[:2] == (6, 6) and [f[0] for f in win.run_map.files] == ["b_cells", "b_8um"] and all(f[2] == "done" for f in win.run_map.files)
    assert win._map_file(1).endswith("b_8um.h5ad") and len(win.done_box.more) == 1
    win.go("results"); pump(.3); assert not win.res_part.isHidden() and win.res_part.count() == 2; win._res_arg("color", "nCount_RNA"); win._res_vals["tissue"]["zoom"] = "2"
    win._pick_part(str(tmp_path / "out" / "8um")); pump(.3); assert win.R.part == "8 µm bins" and win.R.summary["n_cells"] == 60 and win._res_vals["tissue"]["zoom"] == "2"
    m = win._folder_btns[0].menu(); win._part_menu(m); assert [a.text() for a in m.actions()][:2] == ["Cells", "8 µm bins"] and m.actions()[1].isChecked()
    win.outdir.setText(old[0]); win.f_rds.setChecked(old[1]); win.name.setText(old[2])


def test_starts_without_the_slow_packages(tmp_path):
    """The window opens before pandas, anndata and matplotlib are read (about two thirds of the start)."""
    import subprocess, sys
    code = ("import sys\nfrom PySide6.QtWidgets import QApplication\nfrom ursodata.qt import app as A, theme as T\na = QApplication([]); T.apply(a, 'dark'); w = A.Main(); w.show(); a.processEvents()\n"
            "print('slow:', sorted({'pandas', 'anndata', 'matplotlib', 'scipy', 'h5py'} & set(sys.modules)), flush=True)\nimport os; os._exit(0)")
    env = dict(os.environ, HOME=str(tmp_path), URSO_HOME=str(tmp_path / "u"), XDG_CONFIG_HOME=str(tmp_path / "c"), QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120); assert "slow: []" in r.stdout, r.stdout + r.stderr[-800:]


def test_spatialdata_option(win, tmp_path):
    """The SpatialData switch is there for spatial data only, and its file shows on the run map and on Results."""
    from test_spatial import hd_dir
    d = tmp_path / "brain"; hd_dir(d); win._set_mode("singlecell", False); win.f_zarr.setChecked(True); pump(.3); assert win.f_zarr_row.isHidden() and "zarr" not in win.formats()
    win._set_mode("spatial", False); win.load_template(); win.add_paths([str(d)]); pump(until=lambda: "8" in win.hd_data.btns and len(win.model.rows) == 1); win.hd_data.set(["8"]); win.go("options"); pump(.4)
    win.f_rds.setChecked(False); assert not win.f_zarr_row.isHidden() and win.formats() == ["h5ad", "zarr"]; pump(.3); assert ".zarr" in win.pv_txt["files"].text()
    if os.environ.get("SHOT"): win.resize(1400, 900); pump(.5); win.grab().save(os.environ["SHOT"] + "_opt.png")
    win.outdir.setText(str(tmp_path / "o")); win.run_state = ""; win.go("run"); win.draw_run(); pump(.3); assert any(f[0].endswith(".zarr") for f in win.run_map.files), win.run_map.files; win.run_job(False); pump(until=lambda: win.run_state in ("done", "failed"))
    assert win.run_state == "done" and win.job_rec.result["zarr"].endswith(".zarr") and win._map_file([f[0].rsplit(".")[-1] for f in win.run_map.files].index("zarr"))
    if os.environ.get("SHOT"): pump(.5); win.grab().save(os.environ["SHOT"] + "_run.png")
    win.go("results"); pump(.8); assert not win.res_files["zarr"].isHidden() and "read_zarr" in win.res_codes["zarr"].text.text().replace("\u200b", "")
    if os.environ.get("SHOT"): pump(1); win.grab().save(os.environ["SHOT"] + "_res.png")
    win.f_zarr.setChecked(False); win.f_rds.setChecked(True); win._set_mode("singlecell", False)


def test_small_buttons_have_a_shape(win):
    """Small buttons such as Copy are not plain text: the page color is not what is behind them."""
    from PySide6.QtWidgets import QPushButton
    from ursodata.qt import theme as T
    win.go("run"); pump(.2); b = next(b for b in win.findChildren(QPushButton) if b.objectName() == "link" and b.text() == "Copy" and b.isVisible()); im = b.grab().toImage()
    assert im.pixelColor(im.width() // 2, 3).name() == T.C["btn"].lower() != T.C["bg"].lower(); win.go("data")


def test_status_message_leaves_the_buttons_free(win):
    """In the middle at the bottom, never on Back, About this step or Next, also when it is long or the window is small."""
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtWidgets import QFrame, QPushButton
    size = win.size(); t = win.status
    for w, h in ((1400, 900), (win.minimumWidth(), max(win.minimumHeight(), 640))):
        win.resize(w, h); pump(.2)
        for page in ("data", "samples", "options", "run", "results"):
            for m, busy in (("Saved", ""), ("Saved " + "a long name " * 9, ""), ("", "Installing Seurat 5 (R)")):
                t.showMessage(m); t.set_busy(busy); win.go(page); pump(.1); r = t.geometry(); assert t.isVisible() and win.rect().contains(r), (page, m)
                for f in win.findChildren(QFrame, "foot"):
                    for b in f.findChildren(QPushButton) if f.isVisible() else (): assert not r.intersects(QRect(b.mapTo(win, QPoint(0, 0)), b.size())), (page, m, b.text())
        if os.environ.get("SHOT"): t.set_busy(""); win.go("data"); t.showMessage("Ready for a new project"); pump(.3); win.grab().save(f"{os.environ['SHOT']}_{w}.png")
    t.set_busy(""); t.clearMessage(); win.resize(size); win.go("data")
