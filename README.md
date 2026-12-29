# ursoDATA

**Turn FASTQ files, or the output you got from a core facility or company, into a Seurat v5 `.rds` and a Scanpy/AnnData `.h5ad`.**
Bulk RNA-seq, single-cell and spatial (Visium, Visium HD, Xenium, CosMx). A desktop app for Mac, Windows and Linux, a web UI, and a command line. MIT licence.

```
FASTQ ─► FastQC/MultiQC ─► STARsolo | Kallisto|bustools | Alevin-fry | STAR | HISAT2 | Salmon | Kallisto ─┐
Cell Ranger / Space Ranger / STARsolo / kb / alevin-fry / Parse / Xenium / CosMx output ─────────────────┤
Sample sheet (Excel-like metadata) ──────────────────────────────────────────────────────────────────────┤
Reference genome (human, macaque, pig, mouse, rat, mixed species, or your own FASTA + GTF) ───────────────┤
                                                                                                         ▼
                                     Seurat v5 .rds (layer-based)  +  AnnData .h5ad (spliced / unspliced layers)
                                     +  SpatialData .zarr (spatial data)
                                                                                                         ▼
                                     Plot studio (figures and panels: PNG / PDF / SVG)  ─►  Report (Word, PowerPoint, PDF)
```

<p align="center">
<img src="docs/screenshots/desktop-01-data.png" alt="ursoDATA desktop app" width="49%"> <img src="docs/screenshots/web-01-data.png" alt="ursoDATA web UI" width="49%">
</p>

The [user manual](docs/MANUAL.md) shows every step with screenshots. [docs/BUILDING.md](docs/BUILDING.md) explains how to build the Mac `.dmg`, Windows `.exe` and Linux AppImage, `.deb` and `.tar.gz`.

## Download

**Version 0.2.6**, direct downloads (all versions are on the [Releases](../../releases) page, under **Assets**):

