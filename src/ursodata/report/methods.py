"""Methods text and references for a run, from job.json / run_summary.json and the finished files.

methods() is the short paragraph for slides and figure reports. full() is the Methods section of a manuscript: titled
paragraphs in past tense, with settings, versions and numbered references, and only about what the run did.
References were checked against PubMed (matplotlib, pandas and anndata are not in PubMed)."""
from __future__ import annotations
import re
from pathlib import Path

REFS = {
    "starsolo": "Kaminow B, Yunusov D, Dobin A. STARsolo: accurate, fast and versatile mapping/quantification of single-cell and single-nucleus RNA-seq data. bioRxiv 2021. doi:10.1101/2021.05.05.442755",
    "star": "Dobin A, Davis CA, Schlesinger F, et al. STAR: ultrafast universal RNA-seq aligner. Bioinformatics. 2013;29(1):15-21. doi:10.1093/bioinformatics/bts635",
    "kallisto": "Melsted P, Booeshaghi AS, Liu L, et al. Modular, efficient and constant-memory single-cell RNA-seq preprocessing. Nat Biotechnol. 2021;39(7):813-818. doi:10.1038/s41587-021-00870-2",
    "alevin": "He D, Zakeri M, Sarkar H, Soneson C, Srivastava A, Patro R. Alevin-fry unlocks rapid, accurate and memory-frugal quantification of single-cell RNA-seq data. Nat Methods. 2022;19(3):316-322. doi:10.1038/s41592-022-01408-3",
    "cellranger": "Zheng GXY, Terry JM, Belgrader P, et al. Massively parallel digital transcriptional profiling of single cells. Nat Commun. 2017;8:14049. doi:10.1038/ncomms14049",
    "simpleaf": "He D, Patro R. simpleaf: a simple, flexible, and scalable framework for single-cell data processing using alevin-fry. Bioinformatics. 2023;39(10):btad614. doi:10.1093/bioinformatics/btad614",
    "emptydrops": "Lun ATL, Riesenfeld S, Andrews T, et al. EmptyDrops: distinguishing cells from empty droplets in droplet-based single-cell RNA sequencing data. Genome Biol. 2019;20(1):63. doi:10.1186/s13059-019-1662-y",
    "salmon": "Patro R, Duggal G, Love MI, Irizarry RA, Kingsford C. Salmon provides fast and bias-aware quantification of transcript expression. Nat Methods. 2017;14(4):417-419. doi:10.1038/nmeth.4197",
    "hisat2": "Kim D, Paggi JM, Park C, Bennett C, Salzberg SL. Graph-based genome alignment and genotyping with HISAT2 and HISAT-genotype. Nat Biotechnol. 2019;37(8):907-915. doi:10.1038/s41587-019-0201-4",
    "featurecounts": "Liao Y, Smyth GK, Shi W. featureCounts: an efficient general purpose program for assigning sequence reads to genomic features. Bioinformatics. 2014;30(7):923-930. doi:10.1093/bioinformatics/btt656",
    "samtools": "Danecek P, Bonfield JK, Liddle J, et al. Twelve years of SAMtools and BCFtools. Gigascience. 2021;10(2):giab008. doi:10.1093/gigascience/giab008",
    "kallisto_bulk": "Bray NL, Pimentel H, Melsted P, Pachter L. Near-optimal probabilistic RNA-seq quantification. Nat Biotechnol. 2016;34(5):525-527. doi:10.1038/nbt.3519",
    "numpy": "Harris CR, Millman KJ, van der Walt SJ, et al. Array programming with NumPy. Nature. 2020;585(7825):357-362. doi:10.1038/s41586-020-2649-2",
    "scipy": "Virtanen P, Gommers R, Oliphant TE, et al. SciPy 1.0: fundamental algorithms for scientific computing in Python. Nat Methods. 2020;17(3):261-272. doi:10.1038/s41592-019-0686-2",
    "pandas": "McKinney W. Data structures for statistical computing in Python. Proceedings of the 9th Python in Science Conference. 2010:56-61. doi:10.25080/Majora-92bf1922-00a",
    "matplotlib": "Hunter JD. Matplotlib: a 2D graphics environment. Comput Sci Eng. 2007;9(3):90-95. doi:10.1109/MCSE.2007.55",
    "fastqc": "Andrews S. FastQC: a quality control tool for high throughput sequence data. Babraham Bioinformatics; 2010. https://www.bioinformatics.babraham.ac.uk/projects/fastqc/",
    "multiqc": "Ewels P, Magnusson M, Lundin S, Käller M. MultiQC: summarize analysis results for multiple tools and samples in a single report. Bioinformatics. 2016;32(19):3047-3048. doi:10.1093/bioinformatics/btw354",
    "gencode": "Frankish A, Carbonell-Sala S, Diekhans M, et al. GENCODE: reference annotation for the human and mouse genomes in 2023. Nucleic Acids Res. 2023;51(D1):D942-D949. doi:10.1093/nar/gkac1071",
    "ensembl": "Harrison PW, Amode MR, Austine-Orimoloye O, et al. Ensembl 2024. Nucleic Acids Res. 2024;52(D1):D891-D899. doi:10.1093/nar/gkad1049",
    "anndata": "Virshup I, Rybakov S, Theis FJ, Angerer P, Wolf FA. anndata: Access and store annotated data matrices. J Open Source Softw. 2024;9(101):4371. doi:10.21105/joss.04371",
    "spatialdata": "Marconato L, Palla G, Yamauchi KA, et al. SpatialData: an open and universal data framework for spatial omics. Nat Methods. 2025;22(1):58-62. doi:10.1038/s41592-024-02212-x",
    "trust4": "Song L, Cohen D, Ouyang Z, Cao Y, Hu X, Liu XS. TRUST4: immune repertoire reconstruction from bulk and single-cell RNA-seq data. Nat Methods. 2021;18(6):627-630. doi:10.1038/s41592-021-01142-2",
    "imgt": "Lefranc MP, Giudicelli V, Duroux P, et al. IMGT, the international ImMunoGeneTics information system 25 years on. Nucleic Acids Res. 2015;43(D1):D413-D422. doi:10.1093/nar/gku1056",
    "seurat5": "Hao Y, Stuart T, Kowalski MH, et al. Dictionary learning for integrative, multimodal and scalable single-cell analysis. Nat Biotechnol. 2024;42(2):293-304. doi:10.1038/s41587-023-01767-y",
}
TOOL = {"starsolo": ("STARsolo", ["starsolo", "star"]), "kallisto": ("kallisto | bustools (kb-python)", ["kallisto"]),
        "alevin": ("alevin-fry (simpleaf)", ["alevin"]), "cellranger": ("Cell Ranger", ["cellranger"]),
        "star": ("STAR", ["star"]), "salmon": ("Salmon", ["salmon"]), "hisat2": ("HISAT2 and featureCounts", ["hisat2", "featurecounts"])}


