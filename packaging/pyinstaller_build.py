"""Shared PyInstaller step for the ursoDATA desktop app on macOS, Windows and Linux.

    python packaging/pyinstaller_build.py            -> dist/app/ursoDATA(.app)
Run it from the environment that has ursodata, PySide6 installed: everything is bundled.
Platform scripts call this, then sign / make the installer:  macos/build_app.sh, windows/build.ps1, linux/build_appimage.sh
"""
import os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; HERE = ROOT / "packaging"


def main():
    icon = {"darwin": HERE / "macos" / "ursoDATA.icns", "win32": HERE / "windows" / "ursoDATA.ico"}.get(sys.platform, HERE / "linux" / "ursoDATA.png")
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--log-level", "WARN",
            "--name", "ursoDATA", "--icon", str(icon),
            "--distpath", str(ROOT / "dist" / "app"), "--workpath", str(ROOT / "build" / "app"), "--specpath", str(ROOT / "build" / "app"),
            "--collect-all", "ursodata", "--copy-metadata", "anndata", "--collect-submodules", "zarr", "--copy-metadata", "zarr", "--collect-submodules", "numcodecs", "--copy-metadata", "numcodecs",
            "--collect-data", "pptx", "--collect-data", "docx", "--copy-metadata", "ursodata",
            "--exclude-module", "tkinter", "--exclude-module", "webview", "--exclude-module", "PySide6.QtWebEngineCore",
            "--exclude-module", "PySide6.Qt3DCore", "--exclude-module", "PySide6.QtQuick", "--exclude-module", "PySide6.QtQml",
            "--exclude-module", "PySide6.QtMultimedia", "--exclude-module", "PySide6.QtCharts", "--exclude-module", "PySide6.QtPdf"]
    if sys.platform == "darwin":
        args += ["--osx-bundle-identifier", "com.ursosoft.ursodata"]
    args += ["--exclude-module", "scanpy"]   # PCA / UMAP / clustering is not part of ursoDATA
    args.append(str(HERE / "entry.py"))
    print(" ".join(args)); subprocess.check_call(args, cwd=ROOT)


if __name__ == "__main__":
    main()
