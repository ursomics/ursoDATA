"""Short, plain-language explanations shown in the desktop app and the web UI (one place, so both say the same)."""

# Card descriptions (shown under each card title)
CARDS = {
    "experiment": "Tell ursoDATA what kind of data you have and where you are starting from. The explanation below changes with your choices.",
    "your_data": "Pick the folder(s) with your data. Each sample found becomes one row of the sample sheet.",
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

# "About this step" box at the top of each page: input -> this step -> output, then why / what it does / what to check.
# The input and output boxes get a short live detail from the app (e.g. "FASTQ files", ".rds + .h5ad").
ABOUT = {
    "data": dict(icon="📁", step="Find samples", inp="Your data", out="Samples + outputs",
                 why="Everything starts from your raw data and what you want to get out of it.",
                 does="Looks through the folders you pick: FASTQ files, or existing pipeline output (Cell Ranger, STARsolo, kb, alevin-fry, Space Ranger…). It sees which one you have, sets the experiment, groups the files into samples and works out each sample's type.",
                 check="Every sample you expect is listed with the right type badge, and the outputs you want are ticked.",
                 more="FASTQ files are grouped by sample name (the part before _S1_L001_R1_001). Pipeline output is one folder per sample. "
                      "BCR and TCR libraries are listed apart from the samples and attached to the sample with the same name. Untick a folder or a sample to leave it out. The project name labels the run; "
                      "the file name is what the .rds and .h5ad files are called."),
    "refs": dict(icon="🧬", step="Genome", inp="Species", out="Index + gene names",
                 why="Reads are aligned to a genome, and every gene needs a name and flags such as mitochondrial or ribosomal.",
                 does="Downloads (or takes your uploaded) genome FASTA and gene GTF, and builds the aligner index once so later runs reuse it.",
                 check="The species matches your samples and the genome shows as installed. Tick two species only for xenograft or barnyard samples.",
                 more="Starting from pipeline output only the GTF is used, to add gene names and flags. The STAR index for human needs about 32 GB of memory "
                      "and takes a while to build; Kallisto and Salmon indexes are much quicker. Use your own FASTA + GTF "
                      "for other species or versions; they must come from the same release."),
    "samples": dict(icon="📋", step="Sample sheet", inp="Samples found", out="Cell metadata",
                    why="Condition, batch and donor details are what make the data usable for comparisons later.",
                    does="Copies every column of the sheet to each cell's metadata, in both the Seurat and AnnData objects.",
                    check="No red cells, every sample ID is unique, and the same condition is always spelled the same way.",
                    more="Paste a block straight from Excel, fill down with Cmd/Ctrl+D, and add or rename columns with right-click. "
                         "Import or export CSV, TSV or Excel to keep the sheet with your lab notes. Problems are listed under the sheet; "
                         "double-click one to jump to its cell."),
    "options": dict(icon="⚙️", step="Settings", inp="Your choices", out="Run plan",
                    why="The defaults suit most data, but a few choices change what ends up in the objects.",
                    does="Sets spliced / unspliced layers, which gene IDs to keep, annotation, and how much of this computer to use.",
                    check="Threads and memory fit this machine (STAR needs about 32 GB for human) and the gene name option is the one you use.",
                    more="Only the settings that apply to your experiment and tool are shown. Spliced / unspliced layers are only made when "
                         "starting from FASTQ. Seurat-only options are greyed out when the .rds output is not ticked."),
    "run": dict(icon="▶", step="Run", inp="Plan", out="Your objects",
                why="One click turns your data into ready-to-use objects.",
                does="Runs QC, counting and annotation, then builds the objects. Progress and the full log show on this page.",
                check="Preview the commands first. When it is done, check the cell and gene numbers in the report.",
                more="Preview (dry run) prints every command and runs nothing, so you can check the plan first. The output folder gets "
                     "the .rds / .h5ad files, sample_metadata.csv, the qc/ reports and job.json, which lets you re-run the same job later."),
    "plots": dict(icon="📊", step="Plot studio", inp="Finished run", out="Figures",
                  why="Check the data before analysis, and get QC figures ready for a paper or a lab meeting.",
                  does="Draws cells per sample, UMI / gene / % mt violins, the QC scatter, UMIs per cell ranked, top expressed genes and the FastQC "
                       "summary from the output folder, with journal settings (size, DPI, font, palette).",
                  check="Low-quality cells (few genes, high % mt) and samples that look very different from the others.",
                  more="Saved figures go to <output folder>/figures as PNG, PDF and/or SVG, with editable text in PDF and SVG. "
                       "Double-click a saved figure to load its settings again. The look you pick is remembered for next time."),
    "report": dict(icon="📄", step="Report", inp="Saved figures", out=".pptx + .docx",
                   why="Share the results without opening R or Python.",
                   does="Builds a 16:9 PowerPoint and a Word report: title, data summary, per-sample table, your figures with captions, "
                        "and a Methods paragraph with numbered references.",
                   check="The figure order, and the methods text before you paste it into a paper.",
                   more="References were checked against PubMed. Save them as .ris to import into EndNote, Zotero or Mendeley. "
                        "The QC report from MultiQC opens from the link at the top."),
}

# One-line hints under individual options
OPTIONS = {
    "project_name": "Name of the study. Stored inside the objects (Seurat project name) and in the run summary.",
    "file_name": "Name of the output files, without extension. Leave empty to use the project name.",
    "outdir": "A folder for the results. It is created if it doesn't exist.",
    "formats": "AnnData .h5ad for Python (Scanpy); Seurat .rds for R. The .rds needs R with Seurat 5 installed.",
    "zarr": "SpatialData .zarr, a folder with the counts, tissue pictures and cell outlines together. For Python (spatialdata, squidpy, napari) and for R (spatialdataR). ursoDATA needs nothing extra to write it.",
    "include_unspliced": "Extra spliced / unspliced count layers for RNA velocity (scVelo, velocyto), counted from the FASTQ files. Only for FASTQ runs: Cell Ranger output has no spliced / unspliced counts. Leave on unless you want smaller files.",
    "kb_workflow": "nac: mature + nascent counts (recommended). lamanno: classic spliced / unspliced. standard: total counts only (smallest index).",
    "kb_filter": "Drops barcodes that are empty droplets, keeping real cells.",
    "alevin_resolution": "How reads that match several genes are counted. cr-like matches Cell Ranger; leave it unless you have a reason.",
    "alevin_cells": "How cells are told apart from empty droplets. unfiltered-pl keeps all listed barcodes and filters later; knee finds the cut-off automatically.",
    "star_bam": "A sorted BAM lets you view reads in IGV, but it is slow to write and very large.",
    "whitelist_dir": "The list of valid 10x barcodes for your chemistry (for example 3M-february-2018.txt.gz for v3). STARsolo needs it.",
    "expect_cells": "Roughly how many cells you loaded. 0 (automatic) works for most runs.",
    "matrix": "filtered: only barcodes the pipeline called as cells (usual). raw: every barcode, for your own empty-droplet filtering.",
    "hd_bin": "What to read from Visium HD or Stereo-seq. Several can be on: each one gets its own files, made in one run. Cells: the segmented cells of Space Ranger 4 or newer, with their outlines. Bins: 8 µm is the usual size and on to start with, 2 µm is the finest the slide has and very large, 16 µm is smaller and smoother. Other sizes appear when Space Ranger made them. Stereo-seq: the cells found by SAW, or bins of 10, 25, 50 and 100 µm (bin 20, 50, 100 and 200). Standard Visium ignores this.",
    "bulk_strand": "Library strandedness. Most modern kits (for example Illumina TruSeq Stranded) are reverse. Ask your core if unsure.",
    "fastqc": "Quality reports for every FASTQ file (read quality, adapters, duplication), combined into one MultiQC page.",
    "split_layers": "Keeps each sample's counts in its own layer (counts.ctrl, counts.trt …), which Seurat 5 integration expects.",
    "save_figures": "When the run is done, every standard figure is saved in the folder figures inside your results: summary table, cells per sample, violins, scatter, UMI rank, top genes, and the FastQC, STAR, BCR/TCR and tissue figures your run has. They are drawn in the look you last used. Panel figures are not made.",
    "normalize": "Adds log-normalized layers so the object is ready for plots right away.",
    "annotate_genes": "Adds gene symbols, Ensembl IDs, biotype and MT / ribosomal / hemoglobin flags, plus percent.mt per cell.",
    "gene_names": "Tick every gene ID you want stored in the gene metadata, then pick one for the row names. Gene symbols are easiest to read; Ensembl IDs are unique and stable. Other: type GTF gene attributes, for example entrez_id.",
    "celltype_reference": "Optional. A labelled .h5ad (for example a published atlas). Each cell gets the label of the most similar reference cell type.",
    "celltype_label_key": "The column in that reference that holds the cell-type names.",
    "celltype_markers": "Optional. A .json of marker genes per cell type, for example {\"T cell\": [\"CD3E\", \"CD2\"]}. Each cell gets a score per type.",
    "cell_metadata": "Optional. A table with one row per cell (first column = barcode), for example demultiplexing or hashtag calls, merged into the metadata.",
    "threads": "CPU cores for the aligners. Set automatically to all cores of this computer but one, so it stays usable while it runs.",
    "mem": "Memory for the aligners. Set automatically to about 85% of this computer's memory (at least 4 GB left for the system). STAR needs about 32 GB for human or mouse; with less, choose kb or alevin-fry.",
}

ASSAY = {
    "bulk": "Bulk RNA-seq: one expression profile per sample (tissue or sorted population). You get a samples × genes object.",
    "singlecell": "Single-cell RNA-seq (10x Chromium and similar): thousands of cells per sample, each with its own barcode. You get a cells × genes object from the gene-expression (GEX) library. BCR and TCR (VDJ) libraries are added to the cells too: from Cell Ranger or TRUST4 results, or from FASTQ files, which are assembled with TRUST4.",
    "spatial": "Spatial transcriptomics: expression plus each spot's or cell's position in the tissue (Visium, Visium HD, Xenium, Atera, CosMx, Stereo-seq).",
}
START = {
    "fastq": "FASTQ files: the raw reads from the sequencer. ursoDATA runs QC, counts them with the tool below, then builds the objects.",
    "processed": "Existing pipeline output: you already have count matrices (from a core, a company or your own pipeline). They are read directly; nothing is re-aligned.",
    "spatial": "Spatial data starts from the vendor's output (Space Ranger, Xenium, Atera, CosMx, Stereo-seq), so FASTQ is not offered here.",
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
    "out/spaceranger": "Space Ranger output for Visium or Visium HD: counts plus the tissue image and positions. For Visium HD pick cells or the bin size in Options.",
    "out/atera": "Atera output: the cell-by-gene matrix, cell centers and outlines (in µm), clusters and cell types from 10x Atera.",
    "out/xenium": "Xenium output bundle: the cell-by-gene matrix and cell centroids (in µm) from 10x Xenium.",
    "out/cosmx": "CosMx flat files: the exprMat and metadata CSV files exported from AtoMx.",
    "out/stereoseq": "Stereo-seq output of SAW: cells with their outlines (.cellbin.gef) or square bins (.tissue.gef), or the same as text (.gem.gz).",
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
    return dict(cards=CARDS, options=OPTIONS, assay=ASSAY, start=START, tools=TOOLS, about=ABOUT)