def methods(res, version=""):
    """(paragraph text, [reference strings]) for the run in `res`."""
    f = res.facts(); refs = []
    cite = lambda *ks: (" [" + ", ".join(str(_num(refs, REFS[k])) for k in ks if k in REFS) + "]") if any(k in REFS for k in ks) else ""
    was = {"fastqc": "FastQC", "multiqc": "MultiQC", "trust4": "TRUST4", "starsolo": "STAR", "star": "STAR", "kallisto": "kallisto", "alevin": "alevin-fry", "salmon": "salmon"}
    v = lambda tool: f" (v{x})" if (x := f["versions"].get(was.get(tool, tool), "")) else ""
    parts = []
    sc = f["assay"] == "singlecell"
    alone = bool(f.get("vdj_only")); what = " and ".join(f.get("vdj") or [])
    if alone and f["vdj_fastq"] and f["fastqc"] and res.fastqc_html():
        parts.append(f"Read quality was checked with FastQC{v('fastqc')}{cite('fastqc')}.")
    if alone: pass
    elif f["source"] == "fastq":
        if f["fastqc"]:
            parts.append(f"Read quality was checked with FastQC{v('fastqc')}{cite('fastqc')} and summarised with MultiQC{v('multiqc')}{cite('multiqc')}.")
        name, ks = TOOL.get(f["backend"], (f["backend"], []))
        chem = f" The 10x chemistry ({', '.join(f['chemistry'])}) was detected from the reads and matched to the 10x barcode whitelist." if f.get("chemistry") else ""
        parts.append(f"Reads were aligned and counted per {'cell' if sc else 'gene'} with {name}{v(f['backend'])}{cite(*ks)} against the "
                     f"{f['reference'] or 'chosen'} reference genome{cite('gencode') if 'gencode' in str(f['reference']).lower() or f['reference'] in ('human', 'mouse') else ''}.{chem}")
    else:
        name, ks = TOOL.get(f["source"], (f["source"], []))
        arc = f.get("n_peaks") and f["source"] == "cellranger"
        parts.append(f"Existing {name}{' ARC' if arc else ''} output{cite(*ks)} was imported.")
        if f.get("n_peaks"):
            parts.append(f"RNA and ATAC were measured in the same nuclei. The object holds the cut sites of each cell in {f['n_peaks']:,} peaks" + (", made by merging the overlapping peaks of the samples; the cut sites were then counted again from the fragment files" if f.get("peaks_merged") else "") + ".")
    if sc and f.get("vdj"):
        if f["vdj_fastq"]:
            parts.append(f"{what} sequences were assembled " + ("from" if alone else f"for the cells of the gene-expression library from {'their' if len(f['vdj']) > 1 else 'its'} own") + f" FASTQ files with TRUST4{v('trust4')}{cite('trust4')} and the IMGT gene segments{cite('imgt')}; "
                         "the main heavy (beta) and light (alpha) chain of each cell were kept when seen with at least two UMIs, and cells with the same CDR3 DNA in all chains form a clone." + (f" Without gene expression, a barcode was taken as a cell when it had a pair of chains, or one chain with at least {CELL_UMIS} UMIs." if alone else ""))
        if f["vdj_results"]:
            parts.append(f"{what if not f['vdj_fastq'] else 'Existing BCR and TCR'} annotations and clones were taken from {'Cell Ranger' if not f['vdj_trust4'] else 'Cell Ranger or TRUST4'} VDJ results (productive chains of cells only).")
        parts.append("Clone names hold the sample name, and the clone size counts the cells of the sample that share a clone.")
    if alone:
        parts.append(f"The {f['n_cells']:,} cells of {f['n_samples']} sample{'s' if f['n_samples'] != 1 else ''} were combined with the sample metadata into a cell table, a clone table and an AnnData object{cite('anndata')} without genes "
                     f"using ursoDATA{(' v' + version) if version else ''} (https://github.com/ursomics/ursoDATA).")
        return " ".join(parts), refs
    n = f"{f['n_cells']:,} cells" if sc and f.get("n_cells") else (f"{f['n_samples']} samples" if f.get("n_samples") else "")
    objs = []
    if "rds" in f["formats"]: objs.append(f"a Seurat v5 object{cite('seurat5')}")
    if "h5ad" in f["formats"]: objs.append(f"an AnnData object{cite('anndata')}")
    if "zarr" in f["formats"]: objs.append(f"a SpatialData object{cite('spatialdata')}")
    parts.append(f"Counts from {f['n_samples']} sample{'s' if f['n_samples'] != 1 else ''} ({n} and {f['n_genes']:,} genes) were combined with the sample metadata into "
                 f"{', '.join(objs[:-1]) + ' and ' + objs[-1] if len(objs) > 1 else objs[0] if objs else 'one object'} using ursoDATA{(' v' + version) if version else ''} (https://github.com/ursomics/ursoDATA); per-cell QC metrics "
                 "(UMIs, detected genes, % mitochondrial, ribosomal and hemoglobin reads) were added to the cell metadata." if f.get("n_genes") else
                 f"Results were combined with the sample metadata using ursoDATA{(' v' + version) if version else ''} (https://github.com/ursomics/ursoDATA).")
    return " ".join(parts), refs


