"""Short, plain-language explanations shown in the desktop app and the web UI (one place, so both say the same)."""

# Card descriptions (shown under each card title)
CARDS = {
    "experiment": "Tell ursoDATA what kind of data you have and where you are starting from. The explanation below changes with your choices.",
    "your_data": "Pick the folder(s) with your data. Each sample found becomes one row of the sample sheet in step 3.",
    "project": "Where the results go and which files to make. Both files hold the same counts and metadata, so most people keep both.",
    "reference": "The genome is used to align FASTQ reads and to add gene names and flags (mitochondrial, ribosomal) to the objects.",
    "own_genome": "Use this for a species or genome version that isn't in the table: a genome FASTA plus a matching gene annotation GTF.",
    "sheet": "One row per sample. Every column is copied to each cell's metadata, so you can colour and split by condition, batch, donor and so on later.",
    "quant": "Settings for counting reads. Only the settings that apply to your experiment and tool are shown.",
    "objects": "What goes into the Seurat and AnnData objects besides the raw counts.",
    "compute": "How much of this computer the aligners may use. More threads is faster; memory must fit the aligner (STAR needs about 32 GB for human).",
    "summary": "A last check before running. Preview commands first: it shows every command and runs nothing.",
    "results": "When the run finishes, the files and a short report appear here. Progress and the full log show on this page.",
}

# One-line hints under individual options
OPTIONS = {
    "project_name": "Name of the study. Stored inside the objects (Seurat project name) and in the run summary.",
    "file_name": "Name of the output files, without extension. Leave empty to use the project name.",
    "outdir": "A folder for the results. It is created if it doesn't exist.",
    "formats": "Seurat .rds for R; AnnData .h5ad for Python (Scanpy). The .rds needs R with Seurat 5 installed.",
    "include_unspliced": "Extra spliced / unspliced count layers for RNA velocity (scVelo, velocyto), counted from the FASTQ files. Only for FASTQ runs: Cell Ranger output has no spliced / unspliced counts. Leave on unless you want smaller files.",
    "kb_workflow": "nac: mature + nascent counts (recommended). lamanno: classic spliced / unspliced. standard: total counts only (smallest index).",
    "kb_filter": "Drops barcodes that are empty droplets, keeping real cells.",
    "alevin_resolution": "How reads that match several genes are counted. cr-like matches Cell Ranger; leave it unless you have a reason.",
    "alevin_cells": "How cells are told apart from empty droplets. unfiltered-pl keeps all listed barcodes and filters later; knee finds the cut-off automatically.",
    "star_bam": "A sorted BAM lets you view reads in IGV, but it is slow to write and very large.",
    "whitelist_dir": "The list of valid 10x barcodes for your chemistry (for example 3M-february-2018.txt.gz for v3). STARsolo needs it.",
    "expect_cells": "Roughly how many cells you loaded. 0 (automatic) works for most runs.",
    "matrix": "filtered: only barcodes the pipeline called as cells (usual). raw: every barcode, for your own empty-droplet filtering.",
    "hd_bin": "Visium HD bin size. 8 µm is a good default; 2 µm is near single-cell but very large; 16 µm is smaller and smoother.",
    "bulk_strand": "Library strandedness. Most modern kits (for example Illumina TruSeq Stranded) are reverse. Ask your core if unsure.",
    "fastqc": "Quality reports for every FASTQ file (read quality, adapters, duplication), combined into one MultiQC page.",
    "split_layers": "Keeps each sample's counts in its own layer (counts.ctrl, counts.trt …), which Seurat 5 integration expects.",
    "normalize": "Adds log-normalized layers so the object is ready for plots right away.",
    "annotate_genes": "Adds gene symbols, Ensembl IDs, biotype and MT / ribosomal / hemoglobin flags, plus percent.mt per cell.",
    "gene_names": "Tick every gene ID you want stored in the gene metadata, then pick one for the row names. Gene symbols are easiest to read; Ensembl IDs are unique and stable. Other: type GTF gene attributes, for example entrez_id.",
    "celltype_reference": "Optional. A labelled .h5ad (for example a published atlas). Each cell gets the label of the most similar reference cell type.",
    "celltype_label_key": "The column in that reference that holds the cell-type names.",
    "celltype_markers": "Optional. A .json of marker genes per cell type, for example {\"T cell\": [\"CD3E\", \"CD2\"]}. Each cell gets a score per type.",
    "cell_metadata": "Optional. A table with one row per cell (first column = barcode), for example demultiplexing or hashtag calls, merged into the metadata.",
    "threads": "CPU cores for the aligners. The default leaves one free for the rest of the computer.",
    "mem": "Memory for the aligners. Set it to what this computer has, minus a little.",
}

