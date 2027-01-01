# ursoDATA User Manual

Version 0.2.11 · © 2026 Ursus (@ursomics) · MIT licence

This manual walks you through ursoDATA step by step. You don't need to program to use the desktop app or the web UI. New here? Install the app (section 2), open it and press **Try the demo data** (section 4).

---

## 1. What ursoDATA does

You give it either **FASTQ files** or the **output folders** you received from a core facility or company. It gives you back two files that analysis tools understand:

* **`project.rds`**: a Seurat v5 object for R (layer-based, one set of layers per sample).
* **`project.h5ad`**: an AnnData object for Python (Scanpy, scverse, Squidpy).

For spatial data it can also write **`project.zarr`**, a SpatialData object.

Along the way it can run quality control (FastQC and MultiQC), align and count reads, add gene annotation from a reference genome, and attach your sample metadata to every cell. Afterwards the desktop app shows the quality of the run, its **Plot studio** makes figures and panel figures, and its **Report** page turns them into a Word, PowerPoint or PDF report with a Methods paragraph and references.

| Experiment | Start from FASTQ with | Start from existing output |
|---|---|---|
| Bulk RNA-seq | STAR, HISAT2 + featureCounts, Salmon, Kallisto | STAR `ReadsPerGene`, Salmon `quant.sf`, Kallisto `abundance.tsv`, a counts table |
| Single-cell RNA-seq | STARsolo, Kallisto\|bustools, Alevin-fry | Cell Ranger, STARsolo, `kb count`, Alevin-fry / simpleaf, Parse Biosciences split-pipe |
| Spatial: Visium, Visium HD, Xenium, Atera, CosMx, Stereo-seq | not available (run the vendor software first) | Space Ranger `outs` folder, Xenium bundle, Atera output folder, CosMx flat files, SAW output folder (Stereo-seq) |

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

The app can read pipeline output and write `.h5ad` files straight away. For FASTQ processing and `.rds` files you also need the aligners and R/Seurat. The app lists them under **Packages** (on the left, green dot = installed, red dot = missing) with **Install** next to each missing one. On Mac and Linux, installing needs [Miniforge](https://github.com/conda-forge/miniforge); on Windows nothing else is needed. The tools go into `~/.ursodata/tools`.

* **Windows** can install kallisto | bustools (counts single-cell FASTQ files), FastQC with MultiQC, R and Seurat 5. STAR, salmon, simpleaf and TRUST4 are only made for Mac and Linux, so the list shows them in gray and bulk or BCR/TCR FASTQ files can't be counted there (section 2.8 says what to do instead). Reading the output of these programs works on every system.

* **Install all** is at the end of the list when two or more are missing. If one of them cannot be installed on your computer, the others still are.
* **Remove** appears on the right when you point at an installed one. It asks first and says if something else goes with it: Seurat, for example, cannot work without R. What came along with the tool and nothing else needs is removed too. Your data, results and genomes stay, and you can install the tool again at any time.
* Click the name of an installed one to see what each is for, with the same buttons. A tool without **Remove** was installed by you or another program, so ursoDATA leaves it alone.

![Packages: Install, Install all and Remove](screenshots/desktop-19-packages.png)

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
   On a Linux workstation or server, `environment-full.yml` also installs every aligner, TRUST4, FastQC, MultiQC, R and Seurat 5 (slower to install).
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

These 10x Genomics programs are not run inside ursoDATA because of their licence. What does work is their **output**: a Cell Ranger `outs` folder (or `.h5`) and a Space Ranger `outs` folder are loaded like any other results folder (section 4.1).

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

### 2.8 STAR and salmon on Windows

STAR, salmon, simpleaf and TRUST4 are only made for Mac and Linux, so the Windows app can't install them. What to do instead:

| Your FASTQ files | On Windows |
|---|---|
| 10x single-cell | Use **kallisto \| bustools** in the Windows app. It also makes spliced and unspliced counts, and needs much less memory than STAR |
| Bulk RNA-seq, BCR or TCR | Run ursoDATA on a Mac or Linux computer, or in WSL (below) |

Results made elsewhere, by ursoDATA or by the programs themselves, open in the Windows app like any other results folder.

**WSL** is Microsoft's free Linux inside Windows 10 and 11. We have not tested ursoDATA in it.

1. Open **PowerShell** as administrator, run `wsl --install`, and restart the PC. This installs Ubuntu.
2. In Ubuntu, install ursoDATA the Linux way (section 2.1 or 2.3).
3. Copy your FASTQ files into the Linux folders (for example `~/data`), not `/mnt/c/...`: STAR needs a kind of temporary file that Windows drives don't have, and reading is much faster.
4. STAR needs about 32 GB of memory for the human genome, and WSL gets half of the PC's memory unless you change it. On a PC with 48 GB, for example, make a text file `C:\Users\<your name>\.wslconfig` with these two lines, then run `wsl --shutdown` in PowerShell and open Ubuntu again ([Microsoft's guide](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)):

   ```
   [wsl2]
   memory=40GB
   ```

---

## 3. Starting the program