# ---------------------------------------------------------------------------------------------------- the full section
CHEM = {"SC3Pv2": "Chromium 3\u2032 v2", "SC3Pv3": "Chromium 3\u2032 v3", "SC3Pv4": "Chromium GEM-X 3\u2032 v4", "SC5P-R2": "Chromium 5\u2032 (read 2 only)",
        "SC5P-PE": "Chromium 5\u2032 (paired end)", "SC5P-PE-v3": "Chromium GEM-X 5\u2032 v3 (paired end)"}
SOURCE = {"cellranger": ("Cell Ranger", ["cellranger"]), "starsolo": ("STARsolo", ["starsolo", "star"]), "kallisto": ("kallisto | bustools", ["kallisto"]), "alevin": ("alevin-fry", ["alevin"]),
          "parse": ("Parse Biosciences split-pipe", []), "spaceranger": ("Space Ranger", []), "xenium": ("Xenium Onboard Analysis", []), "atera": ("Atera Onboard Analysis", []), "cosmx": ("CosMx", []), "stereoseq": ("the Stereo-seq Analysis Workflow (SAW)", []),
          "star": ("STAR", ["star"]), "hisat2": ("HISAT2 and featureCounts", ["hisat2", "featurecounts"]), "featurecounts": ("featureCounts", ["featurecounts"]), "salmon": ("Salmon", ["salmon"])}
