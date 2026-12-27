"""The "Version X is available" bar above the pages, and its two Help menu items. See ursodata/updates.py."""
from __future__ import annotations
import sys, threading

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from .. import updates as U

KEY = "check_updates"      # QSettings: check when the app opens (on unless turned off)


class Updates(QObject):
    found = Signal(object, str)      # Release or None, error

    def __init__(self, win):
        super().__init__(win)
        self.win = win; self.release = None; self.busy = False; self.manual = False
        self.found.connect(self._show)
        self.bar = QFrame(); self.bar.setObjectName("updatebar"); self.bar.setVisible(False)
        self.bar.setStyleSheet("QFrame#updatebar { border: none; border-bottom: 1px solid palette(mid); background: palette(base); }")
        h = QHBoxLayout(self.bar); h.setContentsMargins(16, 8, 16, 8); h.setSpacing(10)
        self.text = QLabel(); self.text.setTextFormat(Qt.PlainText); self.text.setWordWrap(True); h.addWidget(self.text, 1)
        self.get = QPushButton("Download"); self.get.setObjectName("primary"); self.get.clicked.connect(self.download); h.addWidget(self.get)
        self.news = QPushButton("What's new"); self.news.clicked.connect(self.whats_new); h.addWidget(self.news)
        self.later = QPushButton("Later"); self.later.setToolTip("Hide this until ursoDATA opens again"); self.later.clicked.connect(self.bar.hide); h.addWidget(self.later)

    def wrap(self, w):
        """The window's content with the bar above it."""
        box = QWidget(); v = QVBoxLayout(box); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(self.bar); v.addWidget(w, 1); return box

    def add_menu(self, menu):
        menu.addAction("Check for updates…", lambda: self.check(True))
        a = menu.addAction("Check for updates when ursoDATA opens"); a.setCheckable(True); a.setChecked(self.enabled())
        a.toggled.connect(lambda on: self.win.settings.setValue(KEY, "1" if on else "0")); self.auto = a

    def enabled(self):
        return str(self.win.settings.value(KEY, "1")) != "0"

    def check_on_open(self):
        if self.enabled(): self.check(False)

    def check(self, manual):
        """Ask GitHub in the background, so a slow or missing network never holds up the window."""
        self.manual = self.manual or manual
        if manual: self.win.status.showMessage("Checking for updates…")
        if self.busy: return
        self.busy = True

        def work():
            rel, err = None, ""
            try: rel = U.latest_release()
            except Exception as e: err = str(getattr(e, "reason", "") or e) or type(e).__name__
            try: self.found.emit(rel, err)
            except RuntimeError: pass      # the window was closed meanwhile
        threading.Thread(target=work, daemon=True).start()

    def _show(self, rel, err):
        manual, self.manual, self.busy = self.manual, False, False
        if manual: self.win.status.clearMessage()
        have = U.current_version()
        if rel and U.is_newer(rel.version, have):
            self.release = rel
            self.text.setText(f"ursoDATA {rel.version} is available. You have {have}.")
            # a copy run from source is updated with git, so it gets the release page, not an installer
            self.get.setVisible(bool(rel.download) and getattr(sys, "frozen", False)); self.bar.setVisible(True)
        elif not manual: return            # nothing new, or offline: say nothing unless asked
        elif rel: QMessageBox.information(self.win, "Check for updates", f"You have the latest version of ursoDATA ({have}).")
        else: QMessageBox.warning(self.win, "Check for updates", f"Could not check for updates.\n\n{err}\n\nYou can also look at {U.PAGE}")

    def download(self):
        if QDesktopServices.openUrl(QUrl(self.release.download)):
            self.text.setText(f"ursoDATA {self.release.version} is downloading in your browser. When it is done, quit ursoDATA and "
                              "open the downloaded file to install it over this version.")
            self.get.setVisible(False)

    def whats_new(self): QDesktopServices.openUrl(QUrl(self.release.page))