ASSAY = {
    "bulk": "Bulk RNA-seq: one expression profile per sample (tissue or sorted population). You get a samples × genes object.",
    "singlecell": "Single-cell RNA-seq (10x Chromium and similar): thousands of cells per sample, each with its own barcode. You get a cells × genes object.",
    "spatial": "Spatial transcriptomics: expression plus each spot's or cell's position in the tissue (Visium, Visium HD, Xenium, CosMx).",
}
START = {
    "fastq": "FASTQ files: the raw reads from the sequencer. ursoDATA runs QC, counts them with the tool below, then builds the objects.",
    "processed": "Existing pipeline output: you already have count matrices (from a core, a company or your own pipeline). They are read directly; nothing is re-aligned.",
    "spatial": "Spatial data starts from the vendor's output (Space Ranger, Xenium, CosMx), so FASTQ is not offered here.",
}
TOOLS = {
    "singlecell/starsolo": "STARsolo aligns reads to the genome with STAR and counts them per cell. Closest to Cell Ranger results; free and fast. Gives spliced / unspliced counts. Needs about 32 GB of memory for human and the 10x barcode whitelist.",
    "singlecell/kallisto": "Kallisto | bustools pseudo-aligns reads to the transcriptome. Very fast with little memory (fine on a laptop). The nac workflow gives mature / nascent counts for velocity.",
    "singlecell/alevin": "Alevin-fry (via simpleaf) uses selective alignment: accurate and memory-efficient. USA mode gives spliced / unspliced / ambiguous counts.",
    "bulk/star": "STAR aligns reads to the genome and counts reads per gene. The standard, accurate choice; needs about 32 GB of memory for human.",
    "bulk/hisat2": "HISAT2 aligns with little memory (about 8 GB), then featureCounts counts reads per gene. Good when memory is limited.",
    "bulk/salmon": "Salmon quantifies transcripts without full alignment and sums them per gene. Fast and accurate.",
    "bulk/kallisto": "Kallisto pseudo-aligns to the transcriptome and sums transcripts per gene. The fastest option, with low memory.",
    "out/cellranger": "Cell Ranger output: the matrices made by 10x's pipeline (count or multi). Pick the run folder, outs/, the filtered matrix folder or the .h5 file.",
    "out/starsolo": "STARsolo output: the Solo.out folder from a STARsolo run, including Velocyto counts if they were made.",
    "out/kallisto": "kb count output: the folder kb count wrote (counts_filtered/ or the nac / lamanno matrices).",
    "out/alevin": "Alevin-fry / simpleaf output: the folder that contains af_quant/.",
    "out/spaceranger": "Space Ranger output for Visium or Visium HD: counts plus the tissue image and positions. For Visium HD pick the bin size in Options.",
    "out/xenium": "Xenium output bundle: the cell-by-gene matrix and cell centroids (in µm) from 10x Xenium.",
    "out/cosmx": "CosMx flat files: the exprMat and metadata CSV files exported from AtoMx.",
    "out/counts": "A counts table: one row per gene and one column per sample (CSV / TSV / Excel), for example from a core facility.",
    "out/star": "STAR ReadsPerGene.out.tab files, one per sample.",
    "out/salmon": "Salmon quant.sf files, one per sample; transcripts are summed per gene.",
}


def tool_help(assay: str, fastq: bool, key: str) -> str:
    if fastq:
        return TOOLS.get(f"{assay}/{key}", "")
    if assay == "bulk" and key == "kallisto":
        return "Kallisto abundance.tsv files, one per sample; transcripts are summed per gene."
    return TOOLS.get(f"out/{key}", "")


def as_dict() -> dict:
    return dict(cards=CARDS, options=OPTIONS, assay=ASSAY, start=START, tools=TOOLS)