STRAND = {"unstranded": "without regard to strand", "forward": "for a forward-stranded library", "reverse": "for a reverse-stranded library"}
SPECIES = {"rhesus_macaque": "rhesus macaque"}
NOT_META = {"sample_id", "path", "vdj_bcr", "vdj_tcr", "fastq_dir", "fastq_prefix", "chemistry", "notes", "species", "hd_bin_um", "r1", "r2"}


def _and(xs):
    xs = [str(x) for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def _stored(res):
    """What the finished .h5ad holds: ({gene columns}, {cell columns}); empty when there is no such file."""
    try:
        import h5py
        with h5py.File(res.h5ad, "r") as h: return set(h["var"]), set(h["obs"])
    except Exception: return set(), set()


def pipeline_facts(path):
    """Version, reference and intron setting that Cell Ranger wrote into its web summary, when that file is still next to the data."""
    try:
        p = Path(str(path)).expanduser(); dirs = ([p, p / "outs"] if p.is_dir() else []) + ([p.parent] if p.is_file() or "feature_bc_matrix" in p.name else [])
        from ..io.atera import info, is_atera
        if is_atera(p): return {k: x for k, x in dict(version=str(info(p).get("analysis_sw_version") or "").replace("atera-", "")).items() if x}
        near = next((x[0] for d in dirs if len(x := list(d.glob("*web_summary.html"))) == 1), None)
        if near is None: return {}
        t = near.read_text(encoding="utf-8", errors="ignore"); g = lambda k: (m := re.search(r'\["' + k + r'",\s*"([^"]+)"\]', t, re.I)) and m.group(1)
        v = re.search(r"((?:cell|space)ranger(?:-arc)?)-(\d+\.\d+\.\d+)", g("Pipeline version") or "")
        return {k: x for k, x in dict(version=v and v.group(2), reference=g("Transcriptome") or (g("Reference path") or "").rstrip("/").split("/")[-1], introns=g("Include introns")).items() if x}
    except OSError: return {}


def _genome(job):
    """The reference as it is installed here, or what is known about it from its name."""
    from .. import references as R
    name = str(job.get("reference") or "")
    try: return dict(R.get_ref(name), known=True)
    except Exception: pass
    x = R.registry().get(name)
    return dict({k: x[k] for k in ("label", "species", "assembly", "builtin") if k in x}, builtin=True, known=False) if x else dict(label=name, known=False)


def full(res, info=None):
    """dict(sections=[(title, text)], refs=[...], notes=[...]). `info` holds versions = {name: version}, os, and recorded
    (True when the versions were written down at the end of the run) from session.collect; without it no versions are given."""
    f = res.facts(); job = res.job; info = info or {}; ver = {k: x for k, x in {**(f["versions"] or {}), **(info.get("versions") or {})}.items() if x and x != "installed"}; refs, out, notes = [], [], []
    cite = lambda *ks: " [" + ", ".join(str(n) for n in sorted(_num(refs, REFS[k]) for k in ks)) + "]" if ks else ""
    v = lambda name: f" (version {ver[name]})" if ver.get(name) else ""
    add = lambda title, *parts: out.append((title, " ".join(p for p in parts if p))) if any(parts) else None
    sc, bulk, fq, alone = f["assay"] == "singlecell", f["assay"] == "bulk", f["source"] == "fastq", bool(f.get("vdj_only"))
    rows = job.get("samples") or []; ns = f["n_samples"]; outs = res.summary.get("outputs") or {}; genes_, cells_ = _stored(res); layers = set(res.summary.get("layers") or [])
    split = [k for k in ("spliced", "unspliced", "ambiguous") if k in layers]; vel = bool(split)
    velocity = f"The count matrix is the sum of the {_and(split)} counts, which were also kept as separate layers for RNA velocity." if vel else ""; keep = f"{_and(split).capitalize()} counts were kept as separate layers for RNA velocity." if vel else ""
    g = _genome(job); made = lambda k: k in outs or (k == "h5ad" and res.h5ad is not None) or (k == "rds" and res.rds is not None) or (k == "zarr" and res.zarr is not None)
    tool = f["backend"] if fq else f["source"]; arc = bool(f.get("n_peaks")); chains = f.get("vdj") or []

    # ---- data
    have = lambda k: [str(r.get(k) or "").strip() for r in rows if str(r.get(k) or "").strip().lower() not in ("", "nan")]
    sp = list(dict.fromkeys(SPECIES.get(x.lower(), x) for x in have("species"))) or ([SPECIES.get(g["species"], g["species"])] if g.get("species") not in (None, "", "other") else [])
    meta = [k for k in dict.fromkeys(k for r in rows for k in r) if k not in NOT_META and have(k)]
    kind = (_and(chains) + " sequencing") if alone else "Paired single-nucleus RNA and ATAC sequencing" if arc else {"singlecell": "Single-cell RNA sequencing", "spatial": "Spatial gene expression", "bulk": "Bulk RNA sequencing"}.get(f["assay"], "Sequencing")
    if chains and not alone: kind += f" with paired {_and(chains)} sequencing"
    add("Data", f"{kind} data of {ns:,} {_and(sp) + ' ' if sp else ''}{'sample' if ns == 1 else 'samples'} were processed, starting from {'FASTQ files' if fq or (alone and f['vdj_fastq'] and not f['vdj_results']) else 'finished pipeline output'}.",
        f"Each sample was described by its {_and(k.replace('_', ' ') for k in meta)}." if meta else "")

    # ---- reads
    if res.fastqc_html():
        add("Read quality control", f"The quality of the raw reads was assessed with FastQC{v('FastQC')}{cite('fastqc')}"
            + (f", and the reports of all samples were summarized with MultiQC{v('MultiQC')}{cite('multiqc')}." if res.multiqc else "."), "Reads were not trimmed before quantification." if fq else "")

    # ---- counting
    if fq and not alone:
        rel = str(g.get("release") or ""); src = "gencode" if "GENCODE" in g.get("label", "") else "ensembl" if "Ensembl" in g.get("label", "") else ""
        if src: ref = (f"the {SPECIES.get(g['species'], g['species'])} reference genome {g['assembly']} with the {'GENCODE' if src == 'gencode' else 'Ensembl'} gene annotation"
                       + (f" (release {rel})" if g["known"] and rel and rel != "custom" else "") + cite(src))
        else: ref = f"a custom reference ({g['label']}) with its own genome sequence and gene annotation" if g.get("label") else "the chosen reference genome"
        chems = [c for c in f["chemistry"] if c in CHEM]; p = []
        if sc and chems:
            from ..config import CHEMISTRIES
            p.append(f"The libraries were 10x Genomics {_and(CHEM[c] for c in chems)}" + (f", with a cell barcode of {CHEMISTRIES[chems[0]][0]} bases and a unique molecular identifier (UMI) of {CHEMISTRIES[chems[0]][1]} bases." if len({CHEMISTRIES[c][:2] for c in chems}) == 1 else "."))
        if tool == "starsolo":
            p.append(f"Reads were aligned to {ref} and counted with STARsolo{cite('starsolo')}, the single-cell mode of STAR{v('STAR')}{cite('star')}.")
            p.append("Cell barcodes were matched to the 10x Genomics barcode list with up to one mismatch (1MM_multi_Nbase_pseudocounts). UMIs that differ by one base were collapsed (1MM_CR), and a UMI seen in more than one gene was given to the gene with the most reads (MultiGeneUMI_CR). "
                     "Adapters were clipped as in Cell Ranger 4, and alignments with a score below 30 were discarded.")
            p += ["The count matrix holds uniquely assigned reads that agree with the exons of annotated genes.", keep]
            p.append(f"Cells were separated from empty droplets with the EmptyDrops_CR filter{cite('emptydrops')}." if job.get("matrix", "filtered") == "filtered" else "All barcodes were kept, without cell calling.")
        elif tool == "kallisto" and sc:
            p.append(f"Reads were pseudoaligned to an index built from {ref} and counted with kallisto{v('kallisto')} and bustools{v('bustools')}{cite('kallisto_bulk', 'kallisto')}, run through kb-python{v('kb-python')}.")
            p.append(f"The {job.get('kb_workflow')} workflow was used. {velocity}" if vel else "Reads were counted against annotated transcripts (standard workflow).")
            p.append("Barcodes were corrected against the 10x Genomics barcode list, and bustools removed barcodes with too few UMIs to be a cell." if job.get("kb_filter", True) and job.get("matrix", "filtered") == "filtered" else "No cell calling was applied, so all barcodes were kept.")
        elif tool == "alevin":
            p.append(f"Reads were mapped to an index built from {ref} and quantified with alevin-fry{v('alevin-fry')}{cite('alevin')}, run through simpleaf{v('simpleaf')}{cite('simpleaf')}.")
            n = job.get("expect_cells") or 0; how = {"knee": "Cells were called at the knee of the barcode rank curve.", "expect-cells": f"Cells were called for an expected number of {n:,} cells.", "forced-cells": f"The {n:,} barcodes with the most reads were kept as cells."} if n or job.get("alevin_cells") == "knee" else {}
            p.append(f"UMIs were resolved with the {job.get('alevin_resolution', 'cr-like')} method. " + how.get(job.get("alevin_cells"), "Barcodes were matched to the 10x Genomics barcode list, and those with at least 10 reads were kept."))
            p.append(velocity)
        elif tool == "star": p.append(f"Reads were aligned to {ref} with STAR{v('STAR')}{cite('star')}, and the reads of each gene were counted during alignment (quantMode GeneCounts) {STRAND.get(job.get('bulk_strand'), '')}.")
        elif tool == "hisat2": p.append(f"Reads were aligned to {ref} with HISAT2{v('HISAT2')}{cite('hisat2')}, sorted with SAMtools{v('samtools')}{cite('samtools')}, and counted per gene with featureCounts{v('featureCounts')}{cite('featurecounts')} {STRAND.get(job.get('bulk_strand'), '')}.")
        elif tool == "salmon": p.append(f"Transcripts of {ref} were quantified with Salmon{v('salmon')}{cite('salmon')} using selective alignment, an automatically detected library type and correction for GC bias. Transcript counts and TPM values were summed per gene.")
        elif tool == "kallisto": p.append(f"Transcripts of {ref} were quantified with kallisto{v('kallisto')}{cite('kallisto_bulk')}. Transcript counts and TPM values were summed per gene.")
        else: p.append(f"Reads were quantified against {ref} with {tool}.")
        add("Alignment and quantification", *p)
    elif not alone:
        name, ks = SOURCE.get(tool, SOURCE.get(f["backend"]) if bulk else None) or (tool or "the pipeline", [])
        if tool == "counts": name, ks = "", []
        if arc: name += " ARC"
        # what the pipeline says about itself, when every sample says the same
        got = [pipeline_facts(r.get("path")) for r in rows] if tool in ("cellranger", "spaceranger", "atera") else []; same = lambda k: (x := {d.get(k) for d in got}) and len(x) == 1 and next(iter(x)) or ""
        ver_, ref_, intr = same("version"), same("reference"), same("introns")
        p = [f"Reads were aligned and counted with {name}{f' (version {ver_})' if ver_ else ''}{cite(*ks)}{f' against the {ref_} reference' if ref_ else ''}{', with intronic reads included' if str(intr).lower() == 'true' else ''} before this analysis." if name
             else "Reads were aligned and counted before this analysis, and the table of counts was imported."]
        if tool in ("cellranger", "starsolo", "kallisto", "parse") and not bulk:
            p.append(f"The filtered count matrix of each sample was imported, so the cells are the ones called by {name}." if job.get("matrix", "filtered") == "filtered" else "The raw count matrix of each sample was imported, without cell calling.")
        elif name: p.append("The counts of each sample were imported.")
        p.append(keep)
        add("Alignment and quantification", *p)
        if name and tool not in ("xenium", "atera", "cosmx", "stereoseq"):
            miss = [w for w, x in (("version", ver_), ("reference genome", ref_)) if not x]
            if miss: notes.append(f"Add the {_and(miss)} of {name}. The files this run read don't say {'them' if len(miss) > 1 else 'it'}.")

    # ---- ATAC, BCR, TCR
    if arc: add("Chromatin accessibility", f"RNA and ATAC were measured in the same nuclei. The ATAC count of a nucleus in a peak is the number of transposase cut sites inside it, over {f['n_peaks']:,} peaks.",
                "Overlapping peaks of the samples were merged into one set, and the cut sites were counted again from the fragment files of every sample." if f.get("peaks_merged") else "")
    if chains:
        p = []
        if f["vdj_fastq"]:
            p.append(f"{_and(chains)} sequences were assembled from {'their' if len(chains) > 1 else 'its'} own FASTQ files with TRUST4{v('TRUST4')}{cite('trust4')} and the IMGT gene segments{cite('imgt')}" + ("." if alone else ", for the cells found in the gene-expression library."))
            p.append("For each cell the main heavy (or beta) and light (or alpha) chains were kept when seen with at least two UMIs. Cells of a sample with the same CDR3 nucleotide sequence in all kept chains were grouped into a clone.")
            from ..io.vdj import CELL_UMIS
            if alone: p.append(f"A barcode was taken as a cell when it had a pair of chains, or one chain with at least {CELL_UMIS} UMIs.")
        if f["vdj_results"]:
            t = "Cell Ranger or TRUST4" if f["vdj_trust4"] else "Cell Ranger"
            p.append(f"{'Other ' if f['vdj_fastq'] else ''}{_and(chains)} contigs and clones were taken from {t} V(D)J results{cite(*(['trust4'] if f['vdj_trust4'] else []))}, using productive chains of called cells only.")
            notes.append(f"Add the version and reference of the {t} V(D)J run.")
        p.append("The size of a clone is its number of cells within the sample." + ("" if alone else " The receptors were matched to the gene-expression profiles by cell barcode.")); add(f"{_and(chains)} repertoire", *p)

    # ---- genes and cells
    if not alone:
        p = []; first = str(job.get("gene_names") or "symbol").split(",")[0].strip()
        if "chrom" in genes_ and "GENCODE" not in str([x for _, x in out]) and "Ensembl gene" not in str([x for _, x in out]) and g.get("label"):
            rel = f" (release {g['release']})" if g.get("known") and g.get("release") not in (None, "", "custom") else ""; lab = "gencode" if "GENCODE" in g["label"] else "ensembl" if "Ensembl" in g["label"] else ""
            p.append(f"Gene symbols, biotypes and chromosomes were added from the gene annotation of {g['label']}{rel}{cite(lab) if lab else ''}.")
        elif "chrom" in genes_: p.append("Gene symbols, biotypes and chromosomes were added from the same gene annotation.")
        p.append("Genes were named by their Ensembl identifier." if first == "ensembl" and "gene_ids" in genes_ else "Genes were named by their symbol." if first == "symbol" else f"Genes were named by their {first}.")
        if not bulk:
            pc = [n for c, n in (("percent.mt", "mitochondrial genes"), ("percent.ribo", "ribosomal protein genes (RPS and RPL)"), ("percent.hb", "hemoglobin genes")) if c in cells_]; u_ = "nucleus" if arc else "cell"
            p.append(f"For each {u_}, the total count, the number of detected genes" + (f" and the percentage of counts from {_and(pc)} were" if pc else " were") + " calculated.")
            p.append(f"These values describe the data only: no {u_} or gene was removed.")
        if "species" in cells_ and any(c.startswith("frac_") for c in cells_): p.append("In these mixed-species libraries, a cell was assigned to a species when at least 90% of its UMIs came from that genome, and was called mixed otherwise.")
        if "urso_celltype" in cells_:
            p.append("Cell types were assigned by " + _and((["the highest correlation of the log-normalized expression with the average of each cell type in a labeled reference data set"] if job.get("celltype_reference") else [])
                     + (["the highest mean log-normalized expression of given marker genes"] if job.get("celltype_markers") else [])) + ".")
        if job.get("cell_metadata"): p.append("Further cell annotations were added from a table, matched by cell barcode.")
        add("Gene annotation" if bulk else "Gene annotation and quality metrics", *p)

    # ---- objects
    p = []; unit = "samples" if bulk else "nuclei" if arc else "cells"; size = f"{f['n_cells']:,} {unit}" + (f" and {f['n_genes']:,} genes" if f.get("n_genes") else "") if f.get("n_cells") else ""
    if ns > 1: p.append("The samples were combined into one data set" + (f" of {size}" if size else "") + (". " if bulk or alone else ", keeping every gene found in any sample and counting genes missing from a sample as zero. ") + ("" if bulk else "The sample name was put in front of each cell barcode to keep cell names unique."))
    elif size: p.append(f"The data set holds {size}.")
    p.append("No batch correction was applied." if ns > 1 and not bulk and not alone else "")
    if made("h5ad"): p.append(f"The {'cells, their receptors and the sample metadata' if alone else 'raw counts and the sample metadata'} were saved as an AnnData object{v('anndata')}{cite('anndata')} (.h5ad).")
    if made("rds"):
        p.append(f"The same raw counts were saved as a Seurat object{v('Seurat')}{cite('seurat5')} (.rds)" + (", with one layer of counts per sample" if job.get("split_layers", True) and ns > 1 and not bulk else "") + "."
                 + (" Normalized values were added with NormalizeData, which divides the counts by the total count, multiplies them by 10,000 and takes the natural logarithm of the value plus one." if job.get("normalize", True) else ""))
    if made("zarr"): p.append(f"The counts, the cell table and the cell shapes{' and tissue pictures' if str(job.get('source')) == 'spaceranger' else ''} were also saved in the SpatialData format{cite('spatialdata')} (.zarr).")
    add("Count matrices and analysis objects" if not alone else "Cell and clone tables", *[x.replace(".  ", ". ").strip() for x in p])

    # ---- figures and software
    try:
        from . import plots
        if plots.figures(res): add("Figures", f"Figures were drawn with ursoDATA and Matplotlib{v('matplotlib')}{cite('matplotlib')}.")
    except Exception: pass
    p = [f"All steps {'were run with' if fq or (alone and not f['vdj_results']) else 'after quantification were run with'} ursoDATA{v('ursoDATA')} (https://github.com/ursomics/ursoDATA){' on ' + info['os'] if info.get('os') else ''}."]
    py = [k for k in info.get("python", []) if ver.get(k)]; rp = [k for k in info.get("r", []) if ver.get(k)]; tl = [k for k in info.get("tools", []) if ver.get(k)]
    if py: p.append(f"Python {ver.get('Python', '')} was used with ".replace("  ", " ") + _and(f"{k} {ver[k]}" + (cite(k) if k in ("numpy", "scipy", "pandas") else "") for k in py) + ".")
    if rp: p.append(f"{ver.get('R') or 'R'} was used with " + _and(f"{k} {ver[k]}" for k in rp) + ".")
    if tl: p.append("The command-line tools were " + _and(f"{k} {ver[k]}" for k in tl) + ".")
    add("Software and versions", *p)

    gone = [k for k in info.get("python", []) + info.get("r", []) + info.get("tools", []) if not ver.get(k)]
    if info:
        notes.append("The versions were written down when the run finished." if info.get("recorded") else "The versions are the ones on this computer now. If you updated a program after the run, change its version in the text.")
        if gone: notes.append(f"No version was found for {_and(gone)}, so the text gives none.")
    notes.append("Add what ursoDATA can't know: tissue handling, library kit, sequencer, read length and depth, and the accession number of the data.")
    return dict(sections=out, refs=refs, notes=notes)


def plain(m):
    """The full section as text to paste: headings, paragraphs and the numbered references."""
    return "Methods\n\n" + "\n\n".join(f"{t}\n{x}" for t, x in m["sections"]) + "\n\nReferences\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(m["refs"], 1))


def _num(refs, r):
    if r not in refs: refs.append(r)
    return refs.index(r) + 1


def ris(refs):
    """RIS text (EndNote, Zotero, Mendeley) for the references."""
    out = []
    for r in refs:
        doi = re.search(r"doi:(\S+)", r); year = re.search(r"\b(19|20)\d{2}\b", r)
        au = r.split(". ")[0]; title = r.split(". ")[1] if ". " in r else r
        out.append("TY  - JOUR\n" + "".join(f"AU  - {a.strip()}\n" for a in au.split(",") if a.strip() and a.strip() != "et al")
                   + f"TI  - {title}\n" + (f"PY  - {year.group(0)}\n" if year else "") + (f"DO  - {doi.group(1).rstrip('.')}\n" if doi else "") + "ER  - \n")
    return "\n".join(out)
