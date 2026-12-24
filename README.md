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
                                                                                                         ▼
                                     Plot studio (QC figures: PNG / PDF / SVG)  ─►  Report (PowerPoint, Word, methods + references)
```

<p align="center">
<img src="docs/screenshots/desktop-01-data.png" alt="ursoDATA desktop app" width="49%"> <img src="docs/screenshots/web-01-data.png" alt="ursoDATA web UI" width="49%">
</p>

The [user manual](docs/MANUAL.md) shows every step with screenshots. [docs/BUILDING.md](docs/BUILDING.md) explains how to build the Mac `.dmg`, Windows `.exe` and Linux AppImage, `.deb` and `.tar.gz`.

## Download

**Version 0.1.21**, direct downloads (all versions are on the [Releases](../../releases) page, under **Assets**):

| System | Download | Notes |
|---|---|---|
| macOS, Apple Silicon (M1 and later) | [ursoDATA-0.1.21-mac-arm64.dmg](https://github.com/ursomics/ursoDATA/releases/download/v0.1.21/ursoDATA-0.1.21-mac-arm64.dmg) | Open the dmg and drag ursoDATA to Applications. If macOS says it can't check the app, see [First launch](docs/MANUAL.md#22-first-launch). |
| macOS, Intel | [ursoDATA-0.1.21-mac-intel.dmg](https://github.com/ursomics/ursoDATA/releases/download/v0.1.21/ursoDATA-0.1.21-mac-intel.dmg) | As above. |
| Windows 10/11 | [ursoDATA-0.1.21-windows-setup.exe](https://github.com/ursomics/ursoDATA/releases/download/v0.1.21/ursoDATA-0.1.21-windows-setup.exe) | Installer. If SmartScreen appears: **More info → Run anyway**. |
| Linux (x86_64) | [ursoDATA-0.1.21-linux-x86_64.AppImage](https://github.com/ursomics/ursoDATA/releases/download/v0.1.21/ursoDATA-0.1.21-linux-x86_64.AppImage) | `chmod +x ursoDATA-0.1.21-linux-x86_64.AppImage`, then double-click it. |
| Linux: Debian / Ubuntu (x86_64) | [ursoDATA-0.1.21-linux-amd64.deb](https://github.com/ursomics/ursoDATA/releases/download/v0.1.21/ursoDATA-0.1.21-linux-amd64.deb) | `sudo apt install ./ursoDATA-0.1.21-linux-amd64.deb`, then open ursoDATA from the app menu (or run `ursodata`). |
| Linux: any distro (x86_64) | [ursoDATA-0.1.21-linux-x86_64.tar.gz](https://github.com/ursomics/ursoDATA/releases/download/v0.1.21/ursoDATA-0.1.21-linux-x86_64.tar.gz) | `tar xzf ursoDATA-0.1.21-linux-x86_64.tar.gz`, then `./ursoDATA-0.1.21-linux-x86_64/install.sh` (no sudo; `--remove` uninstalls). |

On a Mac, opening the dmg shows this window. Drag **ursoDATA** onto **Applications**:

<p align="center"><img src="docs/screenshots/mac-installer.png" alt="ursoDATA dmg installer window" width="560"></p>

The apps contain everything for the "existing pipeline output" route and `.h5ad` output. Aligners (STAR, kb, salmon…) and R/Seurat are installed separately. The app has an **Install** button for each missing tool (it needs conda/Miniforge).

## A quick tour

Five steps, the same in the desktop app and the web UI, then two **Tools** in the desktop app for the finished run. Each page starts with an **About this step** box: what goes in, what the step does, what comes out, and what to check.

| | |
|---|---|
| **1. Data & outputs**: pick your data folder(s) first; ursoDATA sets the experiment (single-cell / bulk / spatial, FASTQ or pipeline output), lists every sample with its file type, and detects the 10x chemistry with the matching barcode whitelist. <br><img src="docs/screenshots/desktop-02-your-data.png" width="100%"> | **2. Reference genome**: tick the species; download or upload a genome, or add your own FASTA + GTF. <br><img src="docs/screenshots/desktop-04-reference.png" width="100%"> |
| **3. Sample info**: an Excel-like sheet, one row per sample; every column goes into each cell's metadata. <br><img src="docs/screenshots/desktop-06-samples.png" width="100%"> | **4. Options**: only the options that apply to your data, with an explanation under each. <br><img src="docs/screenshots/desktop-07-options.png" width="100%"> |
| **5. Run**: preview the commands, run, and follow the progress bar and log. <br><img src="docs/screenshots/desktop-10-run-finished.png" width="100%"> | **Light or dark**, three text sizes, and a sidebar you can drag wider. <br><img src="docs/screenshots/desktop-12-light.png" width="100%"> |
| **Tools · Plot studio**: QC figures of the run (cells per sample, UMI / gene / % mt violins, QC scatter, UMI rank, top genes, FastQC) with journal settings; save as PNG, PDF or SVG. <br><img src="docs/screenshots/desktop-13-plot-studio.png" width="100%"> | **Tools · Report & export**: a PowerPoint or Word report from the saved figures, with a data summary, captions, and a Methods paragraph with references; link to the MultiQC report. <br><img src="docs/screenshots/desktop-14-report.png" width="100%"> |

The [user manual](docs/MANUAL.md) walks through every step with more screenshots.

## What it does

| Step | Details |
|---|---|
| **Your data** | Pick one or more folders (Cmd/Ctrl-click several at once, or click again to add more; each folder has a tick box), or **drag and drop** folders or files onto the window (a dropped file adds its folder with only that sample ticked). ursoDATA finds the samples in them (FASTQ files grouped by sample, or one folder per sample of pipeline output), shows a file-type badge for each (FASTQ, H5, MTX, Solo.out…), and lets you untick any you don't want. VDJ/BCR/TCR folders are skipped and can be attached separately. |
| **Start from FASTQ** | Single-cell: **STARsolo**, **Kallisto\|bustools** (`kb`), **Alevin-fry** (`simpleaf`). Bulk: **STAR**, **HISAT2 + featureCounts**, **Salmon**, **Kallisto**. FastQC + MultiQC reports for every run. Spatial data starts from existing output. |
| **GEX vs TCR / BCR** | FASTQ samples from VDJ libraries are recognised from their reads (constant-region sequences in read 2) or names, marked **TCR** / **BCR** and left out of the object; Cell Ranger `vdj` output folders are matched to their GEX sample and add `tcr_*` / `bcr_*` columns to every cell. |
| **10x chemistry** | Detected from the reads (R1 length, poly-T vs 5' TSO, and which 10x barcode list the barcodes match: 3' v2, v3/v3.1, v4, 5'). The matching **barcode whitelist** is picked for STARsolo / alevin-fry and downloaded with one click into `~/.ursodata/whitelists`. Also `ud chemistry` and `ud whitelist`. |
| **Start from pipeline output** | Cell Ranger `count`/`multi` (folder or `.h5`, filtered or raw, Antibody Capture), STARsolo `Solo.out`, `kb count`, Alevin-fry/simpleaf, **Parse Biosciences** split-pipe (`DGE_filtered`; each cell keeps its barcode `bc_wells` and the well of each round), Space Ranger (Visium and Visium HD bins), **Xenium** bundles, **CosMx** flat files, bulk tables (STAR `ReadsPerGene`, Salmon `quant.sf`, Kallisto `abundance.tsv`, plain counts). |
| **Reference genomes** | Human (GRCh38), rhesus macaque (Mmul_10), pig (Sscrofa11.1), mouse (GRCm39) and rat (GRCr8). **Download** them (with progress; skipped if already installed) or **Upload files** you already have. Tick two or more species for xenograft / barnyard samples and ursoDATA builds a combined reference. Or add your own **FASTA + GTF**. Aligner indexes are built once and reused. |
| **Spliced / unspliced** | One switch when starting from FASTQ. STARsolo Velocyto, Kallisto\|bustools `nac` or `lamanno`, Alevin-fry USA mode. Stored as `spliced`, `unspliced`, `ambiguous` layers. (Cell Ranger output has total counts only.) |
| **Annotation** | Gene symbols, Ensembl IDs, biotype, chromosome, MT / ribosomal / hemoglobin flags, `percent.mt`. Choose which gene IDs to store (symbol, Ensembl, any GTF attribute such as `entrez_id`) and which one names the rows. Optional cell-type labels from a labelled `.h5ad` or a marker-gene JSON. |
| **Sample sheet** | Excel-like editor: paste from Excel, fill down, Tab/Enter move down, dropdown columns, validation, add or rename columns. Import/export CSV, TSV, Excel. Every column is added to each cell's metadata. |
| **Outputs** | `<file name>.rds` (Seurat v5 Assay5, one `counts.<sample>` layer per sample, ready for `IntegrateLayers()`), `<file name>.h5ad` (file name set separately from the project name), `sample_metadata.csv`, `job.json` (re-runnable), `qc/` reports (FastQC + `qc/multiqc_report.html`). |
| **Plot studio** (desktop) | QC figures from the output folder: cells per sample, violins of UMIs / genes / % mt / % ribo by sample or condition (with optional cut-off lines), UMIs vs genes colored by % mt, UMIs per cell ranked, top expressed genes, per-sample summary table, reads per sample and a FastQC summary (read straight from the FastQC files). Size, DPI, font, palette (colorblind-safe Okabe-Ito included), points, axes, labels and legend. Saved to `figures/` as PNG / PDF / SVG with editable text. **Make the standard QC set** saves them all in one click. |
| **Report & export** (desktop) | 16:9 PowerPoint and Word reports in `report/`: title slide, data summary and per-sample table, the figures you tick (drag to reorder) with captions, and Methods with numbered, PubMed-checked references (also as `.ris` for EndNote / Zotero / Mendeley). A **package report** (Word / PDF, like R's `sessionInfo()`) lists the versions of every package and tool the run used. |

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
| `environment-full.yml` | All of the above plus STAR, HISAT2, Salmon, Kallisto, kb, simpleaf, FastQC, MultiQC, R and Seurat 5. | Linux workstations and servers (AWS EC2) |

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

Both follow the same five steps: **Data & outputs → Reference genome → Sample info → Options → Run**. *Preview commands (dry run)* shows every command before anything runs. In the desktop app, **Tools → Plot studio** and **Report & export** (under the Run button) turn the finished run into figures and a report.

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

Or push a version tag (`git tag v0.1.21 && git push --tags`) and GitHub Actions builds all three and attaches them to a Release. Signing setup and details: [docs/BUILDING.md](docs/BUILDING.md).

## Notes on the Seurat object

* The RNA assay is a v5 `Assay5`. With several samples the layers are split per sample (`counts.ctrl`, `counts.trt`, …); turn off *split layers* for one joined layer.
* Seurat turns underscores in gene names into dashes. Original symbols and Ensembl IDs are kept in the feature metadata (`gene_name`, `gene_ids`).
* Xenium / CosMx cells get centroids as a Seurat v5 `FOV` and in `obsm["spatial"]`. Control probes become extra assays. Visium / Visium HD use Seurat's `Load10X_Spatial()`.
* `.h5ad`: `X` = raw counts, or log-normalized when processing is on (raw counts then in `layers["counts"]`).

## Status and limits (v0.1)

* Tested with synthetic data (pytest, Seurat 5 and anndata round trips), the web UI in a headless browser, and the desktop app on a virtual display. The Linux AppImage was built and launched.
* Aligner command lines are tested as commands (`--dry-run`), not yet against real FASTQ. Preview them first and compare with your installed versions (`ud tools`).
* Built-in genomes: GENCODE (human 49, mouse M38) and Ensembl 115 (macaque, pig, rat). `ud ref check` tests the links.
* Not supported yet: Slide-seq, MERFISH, multiome (ATAC).

## Development

```bash
conda activate ursodata
pip install -e ".[dev]" && pytest -q
```

Project layout: `src/ursodata/` (engine, `qt/` desktop app, `web/` web UI, `R/` Seurat script), `packaging/` (app builds), `docs/`, `examples/`, `tests/`.

© 2026 Ursus (@ursomics) · MIT licence

## Code signing policy

Free code signing for the Windows installer is provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

**Team roles**
- Committers and reviewers: [ursomics](https://github.com/ursomics)
- Approvers: [ursomics](https://github.com/ursomics)

The macOS apps are signed with an Apple Developer ID and notarized by Apple.

## Privacy

ursoDATA does not send any information to other networked systems unless you ask it to. The only network use is downloading reference genomes (GENCODE / Ensembl) and installing tools (conda-forge / bioconda) when you press **Download** or **Install**.
