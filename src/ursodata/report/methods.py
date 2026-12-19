"""Methods paragraph and references for a run, from job.json / run_summary.json. References were checked against PubMed."""
from __future__ import annotations

REFS = {
    "starsolo": "Kaminow B, Yunusov D, Dobin A. STARsolo: accurate, fast and versatile mapping/quantification of single-cell and single-nucleus RNA-seq data. bioRxiv 2021. doi:10.1101/2021.05.05.442755",
    "star": "Dobin A, Davis CA, Schlesinger F, et al. STAR: ultrafast universal RNA-seq aligner. Bioinformatics. 2013;29(1):15-21. doi:10.1093/bioinformatics/bts635",
    "kallisto": "Melsted P, Booeshaghi AS, Liu L, et al. Modular, efficient and constant-memory single-cell RNA-seq preprocessing. Nat Biotechnol. 2021;39(7):813-818. doi:10.1038/s41587-021-00870-2",
    "alevin": "He D, Zakeri M, Sarkar H, Soneson C, Srivastava A, Patro R. Alevin-fry unlocks rapid, accurate and memory-frugal quantification of single-cell RNA-seq data. Nat Methods. 2022;19(3):316-322. doi:10.1038/s41592-022-01408-3",
    "cellranger": "Zheng GXY, Terry JM, Belgrader P, et al. Massively parallel digital transcriptional profiling of single cells. Nat Commun. 2017;8:14049. doi:10.1038/ncomms14049",
    "fastqc": "Andrews S. FastQC: a quality control tool for high throughput sequence data. Babraham Bioinformatics; 2010. https://www.bioinformatics.babraham.ac.uk/projects/fastqc/",
    "multiqc": "Ewels P, Magnusson M, Lundin S, Käller M. MultiQC: summarize analysis results for multiple tools and samples in a single report. Bioinformatics. 2016;32(19):3047-3048. doi:10.1093/bioinformatics/btw354",
    "gencode": "Frankish A, Carbonell-Sala S, Diekhans M, et al. GENCODE: reference annotation for the human and mouse genomes in 2023. Nucleic Acids Res. 2023;51(D1):D942-D949. doi:10.1093/nar/gkac1071",
    "ensembl": "Harrison PW, Amode MR, Austine-Orimoloye O, et al. Ensembl 2024. Nucleic Acids Res. 2024;52(D1):D891-D899. doi:10.1093/nar/gkad1049",
    "anndata": "Virshup I, Rybakov S, Theis FJ, Angerer P, Wolf FA. anndata: Access and store annotated data matrices. J Open Source Softw. 2024;9(101):4371. doi:10.21105/joss.04371",
    "seurat5": "Hao Y, Stuart T, Kowalski MH, et al. Dictionary learning for integrative, multimodal and scalable single-cell analysis. Nat Biotechnol. 2024;42(2):293-304. doi:10.1038/s41587-023-01767-y",
}
TOOL = {"starsolo": ("STARsolo", ["starsolo", "star"]), "kallisto": ("kallisto | bustools (kb-python)", ["kallisto"]),
        "alevin": ("alevin-fry (simpleaf)", ["alevin"]), "cellranger": ("Cell Ranger", ["cellranger"]),
        "star": ("STAR", ["star"]), "salmon": ("Salmon", []), "hisat2": ("HISAT2 and featureCounts", [])}


def methods(res, version=""):
    """(paragraph text, [reference strings]) for the run in `res`."""
    f = res.facts(); refs = []
    cite = lambda *ks: (" [" + ", ".join(str(_num(refs, REFS[k])) for k in ks if k in REFS) + "]") if any(k in REFS for k in ks) else ""
    v = lambda tool: f" (v{f['versions'][tool]})" if f["versions"].get(tool) else ""
    parts = []
    sc = f["assay"] == "singlecell"
    if f["source"] == "fastq":
        if f["fastqc"]:
            parts.append(f"Read quality was checked with FastQC{v('fastqc')}{cite('fastqc')} and summarised with MultiQC{v('multiqc')}{cite('multiqc')}.")
        name, ks = TOOL.get(f["backend"], (f["backend"], []))
        chem = f" The 10x chemistry ({', '.join(f['chemistry'])}) was detected from the reads and matched to the 10x barcode whitelist." if f.get("chemistry") else ""
        parts.append(f"Reads were aligned and counted per {'cell' if sc else 'gene'} with {name}{v(f['backend'])}{cite(*ks)} against the "
                     f"{f['reference'] or 'chosen'} reference genome{cite('gencode') if 'gencode' in str(f['reference']).lower() or f['reference'] in ('human', 'mouse') else ''}.{chem}")
    else:
        name, ks = TOOL.get(f["source"], (f["source"], []))
        parts.append(f"Existing {name} output{cite(*ks)} was imported.")
    n = f"{f['n_cells']:,} cells" if sc and f.get("n_cells") else (f"{f['n_samples']} samples" if f.get("n_samples") else "")
    objs = []
    if "rds" in f["formats"]: objs.append(f"a Seurat v5 object{cite('seurat5')}")
    if "h5ad" in f["formats"]: objs.append(f"an AnnData object{cite('anndata')}")
    parts.append(f"Counts from {f['n_samples']} samples ({n} and {f['n_genes']:,} genes) were combined with the sample metadata into "
                 f"{' and '.join(objs) or 'one object'} using ursoDATA{(' v' + version) if version else ''} (https://github.com/ursomics/ursoDATA); per-cell QC metrics "
                 "(UMIs, detected genes, % mitochondrial, ribosomal and hemoglobin reads) were added to the cell metadata." if f.get("n_genes") else
                 f"Results were combined with the sample metadata using ursoDATA{(' v' + version) if version else ''} (https://github.com/ursomics/ursoDATA).")
    return " ".join(parts), refs


def _num(refs, r):
    if r not in refs: refs.append(r)
    return refs.index(r) + 1


def ris(refs):
    """RIS text (EndNote, Zotero, Mendeley) for the references."""
    import re
    out = []
    for r in refs:
        doi = re.search(r"doi:(\S+)", r); year = re.search(r"\b(19|20)\d{2}\b", r)
        au = r.split(". ")[0]; title = r.split(". ")[1] if ". " in r else r
        out.append("TY  - JOUR\n" + "".join(f"AU  - {a.strip()}\n" for a in au.split(",") if a.strip() and a.strip() != "et al")
                   + f"TI  - {title}\n" + (f"PY  - {year.group(0)}\n" if year else "") + (f"DO  - {doi.group(1).rstrip('.')}\n" if doi else "") + "ER  - \n")
    return "\n".join(out)
