import io, json, os, sys, urllib.error
import pytest
from ursodata import updates as U

BASE = "https://github.com/ursomics/ursoDATA/releases/download/v9.0.0/ursoDATA-9.0.0"
FILES = ["-mac-arm64.dmg", "-mac-intel.dmg", "-windows-setup.exe", "-linux-amd64.deb", "-linux-x86_64.AppImage", "-linux-x86_64.tar.gz"]


class Resp(io.BytesIO):
    url = U.PAGE + "/tag/v9.0.0"
    def geturl(self): return self.url


def api(assets, tag="v9.0.0"):
    return lambda req, timeout=None: Resp(json.dumps({"tag_name": tag, "assets": [{"browser_download_url": a} for a in assets]}).encode())


def test_version_compare():
    assert U.is_newer("v0.1.10", "0.1.9") and U.is_newer("0.2", "0.1.99")
    assert not U.is_newer("0.1.9", "0.1.10") and not U.is_newer("0.2.0", "0.2")
    assert not U.is_newer("nightly", "0.1.0") and not U.is_newer("0.2", "")


def test_running_version_is_the_one_in_pyproject():
    import ursodata
    assert U._key(ursodata.__version__) and ursodata.__version__ != "0.1.0"


@pytest.mark.parametrize("system,machine,env,exe,want", [
    ("darwin", "arm64", {}, "x", FILES[0]), ("darwin", "x86_64", {}, "x", FILES[1]), ("win32", "AMD64", {}, "x", FILES[2]),
    ("linux", "x86_64", {}, "/opt/ursodata/ursoDATA", FILES[3]), ("linux", "x86_64", {"APPIMAGE": "/a"}, "x", FILES[4]),
    ("linux", "x86_64", {}, "/home/u/ursoDATA", FILES[5]), ("linux", "aarch64", {}, "x", "")])
def test_installer_for_each_computer(system, machine, env, exe, want):
    assert U.installer_suffix(system, machine, env, exe) == want


def test_latest_release(monkeypatch):
    monkeypatch.setattr(U, "installer_suffix", lambda: "-mac-arm64.dmg")
    monkeypatch.setattr("ursodata.net.urlopen", api([BASE + f for f in FILES]))
    r = U.latest_release(); assert (r.version, r.download) == ("9.0.0", BASE + "-mac-arm64.dmg") and r.page.endswith("/tag/v9.0.0")
    monkeypatch.setattr("ursodata.net.urlopen", api(["https://evil.example/ursoDATA-9.0.0-mac-arm64.dmg"]))
    assert U.latest_release().download == ""
    monkeypatch.setattr("ursodata.net.urlopen", api([], tag="v9/../../x"))
    with pytest.raises(ValueError): U.latest_release()


def test_falls_back_to_the_web_page_when_the_api_is_refused(monkeypatch):
    def urlopen(req, timeout=None):
        if "api.github.com" in req.full_url: raise urllib.error.HTTPError(req.full_url, 403, "rate limit", {}, None)
        return Resp()
    monkeypatch.setattr("ursodata.net.urlopen", urlopen)
    r = U.latest_release(); assert (r.version, r.download) == ("9.0.0", "")


# ---- the bar in the desktop app
@pytest.fixture
def win(monkeypatch, tmp_path):
    pytest.importorskip("PySide6"); monkeypatch.setenv("QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen"))
    try:
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication, QMainWindow, QStatusBar, QLabel
    except ImportError as e: pytest.skip(f"Qt can't start here: {e}")
    from ursodata.qt import update_bar as B
    app = QApplication.instance() or QApplication([])
    w = QMainWindow(); w.settings = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat); w.status = QStatusBar(); w.setStatusBar(w.status)
    w.updates = B.Updates(w); w.setCentralWidget(w.updates.wrap(QLabel("page"))); w.updates.add_menu(w.menuBar().addMenu("Help"))
    w.boxes = []
    for k in ("information", "warning"): monkeypatch.setattr(B.QMessageBox, k, lambda *a, k=k: w.boxes.append((k, a[2])))
    monkeypatch.setattr(B.QDesktopServices, "openUrl", lambda u: w.boxes.append(("open", u.toString())) or True)
    def wait():
        import time
        t = time.time()
        while w.updates.busy and time.time() - t < 10: app.processEvents()
        assert not w.updates.busy
    w.wait = wait; w.show(); return w


def test_bar_shows_a_new_version(win, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(U, "latest_release", lambda: U.Release("9.0.0", U.PAGE + "/tag/v9.0.0", BASE + "-mac-arm64.dmg"))
    win.updates.check_on_open(); win.wait()
    assert win.updates.bar.isVisible() and "9.0.0 is available" in win.updates.text.text() and win.updates.get.isVisible() and not win.boxes
    win.updates.news.click(); win.updates.get.click()
    assert win.boxes == [("open", U.PAGE + "/tag/v9.0.0"), ("open", BASE + "-mac-arm64.dmg")]
    win.updates.later.click(); assert not win.updates.bar.isVisible()


def test_quiet_when_up_to_date_or_offline_unless_asked(win, monkeypatch):
    def offline(): raise urllib.error.URLError("no network")
    for f, kind in ((lambda: U.Release(U.current_version(), ""), "information"), (offline, "warning")):
        monkeypatch.setattr(U, "latest_release", f); win.boxes.clear()
        win.updates.check_on_open(); win.wait(); assert not win.boxes and not win.updates.bar.isVisible()
        win.updates.check(True); win.wait(); assert [b[0] for b in win.boxes] == [kind]


def test_automatic_check_can_be_turned_off(win, monkeypatch):
    calls = []; monkeypatch.setattr(U, "latest_release", lambda: calls.append(1) or U.Release(U.current_version(), ""))
    assert win.updates.auto.isChecked(); win.updates.auto.setChecked(False)
    win.updates.check_on_open(); assert not win.updates.busy and not calls
    win.updates.check(True); win.wait(); assert calls