| Interface | Command | Best for |
|---|---|---|
| Desktop app | Open **ursoDATA** from Applications / Start menu, or `ud desktop` | Your own computer; native windows, figures and reports |
| Web UI | `ud web` (opens http://127.0.0.1:8765) | A browser, or a server through an SSH tunnel |
| Command line | `ud build ...` | Scripts and repeat runs |

`ud` is the short command; `ursodata`, and the old names `uo` and `ursoobject`, do the same thing. Section 4 is about the desktop app and section 5 about the web UI. Both make the same files.

---

## 4. The desktop app, step by step

![The desktop app with the demo data](screenshots/desktop-01-data.png)

What you see:

* **Top bar**: the name and state of your project, the four pages **Setup**, **Results**, **Plot studio** and **Report**, and the **Preview commands** and **Run** buttons. While a run is going, Run becomes **Stop**.
* **Left**: the pages **Setup**, **Results**, **Plot studio** and **Report** (also at the top), and under Setup its four steps **Data**, **Samples**, **Options** and **Run**, each with its state. A check mark means the step is ready, a yellow mark means it still needs something. Below them is the **Packages** list: a green dot means the program is installed, a red dot means it is missing, and **Install** next to it gets it. You only need the ones for your own data. Click **Packages** to close or open the list; **View → Packages** says what each one is for. At the bottom are three text sizes, the light / automatic / dark switch and the theme colors. Drag the right edge of this panel to make it wider or narrower; double-click the edge for the normal width.
* **Toolbar**: one row of tools under the top bar that changes with the page (see 4.9).
* **Status bar**: the row at the bottom. It shows what is running (a run, an install, a download or a figure), how far it is and for how long, on every page. Short messages such as "Saved" appear there too, and it says **Ready** when nothing is running. The bar fills up during a run; for installs and downloads it moves from left to right.
* **About this step**, at the bottom right of a step, explains why the step is there, what it does and what to check.

**Try it first.** Press **Try the demo data** on the Data step. The app brings 800 real blood cells in four samples (two healthy donors, from 10x Genomics, CC BY 4.0), already as Cell Ranger output. Press **Run** and you have results in a few seconds, without downloading or installing anything (the Seurat file needs R with Seurat).

### 4.1 Data

Pick the card closest to what you have:

| Card | For |
|---|---|
| **FASTQ files** | Raw reads ending in `.fastq.gz` |
| **A results folder** | Output of Cell Ranger, STARsolo, kb, alevin-fry, Parse split-pipe, or a bulk counts table |
| **Spatial data** | Output of Space Ranger (Visium, Visium HD with cells or bins), Xenium, Atera, CosMx or Stereo-seq (SAW) |
| **I am not sure** | Choose a folder and ursoDATA checks what is in it |

Then choose the folder in the window that opens, or **drag folders or files** from Finder / Explorer onto the app. A dropped file (for example the R1 and R2 of one sample, or a `.h5`) adds its folder with only that sample ticked.

**What ursoDATA found** shows the result, and you can change every line:

* **Folder**: **Add folder** adds more data and keeps what you have; **Change**, or a click on the chosen card, opens another folder in its place (Cancel keeps what you have). The files of finished runs stay. With several folders, each one gets a tick box; right-click one to remove it.
* **Contents**: how many samples were found. The list below shows each sample with its file type; **Hide samples** closes it. Untick the ones you don't want. Click a column title (the small arrows beside it) to sort the list.
* **Count with** (FASTQ) or **Made by** (results): the counting tool, or the program that made the files.
* **Project name**: the name of the results. You can also change it on the Options step, or with the pencil beside the name at the top of the window.
* **Visium HD** (only for Visium HD folders): **Cells**, the cells that Space Ranger 4 or newer segmented, or **bins** of 2, 8 or 16 µm and any other size in the folder. 8 µm is on to start with; 2 µm is the finest the slide has. **Several can be on together.** Cells and bins of each size are different rows, so each gets its own folder (`cells`, `8um`) with its own files, made in one run. On Results, *Data* switches between them, and the figure stays at the same place of the tissue. In Plot studio and Report, the folder button at the top right does the same.
* **Experiment**: single-cell, bulk or spatial.
* **Species**: the genome. FASTQ files need it for counting; **Download** gets it. It is not shown for results of another program, because they are already counted: ursoDATA finds the species from the gene IDs, and adds gene types and chromosomes when that genome is downloaded. **Genomes** opens the page of section 4.2.
* **Chemistry** and **Barcode list** (10x FASTQ): detected from the reads: the length of R1, poly-T (3') or the template-switch oligo (5'), and which 10x barcode list the barcodes match (3' v2, 3' v3/v3.1, 3' v4, 5'). Until that list is on your computer the chemistry is a *best guess*. When your samples have different chemistries, every list they need is named. **Download** gets exactly the missing ones (18 MB for 10x 3' v3) into `~/.ursodata/whitelists`; once it is there, **Open folder** shows it. STARsolo needs the list, kb brings its own. When all samples have the same chemistry it is shown once; otherwise there is one line per chemistry with the samples that differ. Hover over it for each sample. A chemistry typed in the sample table wins over detection.
* **BCR and TCR**: immune receptor libraries, shown when there are any. See below.

![Visium HD: cells or bins, and the project name](screenshots/desktop-21-visium-hd.png)

![FASTQ files: counting tool, species and detected chemistry](screenshots/desktop-02-fastq.png)

**BCR and TCR libraries.** They are listed apart from the samples, and each one is attached to the gene expression sample it belongs to: the sample with the same name (`donor1_GEX`, `donor1_BCR`, `donor1_TCR`), or the only one there is. Untick a library to leave it out, or choose another sample next to it.

| Your data | What to do |
|---|---|
| Gene expression, BCR and TCR from the same cells | Run them together. One object holds the genes and the receptors of each cell |
| Only BCR or TCR | Leave gene expression out: choose the BCR or TCR folder, or untick every gene expression sample. Each library then makes its own sample (`PBMC_1k_vdj_b` and `PBMC_1k_vdj_t` are both `PBMC_1k`), and you can choose another sample next to it |
| Replicates (other mice, donors or cell captures) | Keep them as separate samples: `ctrl_1`, `ctrl_2`. Barcodes of two captures have nothing to do with each other |
| One library sequenced twice (FASTQ) | Choose the same sample for both. Their reads are put together before assembly |

![BCR and TCR libraries, each with its sample](screenshots/desktop-15-bcr-tcr.png)

* **Results**: Cell Ranger `vdj_b` / `vdj_t` folders (`filtered_contig_annotations.csv`), or a TRUST4 `_barcode_report.tsv`.
* **FASTQ files**: assembled with **TRUST4** (install it once under **Packages**; it runs on Mac and Linux, not on Windows), for human and mouse 10x 5' libraries. The IMGT gene segments (0.4 MB) are downloaded the first time. Only the cells of the gene expression sample are used. A very deep library takes about five minutes.
* Libraries are recognised by their reads (25 to 40 % of read 2 starts in a receptor constant gene, against under 1 % in gene expression) or by `vdj`, `TCR` or `BCR` in their name. The read check uses human sequences, so name mouse libraries that way.
* With gene expression results (for example Cell Ranger) and VDJ FASTQ files, type the FASTQ folder and file prefix, such as `/data/fastq/donor1_TCR`, into a `vdj_tcr` or `vdj_bcr` column of the sample table.
* **Without gene expression**, Cell Ranger results keep the cells Cell Ranger called. From FASTQ files, a barcode counts as a cell when it has a pair of chains, or one chain with at least 6 UMIs. On 10x's 1,000 blood cell data set that gave 482 T cells (474 of them the same as Cell Ranger's 482) and 83 B cells (81 the same). It was tuned on that data set, so gene expression from the same cells is still the better way to tell cells from background. There are no genes, so there is no Seurat file; section 6 lists what you get.

What each cell gets (`bcr_` columns likewise):

| Column | Holds |
|---|---|
| `has_tcr` | Whether a receptor was found |
| `tcr_clonotype` | The clone. The name starts with the sample, because every sample counts from clonotype 1 again |
| `tcr_clone_size` | How many cells of the sample in the object share the clone |
| `tcr_chains`, `tcr_v_genes`, `tcr_j_genes` | For example `TRA;TRB` and its genes, in the same order |
| `tcr_cdr3_aa`, `tcr_cdr3_nt` | The CDR3 as amino acids and as DNA |
| `tcr_n_contigs` | Number of chains found |
| `bcr_isotype` | The antibody class, from the constant gene of the heavy chain (`IGHM`, `IGHG1`, `IGHA1`...) |

From Cell Ranger, clones are the ones Cell Ranger made. From TRUST4, ursoDATA keeps the main heavy (beta) and light (alpha) chain of each cell when they have at least two UMIs, and cells with the same CDR3 DNA form a clone; a cell with one chain joins a clone when only one fits. On 10x's public 1,000 blood cell data set (972 cells), TRUST4 found a TCR in 494 cells and Cell Ranger in 481 (480 in both), and a BCR in 85 and 83 (83 in both); 97 % and 98 % of the TRUST4 chains were the same as Cell Ranger's.

**RNA and ATAC from the same nuclei (10x Multiome).** Choose the output folder of **Cell Ranger ARC**, like any other results folder; the sample gets the type *RNA, ATAC*. The genes work as always, and the peaks go into the same `.h5ad` and `.rds` (sections 6.1 and 6.2).

* Each cell also gets `nCount_ATAC` (cut sites in peaks), `nFeature_ATAC` (peaks), `atac_fragments`, `percent.in_peaks` and `percent.TSS` (share of its fragments in peaks and at gene starts). Results has an **ATAC** figure, and the Plot studio offers these values in *QC violin* and *scatter*. Each peak keeps the gene and the kind (promoter, distal, intergenic) that ARC gave it.
* **Several samples**: every ARC run finds its own peaks. ursoDATA merges the ones that overlap and counts the cut sites again from `atac_fragments.tsv.gz`, so all samples have the same peaks. This takes about half a minute per 500 MB of fragments. On 10x's 3k PBMC data the counts are identical to Cell Ranger ARC's. Without the fragment files the counts are added up instead, and the log warns not to compare samples peak by peak.
* Keep `atac_fragments.tsv.gz`, its `.tbi`, `per_barcode_metrics.csv` and `atac_peak_annotation.tsv` in the folder. The fragment files are not copied, only their place is saved.
* ATAC from FASTQ files, and ATAC without RNA, are not supported.

Which counting tool?

| Tool | Notes |
|---|---|
| STARsolo | Free, fast, closest to Cell Ranger results. Spliced and unspliced counts through its Velocyto feature. Needs the 10x barcode whitelist for your chemistry: picked on this step. |
| Kallisto\|bustools | Very fast, low memory. Workflows: **nac** (mature / nascent / ambiguous), **lamanno** (spliced / unspliced), **standard** (total only). |
| Alevin-fry (simpleaf) | Selective alignment, USA mode for spliced / unspliced / ambiguous. |

**Parse Biosciences (Evercode WT) output.** Choose the split-pipe output folder. Every sample folder with `DGE_filtered/` (`count_matrix.mtx`, or `DGE.mtx` in older versions, with `all_genes.csv` and `cell_metadata.csv`) becomes one sample; `all-sample/` is used only when there are no per-sample folders. ursoDATA sets **Parse Biosciences** for you and shows a **Parse** badge. Each cell is named by its Parse barcode combination (`bc_wells`, for example `01_37_80`), and all of `cell_metadata.csv` goes into the cell metadata as `parse_*` columns: the well of each barcoding round (`parse_bc1_well`, `parse_bc2_well`, `parse_bc3_well`), species, gene and transcript counts. Choosing *raw* under **More options → Matrix to load** reads `DGE_unfiltered/` instead. (Parse FASTQ files need Parse's own split-pipe first.)

### 4.2 Genomes

Open this page with **Genomes** in the Species line. It lists the built-in genomes: **human (GRCh38), rhesus macaque (Mmul_10), pig (Sscrofa11.1), mouse (GRCm39), rat (GRCr8)**, and any you added.

![Genomes and aligner indexes](screenshots/desktop-03-genomes.png)

* **Download** gets the FASTA and GTF from GENCODE / Ensembl. A download that stops continues where it was, and a genome you already have is not downloaded again.
* **Upload files** installs a genome from a FASTA and GTF you already have.
* **Tick two or more species** if one sample has cells from several species (xenograft, barnyard). Download each one, then build the combined genome with the button that appears.
* **Aligner indexes** are built automatically the first time a run needs one, then reused. The table shows which exist and what they cost in time and memory. **Build** makes one ahead of time.
* **Add your own genome** (at the bottom, open to start with; click its title to close it): a name, a species, a **FASTA** and a gene-level **GTF** (`.gz` is fine). ursoDATA checks that the chromosome names match.
* Genomes are kept in `~/.ursodata/references`. **Change** picks another folder, for example an external drive.

### 4.3 Samples

One row per sample, filled in from your data. Columns marked with **\*** are required (Sample, Folder, and Species when you start from FASTQ) and are filled in for you; all others are optional. Every column is copied to each cell, so you can later color or split by `condition`, `batch`, `donor` and so on. You can rename a sample here; the link to its files is kept. The colored dots follow the **condition**, and the same colors are used in the run map and the figures.

![The sample table](screenshots/desktop-04-samples.png)

| Action | How |
|---|---|
| Change a cell | Double-click it, or select it and type |
| Paste from Excel / Google Sheets | Select the top left cell, then Ctrl/Cmd+V |
| Fill down | Ctrl/Cmd+D, or the fill tool in the toolbar |
| Move | Arrow keys. **Tab** and **Enter** go down to the next row |
| Lists | Species, chemistry, strandedness and others offer a list |
| Rows and columns | Tools in the toolbar, or right-click. Add any column you like: donor, age, treatment |
| Sort | Click a column title, with the small arrows beside it; click again for the other direction. Empty cells stay at the end. The output files follow this order |
| Import / export | **Import table** and **Export** in the toolbar (CSV, TSV, Excel). You can choose several tables at once, or import one after the other. Samples that are already in the list are filled in from the table and the other samples stay. When a table has only other samples, ursoDATA asks if they are added or replace the current ones. A table with sample names but no folders fills in the samples with the same names. Folders in the table, also those of BCR and TCR (`vdj_bcr`, `vdj_tcr`), can be full paths or relative to where the table is. A table of FASTQ files switches ursoDATA to FASTQ by itself |
| Undo / redo | The arrows in the toolbar, or Ctrl/Cmd+Z and Shift+Ctrl/Cmd+Z |

Problems are listed under the table; double-click one to jump to its cell.

**Rules checked for you**

* `sample_id` must be unique and contain only letters, numbers, `_`, `.` and `-` (no spaces).
* Required columns must be filled.
* Dropdown columns should hold one of the listed values.

**Templates (columns)**

| Template | Used when | Required columns |
|---|---|---|
| `singlecell_fastq` | Single-cell, starting from FASTQ | `sample_id`, `fastq_dir`, `species` |
| `singlecell_processed` | Single-cell, starting from pipeline output | `sample_id`, `path` |
| `spatial` | Spatial from Space Ranger, Xenium, Atera, CosMx or SAW output | `sample_id`, `path` (and `hd_bin_um` for Visium HD and Stereo-seq) |
| `bulk` | Bulk from FASTQ | `sample_id`, `fastq_1`, `species` (`fastq_2` for paired-end) |

The optional `vdj_bcr` / `vdj_tcr` columns hold the BCR or TCR library of a sample: a results folder, or a FASTQ folder and file prefix. The Data step fills them in. A row with one of them and an empty `fastq_dir` (or `path`) is a sample without gene expression; a job can't mix samples with and without it. Two FASTQ libraries with `;` between them are one library sequenced twice.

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
| Atera | the Atera output folder (contains `experiment.spatial`, `cell_feature_matrix.zarr.zip` and `cells.zarr.zip`) |
| Stereo-seq | the SAW run folder, its `outs` or `feature_expression` folder, or one `.gef` or `.gem.gz` file. Cells: `*.adjusted.cellbin.gef`, `*.cellbin.gef` or `*.cellbin.gem.gz`. Bins: `*.tissue.gef` or `*.tissue.gem.gz`. Files of several chips in one folder are one sample each |
| CosMx | the folder with `*_exprMat_file.csv(.gz)` and `*_metadata_file.csv(.gz)`, and `*polygons.csv(.gz)` when there is one |
| Visium HD | the Space Ranger folder or its `outs`, with `segmented_outputs` (cells) and `binned_outputs` (bins). The folder is one sample |
| Bulk | the per-sample file (`ReadsPerGene.out.tab`, `quant.sf`, `abundance.tsv`) or one counts table |

You can also merge a **per-cell table** (CSV/TSV whose first column is the cell barcode) under **Options → More options**.

### 4.4 Options

The switches already fit your data; a switch that doesn't apply is grey. **What comes out** on the right shows a real piece of the object you will get, read from your files, with the columns each cell and gene will have.

![Options with the live preview](screenshots/desktop-05-options.png)

Under the switches are the **project name** (also the name of the files, unless you type another one under More options), the folder for the results, and how much of the computer may be used. **More options** holds the less common settings:

| Option | What it does |
|---|---|
| Spliced / unspliced layers | Adds `spliced`, `unspliced`, `ambiguous` layers (for RNA velocity). STARsolo, Kallisto (nac / lamanno) and Alevin-fry. **Only when you start from FASTQ files**: Cell Ranger output holds total counts only, so the option is replaced by a notice. Output that already has these layers (STARsolo with a Velocyto folder, kb nac / lamanno) keeps them automatically. |
| Kallisto workflow, bustools filtering | nac, lamanno or standard; remove empty droplets |
| Alevin-fry resolution and cell calling | cr-like, cr-like-em, parsimony, trivial; permit list, knee, expected or forced cells |
| STARsolo BAM | Write a BAM (slower). The barcode whitelist is on the Data step |
| Matrix to load | `filtered` (cells called by the pipeline) or `raw` (all barcodes) |
| Cells or bins | For Visium HD and Stereo-seq. Cells, and bins of the sizes that are in the folder; several can be on. The same choice as on the Data step. In a settings file: `"hd_bin": "cells,8"`. For one sample only, use the column `hd_bin_um` in the sample table (not shown by default: import a table that has it, or type `hd_bin_um` under Add column) (`cells`, `2`, `8`, `16`). Stereo-seq has cells and 10, 25, 50 and 100 µm, which are bin 20, 50, 100 and 200 |
| Save default figures | On at the start: when the run is done, the default set of figures is saved in `figures/`, in the look you last used. A figure you saved yourself keeps its look and is drawn again with the new data. Tissue maps of single genes and panel figures are not included: save those in Plot studio |
| SpatialData file | Spatial data only, off unless you switch it on (one of the switches at the top): the `.zarr` folder of section 6.3 |
| Bulk strandedness | unstranded, forward, reverse |
| Seurat split layers per sample | One `counts.<sample>` layer per sample, ready for integration (only with `.rds` output) |
| Seurat normalized layers | Runs `NormalizeData` so `data.<sample>` layers exist (only with `.rds` output) |
| Gene annotation | Adds the gene type (such as protein coding) and the chromosome from the genome file. `percent.mt` is calculated with it on or off. This step is called *Annotate* for FASTQ files and *Genes and QC* for finished results |
| Gene IDs, Row names | Tick every gene ID to store in the gene metadata: *Gene symbol*, *Ensembl ID*, and *Other GTF IDs* (type attributes such as `entrez_id, gene_type`). Then pick one of them as the **Row names** in the .rds / .h5ad. Genes without that ID keep their symbol. Command line: `--gene-names ensembl,symbol,entrez_id` (the first one is the row names). |
| Cell-type reference (.h5ad) | A labelled reference for correlation-based labels, written to `urso_celltype` |
| Marker genes (.json) | For example `{"T cell": ["CD3E", "CD2"]}`; scores written to `urso_celltype_marker` |
| FastQC + MultiQC | Quality reports for FASTQ runs (in the `qc` folder) |
| Threads, memory | Computer resources for the aligners |

### 4.5 Run

The map shows how your samples become files. Press **Preview commands** to see every command without running anything, then **Run** (the wide button under the map, the one at the top, or Ctrl/Cmd+Enter). You can keep using the app while it runs.

![Ready to run](screenshots/desktop-06-run.png)

While it runs, the map shows where it is, and the log below shows every command and its output. **Stop** ends the run and the program it started; files made so far are kept.

Everything on the map can be clicked. A **sample** opens its row in the sample table. A **step** opens its settings; once the run has reached it, it shows that part of the log. A **file** opens Options before the run, and the finished file in its folder after it.

With BCR or TCR FASTQ files the map has one more step, **BCR, TCR**. If FastQC or TRUST4 is missing, the app offers to install it first. A FASTQ run without its genome takes you to the Genomes page.

![A finished run](screenshots/desktop-07-run-finished.png)

### 4.6 Results

Results opens by itself after a run. **Open results** in the toolbar opens the folder of any earlier run.

![Results](screenshots/desktop-08-results.png)

* **Finished files** at the lower right: **Show** shows a file in its folder. Below them, **Open in Python** and **Open in R** give the code that opens it; click the box to copy it with the full path. The Run page shows the same after a run, under **Finished files**.
* **The list on the left** has every figure of the run, the same ones as in Plot studio (section 4.7): cells, FastQC and alignment for runs from FASTQ files, and BCR and TCR when the cells have a receptor. In a narrow window it is the **Figure** menu on the right. For the QC violins, **Genes**, **UMIs**, **Mitochondrial** and **Ribosomal** switch what is shown. The settings on the right are the ones of the figure in view. The table below has the numbers of each sample.
* FastQC plots, the alignment figures and the tables are always on white, because they keep the colors of the original reports.
* **Look**: ursoDATA's own style, or the original **Scanpy** or **Seurat** style. **Shape** draws the QC violins as violins, curves or dots (one dot per cell).
* **Save figure** keeps it for the report. **Edit in Plot studio** opens the same figure with all settings: text, sizes, axes, and panel figures.
* **Quality report** in the toolbar opens MultiQC and FastQC (FASTQ runs).

### 4.7 Plot studio

**Single figure.** Pick a figure on the left; the settings are on the right and the preview follows as you go.

![Plot studio, single figure](screenshots/desktop-09-plot-studio.png)

| Figure | Shows |
|---|---|
| QC violins | UMIs, genes, % mitochondrial, % ribosomal or % hemoglobin per cell, by sample, condition or batch, with optional cut-off lines |
| Cells per sample | Number of cells |
| Genes vs UMIs | One dot per cell, colored by % mitochondrial or any column |
| UMIs per cell, ranked | One line per sample |
| Top expressed genes | Genes with the largest share of the counts. Many mitochondrial or ribosomal genes here are a warning sign |
| Summary table | Cells, median UMIs, genes and % MT per sample |
| Tissue map (spatial data) | Every spot, bin or cell at its place, on the tissue picture when there is one, with a scale bar. Color by a gene (type its name), cluster, UMIs, genes, % MT, cell area or any column. **Draw a box with the mouse to zoom in** to that part, or click a place to go one step closer. **Right-click to zoom out**, or use the − and + buttons next to *Zoom*; *Zoom* > *Whole* goes back. When zoomed in, choose *Mouse* > *Move* to drag the map to another place, or click a place on the small map of the whole tissue (the arrow keys work there too). *Tissue* shows the picture, makes it faint or hides it. *Picture* (Visium and Visium HD) chooses its resolution: *Low* and *High* are the two pictures that Space Ranger saves, *Automatic* takes the one that fits the zoom. For full resolution choose *Microscope file...* and open the picture that was given to Space Ranger (TIFF, BTF, SVS, PNG or JPEG): it is not in the Space Ranger output. ursoDATA remembers where it is for this results folder and uses it for saved figures too |
| Cells with BCR or TCR | Share of the cells with each receptor |
| Clone size | How much of a sample is made of large clones |
| Antibody class | IgM, IgD, IgG, IgA and IgE per sample |
| V genes | The most used V genes of a chain, compared between groups |
| CDR3 length | Length of the CDR3 of a chain |
| Shared clones | Clones found in two samples: cells with the same CDR3 DNA in all their chains (cells with one chain are left out) |
| Reads per file | Number of reads in each FASTQ file |
| FastQC plots | All plots of the FastQC report: quality per base, per read and per tile, base content, GC, N, read length, duplicates, overrepresented sequences, adapters, unique and duplicate reads |
| FastQC summary | One line per file with its reads, GC, duplicates and the pass, warning and fail marks |
| Alignment | From STAR: alignment scores and statistics per sample, and the reads in genes |

![The tissue map of a Visium HD mouse brain, colored by one gene (10x Genomics data, CC BY 4.0)](screenshots/desktop-20-tissue-map.png)

![Zoomed in on a Visium HD colon sample, with the microscope file as the picture; the small map shows the place (10x Genomics data, CC BY 4.0)](screenshots/desktop-22-tissue-zoom.png)

The six BCR and TCR figures appear when the cells have a receptor. The FastQC and alignment figures appear for runs that started from FASTQ files.

**FastQC plots.** Choose the plot and the file on the right. One file is drawn like the FastQC report; **All files** puts every file in one plot, like MultiQC. **Open the original FastQC report** (or **MultiQC report**) opens the report itself in your browser; it is in the `qc/` folder, and for new runs the MultiQC page also holds the STAR results. ursoDATA doesn't trim reads, so there are no trimming plots.

![FastQC plots in the Plot studio](screenshots/desktop-17-fastqc.png)

![Clone size in the Plot studio (real cells; the large clones are made up for this picture)](screenshots/desktop-16-clones.png)

* **Look** and **Shape** work as on Results. **Apply the change**, next to *Saved figures*, draws every saved figure again with the look, colors, fonts and lines you see now. Each figure keeps its own title and size.
* **Axis lines**: X and Y in every look to start with. Box, X only, Y only and None are the others; **As the original** draws them as Scanpy or Seurat does (a box in most Scanpy plots).
* **Axis thickness**: the same button in the tool row, or **Thickness (pt)** under *Title and axes*, sets how thick the axis lines and their tick marks are, in points. Automatic is 0.8 (1.1 in the Seurat look).
* **Bold text**: the **B** button, or the switches under *Text*, make the title, the axis names, the numbers and names along the axes, or the color key bold, each on its own. The Seurat look starts with a bold title, as Seurat draws it.
* **Color key**: right, top, best place or none. A button that does nothing for the figure in view is gray, and its tip says why.
* **Colors**: Automatic follows the look; ursus, Okabe-Ito (colorblind-safe), Scanpy, tab10, Set2, Dark2 and Paired are the others.
* The folded parts hold the size (one journal column is about 3.5 in wide, a page about 7 in), resolution (600 DPI to start with), file types (PNG, PDF, SVG; text in PDF and SVG stays editable), fonts, lines, points and axis texts.
* The standard figures are already there after a run (switch **Save default figures** under Options). **Save figure** writes to `<results folder>/figures/`. If there are none yet, the button **Save default figures** next to *Saved figures* saves the whole standard set at once in the look you see (summary table, a tissue map per sample for spatial data, cells per sample, violins, scatter, UMI rank, top genes, and the FastQC, STAR and BCR/TCR figures your run has); a saved figure with the same name is replaced. Double-click a saved figure to change it again.

**Panel figure.** Click saved figures in the order you want them; they become panels A, B, C.

**Figure 1, 2, 3.** Every figure of your paper has its own tab above the page. **New figure** starts the next one, with the same width, spaces, letters and look. A green dot means the figure is saved as you see it; an orange ring means it has changes that are not saved. **More** (or a right-click on the tab) duplicates a figure, moves it left or right (the numbers follow) or deletes it. Figures you have not saved yet are still there when you open the folder again.

![Plot studio, panel figure](screenshots/desktop-10-panel-figure.png)

* **Layout**: the size of the whole figure in mm (one column 89, one and a half 120, two columns 183, or your own), the arrangement (grid, custom, big left, big top, one row), the space between panels, and one look for all of them.
* **Panel**: click a panel to set its width, height and place, or **drag it**, and drag a corner to resize it. Pink lines show what it lines up with. The arrow keys move it in small steps and Delete takes it out.
* **Letters**: A, a, (a) or none, their size, and the text size in the panels.
* **Legend**: the number and the legend of the figure. The **title** is right under the figure. Leave them empty and they are written for you from the data.
* The toolbar lines panels up (left, center, right, top, middle, bottom), gives them the same width or height, and spaces them evenly.
* **Make figure** saves the figure in view as PNG and PDF; **Make all figures** saves every one. **Report → Panel figures** then puts them in one Word, PowerPoint or PDF file, one per page.

### 4.8 Report

![Report](screenshots/desktop-11-report.png)

* **Single figures** makes a report with a data summary, your figures with legends, and Methods. **Panel figures** makes one with the panel figures. Tick what goes in, and drag to change the order. **Select all** and **Unselect all** are in the toolbar; the one that matches your ticks is lit.
* The pages in the middle are what you will get. Choose **Word**, **PowerPoint** (16:9) or **PDF** in the toolbar.
* Reports are plain black Arial. **Choose** uses your own Word (`.docx`, `.dotx`) or PowerPoint (`.pptx`, `.potx`) template instead.
* Files go to `<results folder>/report/`.

**Methods and packages** is one report with the methods of your run, written like the Methods section of a paper, and the software behind it:

* **Methods**: what was done to your data, step by step and in the past tense, with the settings that matter, the reference genome and the version of every program. Only what your run did is in the text, and no results beyond the number of cells and genes.
* **References**: numbered as in the text, only for the methods you used, and checked against PubMed.
* **Check before you use the text**: what ursoDATA can't know, such as the sequencer, the library kit or, when the files don't say it, the version of Cell Ranger.
* **Packages, tools, settings and computer**: tables of every Python package, R package and command-line tool with its version, the settings of the run, and a record of the computer like R's `sessionInfo()`.

Every part is in the report to start with; switch off what you don't need on the right, and the preview, Word and PDF follow. Without the references, their numbers leave the text too. Click the name of a part to jump to it. **Copy methods** puts the methods and references on the clipboard, **Save references** writes a `.ris` file for EndNote, Zotero or Mendeley, and **Make Word** or **Make PDF** saves the whole report. **List everything ursoDATA can use** also shows what this run did not need. From 0.2.0 on, a run writes down its versions when it finishes, so the text stays right after you update a program; for older runs it gives the versions on your computer now. On the command line: `ud packages <output folder> --format pdf` (add `--parts methods,references` for some parts only).

![Methods and packages](screenshots/desktop-12-methods.png)

### 4.9 Toolbar, colors, shortcuts, updates

**Toolbar.** The ≡ button at the top right (or **View → Toolbar**) offers three kinds: **Large icons with names**, **Slim row**, and **Hidden**. The app remembers your choice. While it is hidden, the same tools are in the **Tools** menu and on the pages.

![The toolbar with large icons](screenshots/desktop-13-large-icons.png)

**Light or dark.** The switch at the bottom left; **Auto** follows your computer. The **A A A** buttons change the text size.

**Theme colors.** The palette button at the bottom left (or **View → Theme colors**) changes three colors: the **accent** (buttons, switches, the current step), the **left menu** and the **window**. **+** opens a color picker for a color of your own; for the window, ursoDATA uses it as a light tint so that text stays readable. The left menu is dark gray in both light and dark until you change it. **Back to the original colors** undoes all three. Figures and reports don't change.

![Theme colors](screenshots/desktop-18-colors.png)

![Light colors](screenshots/desktop-14-light.png)

| Shortcut | Action |
|---|---|
| Ctrl/Cmd+N | Start over |
| Ctrl/Cmd+O | Choose data folders |
| Ctrl/Cmd+S | Save settings |
| Ctrl/Cmd+1 … 4 | Data, Samples, Options, Run |
| Ctrl/Cmd+5, 6, 7 | Results, Plot studio, Report |
| Ctrl/Cmd+Enter | Run |
| Ctrl/Cmd+J | The run and its log |
| Ctrl/Cmd+Z, Shift+Ctrl/Cmd+Z | Undo, redo (sample table, figure, panel figure) |
| Ctrl/Cmd and + / − (or Ctrl/Cmd + scroll) | Bigger or smaller |
| Ctrl/Cmd+0 | Normal size |

**Start over.** The button in the toolbar of the setup steps (also **File → Start over**) clears the chosen data, the sample table and the options, for a new project. It asks first. Your files, finished results, genomes and packages stay, and so do the save folder, the genome choice and the computer use.

**Settings files.** **File → Save settings** writes everything you chose to a `job.json`, and **Open settings** loads it again. Every results folder has one too. Open and Save windows start in your **Documents** folder.

**Updates.** When the app opens it asks GitHub whether a newer version is out. If so, a bar at the top says which one: **Download** gets the installer for your computer in your browser, **What's new** opens the release page, and **Later** hides the bar until the next start. Then quit ursoDATA and open the downloaded file to install it over the old version; your settings and genomes are kept. **Help → Check for updates…** checks at any time, and **Help → Check for updates when ursoDATA opens** turns the automatic check off. A copy run from source shows the bar without Download; update it as in section 2.3.

---

## 5. The web UI

`ud web` opens the web UI in your browser. It makes the same files in five steps: **Data & outputs → Reference genome → Sample info → Options → Run**. Everything section 4 says about folders, chemistry, genomes, the sample table and the options holds here too. The Results, Plot studio and Report pages are only in the desktop app.

**Step 1. Data and outputs.** Press **Choose data folder…**. The experiment and the samples are filled in from it. The project name, the file name and the folder for the results are on the same page.

![Web UI, step 1](screenshots/web-01-data.png)

![Web UI, your data and the outputs](screenshots/web-02-your-data.png)

**Step 2. Reference genome.** Tick the species, then download it or upload your files. Starting from pipeline output it is optional.

![Web UI, step 2](screenshots/web-03-reference.png)

**Step 3. Sample info.** Every column heading has a menu to rename or delete it. Ctrl/Cmd+Z undoes a change, red cells are errors and amber ones warnings.

![Web UI, step 3](screenshots/web-04-samples.png)

**Step 4. Options.** Only the options for your data are shown.

![Web UI, step 4](screenshots/web-05-options.png)

**Step 5. Run.** Preview the commands, run, and download the `.rds` and `.h5ad`. **Download job file** saves the settings.

![Web UI, step 5](screenshots/web-06-run.png)

The switch in the sidebar changes between light, automatic and dark:

![Web UI, light](screenshots/web-07-light.png)

---

## 6. What you get

In the output folder:

```
project.rds              Seurat v5 object
project.h5ad             AnnData object
project.zarr/            SpatialData object (spatial data, when switched on)
sample_metadata.csv      the sample sheet you used
job.json                 every setting (re-run with: ud build --job job.json)
run_summary.json         cells, genes, layers, warnings, versions of the packages and tools
quant/                   per-sample aligner output (FASTQ runs)
vdj/                     TRUST4 results per sample (BCR or TCR FASTQ files)
qc/                      FastQC and MultiQC HTML reports (FASTQ runs)
figures/                 the standard figures, and yours from the Plot studio (PNG / PDF / SVG)
report/                  Word / PowerPoint / PDF reports, the methods and packages report, references.ris, figures.json
```

A run with only BCR or TCR gives three files instead of the two objects:

```
project.h5ad             AnnData without genes: one row per cell, with its receptor columns
project_clones.csv       one row per clone: sample, receptor, cells, chains, V and J genes, CDR3
project_cells.csv        the cell table, for R, Excel or Prism
```

### 6.1 Opening the Seurat object (R)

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

With RNA and ATAC, the peaks are a second assay:

```r
peaks <- LayerData(obj, assay = "ATAC", layer = "counts")
head(obj[["ATAC"]][[]])       # chrom, start, end, gene, peak_type
# for Signac (one sample): a chromatin assay with the fragments
library(Signac)
obj[["peaks"]] <- CreateChromatinAssay(counts = peaks, sep = c("-", "-"), fragments = Misc(obj, "atac_fragments")[[1]])
```

Standard Visium is loaded with Seurat's own `Load10X_Spatial()`. Visium HD gets the same kind of image object that Seurat makes (`VisiumV2`) and the same assay names: `Spatial.Polygons` for cells, `Spatial.008um` for 8 µm bins. For Xenium, Atera, CosMx and Stereo-seq each sample gets a `FOV` with centers and, when the files have them, cell outlines (`Images(obj)`, `GetTissueCoordinates(obj[["sampleA"]])`). To draw the tissue:

```r
SpatialFeaturePlot(obj, "Slc17a7", plot_segmentations = TRUE)     # Visium HD cells with their outlines
SpatialDimPlot(obj, group.by = "cluster")                         # Visium, Visium HD
ImageDimPlot(obj, fov = "sampleA", boundaries = "segmentation")   # Xenium, Atera, CosMx, Stereo-seq cells
```

In all spatial data control probes and codewords are kept as extra assays (`NegProbes`, `SystemControl`) or `ctrl_*` metadata columns. Seurat turns underscores in gene names into dashes; original symbols and Ensembl IDs are in the feature metadata (`gene_name`, `gene_ids`).

### 6.2 Opening the AnnData object (Python)

```python
import scanpy as sc
adata = sc.read_h5ad("project.h5ad")
adata.obs.head()                      # per-cell metadata (sample_id, condition, percent.mt, ...)
adata.layers.keys()                   # spliced, unspliced, ambiguous (if requested)
adata.obsm["spatial"]                 # spatial coordinates (spatial data)
adata.uns["spatial"]                  # tissue pictures and scale factors (Visium, Visium HD)
adata.uns["outlines"]                 # cell outlines: cell, x, y (Visium HD cells, Xenium, Atera, new CosMx, Stereo-seq cells)
```

With RNA and ATAC, the peaks are in `obsm`, and what is known of them in `uns`. As an AnnData object of their own:

```python
import anndata
atac = anndata.AnnData(adata.obsm["atac"], obs=adata.obs, var=adata.uns["atac_peaks"])
```

`adata.X` holds the **raw counts**.

Cell names: with one sample they are the barcodes. With several samples they are `<sample_id>_<barcode>`, and the plain barcode is kept in `obs["barcode"]`.

### 6.3 Opening the SpatialData object (Python or R)

For Visium, Visium HD, Xenium, Atera, CosMx and Stereo-seq, switch on **SpatialData file** under Options. `project.zarr` is a folder: keep everything in it together. ursoDATA writes it by itself; to open it, install the packages in your own Python: `pip install spatialdata spatialdata-plot`.

```python
import spatialdata, spatialdata_plot
sdata = spatialdata.read_zarr("project.zarr")
sdata                                 # pictures, shapes, table and coordinate systems
sdata["table"]                        # the AnnData object: raw counts and the cell table
sdata.pl.render_images("sampleA_hires_image").pl.render_shapes("sampleA_cells", color="Slc17a7").pl.show(coordinate_systems="sampleA")
```

| Part | Name | What it is |
|---|---|---|
| Images | `sampleA_hires_image`, `sampleA_lowres_image` | The tissue pictures of Space Ranger (Visium, Visium HD). The full-size microscope picture is not included |
| Shapes | `sampleA_cells` | Cell outlines (Visium HD cells, Xenium, Atera, new CosMx, Stereo-seq cells), or a circle with the area of the cell when there is no outline |
| | `sampleA_square_008um` | Visium HD bins, as squares |
| | `sampleA_spots` | Visium spots, as circles |
| Table | `table` | All samples; `region` and `instance_id` say which shape belongs to each row |

Each sample is a coordinate system with its own name, in full-size pixels (Xenium, Atera, Stereo-seq: µm). SpatialData allows only letters, numbers, `_`, `.` and `-` in names, so other characters in sample and column names become `_`.

In R (4.5 or newer), the Bioconductor package `spatialdataR` reads the same folder with `readSpatialData("project.zarr")`. We have not tested that.

---

## 7. Command line reference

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

Common `build` options: `--assay singlecell|spatial|bulk`, `--source`, `--backend`, `--reference`, `--fasta` / `--gtf` (custom genome), `--threads`, `--mem-gb`, `--formats rds,h5ad,zarr`, `--no-unspliced`, `--no-fastqc`, `--celltype-reference`, `--celltype-markers`, `--dry-run`.

Example job files are in the `examples` folder. Any option in the app can also be set in a job file (see `src/ursodata/config.py` for the full list). The desktop app can save and open job files (**File → Save settings / Open settings**); the web UI has **Download job file** in step 5.

---

## 8. Using it on a server (AWS EC2)

1. Install ursoDATA on the instance (section 2.3, with `environment-full.yml`).
2. Start it there: `ud web`.
3. On your own computer open a tunnel: `ssh -L 8765:localhost:8765 user@ec2-address`.
4. Browse to http://localhost:8765.

Folder pickers in the web UI show the **server's** folders. If your data is in S3, mount it (for example with `mountpoint-s3` or `s3fs`) or copy it to the instance first. If you start the server with `--host 0.0.0.0`, an access token is required; keep the port closed to the public and prefer the SSH tunnel.

---

## 9. Troubleshooting

| Problem | What to do |
|---|---|
| `Rscript not found` or `.rds` not written | Install R and Seurat ≥ 5 (Install button, or `environment-full.yml`). The `.h5ad` is still written. The staged files stay in `<output>/seurat_stage`; run `Rscript src/ursodata/R/to_seurat.R seurat_stage out.rds` later. |
| `'STAR' not found on PATH` (or another tool) | Run `ud tools`, or look at **Packages** in the app, and press Install. |
| `Reference 'human' is not installed` | Press **Download** in the Species line of the Data step (web: step 2), or run `ud ref fetch human`. |
| Two species ticked but Run complains | Install every ticked species, then build the combined genome (section 4.2). |
| Download fails or stops | Run `ud ref check`. The release may have changed; use `--release`, or use **Upload files** with your own FASTA + GTF. |
| `Barcode whitelist ... not found` | On the Data step, press **Download** next to *Barcode list*, or choose a folder that has the 10x list (for example `3M-february-2018.txt.gz`). `ud whitelist` downloads it from the command line. |
| No samples found in a folder | For FASTQ, file names should look like `name_S1_L001_R1_001.fastq.gz` or `name_1.fastq.gz`. For pipeline output, pick the folder that holds one sub-folder per sample. |
| `No cell_feature_matrix.h5` (Xenium) or `CosMx flat files not found` | Point `path` at the folder that directly contains those files. |
| A BCR or TCR library has no sample | Choose the sample next to it on the Data step. Only libraries whose name matches a sample, or that come with a single sample, are attached by themselves. |
| Few cells get a BCR or TCR | The library must come from the same cells as its gene expression sample. The log says how many barcodes match. |
| BCR or TCR from other cells than the gene expression | Run them on their own (*BCR and TCR libraries*). |
| FASTA and GTF share no chromosome names | They come from different sources (for example `chr1` vs `1`). Use a matching pair. |
| Spliced / unspliced layers are missing | Turn the option on and use a backend that supports it. Multi-sample runs keep only layers present in all samples. |
| A command is rejected by a tool | Tool options change between versions. Use **Preview commands**, compare with the tool's `--help`, and report it. |
| `conda env create` fails on one package | Remove that line from `environment.yml`, create the environment, and install the package later with pip. |
| `EnvironmentNameNotFound: ursodata` | The environment wasn't created yet (or creation failed). Run `conda env create -f environment.yml` again and check its last lines. |

---

## 10. Limits of version 0.2

* Aligner command lines are tested as commands (dry run), not against real FASTQ data. Always preview them first.
* The rat genome is GRCr8 (Ensembl replaced mRatBN7.2 with it); for mRatBN7.2 add it yourself (section 4.2) from an older Ensembl release.
* Built-in genome links use GENCODE (human 49, mouse M38) and Ensembl 115 (macaque, pig, rat).
* Cell-type annotation is lightweight (reference correlation and marker scores).
* Xenium and CosMx: the cell-by-gene matrix, centers, cell outlines, clusters (Xenium) and per-cell metadata are imported; transcript tables and tissue images are not, so they are not in the `.zarr` file either. CosMx coordinates stay in pixels (0.12028 µm per pixel).
* Xenium was tested with a real Xenium Onboard Analysis 4.0 run, CosMx with a real older export (without outlines). The outlines and the new probe names of AtoMx 1.3.2 and later were tested with synthetic files that follow the documented layout.
* Atera (Atera Onboard Analysis 1.0 and later): the counts, centers, cell outlines, clusters and the Azimuth cell types (`azimuth_broad`, `azimuth_coarse`, `azimuth_fine`) are imported; transcripts and pictures are not. Cells are named by their barcode, and `cell_id` holds the number that Seurat's `LoadAtera()` uses. Negative control probes and genomic controls become extra assays; of the thousands of control codewords only the sum per cell is kept. Tested with real 1.0.4 and 1.1.1 data from 10x Genomics. Early preview data from 10x has the Xenium layout and is read as Xenium.
* Whole Atera slides are big. A kidney slide with 399,120 cells needed about 6 GB of memory only to read it, and slides with more counts per cell need two to three times as much, so use a computer with 32 GB or more, or start with a part of the slide.
* Stereo-seq (STOmics, output of SAW): the counts, centers, cell outlines, cell areas and SAW's clusters are imported, all in µm (one spot is 0.5 µm). ursoDATA reads the cells when there are any, and else 25 µm bins. The file with adjusted cell borders is used when both are there. Text files (`.gem.gz`) hold no outlines, so the center of a cell is the middle of its spots. Not imported: the microscope pictures, the `.raw.gef` of the whole chip when there is a `.tissue.gef`, exon counts, and the proteins of Stereo-CITE. Tested with real cell files (GEF and GEM) from public data; bins were compared with STOmics' own reader (gefpy) and gave the same counts.
* Xenium protein (Onboard Analysis 4.0 and later) goes into its own assay. Its values are scaled mean intensities, not counts.
* BCR and TCR FASTQ files: human and mouse 10x 5' libraries, on Mac and Linux. TRUST4 and Cell Ranger can name very similar V genes differently (97 % of TCR and 78 % of BCR V genes agreed in our test). Mutation and lineage analysis are not included.
* RNA and ATAC (10x Multiome) are read from Cell Ranger ARC output, not from FASTQ files. ATAC without RNA, Slide-seq and MERFISH are not supported.

---

## 11. Quick glossary

* **FASTQ**: raw sequencing reads.
* **FASTA / GTF**: the genome sequence and its gene annotation.
* **Combined reference**: two or more genomes joined, with chromosome and gene names prefixed by species, for samples with cells from several species.
* **Layer** (Seurat v5): a matrix inside an assay, for example `counts` or `data`; with several samples each sample gets its own copy (`counts.ctrl`).
* **AnnData / `.h5ad`**: the Python single-cell data format (cells in rows, genes in columns).
* **Spliced / unspliced**: reads from mature mRNA versus nascent transcripts; used for RNA velocity.
* **BCR, TCR, VDJ**: the receptors of B and T cells, made by joining V, D and J gene segments.
* **Clone (clonotype)**: cells with the same receptor, which come from one parent cell.
* **CDR3**: the most variable part of a receptor, where V, D and J meet.
* **Whitelist**: the list of valid 10x cell barcodes.
* **Dry run**: show the commands without running them.
