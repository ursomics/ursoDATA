"""Command line interface:  ursodata <command>"""
from __future__ import annotations
import argparse, json, os, sys
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog=(os.path.basename(sys.argv[0]) if os.path.basename(sys.argv[0]) in ("ud", "uo", "ursodata", "ursoobject") else "ud"), description="Build Seurat v5 .rds and AnnData .h5ad objects from FASTQ or pipeline output.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="run a job (JSON/YAML job file, or flags)")
    b.add_argument("--job", help="job file (.json/.yaml)")
    b.add_argument("--samples", help="sample metadata sheet (.csv/.tsv/.xlsx)")
    b.add_argument("--assay", choices=["bulk", "singlecell", "spatial"], default=None)
    b.add_argument("--source", help="cellranger|starsolo|kallisto|alevin|spaceranger|counts|fastq")
    b.add_argument("--backend", help="FASTQ backend: starsolo|kallisto|alevin | star|hisat2|salmon|kallisto")
    b.add_argument("--reference", help="reference name (human, mouse, pig, rhesus_macaque or a custom one)")
    b.add_argument("--fasta"); b.add_argument("--gtf")
    b.add_argument("-o", "--outdir"); b.add_argument("--name"); b.add_argument("--file-name", help="output file base name (default: --name)")
    b.add_argument("--threads", type=int); b.add_argument("--mem-gb", type=int)
    b.add_argument("--formats", help="comma list: h5ad,rds,zarr (zarr: SpatialData, spatial data only)")
    b.add_argument("--no-unspliced", action="store_true", help="skip spliced/unspliced layers")
    b.add_argument("--kb-workflow", choices=["standard", "nac", "lamanno"])
    b.add_argument("--no-fastqc", action="store_true")
    b.add_argument("--gene-names", help="row names: symbol (default), ensembl, or a GTF gene attribute such as entrez_id")
    b.add_argument("--celltype-reference"); b.add_argument("--celltype-label-key"); b.add_argument("--celltype-markers")
    b.add_argument("--dry-run", action="store_true", help="print the commands without running them")

    r = sub.add_parser("ref", help="reference genomes")
    rs = r.add_subparsers(dest="rcmd", required=True)
    rs.add_parser("list")
    f = rs.add_parser("fetch"); f.add_argument("name"); f.add_argument("--release"); f.add_argument("--force", action="store_true", help="re-download even if installed")
    a = rs.add_parser("add", help="register your own FASTA + GTF")
    a.add_argument("name"); a.add_argument("--fasta", required=True); a.add_argument("--gtf", required=True); a.add_argument("--species", default="other")
    c = rs.add_parser("check", help="test that built-in download URLs respond"); c.add_argument("name", nargs="?")
    cb = rs.add_parser("combine", help="combine installed references for mixed-species samples, e.g.: combine human pig")
    cb.add_argument("names", nargs="+"); cb.add_argument("--name", help="name of the combined reference (default: human+pig)")
    i = rs.add_parser("index", help="build an aligner index")
    i.add_argument("name"); i.add_argument("tool", choices=["star", "hisat2", "salmon", "kallisto", "kb", "simpleaf"])
    i.add_argument("--threads", type=int, default=8); i.add_argument("--variant", default="standard", choices=["standard", "nac", "lamanno", "unspliced"])
    i.add_argument("--dry-run", action="store_true")

    m = sub.add_parser("metadata", help="metadata sheet helpers")
    ms = m.add_subparsers(dest="mcmd", required=True)
    t = ms.add_parser("template"); t.add_argument("kind"); t.add_argument("-o", "--out", required=True); t.add_argument("-n", type=int, default=4)
    v = ms.add_parser("validate"); v.add_argument("kind"); v.add_argument("sheet"); v.add_argument("--check-paths", action="store_true")

    sub.add_parser("tools", help="show which external tools are installed")
    pk = sub.add_parser("packages", help="methods and packages report (manuscript-style methods, versions, settings) for a results folder, as .docx or .pdf")
    pk.add_argument("outdir", nargs="?", help="output folder of a run (omit for packages and this computer only)")
    pk.add_argument("--format", choices=["docx", "pdf"], default="pdf"); pk.add_argument("--all", action="store_true", help="list every package, not only the ones the run used")
    pk.add_argument("--parts", help="only these parts, separated by commas: methods, references, check, packages, tools, settings, computer"); pk.add_argument("-o", "--out", help="file to write")
    ch = sub.add_parser("chemistry", help="detect the 10x chemistry of a FASTQ folder"); ch.add_argument("fastq_dir"); ch.add_argument("--prefix"); ch.add_argument("--whitelist-dir")
    wl = sub.add_parser("whitelist", help="download 10x barcode whitelists (no name = list them)"); wl.add_argument("name", nargs="?"); wl.add_argument("-o", "--outdir")
    d = sub.add_parser("demo", help="create tiny synthetic example data and build both objects from it")
    d.add_argument("-o", "--outdir", default="ursodata_demo")
    w = sub.add_parser("web", help="start the web UI"); w.add_argument("--host", default="127.0.0.1"); w.add_argument("--port", type=int, default=8765)
    dk = sub.add_parser("desktop", help="start the desktop app (Qt; needs PySide6)"); dk.add_argument("--web", action="store_true", help="the web UI in its own window (pywebview) instead"); dk.add_argument("--classic", action="store_true", help="the Tkinter app instead")

    args = ap.parse_args(argv)
    if args.cmd == "chemistry":
        from .chemistry import detect
        r = detect(args.fastq_dir, args.prefix, args.whitelist_dir)
        print(f"{r['chem']}  ({r['label']})  R1 {r['r1_len']} bp  {r['end'] or ''}\n  whitelist: {r['whitelist']}\n  {r['note']}")
        for k, v in r["hits"].items(): print(f"  {k}: {v:.1%} of barcodes")
        return
    if args.cmd == "whitelist":
        from .chemistry import WHITELISTS, download_whitelist, find_whitelist
        if not args.name:
            for k, (mb, what) in WHITELISTS.items():
                p = find_whitelist(k, args.outdir); print(f"{k:26s} {mb:3d} MB  {what:24s} {p or 'not downloaded'}")
            return
        name = args.name if args.name.endswith(".txt") else args.name.replace(".gz", "")
        print(download_whitelist(name, args.outdir)); return
    if args.cmd == "packages":
        from .report import session, Results
        res = Results(args.outdir) if args.outdir else None
        print(session.build(res, args.format, out=args.out, only_used=not args.all, parts=[x.strip() for x in args.parts.split(",") if x.strip()] if args.parts is not None else None)); return
    if args.cmd == "tools":
        from .tools import detect_tools, TOOLS, r_has_seurat
        for k, v in detect_tools().items():
            print(f"{'OK     ' if v else 'missing'}  {k:14s} {TOOLS[k]}" + (f"  [{v}]" if v else ""))
        print(f"{'OK     ' if r_has_seurat() else 'missing'}  Seurat (R)     Seurat >= 5 R package")
    elif args.cmd == "demo":
        from . import demo_data as D, metadata as M
        from .config import Job
        from .build import build_objects
        root = Path(args.outdir).resolve(); root.mkdir(parents=True, exist_ok=True)
        D.starsolo_dir(root / "ctrl"); D.starsolo_dir(root / "treated", nc=70, seed=9); g = D.gtf_file(root / "genes.gtf")
        sheet = M.blank("singlecell_processed", 2); sheet["path"] = [str(root / "ctrl"), str(root / "treated")]; sheet["sample_id"] = ["ctrl", "treated"]; sheet["condition"] = ["ctrl", "treated"]
        M.write_sheet(sheet, root / "sample_metadata.csv")
        res = build_objects(Job(name="demo", outdir=str(root / "out"), source="starsolo", samples=sheet.to_dict("records"), gtf=str(g), reference="demo"))
        for w in res.get("warnings", []): print("WARNING:", w)
        print("demo data + sample sheet in", root)
    elif args.cmd == "ref":
        from . import references as R
        if args.rcmd == "list":
            for x in R.list_refs():
                print(f"{x['name']:18s} {'installed' if x['ready'] else 'not downloaded':15s} {x['label']}")
        elif args.rcmd == "fetch":
            R.fetch(args.name, args.release, force=args.force); print("done")
        elif args.rcmd == "add":
            R.add_custom(args.name, args.fasta, args.gtf, args.species); print("registered")
        elif args.rcmd == "combine":
            print(R.build_combined(args.names, args.name)["name"])
        elif args.rcmd == "check":
            print(json.dumps(R.check_urls(args.name), indent=2))
        elif args.rcmd == "index":
            print(R.build_index(args.name, args.tool, args.threads, variant=args.variant, dry_run=args.dry_run))
    elif args.cmd == "metadata":
        from . import metadata as M
        if args.mcmd == "template":
            M.write_sheet(M.blank(args.kind, args.n), args.out); print(f"wrote {args.out}")
        else:
            df = M.read_sheet(args.sheet); iss = M.validate(df, args.kind, args.check_paths)
            for x in iss:
                print(f"[{x['level']}] row {x['row'] if x['row'] is not None else '-'} {x['column']}: {x['message']}")
            sys.exit(1 if any(x["level"] == "error" for x in iss) else 0)
    elif args.cmd == "web":
        from .web.server import serve; serve(args.host, args.port)
    elif args.cmd == "desktop":
        if args.classic or args.web:
            from .desktop.window import main as dm; dm(["--classic"] if args.classic else [])
        else:
            try:
                from .qt.app import main as qm
            except ImportError:
                print("The desktop app needs PySide6:  pip install PySide6   (or: ud desktop --web / --classic)"); sys.exit(1)
            sys.exit(qm([]))
    elif args.cmd == "build":
        from .config import Job
        from .build import build_objects
        from . import metadata as M
        job = Job.load(args.job) if args.job else Job()
        for k in ("assay", "source", "backend", "reference", "fasta", "gtf", "outdir", "name", "file_name", "threads", "kb_workflow",
                  "celltype_reference", "celltype_label_key", "celltype_markers", "gene_names"):
            v = getattr(args, k, None)
            if v: setattr(job, k, v)
        if args.mem_gb: job.mem_gb = args.mem_gb
        if args.formats: job.formats = args.formats.split(",")
        if args.no_unspliced: job.include_unspliced = False
        if args.no_fastqc: job.fastqc = False
        if args.dry_run: job.dry_run = True
        if args.samples:
            job.samples = M.read_sheet(args.samples).to_dict("records")
        res = build_objects(job)
        for w in res.get("warnings", []): print("WARNING:", w)
        for k in ("h5ad", "rds", "zarr"):
            if k in res: print(f"{k}: {res[k]}")


if __name__ == "__main__":
    main()