| System | Download | Notes |
|---|---|---|
| macOS, Apple Silicon (M1 and later) | [ursoDATA-0.2.6-mac-arm64.dmg](https://github.com/ursomics/ursoDATA/releases/download/v0.2.6/ursoDATA-0.2.6-mac-arm64.dmg) | Open the dmg and drag ursoDATA to Applications. If macOS says it can't check the app, see [First launch](docs/MANUAL.md#22-first-launch). |
| macOS, Intel | [ursoDATA-0.2.6-mac-intel.dmg](https://github.com/ursomics/ursoDATA/releases/download/v0.2.6/ursoDATA-0.2.6-mac-intel.dmg) | As above. |
| Windows 10/11 | [ursoDATA-0.2.6-windows-setup.exe](https://github.com/ursomics/ursoDATA/releases/download/v0.2.6/ursoDATA-0.2.6-windows-setup.exe) | Installer. If SmartScreen appears: **More info → Run anyway**. |
| Linux (x86_64) | [ursoDATA-0.2.6-linux-x86_64.AppImage](https://github.com/ursomics/ursoDATA/releases/download/v0.2.6/ursoDATA-0.2.6-linux-x86_64.AppImage) | `chmod +x ursoDATA-0.2.6-linux-x86_64.AppImage`, then double-click it. |
| Linux: Debian / Ubuntu (x86_64) | [ursoDATA-0.2.6-linux-amd64.deb](https://github.com/ursomics/ursoDATA/releases/download/v0.2.6/ursoDATA-0.2.6-linux-amd64.deb) | `sudo apt install ./ursoDATA-0.2.6-linux-amd64.deb`, then open ursoDATA from the app menu (or run `ursodata`). |
| Linux: any distro (x86_64) | [ursoDATA-0.2.6-linux-x86_64.tar.gz](https://github.com/ursomics/ursoDATA/releases/download/v0.2.6/ursoDATA-0.2.6-linux-x86_64.tar.gz) | `tar xzf ursoDATA-0.2.6-linux-x86_64.tar.gz`, then `./ursoDATA-0.2.6-linux-x86_64/install.sh` (no sudo; `--remove` uninstalls). |

On a Mac, opening the dmg shows this window. Drag **ursoDATA** onto **Applications**:

<p align="center"><img src="docs/screenshots/mac-installer.png" alt="ursoDATA dmg installer window" width="560"></p>

The apps contain everything for the "existing pipeline output" route and `.h5ad` output. Aligners (STAR, kb, salmon…) and R/Seurat are installed separately. The app has an **Install** button for each missing tool under **Packages**, **Install all** for the rest in one go, and **Remove** for tools you no longer need (on Mac and Linux it needs conda/Miniforge). On Windows it installs kallisto | bustools, FastQC with MultiQC, R and Seurat; the other aligners are only made for Mac and Linux.

**STAR and salmon on Windows.** STAR, salmon, simpleaf and TRUST4 are only made for Mac and Linux, so they don't run in the Windows app. For 10x single-cell FASTQ files, use kallisto | bustools there (with spliced and unspliced counts; it needs much less memory than STAR). For bulk or BCR/TCR FASTQ files, run ursoDATA on a Mac or Linux computer, or in WSL (Linux inside Windows). The Windows app opens the results. See [the manual](docs/MANUAL.md#28-star-and-salmon-on-windows).

## A quick tour

New in 0.2: a simpler desktop app with four pages, **Setup**, **Results**, **Plot studio** and **Report**. Press **Try the demo data** to see it work on 800 real blood cells before you use your own.

| | |
|---|---|
| **Data**: pick what you have, or let ursoDATA check the folder. It finds the samples, the program that made them, and for FASTQ the 10x chemistry. <br><img src="docs/screenshots/desktop-02-fastq.png" width="100%"> | **Samples**: an Excel-like table, one row per sample. Every column goes into each cell's metadata. <br><img src="docs/screenshots/desktop-04-samples.png" width="100%"> |
| **Options**: switches that already fit your data, next to a preview of the object you will get. <br><img src="docs/screenshots/desktop-05-options.png" width="100%"> | **Run**: a map from samples to files, the commands and the log. <br><img src="docs/screenshots/desktop-07-run-finished.png" width="100%"> |
| **Results**: the files, the quality of every sample, and three looks: ursoDATA, Scanpy and Seurat. <br><img src="docs/screenshots/desktop-08-results.png" width="100%"> | **Plot studio**: figures with journal settings, saved as PNG, PDF or SVG. <br><img src="docs/screenshots/desktop-09-plot-studio.png" width="100%"> |
| **Panel figures**: Figure 1, 2, 3 in tabs. Click figures to make A, B, C, then set sizes and spacing, drag, and line them up. <br><img src="docs/screenshots/desktop-10-panel-figure.png" width="100%"> | **Report**: Word, PowerPoint or PDF with legends, Methods and references, previewed page by page. <br><img src="docs/screenshots/desktop-11-report.png" width="100%"> |
| **Toolbar**: large icons, a slim row, or hidden. <br><img src="docs/screenshots/desktop-13-large-icons.png" width="100%"> | **Light or dark**, in three text sizes. <br><img src="docs/screenshots/desktop-14-light.png" width="100%"> |

The web UI makes the same files in five steps. The [user manual](docs/MANUAL.md) walks through everything.

## What it does

| Step | Details |
|---|---|
| **Your data** | Pick one or more folders (Cmd/Ctrl-click several at once, or click again to add more; several folders get a tick box each), or **drag and drop** folders or files onto the window (a dropped file adds its folder with only that sample ticked). ursoDATA finds the samples in them (FASTQ files grouped by sample, or one folder per sample of pipeline output), shows a file-type badge for each (FASTQ, H5, MTX, Solo.out…), and lets you untick any you don't want. BCR and TCR libraries are listed apart and attached to their sample. |
| **Start from FASTQ** | Single-cell: **STARsolo**, **Kallisto\|bustools** (`kb`), **Alevin-fry** (`simpleaf`). Bulk: **STAR**, **HISAT2 + featureCounts**, **Salmon**, **Kallisto**. FastQC + MultiQC reports for every run. Spatial data starts from existing output. |
| **BCR and TCR** (VDJ) | Added to the cells of the matching sample, from Cell Ranger `vdj` or TRUST4 results, or from **VDJ FASTQ files, assembled with TRUST4** (human and mouse; Mac and Linux). VDJ libraries are told apart from gene expression by their reads and names. Every cell gets its clone (named per sample), clone size, V and J genes, CDR3 (amino acids and DNA) and antibody class. **BCR or TCR without gene expression** works too: an `.h5ad`, a clone table and a cell table. |
| **10x chemistry** | Detected from the reads (R1 length, poly-T vs 5' TSO, and which 10x barcode list the barcodes match: 3' v2, v3/v3.1, v4, 5'). The matching **barcode whitelist** is picked for STARsolo / alevin-fry and downloaded with one click into `~/.ursodata/whitelists`. Also `ud chemistry` and `ud whitelist`. |
| **Start from pipeline output** | Cell Ranger `count`/`multi` (folder or `.h5`, filtered or raw, Antibody Capture), **Cell Ranger ARC** (RNA and ATAC of the same nuclei in one object; the peaks of several samples are merged and counted again), STARsolo `Solo.out`, `kb count`, Alevin-fry/simpleaf, **Parse Biosciences** split-pipe (`DGE_filtered`; each cell keeps its barcode `bc_wells` and the well of each round), Space Ranger (Visium, and Visium HD as segmented cells or bins of any size), **Xenium** bundles, **CosMx** flat files, bulk tables (STAR `ReadsPerGene`, Salmon `quant.sf`, Kallisto `abundance.tsv`, plain counts). |
| **Reference genomes** | Human (GRCh38), rhesus macaque (Mmul_10), pig (Sscrofa11.1), mouse (GRCm39) and rat (GRCr8). **Download** them (with progress; skipped if already installed) or **Upload files** you already have. Tick two or more species for xenograft / barnyard samples and ursoDATA builds a combined reference. Or add your own **FASTA + GTF**. Aligner indexes are built once and reused. |
| **Spliced / unspliced** | One switch when starting from FASTQ. STARsolo Velocyto, Kallisto\|bustools `nac` or `lamanno`, Alevin-fry USA mode. Stored as `spliced`, `unspliced`, `ambiguous` layers. (Cell Ranger output has total counts only.) |
| **Annotation** | Gene symbols, Ensembl IDs, biotype, chromosome, MT / ribosomal / hemoglobin flags, `percent.mt`. Choose which gene IDs to store (symbol, Ensembl, any GTF attribute such as `entrez_id`) and which one names the rows. Optional cell-type labels from a labelled `.h5ad` or a marker-gene JSON. |
| **Sample sheet** | Excel-like editor: paste from Excel, fill down, Tab/Enter move down, dropdown columns, validation, add or rename columns. Import/export CSV, TSV, Excel. Every column is added to each cell's metadata. |
| **Outputs** | `<file name>.rds` (Seurat v5 Assay5, one `counts.<sample>` layer per sample, ready for `IntegrateLayers()`), `<file name>.h5ad` (file name set separately from the project name), for spatial data also `<file name>.zarr` (SpatialData; off by default), `sample_metadata.csv`, `job.json` (re-runnable), `qc/` reports (FastQC + `qc/multiqc_report.html`). |
| **Results** (desktop) | Every figure of the run in one list (QC, FastQC, alignment, BCR and TCR), with the medians of each sample, right after the run. Each figure in the ursoDATA, Scanpy or Seurat look; QC violins as violins, curves or dots. Copy the R or Python line that opens each file. |
| **Plot studio** (desktop) | QC violins with optional cut-off lines, cells per sample, genes vs UMIs, UMIs per cell ranked, top expressed genes, summary table. Spatial data: a **tissue map** of any gene, cluster or count, on the tissue picture, with a click to zoom in. From FASTQ runs: all FastQC plots (one file, or all files like MultiQC), a FastQC summary, and STAR alignment scores and reads in genes. With BCR or TCR data: cells with a receptor, clone size, antibody class, V genes, CDR3 length and clones shared between samples. Size, DPI, font, palette (colorblind-safe Okabe-Ito included), points, axis lines, labels and color key, with undo. **Panel figures** at a journal width in mm: arrangement, spacing, size and place of every panel, drag, align, equal gaps. Saved to `figures/` as PNG / PDF / SVG with editable text. |
| **Report** (desktop) | Word, 16:9 PowerPoint and PDF reports in `report/`, previewed before you make them: data summary and per-sample table, the figures you tick (drag to reorder) with legends, and Methods with numbered, PubMed-checked references (also as `.ris` for EndNote / Zotero / Mendeley). Plain black Arial, or your own Word / PowerPoint template. A **Methods and packages** report (Word / PDF) has a full, manuscript-style Methods section with settings, versions and references, plus tables of every package and tool the run used. |

## Install from source

You need [Miniforge](https://github.com/conda-forge/miniforge) (conda/mamba).

```bash
git clone https://github.com/ursomics/ursoDATA.git
cd ursoDATA
conda env create -f environment.yml      # Mac / Windows / Linux: app, web UI, all readers, .h5ad
conda activate ursodata
ud tools                                 # shows which aligners / R / Seurat were found
```

| Environment file | What you get | Best for |
|---|---|---|
| `environment.yml` | Python 3.12, desktop app (PySide6), web UI, every pipeline-output reader, `.h5ad` output. Missing tools can be installed later from the app. | Laptops (Mac, Windows, Linux) |
| `environment-full.yml` | All of the above plus STAR, HISAT2, Salmon, Kallisto, kb, simpleaf, TRUST4, FastQC, MultiQC, R and Seurat 5. | Linux workstations and servers (AWS EC2) |

**On another computer**: clone the repository there and repeat the steps above. Before you start work, run `git pull` to get the latest changes; when you finish, `git add -A && git commit -m "…" && git push`. See [docs/BUILDING.md](docs/BUILDING.md#working-on-another-mac) for moving the Apple signing certificate.

Extras with pip, inside the environment: `pip install -e ".[dev]"` (tests).

**Docker** (Linux, full toolset): `docker build -t ursodata . && docker run -p 8765:8765 -v $PWD:/data -v urso_refs:/refs ursodata`, then open the URL with `?token=…` from the log.

**Cell Ranger and Space Ranger are never run by ursoDATA** (10x licence). Their **output** (`outs/` folders or `.h5`) is read directly.
The `.rds` step needs R with **Seurat ≥ 5**. Without it, ursoDATA still writes the `.h5ad` and keeps the staged files in `<output>/seurat_stage`, so you can run `Rscript src/ursodata/R/to_seurat.R seurat_stage out.rds` later.

## Use it

```bash
ud desktop    # desktop app (Qt; native look on Mac, Windows and Linux, dark or light)
ud web        # web UI at http://127.0.0.1:8765 (dark / light / auto switch in the sidebar)
ud demo       # builds both objects from tiny synthetic data
```

The desktop app has four pages: **Setup** (Data, Samples, Options, Run), **Results**, **Plot studio** and **Report**. The web UI has the setup in five steps. In both, *Preview commands* shows every command before anything runs.

`ud` is the short command. `ursodata` works too, and so do the old names `uo` and `ursoobject`.

**Command line:**

```bash
ud metadata template singlecell_processed -o samples.csv
ud metadata validate singlecell_processed samples.csv
ud build --samples samples.csv --source cellranger --reference human -o results --name study1
ud build --samples samples.csv --source cellranger --reference human -o results
ud build --job examples/job_fastq_kallisto.yaml --dry-run
ud ref list | fetch human | add my_genome --fasta g.fa.gz --gtf g.gtf.gz | index human star
ud ref combine human mouse          # mixed-species reference
ud tools
```

**Python:**

```python
from ursodata import build_objects
from ursodata.config import Job
res = build_objects(Job(name="study1", outdir="results", source="cellranger", samples=[
    {"sample_id": "ctrl", "path": "/data/ctrl/outs", "condition": "control"},
    {"sample_id": "trt",  "path": "/data/trt/outs",  "condition": "treated"}]))
res["adata"]   # AnnData;  res["rds"], res["h5ad"] = file paths
```

### On a server (AWS EC2 / S3)

Run `ud web` on the instance and tunnel: `ssh -L 8765:localhost:8765 user@ec2-host`, then browse `http://localhost:8765`. With `--host 0.0.0.0` an access token is required and printed at start. Folder pickers browse the server's files; mount S3 (`mountpoint-s3`, `s3fs`) or sync it first.

## Build the desktop apps

```bash
bash packaging/macos/build_app.sh                                  # Mac: signed + notarized .dmg
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1   # Windows: Setup .exe
bash packaging/linux/build_appimage.sh                             # Linux: .AppImage
bash packaging/linux/build_deb_tar.sh                              # Linux: .deb and .tar.gz (after the AppImage)
```

Or push a version tag (`git tag v0.2.6 && git push --tags`) and GitHub Actions builds all three and attaches them to a Release. Signing setup and details: [docs/BUILDING.md](docs/BUILDING.md).

## Notes on the Seurat object

* The RNA assay is a v5 `Assay5`. With several samples the layers are split per sample (`counts.ctrl`, `counts.trt`, …); turn off *split layers* for one joined layer.
* Seurat turns underscores in gene names into dashes. Original symbols and Ensembl IDs are kept in the feature metadata (`gene_name`, `gene_ids`).
* Xenium / CosMx cells get centers and outlines as a Seurat v5 `FOV`, and in `obsm["spatial"]` and `uns["outlines"]`. Control probes become extra assays. Visium uses Seurat's `Load10X_Spatial()`; Visium HD cells and bins get the same image object and assay names.
* `.zarr` (SpatialData): pictures, shapes (cells, bins or spots) and one table; every sample is a coordinate system of its own. Checked by opening it with spatialdata 0.9.
* `.h5ad`: `X` = raw counts, or log-normalized when processing is on (raw counts then in `layers["counts"]`).

## Status and limits (v0.2)

* Tested with synthetic data (pytest, Seurat 5 and anndata round trips), the web UI in a headless browser, and the desktop app on a virtual display. The Linux AppImage was built and launched.
* Aligner command lines are tested as commands (`--dry-run`), not yet against real FASTQ. Preview them first and compare with your installed versions (`ud tools`).
* Built-in genomes: GENCODE (human 49, mouse M38) and Ensembl 115 (macaque, pig, rat). `ud ref check` tests the links.
* Not supported yet: Slide-seq, MERFISH, ATAC from FASTQ files or without RNA.

## Development

```bash
conda activate ursodata
pip install -e ".[dev]" && pytest -q
```

Project layout: `src/ursodata/` (engine, `qt/` desktop app, `web/` web UI, `R/` Seurat script), `packaging/` (app builds), `docs/`, `examples/`, `tests/`.

© 2026 Ursus (@ursomics) · MIT licence

## Code signing

The macOS apps are signed with an Apple Developer ID and notarized by Apple. The Windows installer is not code-signed yet, so SmartScreen may ask once: click **More info → Run anyway**.

## Privacy

ursoDATA does not send your data or any information about you to other networked systems unless you ask it to. It uses the network to download reference genomes (GENCODE / Ensembl) and barcode lists, and to install tools (conda-forge / bioconda), when you press **Download** or **Install**. The desktop app also asks GitHub for the latest version number when it opens. That request contains nothing about you or your data, and you can turn it off under **Help → Check for updates when ursoDATA opens**.
