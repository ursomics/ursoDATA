"""Local web UI (Flask). Start with:  ud web   (default http://127.0.0.1:8765)
For remote use (AWS EC2) bind to 0.0.0.0 -- a random access token is then required (printed at start)."""
from __future__ import annotations
from .. import help as _help
import io, json, os, secrets, shutil, subprocess, sys, tempfile
from pathlib import Path
import pandas as pd
from flask import Flask, jsonify, request, send_file, send_from_directory, abort, make_response

from .. import metadata as M, references as R, jobs as J
from ..config import Job, CHEMISTRIES
from ..tools import detect_tools, TOOLS, r_has_seurat, install_info, install_tools

STATIC = Path(__file__).parent / "static"


def create_app(token: str | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 ** 3

    @app.before_request
    def _auth():
        if not token:
            return
        if request.args.get("token") == token or request.cookies.get("urso_token") == token:
            return
        abort(401)

    @app.after_request
    def _cookie(resp):
        if token and request.args.get("token") == token:
            resp.set_cookie("urso_token", token, httponly=True, samesite="Strict")
        return resp

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/favicon.ico")
    def favicon():
        return send_from_directory(STATIC, "favicon.ico")

    @app.get("/logo.png")
    def logo():
        return send_from_directory(STATIC, "logo.png")

    @app.get("/apple-touch-icon.png")
    def apple_touch_icon():
        return send_from_directory(STATIC, "apple-touch-icon.png")

    @app.get("/api/state")
    def state():
        return jsonify(
            tools={k: bool(v) for k, v in detect_tools().items()}, tool_desc=TOOLS, seurat=r_has_seurat(), help=_help.as_dict(),
            refs=R.list_refs(), templates={k: {"label": M.TEMPLATE_LABELS[k], "columns": M.TEMPLATES[k]} for k in M.TEMPLATES},
            chemistries=list(CHEMISTRIES), home=str(Path.home()), cwd=os.getcwd(), job_defaults=Job().to_dict(),
            installer=install_info(), native_pick=_native_pick_ok(), system=__import__('ursodata.sysinfo', fromlist=['x']).summary())

    @app.get("/api/template/<kind>")
    def template(kind):
        n = int(request.args.get("n", 4))
        return jsonify(columns=list(M.blank(kind, 0).columns), rows=M.blank(kind, n).to_dict("records"))

    @app.post("/api/metadata/validate")
    def validate():
        d = request.get_json()
        df = pd.DataFrame(d["rows"])
        return jsonify(issues=M.validate(df, d["kind"], d.get("check_paths", False)))

    @app.post("/api/metadata/export")
    def export():
        d = request.get_json()
        df = pd.DataFrame(d["rows"], columns=d.get("columns") or None)
        fmt = d.get("format", "csv")
        buf = io.BytesIO()
        if fmt == "xlsx":
            df.to_excel(buf, index=False); mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            sep = "\t" if fmt == "tsv" else ","
            buf.write(df.to_csv(sep=sep, index=False).encode()); mime = "text/tab-separated-values" if fmt == "tsv" else "text/csv"
        buf.seek(0)
        return send_file(buf, mimetype=mime, as_attachment=True, download_name=f"sample_metadata.{fmt}")

    @app.post("/api/metadata/import")
    def imp():
        f = request.files["file"]
        suffix = Path(f.filename).suffix or ".csv"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as t:
            f.save(t.name)
        try:
            df = M.read_sheet(t.name)
        finally:
            os.unlink(t.name)
        return jsonify(columns=list(df.columns), rows=df.to_dict("records"))

    @app.post("/api/metadata/scan")
    def scan():
        d = request.get_json()
        try:
            df = M.scan_folder(d["kind"], d["folder"])
            rows = df.to_dict("records")
            vdj = []
            if d["kind"] == "singlecell_fastq": rows, vdj = M.split_vdj_fastq(rows)      # BCR / TCR reads are not samples of their own
            if d["kind"].startswith("singlecell"): vdj += M.find_vdj(d["folder"], rows)
        except Exception as e:
            return jsonify(error=str(e)), 400
        types = [M.input_type(d["kind"], r) for r in rows]
        return jsonify(columns=list(df.columns), rows=rows, vdj=vdj, types=types)

    # ---- native OS file/folder picker (only when the browser runs on the same machine as the server) ----
    def _native_pick_ok() -> bool:
        if request.remote_addr not in ("127.0.0.1", "::1"):
            return False
        if sys.platform == "darwin":
            return shutil.which("osascript") is not None
        if sys.platform.startswith("linux"):
            return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and shutil.which("zenity") is not None
        return False

    def _prewarm_picker():
        """Load the AppleScript machinery into the OS cache so the first Finder dialog opens faster."""
        if sys.platform == "darwin" and shutil.which("osascript"):
            import threading
            threading.Thread(target=lambda: subprocess.run(["osascript", "-e", "return 1"], capture_output=True, timeout=30),
                             daemon=True).start()

    _prewarm_picker()

    @app.get("/api/native_pick")
    def native_pick():
        if not _native_pick_ok():
            return jsonify(unavailable=True)
        folder = request.args.get("kind", "folder") == "folder"
        multi = folder and request.args.get("multi") == "1"
        start = Path(request.args.get("start") or Path.home()).expanduser()
        if start.is_file():
            start = start.parent
        if not start.is_dir():
            start = Path.home()
        try:
            if sys.platform == "darwin":
                what = "choose folder" if folder else "choose file"
                prompt = "Choose a folder" if folder else "Choose a file"
                if multi:
                    prompt = "Choose one or more folders (Cmd-click to pick several)"
                    lines = [f'set fs to (choose folder with prompt "{prompt}" default location (POSIX file {json.dumps(str(start))}) with multiple selections allowed)',
                             'set out to ""', 'repeat with f in fs', 'set out to out & (POSIX path of f) & linefeed', 'end repeat', 'return out']
                    args = ["osascript", "-e", "activate"]
                    for ln in lines:
                        args += ["-e", ln]
                else:
                    script = f'POSIX path of ({what} with prompt "{prompt}" default location (POSIX file {json.dumps(str(start))}))'
                    args = ["osascript", "-e", "activate", "-e", script]
                r = subprocess.run(args, capture_output=True, text=True, timeout=900)
                if r.returncode != 0:
                    if "-128" in r.stderr:  # user pressed Cancel
                        return jsonify(cancelled=True)
                    return jsonify(unavailable=True, error=r.stderr.strip())
            else:
                cmd = ["zenity", "--file-selection", f"--filename={start}/"] + (["--directory"] if folder else []) + (["--multiple", "--separator=\n"] if multi else [])
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
                if r.returncode == 1:
                    return jsonify(cancelled=True)
                if r.returncode != 0:
                    return jsonify(unavailable=True, error=r.stderr.strip())
        except (OSError, subprocess.TimeoutExpired) as e:
            return jsonify(unavailable=True, error=str(e))
        _prewarm_picker()
        paths = [x.rstrip("/") if len(x) > 1 else x for x in (ln.strip() for ln in r.stdout.splitlines()) if x]
        if multi:
            return jsonify(paths=paths, path=paths[0] if paths else "")
        return jsonify(path=paths[0] if paths else "")

    @app.get("/api/browse")
    def browse():
        p = Path(request.args.get("path") or Path.home()).expanduser()
        if p.is_file():
            p = p.parent
        if not p.exists():
            return jsonify(error=f"{p} does not exist"), 400
        items = []
        try:
            for c in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                if c.name.startswith("."):
                    continue
                items.append(dict(name=c.name, dir=c.is_dir(), path=str(c)))
        except PermissionError:
            return jsonify(error="Permission denied"), 403
        return jsonify(path=str(p), parent=str(p.parent), items=items[:1000])

    @app.post("/api/refs/fetch")
    def refs_fetch():
        d = request.get_json()
        rec = _bg(lambda log: R.fetch(d["name"], d.get("release") or None, log=log), f"Download reference {d['name']}")
        return jsonify(job=rec)

    @app.post("/api/refs/add")
    def refs_add():
        name = request.form["name"]; species = request.form.get("species", "other")
        tmp = Path(tempfile.mkdtemp(prefix="urso_ref_"))
        paths = {}
        for k in ("fasta", "gtf"):
            if request.files.get(k) and request.files[k].filename:
                fn = tmp / Path(request.files[k].filename).name
                request.files[k].save(fn); paths[k] = str(fn)
            elif request.form.get(k + "_path"):
                paths[k] = request.form[k + "_path"]
        if "fasta" not in paths or "gtf" not in paths:
            return jsonify(error="Provide both a FASTA and a GTF (upload or server path)"), 400
        try:
            m = R.add_custom(name, paths["fasta"], paths["gtf"], species)
        except Exception as e:
            return jsonify(error=str(e)), 400
        return jsonify(ref=m)

    @app.post("/api/tools/install")
    def tools_install():
        names = (request.get_json() or {}).get("names") or []
        info = install_info()
        if not info["available"]:
            return jsonify(error=info["reason"]), 400
        if not names or any(n not in info["packages"] for n in names):
            return jsonify(error=f"Unknown tool(s): {names}"), 400
        return jsonify(job=_bg(lambda log: install_tools(names, log=log), "Install " + ", ".join(names)))

    @app.post("/api/refs/combine")
    def refs_combine():
        parts = (request.get_json() or {}).get("parts") or []
        ready = {r["name"] for r in R.list_refs() if r["ready"] and not r.get("combined")}
        if len(parts) < 2 or any(p not in ready for p in parts):
            return jsonify(error="Pick at least two installed references"), 400
        return jsonify(job=_bg(lambda log: R.build_combined(parts, log=log), "Combine references " + " + ".join(parts)), name="+".join(parts))

    @app.post("/api/refs/install")
    def refs_install():
        """Install a built-in reference (human/mouse/rat/pig/macaque) from the user's own FASTA + GTF instead of downloading."""
        name = request.form.get("name", "")
        if name not in R.registry():
            return jsonify(error=f"Unknown built-in reference '{name}'"), 400
        tmp = None; paths = {}
        for k in ("fasta", "gtf"):
            if request.files.get(k) and request.files[k].filename:
                tmp = tmp or Path(tempfile.mkdtemp(prefix="urso_ref_"))
                fn = tmp / Path(request.files[k].filename).name
                request.files[k].save(fn); paths[k] = str(fn)
            elif request.form.get(k + "_path", "").strip():
                paths[k] = request.form[k + "_path"].strip()
        if "fasta" not in paths or "gtf" not in paths:
            return jsonify(error="Provide both a genome FASTA and a GTF (upload or pick a file on this computer)"), 400

        def work(log):
            try:
                R.install_builtin(name, paths["fasta"], paths["gtf"], log=log)
            finally:
                if tmp:
                    import shutil
                    shutil.rmtree(tmp, ignore_errors=True)
        return jsonify(job=_bg(work, f"Install reference {name} from files"))

    @app.post("/api/refs/index")
    def refs_index():
        d = request.get_json()
        rec = _bg(lambda log: R.build_index(d["name"], d["tool"], int(d.get("threads", 8)), log=log, variant=d.get("variant", "standard")),
                  f"Index {d['name']} / {d['tool']}")
        return jsonify(job=rec)

    @app.post("/api/jobs")
    def jobs_start():
        d = request.get_json()
        job = Job.from_dict(d)
        if not job.samples:
            return jsonify(error="No samples in the sheet"), 400
        rec = J.start(job)
        return jsonify(id=rec.id)

    @app.get("/api/jobs/<jid>")
    def jobs_get(jid):
        rec = J.JOBS.get(jid) or abort(404)
        return jsonify(rec.summary(int(request.args.get("since", 0))))

    @app.get("/api/jobs/<jid>/download/<kind>")
    def jobs_dl(jid, kind):
        rec = J.JOBS.get(jid) or abort(404)
        p = rec.result.get(kind)
        if not p or not Path(p).exists():
            abort(404)
        return send_file(p, as_attachment=True)

    @app.get("/api/jobs/<jid>/qc")
    def jobs_qc(jid):
        rec = J.JOBS.get(jid) or abort(404)
        qc = Path(rec.job.outdir) / "qc"
        from ..report.results import Results
        try: R_ = Results(rec.job.outdir); files = sorted(str(p.relative_to(qc)) for p in ([R_.multiqc] if R_.multiqc else []) + R_.fastqc_html())
        except Exception: files = []
        return jsonify(files=files)

    @app.get("/api/jobs/<jid>/qc/<path:rel>")
    def jobs_qc_file(jid, rel):
        rec = J.JOBS.get(jid) or abort(404)
        qc = (Path(rec.job.outdir) / "qc").resolve()
        p = (qc / rel).resolve()
        if qc not in p.parents or not p.exists():
            abort(404)
        return send_file(p)

    # generic background tasks (reference download / index) use the job table
    def _bg(fn, title):
        import threading, uuid, time
        from ..jobs import JobRecord
        rec = JobRecord(Job(name=title)); J.JOBS[rec.id] = rec; rec.status = "running"

        def t():
            try:
                fn(rec.write); rec.status = "done"
            except BaseException as e:  # noqa
                rec.error = f"{type(e).__name__}: {e}"; rec.write("ERROR: " + rec.error); rec.status = "failed"
            rec.ended = time.time()
        threading.Thread(target=t, daemon=True).start()
        return rec.id

    return app


def serve(host="127.0.0.1", port=8765, open_browser=True):
    token = None
    if host not in ("127.0.0.1", "localhost"):
        token = os.environ.get("URSO_TOKEN") or secrets.token_urlsafe(16)
        print(f"\nRemote mode: open  http://<server-address>:{port}/?token={token}\n"
              "Tip (AWS EC2): keep the port closed and use an SSH tunnel instead:  ssh -L 8765:localhost:8765 user@ec2-host\n", flush=True)
    app = create_app(token)
    if open_browser and host in ("127.0.0.1", "localhost"):
        import threading, webbrowser
        threading.Timer(1.0, lambda: webbrowser.open(f"http://{host}:{port}/")).start()
    print(f"ursoDATA web UI on http://{host}:{port}", flush=True)
    app.run(host=host, port=port, threaded=True, debug=False)


def main():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(); serve(a.host, a.port, not a.no_browser)


if __name__ == "__main__":
    main()
