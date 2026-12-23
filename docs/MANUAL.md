# ursoDATA User Manual

Version 0.1.15 · © 2026 Ursus (@ursomics) · MIT licence

This manual walks you through ursoDATA step by step. You don't need to program to use the desktop app or the web UI.

---

## 1. What ursoDATA does

You give it either **FASTQ files** or the **output folders** you received from a core facility or company. It gives you back two files that analysis tools understand:

* **`project.rds`**: a Seurat v5 object for R (layer-based, one set of layers per sample).
* **`project.h5ad`**: an AnnData object for Python (Scanpy, scverse, Squidpy).

Along the way it can run quality control (FastQC and MultiQC), align and count reads, add gene annotation from a reference genome, and attach your sample metadata to every cell. Afterwards the desktop app's **Plot studio** makes QC figures of the run and **Report & export** turns them into a PowerPoint or Word report with a Methods paragraph and references.

| Experiment | Start from FASTQ with | Start from existing output |
|---|---|---|
| Bulk RNA-seq | STAR, HISAT2 + featureCounts, Salmon, Kallisto | STAR `ReadsPerGene`, Salmon `quant.sf`, Kallisto `abundance.tsv`, a counts table |
| Single-cell RNA-seq | STARsolo, Kallisto\|bustools, Alevin-fry | Cell Ranger, STARsolo, `kb count`, Alevin-fry / simpleaf, Parse Biosciences split-pipe |
| Spatial: Visium, Visium HD, Xenium, CosMx | not available (run the vendor software first) | Space Ranger `outs` folder, Xenium bundle, CosMx flat files |

---

## 2. Installing

### 2.1 The app (easiest)

Download the file for your computer from the project's GitHub **Releases** page (on the repository page, click **Releases** on the right, open the newest release, and look under **Assets**):

* **Mac**: `ursoDATA-<version>-mac-arm64.dmg` (Apple Silicon: M1 and later) or `ursoDATA-<version>-mac-intel.dmg` (Intel). Open it and drag **ursoDATA** to **Applications**.
* **Windows**: `ursoDATA-<version>-windows-setup.exe`. Run it and follow the installer.
* **Linux**, three choices:
  * Debian / Ubuntu: `ursoDATA-<version>-linux-amd64.deb`. Install it with `sudo apt install ./ursoDATA-<version>-linux-amd64.deb`. ursoDATA then appears in the app menu, and `ursodata` starts it from a terminal. Remove it with `sudo apt remove ursodata`.
  * Any distribution: `ursoDATA-<version>-linux-x86_64.tar.gz`. Unpack it (`tar xzf ursoDATA-*-linux-x86_64.tar.gz`) and run `./ursoDATA-<version>-linux-x86_64/install.sh`. It installs for your user only (no sudo) into `~/.local`, with a menu entry and the `ursodata` command. `install.sh --remove` uninstalls it. You can also run `./ursoDATA` from the unpacked folder without installing.
  * AppImage: `ursoDATA-<version>-linux-x86_64.AppImage`. Make it executable (`chmod +x ursoDATA-*.AppImage`) and open it.

