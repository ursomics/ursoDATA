"""ursoDATA desktop app: the web UI (dark theme) in its own native window, with native Open / Save panels.

Run:  ud desktop             (needs:  pip install pywebview  — bundled in the packaged ursoDATA.app)
      ud desktop --classic   (the Tkinter app)
Without pywebview it falls back to opening the web UI in your browser.
"""
from __future__ import annotations
import base64, os, socket, subprocess, sys, threading, urllib.request, webbrowser
from pathlib import Path

MAC = sys.platform == "darwin"


def _login_path():
    """Apps started from Finder get a bare PATH; borrow the user's shell PATH so STAR, Rscript, conda … are found."""
    extra = []
    if MAC:
        try:
            sh = os.environ.get("SHELL") or "/bin/zsh"
            r = subprocess.run([sh, "-ilc", "printf %s \"$PATH\""], capture_output=True, text=True, timeout=15)
            extra += [p for p in r.stdout.strip().splitlines()[-1].split(":") if p] if r.stdout.strip() else []
        except Exception:
            pass
        h = Path.home()
        extra += [str(h / d / "bin") for d in ("miniforge3/envs/ursodata", "mambaforge/envs/ursodata", "miniconda3/envs/ursodata",
                                               "anaconda3/envs/ursodata", "miniforge3/envs/ursoobject", "miniconda3/envs/ursoobject", "miniforge3", "mambaforge", "miniconda3")]
        extra += ["/opt/homebrew/bin", "/usr/local/bin", "/Library/Frameworks/R.framework/Resources/bin"]
    cur = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys([p for p in cur if p] + [p for p in extra if Path(p).is_dir()]))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


def _start_server(port: int):
    from werkzeug.serving import make_server
    from ..web.server import create_app
    srv = make_server("127.0.0.1", port, create_app(None), threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class Api:
    """Called from the page as window.pywebview.api.*: native Open / Save panels and links that leave the app."""
    def __init__(self, base: str):
        self.base = base; self.window = None

    def _dlg(self, kind):
        import webview
        FD = getattr(webview, "FileDialog", None)
        return getattr(FD, kind) if FD else getattr(webview, kind + "_DIALOG")

    def pick(self, kind: str = "folder", start: str = ""):
        d = start if start and Path(start).expanduser().is_dir() else (str(Path(start).expanduser().parent) if start and Path(start).expanduser().exists() else str(Path.home()))
        r = self.window.create_file_dialog(self._dlg("FOLDER" if kind == "folder" else "OPEN"), directory=d)
        if not r:
            return ""
        p = r[0] if isinstance(r, (list, tuple)) else r
        return p.rstrip("/") if len(p) > 1 else p

    def _ask_save(self, name: str):
        r = self.window.create_file_dialog(self._dlg("SAVE"), directory=str(Path.home() / "Downloads"), save_filename=name)
        return (r[0] if isinstance(r, (list, tuple)) else r) or None

    def save_file(self, name: str, b64: str):
        p = self._ask_save(name)
        if not p:
            return ""
        Path(p).write_bytes(base64.b64decode(b64)); return p

    def save_url(self, path: str, name: str):
        p = self._ask_save(name)
        if not p:
            return ""
        with urllib.request.urlopen(self.base + path) as r, open(p, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        return p

    def open_external(self, url: str):
        webbrowser.open(url if url.startswith("http") else self.base + url); return True

    def reveal(self, path: str):
        if MAC:
            subprocess.Popen(["open", "-R", path])
        return True


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--classic" in argv:
        from .app import main as classic
        return classic()
    _login_path()
    port = _free_port(); base = f"http://127.0.0.1:{port}"
    _start_server(port)
    try:
        import webview
    except ImportError:
        print("pywebview is not installed, so ursoDATA opens in your browser instead.\n"
              "For its own window:  pip install pywebview   then run  ud desktop  again.\n"
              f"ursoDATA is running on {base}  (Ctrl+C to quit)", flush=True)
        webbrowser.open(base + "/")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        return
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception:
        pass
    api = Api(base)
    api.window = webview.create_window("ursoDATA", base + "/?app=1", js_api=api, width=1360, height=900, min_size=(1000, 680),
                                       background_color="#1e1e1e", text_select=True)
    from ..paths import data_home
    store = data_home() / "webview"; store.mkdir(parents=True, exist_ok=True)
    webview.start(private_mode=False, storage_path=str(store))


if __name__ == "__main__":
    main()