The app can read pipeline output and write `.h5ad` files straight away. For FASTQ processing and `.rds` files you also need the aligners and R/Seurat. The app lists them under **This machine** with an **Install** button next to each missing one. Installing needs [Miniforge](https://github.com/conda-forge/miniforge); the tools go into `~/.ursodata/tools`.

### 2.2 First launch

* **Mac**: if the app is not signed with a Developer ID, macOS says it *cannot verify* ursoDATA. Click **Done**, then open **System Settings → Privacy & Security**, scroll down and click **Open Anyway** next to the ursoDATA message (or right-click the app in Applications → **Open**). You only do this once.
* **Windows**: if SmartScreen shows *Windows protected your PC*, click **More info → Run anyway**.
* **Linux**: if the AppImage won't start with a FUSE error, run it with `--appimage-extract-and-run` or install `libfuse2`.

### 2.3 From source with conda (Mac, Windows, Linux)

1. Install **Miniforge** from https://github.com/conda-forge/miniforge and open a new Terminal (on Windows, the *Miniforge Prompt*).
2. Get the code (download the zip from GitHub and unzip it, or `git clone`), then go into the folder:
   ```
   cd path/to/ursoDATA
   ```
3. Create the environment. It takes a few minutes the first time:
   ```
   conda env create -f environment.yml
   conda activate ursodata
   ```
   On a Linux workstation or server, `environment-full.yml` also installs every aligner, FastQC, MultiQC, R and Seurat 5 (slower to install).
4. Check what was found:
   ```
   ud tools
   ```
   Every tool you plan to use should say `OK`. Missing ones can be installed from the app.

To update later: get the new code, then `conda activate ursodata` and `pip install -e .` in the folder.

### 2.4 Python only (pip)

```
pip install -e ".[desktop]"
```

This gives you the app and all the "start from existing output" features, plus `.h5ad` files. Add `.[desktop]` for the desktop app. For `.rds` files you also need R with the **Seurat ≥ 5** package. For FASTQ processing you need the aligners on your PATH.

### 2.5 Cell Ranger and Space Ranger

These 10x Genomics programs are not run inside ursoDATA because of their licence. What does work is their **output**: a Cell Ranger `outs` folder (or `.h5`) and a Space Ranger `outs` folder are loaded like any other pipeline output (Step 1, *Existing pipeline output*).

### 2.6 Docker

```
docker build -t ursodata .
docker run -p 8765:8765 -v $PWD:/data -v urso_refs:/refs ursodata
```

Open the address printed in the log (it ends with `?token=...`). The image contains the full toolset (aligners, R, Seurat).

### 2.7 Checking that it works

```
ud demo
```

This makes tiny synthetic data and builds both files from it. Look in the `ursodata_demo/out` folder for `demo.h5ad` and `demo.rds`.

---

## 3. Starting the program

| Interface | Command | Best for |
|---|---|---|
| Desktop app | Open **ursoDATA** from Applications / Start menu, or `ud desktop` | Your own computer; native windows and file dialogs |
| Web UI | `ud web` (opens http://127.0.0.1:8765) | A browser, or a server through an SSH tunnel |
| Command line | `ud build ...` | Scripts and repeat runs |

`ud` is the short command; `ursodata`, and the old names `uo` and `ursoobject`, do the same thing.

The desktop app and the web UI follow the same five steps and look the same. The desktop app also has two **Tools** for a finished run: the **Plot studio** and **Report & export** (section 4, after step 5).

![The desktop app: numbered steps on the left, the page for the current step on the right](screenshots/desktop-01-data.png)

What you see:

* **Left sidebar**: the five steps, each with a round number and a status line under it (for example "4 of 4 samples" or "human"). The current step has an orange number. Below them are the **Run** and **Preview (dry run)** buttons, then **TOOLS** (**Plot studio** and **Report & export**), the **A / A / A** text-size switch, the **Light / Auto / Dark** switch and **Packages in this machine** (green dot = installed, red = missing, with an **Install** button). Drag the thin line on the right edge of the sidebar to make it wider or narrower.
* **About this step** (top of every page): what goes in → what this step does → what comes out, then *Why*, *What it does* and *What to check*. **More detail** opens a longer explanation. Click the title to fold the box away on every page; ursoDATA remembers it.
* **Cards** below it hold the settings for the step. Grey text under each setting explains it.

The light look (**Light** at the bottom of the sidebar; **Auto** follows your computer):

![Desktop app, light](screenshots/desktop-12-light.png)

The web UI (`ud web`) has the same layout in your browser:

![Web UI, step 1](screenshots/web-01-data.png)

![Web UI, light](screenshots/web-07-light.png)

---

## 4. The five steps and the tools

The sidebar shows the five steps with a short status under each (for example "4 of 4 samples" or "human"). A warning sign means that step still needs something.

### Step 1. Data and outputs

**Your data** comes first. Pick the data, and ursoDATA sets the rest of the page from it.

1. Press **Choose data folder…** and pick the folder with your FASTQ files, or the folder that holds one output folder per sample (Cell Ranger, STARsolo, kb, alevin-fry, Parse split-pipe, Space Ranger…). A native folder window opens. Or **drag and drop** folders or files from Finder / Explorer anywhere onto the window: a folder is added like Choose data folder; a file (for example the R1 and R2 FASTQ of one sample, or a `.h5`) adds its folder with only the samples of those files ticked.
2. ursoDATA looks at what is inside and sets the **Experiment** card below for you: *FASTQ files* or *Existing pipeline output*, and *Single-cell (GEX / VDJ)* (a short barcode read R1, or matrix.mtx / .h5 files), *Bulk* (long reads, or quant.sf / ReadsPerGene files) or *Spatial* (tissue_positions). A green line in the Experiment card says what it picked; change it there if it is wrong.
3. Every sample found is listed with a badge for the file type: **FASTQ**, **H5**, **MTX**, **Solo.out**, **kb**, **alevin** and so on. FASTQ files are grouped by sample name, across lanes (`_L001`, `_L002`…).
4. Samples in more than one place? In the folder window, Cmd-click (Ctrl-click on Windows/Linux) to pick several folders at once, or press **Choose data folder…** again: each click adds more folders, it never replaces the ones you have. Every folder gets a tick box: untick it to leave its samples out, tick it to bring them back. Remove a folder with its ✕ (web) or **Remove selected folder** (desktop). **Clear all** starts over.
5. Untick any sample you don't want. **Select all** and **Unselect all** help with long lists. Drag the lines between the column headings to make the Sample or Path column wider.
6. VDJ / BCR / TCR folders (Cell Ranger `vdj_b`, `vdj_t`) are skipped automatically, because they aren't gene-expression data. They are shown separately, and you can attach them to the matching sample.

**TCR / BCR FASTQ are found automatically.** In the same pass, ursoDATA reads a few thousand reads of each FASTQ sample: VDJ-enriched libraries carry the start of the T-cell receptor (TRAC / TRBC) or immunoglobulin constant genes in read 2 (typically 25–40 % of reads, against under 1 % in gene-expression libraries). Those samples get a **TCR** or **BCR** badge and are unticked, because the objects are built from gene-expression reads; run `cellranger vdj` on them and add its output to attach the clonotypes. Names such as `vdj_t`, `TCR`, `BCR` are used too. (The read check uses human constant regions; for mouse, name the folders so.)

**Chemistry and barcode whitelist** (single-cell FASTQ). They appear right under the folder list once samples are listed:

* **Chemistry**: detected from the reads of each sample: the length of R1, poly-T (3') or the template-switch oligo (5'), and which 10x barcode list the barcodes match (3' v2, 3' v3/v3.1, 3' v4, 5'). Until the 10x lists are on your computer it says *best guess*; after the download it is confirmed (for example "100% of barcodes are in 3M-february-2018.txt"). **Detect again** re-reads the files. A chemistry typed in the sample sheet (step 3) wins over detection.
* **Barcode whitelist** (STARsolo, and alevin-fry with *unfiltered-pl*): the list that matches the detected chemistry is picked for you. If it isn't on your computer yet, a **Download** button for exactly that list appears (18 MB for 10x 3' v3); it is saved in `~/.ursodata/whitelists`, or in the folder you choose under it. kb (kallisto) brings its own list and doesn't need it.

**Experiment** (set from your data; change it if needed)

* **Experiment type**: bulk, single-cell or spatial.
* **Start from**: *FASTQ files* (ursoDATA aligns and counts; choose the **quantification tool**) or *Existing pipeline output* (choose the **output type**, for example Cell Ranger).

The ticked samples become the rows of the sample sheet in step 3, where you add condition, batch and other details.

**Project & outputs**

* **Project name**: the name of the study. It is stored inside the objects (Seurat project name) and in the run summary.
* **File name**: the name of the output files, without extension. A preview underneath shows exactly what you will get, for example `LPS_study_v1.rds, LPS_study_v1.h5ad`. Leave it empty to use the project name.
* **Output folder**, and which files to write: Seurat v5 `.rds`, AnnData `.h5ad`, or both. The Seurat-only options in step 4 are greyed out when `.rds` is not ticked.

Which quantification tool?

| Tool | Notes |
|---|---|
| STARsolo | Free, fast, closest to Cell Ranger results. Spliced and unspliced counts through its Velocyto feature. Needs the 10x barcode whitelist for your chemistry: picked and downloaded on step 1 (see above). |
| Kallisto\|bustools | Very fast, low memory. Workflows: **nac** (mature / nascent / ambiguous), **lamanno** (spliced / unspliced), **standard** (total only). |
| Alevin-fry (simpleaf) | Selective alignment, USA mode for spliced / unspliced / ambiguous. |

**Step 1 in pictures.** Before you choose data: **Your data** is at the top, the **Experiment** card under it:

![Step 1: Your data first, then the experiment](screenshots/desktop-01-data.png)

After **Choose data folder…** (here the human demo FASTQ): the folder with its tick box, the detected chemistry (10x 3' v3, confirmed by the barcodes), the matching whitelist, and the 4 samples with their FASTQ badges:

![Step 1: Your data, chemistry, barcode whitelist and the 4 samples](screenshots/desktop-02-your-data.png)

The same card in the web UI:

![Web UI: Your data and Project & outputs](screenshots/web-02-your-data.png)

Set the project name, the file name (the preview shows the files you will get) and the output folder, and tick the outputs:

![Step 1: Project & outputs](screenshots/desktop-03-outputs.png)

**Parse Biosciences (Evercode WT) output.** Choose the split-pipe output folder. Every sample folder with `DGE_filtered/` (`count_matrix.mtx`, `all_genes.csv`, `cell_metadata.csv`) becomes one sample; `all-sample/` is used only when there are no per-sample folders. ursoDATA sets *Existing pipeline output → Parse Biosciences* for you and shows a **Parse** badge. Each cell is named by its Parse barcode combination (`bc_wells`, for example `01_37_80`), and all of `cell_metadata.csv` goes into the cell metadata as `parse_*` columns: the well of each barcoding round (`parse_bc1_well`, `parse_bc2_well`, `parse_bc3_well`), species, gene and transcript counts. *Matrix to load: raw* in step 4 reads `DGE_unfiltered/` instead. (Parse FASTQ files need Parse's own split-pipe first.)

### Step 2. Reference genome

The reference table lists the built-in genomes: **human (GRCh38), rhesus macaque (Mmul_10), pig (Sscrofa11.1), mouse (GRCm39), rat (GRCr8)**, plus any you added.

* **Use**: tick the species of your samples. Tick **two or more** if one sample has cells from several species (xenograft, barnyard / species-mixing). ursoDATA then needs a **combined reference**: install each species first, then press **Build** (web: the button in the hint above the table). Combined references appear in the table as, for example, `human+mouse`.
* **Download** fetches the FASTA and GTF from GENCODE / Ensembl with a progress bar. A genome that is already installed is not downloaded again.
* **Upload files** uses a FASTA and GTF you already have for that species (for example from your institute's shared drive), so nothing is downloaded.
* **Add your own genome** (below the table): give a name, a species label, a genome **FASTA** and a gene-level **GTF** (`.gz` is fine). ursoDATA checks that the chromosome names in the two files match.
* Aligner **indexes** (STAR, HISAT2, Salmon, Kallisto, kb, simpleaf) are built automatically the first time a run needs them and then reused. The **Aligner indexes** table under the genome list shows, for the selected genome, which indexes are built and what each one costs; the one your run uses is marked ▶. Press **Build** (or **Install + build** if the tool is missing) to build one ahead of time, or run `ud ref index human star`. Indexes are stored in the genome's folder, under `index/<tool>`.
* Starting from **pipeline output** (Cell Ranger, STARsolo, kb, alevin-fry, Parse, Space Ranger …) nothing is aligned, so no index is needed and the genome is **optional**: it only adds gene types and chromosomes from the GTF. Tick **Skip the reference genome** to go without it.

Genomes are stored in `~/.ursodata/references` (change it with the `URSO_REF_DIR` environment variable). The GTF is also used for **gene annotation**: gene symbols, Ensembl IDs, biotype, chromosome, and flags for mitochondrial, ribosomal and hemoglobin genes.

**Step 2 in pictures.** Tick the species. "Installed and ready" means nothing has to be downloaded; other rows have **Download** and **Upload files** buttons:

![Step 2: the reference genome table](screenshots/desktop-04-reference.png)

Lower on the page: the **Aligner indexes** table and **Add your own genome**:

![Step 2: build an index, or add your own FASTA + GTF](screenshots/desktop-05-own-genome.png)

The web UI:

![Web UI, step 2](screenshots/web-03-reference.png)

### Step 3. Sample info (the metadata sheet)

An Excel-like table with one row per sample, filled in from step 1. Everything you enter is added to every cell's metadata, so you can later colour or split by `condition`, `batch`, `donor` and so on. You can rename a `sample_id` here; the link to its files is kept.

**Using the table**

| Action | How |
|---|---|
| Edit a cell | Click it and type (desktop: double-click or F2 to edit existing text) |
| Paste from Excel / Google Sheets | Click the top-left target cell and press Ctrl/Cmd+V |
| Fill down | Ctrl/Cmd+D copies the cell above; right-click for *Fill whole column* (desktop) |
| Move | Arrow keys. **Tab** and **Enter** move down to the next row (Shift+Tab moves up); at the last row Tab jumps to the top of the next column |
| Dropdown columns | Species, chemistry, strandedness, capture area and others offer a list |
| Add / delete rows | **+ Row**, the ✕ next to a row number (web), or right-click (desktop) |
| Add / rename / delete columns | **+ Column**, or the ▾ menu on a column heading (web), or right-click (desktop). Add anything you like: donor, age, treatment… |
| Import | CSV, TSV or Excel file |
| Export | CSV, TSV or Excel |
| Undo | Ctrl/Cmd+Z in the web table |

Red cells mean an error and amber a warning. The reason shows on hover (web) or in the list under the table (desktop; double-click a line to jump to its cell).

**Rules checked for you**

* `sample_id` must be unique and contain only letters, numbers, `_`, `.` and `-` (no spaces).
* Required columns (marked `*`) must be filled.
* Dropdown columns should hold one of the listed values.

**Templates (columns)**

| Template | Used when | Required columns |
|---|---|---|
| `singlecell_fastq` | Single-cell, starting from FASTQ | `sample_id`, `fastq_dir`, `species` |
| `singlecell_processed` | Single-cell, starting from pipeline output | `sample_id`, `path` |
| `spatial` | Spatial from Space Ranger, Xenium or CosMx output | `sample_id`, `path` (and `hd_bin_um` for Visium HD) |
| `bulk` | Bulk from FASTQ | `sample_id`, `fastq_1`, `species` (`fastq_2` for paired-end) |

The `vdj_bcr` / `vdj_tcr` columns only appear when you attach a BCR or TCR folder in step 1.

Useful optional columns: `fastq_prefix` (the sample name in the FASTQ file names, if different from `sample_id`), `chemistry` (SC3Pv2, SC3Pv3, SC3Pv4, SC5P-PE…; blank or `auto` means SC3Pv3), `condition`, `batch`, `tissue`, `replicate`, `notes`.

What goes in `path`?

| Output type | Point `path` to |
|---|---|
| Cell Ranger | the `outs` folder, the `filtered_feature_bc_matrix` folder, or the `.h5` file |
| STARsolo | the folder containing `Solo.out` (or `Solo.out` itself) |
| Kallisto\|bustools | the `kb count` output folder |
| Alevin-fry / simpleaf | the quantification folder (the one containing `af_quant/alevin`) |
| Space Ranger | the Space Ranger run folder (or its `outs`) |
| Xenium | the Xenium output bundle (contains `cell_feature_matrix.h5` and `cells.parquet` or `cells.csv.gz`) |
| CosMx | the folder with `*_exprMat_file.csv(.gz)` and `*_metadata_file.csv(.gz)` |
| Bulk | the per-sample file (`ReadsPerGene.out.tab`, `quant.sf`, `abundance.tsv`) or one counts table |

You can also merge a **per-cell table** (CSV/TSV whose first column is the cell barcode) in step 4.

**Step 3 in pictures.** One row per sample, filled in from step 1. Here `condition`, `batch` and `tissue` were added; every column ends up in each cell's metadata:

![Step 3: the sample sheet](screenshots/desktop-06-samples.png)

The web UI, with a dropdown in every column heading:

![Web UI, step 3](screenshots/web-04-samples.png)

### Step 4. Options

| Option | What it does |
|---|---|
| Spliced / unspliced layers | Adds `spliced`, `unspliced`, `ambiguous` layers (for RNA velocity). STARsolo, Kallisto (nac / lamanno) and Alevin-fry. **Only when you start from FASTQ files**: Cell Ranger output holds total counts only, so the option is replaced by a notice. Output that already has these layers (STARsolo with a Velocyto folder, kb nac / lamanno) keeps them automatically. |
| Kallisto workflow, bustools filtering | nac, lamanno or standard; remove empty droplets |
| Alevin-fry resolution and cell calling | cr-like, cr-like-em, parsimony, trivial; permit list, knee, expected or forced cells |
| STARsolo BAM | Write a BAM (slower). The barcode whitelist is on step 1, under your samples |
| Matrix to load | `filtered` (cells called by the pipeline) or `raw` (all barcodes) |
| Visium HD bin | 2, 8 or 16 µm (0 for standard Visium) |
| Bulk strandedness | unstranded, forward, reverse |
| Seurat split layers per sample | One `counts.<sample>` layer per sample, ready for integration (only with `.rds` output) |
| Seurat normalized layers | Runs `NormalizeData` so `data.<sample>` layers exist (only with `.rds` output) |
| Annotate genes from GTF | Symbols, IDs, biotype, flags, `percent.mt` |
| Gene IDs, Row names | Tick every gene ID to store in the gene metadata: *Gene symbol*, *Ensembl ID*, and *Other GTF IDs* (type attributes such as `entrez_id, gene_type`). Then pick one of them as the **Row names** in the .rds / .h5ad. Genes without that ID keep their symbol. Command line: `--gene-names ensembl,symbol,entrez_id` (the first one is the row names). |
| Cell-type reference (.h5ad) | A labelled reference for correlation-based labels, written to `urso_celltype` |
| Marker genes (.json) | For example `{"T cell": ["CD3E", "CD2"]}`; scores written to `urso_celltype_marker` |
| FastQC + MultiQC | Quality reports for FASTQ runs (in the `qc` folder) |
| Threads, memory | Computer resources for the aligners |

**Step 4 in pictures.** Only the options that apply to your data are shown. Starting from Cell Ranger output, the spliced / unspliced option is replaced by a notice, and **Matrix to load** and the Seurat layer options appear:

![Step 4: quantification and object options](screenshots/desktop-07-options.png)

Further down: annotation, gene IDs, row names, cell-type labels, and **Compute** (threads and memory):

![Step 4: annotation and compute](screenshots/desktop-08-compute.png)

The web UI:

![Web UI, step 4](screenshots/web-05-options.png)

### Step 5. Run

1. Read the summary. It warns you if the sample sheet has errors, a reference is missing, or Seurat 5 isn't installed.
2. Press **Preview commands (dry run)** first. Nothing is executed; every command that would run is printed in the log so you can check it.
3. Press **Run** (desktop: also Ctrl/Cmd+Enter). A progress bar shows the current step and the time so far, for example *Step 2 of 4: Annotating · 1:12* (Quantifying FASTQ, Reading samples, Annotating, Writing .h5ad, Writing .rds). It turns green when the run finishes and red if it fails. The full log is below it, in the **Log** box. When it finishes, download the `.rds` and `.h5ad` (web) or click the file links / **Open output folder** (desktop).

**Step 5 in pictures.** The summary before running:

![Step 5: the summary, with Run, Preview commands and Open output folder](screenshots/desktop-09-run-summary.png)

After the run: a green bar, the time it took, and links to the `.h5ad` and `.rds` files:

![Step 5: finished run](screenshots/desktop-10-run-finished.png)

The **Log** box shows every step and file written:

![Step 5: the log](screenshots/desktop-11-run-log.png)

The web UI, after a finished run:

![Web UI, step 5](screenshots/web-06-run.png)

### Tools: Plot studio

Under **TOOLS** in the sidebar (desktop app). It works on a finished run: the last run is loaded automatically, or press **Choose…** under *Results folder* and pick the output folder of any earlier run. The links under it open the **QC report (MultiQC)** (`qc/multiqc_report.html`) and the FastQC files.

1. Pick a **Figure**:
   * *Per-sample summary table*: cells, median UMIs, genes and % mt per sample.
   * *Cells per sample*, colored by condition (or any sample-sheet column).
   * *QC violin*: UMIs, genes, % mt, % ribosomal or % hemoglobin per cell, grouped by sample, condition, batch…; optional lower / upper lines to mark cut-offs.
   * *QC scatter*: UMIs vs genes, colored by % mt (or any column).
   * *UMIs per cell, ranked*: one line per sample.
   * *Top expressed genes*: the genes that take the largest share of each cell's counts (mitochondrial and ribosomal genes high here is a warning sign).
   * *Reads per sample* and *FastQC summary table* (FASTQ runs with FastQC on): read numbers, length, % GC, % duplicates and the FastQC modules that warned or failed, read straight from the FastQC files.
2. Change the look on the left; the preview on the right updates as you go. **Output**: format (PNG, PDF, SVG; PDF and SVG keep the text editable), resolution (300 DPI for most journals), width and height in inches (one column ≈ 3.5 in, full page ≈ 7 in), transparent background, font and font size. **Colors**: palette (ursus, Okabe-Ito colorblind-safe, Scanpy, tab10, Set2, Dark2, Paired) and color map. **Points**, **Axes** (titles, labels, log scale, rotated labels, grid) and **Labels** (legend, cell counts, median line). The look is remembered for next time; **Reset look to defaults** goes back.
3. **Save figure** writes it to `<output folder>/figures/` and adds it to *Saved figures*. Give it a file name and a slide title, or leave them empty for automatic ones. **Make the standard QC set** saves all the figures above in one click. **Copy image** puts the preview on the clipboard.
4. Double-click a saved figure to load its settings again and change it.

![Tools: Plot studio](screenshots/desktop-13-plot-studio.png)

### Tools: Report & export

1. **Figures in the report**: every saved figure, ticked. Untick the ones you don't want and drag them into the order you want.
2. **Report**: title, subtitle, author and file name (empty boxes use the grey text), and what to include: title slide, data summary, Methods + references, figure captions.
3. **Make PowerPoint** (16:9) or **Make Word**. The files go to `<output folder>/report/`; the links open them.
4. **Methods text**: a paragraph that says what was run (FastQC / MultiQC, the aligner and reference, the detected chemistry, the objects made) with numbered references checked against PubMed. **Copy text** to paste it into a paper; **Save references** writes a `.ris` file for EndNote, Zotero or Mendeley.
5. **Package report**: a sessionInfo()-style record as Word or PDF: operating system, Python and R versions, and every Python package, R package and command-line tool (STAR, kb, FastQC …) this run used, with versions, plus the run's methods and settings. Tick the box to list everything ursoDATA can use instead. From the command line: `ud packages <output folder> --format pdf`.

![Tools: Report & export](screenshots/desktop-14-report.png)

---

## 5. What you get

In the output folder:

```
project.rds              Seurat v5 object
project.h5ad             AnnData object
sample_metadata.csv      the sample sheet you used
job.json                 every setting (re-run with: ud build --job job.json)
run_summary.json         cells, genes, layers, warnings
quant/                   per-sample aligner output (FASTQ runs)
qc/                      FastQC and MultiQC HTML reports (FASTQ runs)
figures/                 figures saved in the Plot studio (PNG / PDF / SVG)
report/                  PowerPoint / Word reports, package report, references.ris, figures.json
```

### 5.1 Opening the Seurat object (R)

```r
library(Seurat)
obj <- readRDS("project.rds")
Layers(obj[["RNA"]])          # counts.ctrl, counts.trt, spliced.ctrl, ... data.ctrl, ...
obj$condition                 # your metadata columns
# Seurat v5 integration, for example:
obj <- FindVariableFeatures(obj); obj <- ScaleData(obj); obj <- RunPCA(obj)
obj <- IntegrateLayers(obj, method = HarmonyIntegration, orig.reduction = "pca", new.reduction = "harmony")
obj <- JoinLayers(obj)        # merge the per-sample layers when needed
```

Visium and Visium HD objects are loaded with Seurat's own `Load10X_Spatial()`, so images and coordinates are native Seurat objects. For Xenium and CosMx each sample gets a centroid `FOV` (`Images(obj)`, `GetTissueCoordinates(obj[["sampleA"]])`); control probes and codewords are kept as extra assays (`NegProbes`, `SystemControl`) or `ctrl_*` metadata columns. Seurat turns underscores in gene names into dashes; original symbols and Ensembl IDs are in the feature metadata (`gene_name`, `gene_ids`).

### 5.2 Opening the AnnData object (Python)

```python
import scanpy as sc
adata = sc.read_h5ad("project.h5ad")
adata.obs.head()                      # per-cell metadata (sample_id, condition, percent.mt, ...)
adata.layers.keys()                   # spliced, unspliced, ambiguous (if requested)
adata.obsm["spatial"]                 # spatial coordinates (spatial data)
```

`adata.X` holds the **raw counts**.

Cell names: with one sample they are the barcodes. With several samples they are `<sample_id>_<barcode>`, and the plain barcode is kept in `obs["barcode"]`.

---

## 6. Command line reference

```
ud tools                                    which tools were found
ud demo                                     synthetic example
ud desktop [--web | --classic]              desktop app (Qt); --web = web UI in a window, --classic = older Tkinter app
ud web [--host H --port P]                  web UI

ud ref list
ud ref fetch human [--release 49] [--force]
ud ref add my_genome --fasta g.fa.gz --gtf g.gtf.gz --species pig
ud ref combine human mouse [--name human+mouse]   mixed-species reference
ud ref index human star [--variant nac] [--threads 16] [--dry-run]
ud ref check                                test the built-in download links

ud metadata template singlecell_processed -o samples.csv
ud metadata validate singlecell_processed samples.csv [--check-paths]

ud build --job job.yaml [--dry-run]
ud build --samples samples.csv --source cellranger --reference human -o results --name study1
ud build --samples fq.csv --source fastq --backend kallisto --kb-workflow nac --reference mouse -o results
```

Common `build` options: `--assay singlecell|spatial|bulk`, `--source`, `--backend`, `--reference`, `--fasta` / `--gtf` (custom genome), `--threads`, `--mem-gb`, `--formats rds,h5ad`, `--no-unspliced`, `--no-fastqc`, `--celltype-reference`, `--celltype-markers`, `--dry-run`.

Example job files are in the `examples` folder. Any option in the app can also be set in a job file (see `src/ursodata/config.py` for the full list). The desktop app can save and open job files (**File → Save job file / Open job file**); the web UI has **Download job file** in step 5.

---

## 7. Using it on a server (AWS EC2)

1. Install ursoDATA on the instance (section 2.3, with `environment-full.yml`).
2. Start it there: `ud web`.
3. On your own computer open a tunnel: `ssh -L 8765:localhost:8765 user@ec2-address`.
4. Browse to http://localhost:8765.

Folder pickers in the web UI show the **server's** folders. If your data is in S3, mount it (for example with `mountpoint-s3` or `s3fs`) or copy it to the instance first. If you start the server with `--host 0.0.0.0`, an access token is required; keep the port closed to the public and prefer the SSH tunnel.

---

## 8. The desktop app

The desktop app is a native Qt application for Mac, Windows and Linux. It looks and works like the web UI: the same five steps, the same **About this step** box at the top of every step (what goes in → what the step does → what comes out, then *Why*, *What it does* and *What to check*, with **More detail**; click the title to fold it away on every page), and Download / Upload files buttons on each genome in the reference table. On the left: the five steps with their status, a **Run** button, **Preview commands (dry run)**, **TOOLS** (Plot studio and Report & export), **Packages in this machine** (which tools are installed, with Install buttons), the text size and Light / Auto / Dark switches. Drag the thin line beside the menu to make it wider or narrower. The run log is in the **Log** box on the *Run* page, and sample sheet problems are listed under the table on *Sample info*.

| Shortcut | Action |
|---|---|
| Ctrl/Cmd+O | Choose data folder |
| Ctrl/Cmd+S | Save job file |
| Ctrl/Cmd+1 … 5 | Go to a step (6 and 7: Plot studio, Report & export) |
| Ctrl/Cmd+Enter | Run |
| Ctrl/Cmd+J | Go to the Run page and its log |
| Ctrl/Cmd and + / − (or Ctrl/Cmd + scroll) | Zoom in / out: all text, boxes and buttons scale |
| Ctrl/Cmd+0 | Back to the default text size |

**View → Appearance** switches between Dark, Light and System. The app remembers the window size, appearance and text size. **Help → Open web UI in browser** starts the web version.

---

## 9. Troubleshooting

| Problem | What to do |
|---|---|
| `Rscript not found` or `.rds` not written | Install R and Seurat ≥ 5 (Install button, or `environment-full.yml`). The `.h5ad` is still written. The staged files stay in `<output>/seurat_stage`; run `Rscript src/ursodata/R/to_seurat.R seurat_stage out.rds` later. |
| `'STAR' not found on PATH` (or another tool) | Run `ud tools`, or look at **This machine** in the app, and press Install. |
| `Reference 'human' is not installed` | Step 2: press Download or Upload files, or run `ud ref fetch human`. |
| Two species ticked but Run complains | Install every ticked species, then build the combined reference (step 2). |
| Download fails or stops | Run `ud ref check`. The release may have changed; use `--release`, or use **Upload files** with your own FASTA + GTF. |
| `Barcode whitelist ... not found` | On step 1, press **Download** next to *Barcode whitelist*, or choose a folder that has the 10x list (for example `3M-february-2018.txt.gz`). `ud whitelist` downloads it from the command line. |
| No samples found in a folder | For FASTQ, file names should look like `name_S1_L001_R1_001.fastq.gz` or `name_1.fastq.gz`. For pipeline output, pick the folder that holds one sub-folder per sample. |
| `No cell_feature_matrix.h5` (Xenium) or `CosMx flat files not found` | Point `path` at the folder that directly contains those files. |
| FASTA and GTF share no chromosome names | They come from different sources (for example `chr1` vs `1`). Use a matching pair. |
| Spliced / unspliced layers are missing | Turn the option on and use a backend that supports it. Multi-sample runs keep only layers present in all samples. |
| A command is rejected by a tool | Tool options change between versions. Use **Preview commands**, compare with the tool's `--help`, and report it. |
| `conda env create` fails on one package | Remove that line from `environment.yml`, create the environment, and install the package later with pip. |
| `EnvironmentNameNotFound: ursodata` | The environment wasn't created yet (or creation failed). Run `conda env create -f environment.yml` again and check its last lines. |

---

## 10. Limits of version 0.1

* Aligner command lines are tested as commands (dry run), not against real FASTQ data. Always preview them first.
* The rat genome is GRCr8 (Ensembl replaced mRatBN7.2 with it); for mRatBN7.2 add it yourself in step 2 from an older Ensembl release.
* Built-in genome links use GENCODE (human 49, mouse M38) and Ensembl 115 (macaque, pig, rat).
* Cell-type annotation is lightweight (reference correlation and marker scores).
* Xenium and CosMx: the cell-by-gene matrix, centroids and per-cell metadata are imported; transcript tables, cell boundaries and images are not. CosMx coordinates stay in pixels (0.12028 µm per pixel). Both readers were tested with synthetic files that follow the documented layouts.
* Slide-seq, MERFISH and multiome (ATAC) are not supported yet.

---

## 11. Quick glossary

* **FASTQ**: raw sequencing reads.
* **FASTA / GTF**: the genome sequence and its gene annotation.
* **Combined reference**: two or more genomes joined, with chromosome and gene names prefixed by species, for samples with cells from several species.
* **Layer** (Seurat v5): a matrix inside an assay, for example `counts` or `data`; with several samples each sample gets its own copy (`counts.ctrl`).
* **AnnData / `.h5ad`**: the Python single-cell data format (cells in rows, genes in columns).
* **Spliced / unspliced**: reads from mature mRNA versus nascent transcripts; used for RNA velocity.
* **Whitelist**: the list of valid 10x cell barcodes.
* **Dry run**: show the commands without running them.
