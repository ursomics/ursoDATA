Turn FASTQ files, or the output you got from a core facility or company, into a Seurat v5 `.rds` and an AnnData `.h5ad`, now with installers for every computer.

## Download

| Your computer | File |
|---|---|
| Mac with Apple Silicon (M1 and later) | [`ursoDATA-{VER}-mac-arm64.dmg`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-mac-arm64.dmg) |
| Mac with an Intel processor | [`ursoDATA-{VER}-mac-intel.dmg`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-mac-intel.dmg) |
| Windows 10/11 (64-bit) | [`ursoDATA-{VER}-windows-setup.exe`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-windows-setup.exe) |
| Linux (64-bit, any distribution) | [`ursoDATA-{VER}-linux-x86_64.AppImage`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-linux-x86_64.AppImage) |
| Linux (Ubuntu, Debian, Mint, Pop!_OS) | [`ursoDATA-{VER}-linux-amd64.deb`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-linux-amd64.deb) |
| Linux (plain folder, no install) | [`ursoDATA-{VER}-linux-x86_64.tar.gz`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-linux-x86_64.tar.gz) |

The Mac apps are **signed and notarized by Apple**, so they open with a normal double-click: open the dmg and drag ursoDATA to Applications. On Windows, SmartScreen may ask once: click **More info → Run anyway**. On Linux, make the AppImage executable (`chmod +x ursoDATA-*.AppImage`, or right-click → Properties → Permissions) and double-click it; or install the .deb (`sudo apt install ./ursoDATA-{VER}-linux-amd64.deb`); or unpack the .tar.gz and run `./ursoDATA` (or `./install.sh` for a menu entry, no sudo). Step-by-step help with screenshots is in the [manual](https://github.com/ursomics/ursoDATA/blob/main/docs/MANUAL.md).

The apps include everything for starting from existing pipeline output and writing `.h5ad`. Aligners (STAR, kb, salmon…) and R/Seurat are installed separately: the app has an **Install** button for each one.

## New in 0.2.11

- Plot studio: **thickness of the axis lines** and their tick marks, in points.
- Plot studio: **bold** for the title, the axis names, the numbers and names along the axes, and the color key, each on its own (the **B** button, or the switches under *Text*). In the Seurat look the bold title can now be turned off.

## New in 0.2.10

- Tissue map: **−** and **+** buttons next to *Zoom*, and the hint on the map always says how to zoom out: right-click.
- For finished results (Cell Ranger, Space Ranger and others) the run step **Annotate** is now called **Genes and QC**, because that is what it adds: gene names, genes, UMIs and % MT of every cell, and gene types and chromosomes when the genome is downloaded. Nothing is counted again. FASTQ runs still show **Annotate**.

## New in 0.2.9

- **Tissue map**: draw a box with the mouse to zoom in to that part, right-click to zoom out one step. A click still goes one step closer.
- **Move around** when you are zoomed in: choose **Move** next to *Mouse* and drag the map, or click another place on the small map of the whole tissue.
- **New**: *Picture* chooses the tissue picture of Visium and Visium HD: automatic, low resolution, high resolution, or your own **microscope file** at full resolution (TIFF, BTF, SVS, PNG or JPEG, the one that was given to Space Ranger). ursoDATA checks that it fits the sample.
- Two places of a tissue saved at the same zoom are now two files.

## New in 0.2.8

- On the Data page, click the chosen card again to open another folder in place of the current one. **Add folder** still adds samples to the ones you have.
- **Fixed**: when an output folder was used again for other samples, Results, Plot studio and the report still showed the FastQC plots, alignment, saved figures and .rds of the earlier run. Now they show only the last run. No file is deleted.
- In Plot studio, **Save all figures** is now **Apply the change**, because the figures already save themselves after a run. It gives all saved figures the look, colors, fonts and lines you see, and replaces **Use for all figures**.
- A wide **Run** button under the map on the Run step, besides the one at the top.
- The sample table for spatial data no longer shows the columns **Bin** and **Slide** by default. The bin size is chosen once on the Data page. A table you import keeps them.
- **New**: **Stereo-seq** from STOmics. Choose the output folder of SAW, or a `.gef` or `.gem.gz` file. ursoDATA reads the cells with their outlines, or square bins of 10, 25, 50 and 100 µm (bin 20, 50, 100 and 200), and makes `.h5ad`, `.rds`, SpatialData `.zarr` and tissue maps.
- **New**: **Atera** from 10x Genomics. Choose the Atera output folder: ursoDATA reads the counts, positions, cell outlines, clusters and cell types, and makes `.h5ad`, `.rds`, SpatialData `.zarr` and tissue maps.
- **New**: a status bar at the bottom of the window. It shows what is running, how far it is and for how long, on every page. Short messages appear there too.
- **New**: a default set of figures is saved by itself when a run is done, in the folder `figures`. Tissue maps of single genes and panel figures are not included. The switch **Save default figures** under Options turns it off.
- **Fixed**: Xenium and CosMx folders are recognized by themselves. They were taken for Cell Ranger output, so the run stopped and the **SpatialData file** switch was hidden. A samples table can also name folders relative to where the table is, and its species sets the genome.
- **Species** is asked for FASTQ files only. For finished results ursoDATA finds it from the gene IDs.
- The sample list shows full sample names.
- A Visium HD folder without cell segmentation says so next to its bin sizes.
- **Parse**: files from older split-pipe versions (`DGE.mtx`) are read too, and the first page names Parse. Tested with real data from Parse Biosciences.
- **Import table** with finished results also fills the Data page: the sample list, **Made by**, and the choice of cells or bins for Visium HD.
- The tissue map in Plot studio starts with the clusters.
- **Import table** takes several tables at once. A table fills in the samples you already have and keeps the others; new samples are added.
- **Species** in the sample table stays empty for finished results until you or your table fill it in. It used to say human for every sample. A run fills it in from the genes.
- **Fixed**: the tissue map stayed empty, or said that it can't be drawn, for a sample without cell outlines or clusters when another sample in the same run had them. Samples without a condition no longer stop other figures.
- For Visium HD and Stereo-seq, only the cells and bin sizes that all samples have are offered, so a run doesn't stop halfway.
- **Import table** finds BCR and TCR folders written relative to the table, and a table of FASTQ files switches ursoDATA to FASTQ by itself.
- **Made by** names the program for spatial data: Space Ranger, Xenium Ranger, Atera, AtoMx (CosMx) or SAW (Stereo-seq).

## New in 0.2.7

- **Fixed**: the small status message no longer covers the **Next** button. It is in the middle at the bottom now.
- **Easier to see**: small buttons that were plain text, such as **Select all**, **Copy**, **Remove** and **Open folder**, now have a button shape.

## New in 0.2.6

- **SpatialData (`.zarr`)** for Visium, Visium HD, Xenium and CosMx: switch on **SpatialData file** under Options. One folder holds the counts, the cell table, the tissue pictures and the outline of every cell, bin or spot, ready for spatialdata, squidpy and napari in Python and spatialdataR in R. Nothing extra has to be installed to write it.
- The manual explains what to use instead of **STAR and salmon on Windows**.

## New in 0.2.5

- ursoDATA **starts about three times as fast**: the analysis packages load after the window is open.
- **Windows: Install buttons** for kallisto | bustools (counts single-cell FASTQ files), FastQC with MultiQC, R and Seurat 5. Nothing else has to be there first, not even conda. STAR, salmon, simpleaf and TRUST4 are only made for Mac and Linux, and the list now says so.
- **Windows: the ursoDATA icon** in the taskbar, and no black windows while programs run.

## New in 0.2.4

- Report page: **Select all** is lit when every figure is ticked, and **Unselect all** when none is. Their icons no longer look like tick boxes.

## New in 0.2.3

- **Fixed**: figures saved with a clear background were black in reports. They are on white paper now, also the ones saved before.
- The Report page answers much faster: Select all, Unselect all and every tick show at once, and the preview is drawn about four times as fast.

## New in 0.2.2

- The name **ursoDATA** at the top left has two colors, like ursoUMAP, and a ™ sign. "DATA" follows the accent color.

## New in 0.2.1

- **Install all** is now in the Packages list on the left, whenever two or more programs are missing. If one cannot be installed, the others still are.
- **Remove** a program you no longer need: point at it in the Packages list. ursoDATA asks first, says what else goes with it, and removes only what it installed itself.
- **Add your own genome** on the Genomes page is open to start with.
- Open and Save windows start in your **Documents** folder.
- **Visium HD cells**: read the cells that Space Ranger 4 or newer segmented, with their outlines and clusters, or bins of any size in the folder. Choose one or several on the Data step; one run makes the files of each.
- **Tissue map**: a new figure for Visium, Visium HD, Xenium and CosMx. Color the tissue by a gene, cluster or count, and click to look closer.
- **Xenium and CosMx**: cell outlines and clusters are read. The negative probes of new CosMx exports are no longer counted as genes.
- **Project name** is on the Data step too, and the pencil beside the name at the top changes it.
- The sample table marks the **required** columns.
- **Barcode lists**: when samples have different 10x chemistries, every list they need is named and downloaded, not only the most common one.
- **Fixed**: opening the results of a run with a panel figure right after starting the app stopped with an error.

## New in 0.2.0

A new desktop app: simpler, calmer and easier to follow, in light and dark. Your settings, genomes and earlier results all keep working.

- **Four pages**: Setup (Data, Samples, Options, Run), Results, Plot studio and Report.
- **Try the demo data**: 800 real blood cells come with the app, so you can see a full run in seconds.
- **Options with a live preview** of the object you will get, read from your own files.
- **Run map**: how each sample becomes a file, and where the run is. Click a sample, a step or a file to go to it. **Stop** now also ends the program that is running.
- **Results page**: every figure of the run and the numbers of every sample right after the run, and the R or Python line that opens each file.
- **Figure looks**: ursoDATA, or the original Scanpy or Seurat style. QC violins can be violins, curves or dots. Axis lines (x and y to start with, a box, one or none) and the color key can be set in every look.
- **FastQC, MultiQC and STAR figures**: every plot of the FastQC report for one file or for all files, a FastQC summary, alignment scores and reads in genes, and a button that opens the original report. The MultiQC page now holds the STAR results too.
- **Panel figures**: figure size in mm, spacing, size and place of each panel. Drag, resize, line up, equal gaps, one look for all. **Figure 1, 2, 3** side by side in tabs: add, duplicate, reorder, and make them all at once.
- **BCR and TCR (VDJ)**: raw VDJ FASTQ files are now assembled with TRUST4 (human and mouse, on Mac and Linux) and attached to the sample they belong to. Every cell gets its clone, clone size, V and J genes, CDR3 as amino acids and DNA, and antibody class.
- **BCR or TCR on its own**: no gene expression needed. You get a cell table, a clone table and an `.h5ad`, with the figures and the report. A library sequenced twice is put together.
- **RNA and ATAC together** (10x Multiome): Cell Ranger ARC output becomes one `.h5ad` and one `.rds` with genes and peaks. Peaks of several samples are merged and counted again from the fragments.
- **Finished files**: Show opens the folder of each file, and *Open in R* and *Open in Python* give the code to copy.
- **TRUE and FALSE columns** of the Seurat file (`has_tcr`, `mt`) are now logical in R, so `subset(obj, has_tcr)` works.
- **BCR and TCR figures** in Results, Plot studio and the report: cells with a receptor, clone size, antibody class, V genes, CDR3 length and clones shared between samples.
- **Clone names hold the sample name**, so clonotype 1 of two samples is no longer mixed up.
- **Report preview**: see the pages before you make the Word, PowerPoint or PDF file.
- **Toolbar** that changes with the page: large icons with names, a slim row, or hidden. **Undo and redo** for the sample table, figures and panels.
- **Methods and packages** is one report now: a full Methods section for your paper, with settings, the reference genome, the version of every program and only the references you need, followed by tables of all packages, tools and settings. Switch off the parts you don't need, and see it before you make the Word or PDF file. Each run writes down its versions when it finishes.
- **Packages** are listed in the left panel, with a green dot for installed, a red dot for missing, and Install next to it.
- **Start over**: one button clears the data, sample table and options for a new project.
- **Sort by clicking a column title**, in the list of found samples and in the sample table.
- **Chemistry in one line** when all samples share it; samples that differ are named.
- **Left menu** with the four pages and the setup steps. Drag its edge to make it wider or narrower.
- **Theme colors**: choose the accent, the left menu and the window color, in light and dark.
- **Update notifications**: when a newer version is out, a bar at the top says so, with **Download** and **What's new**. The automatic check can be turned off in the Help menu.
- Fixed: results counted with an older genome stopped at "Annotating", because some genes are no longer in the current one. They now keep their name.
- Fixed: legends in the PDF report stopped short of the right edge. The title slide of the panel figure PowerPoint was off center, a Word report could split a figure from its legend, a preview of existing results wrote files, and About showed the wrong version.

## New in 0.1.23
- Reports in a plain scientific style: black Arial, three-line tables, bold "Figure N." legends, Methods and References.
- New PDF report next to Word and PowerPoint.
- The report of single figures and the multi-panel figure report (Word, PowerPoint, PDF) are now separate.
- Use your own Word (.docx/.dotx) or PowerPoint (.pptx/.potx) template for the reports.

## New in 0.1.22

- **Plot studio "failed to load glyph"**: typing a text size (e.g. the "1" of "12") redrew the figure at 1 pt, which matplotlib can't draw. Text sizes below 4 pt are now drawn at 4 pt, and number boxes redraw when you press Enter or leave the box.

## New in 0.1.21

- **FastQC made no reports**: FastQC 0.13 (what conda installs now) no longer accepts the short `-o` option, so every FastQC call stopped at once. ursoDATA now uses `--outdir`, which works with every FastQC version.
- **MultiQC missing**: Run also offers to install MultiQC when Quality reports is ticked, and the Log says when the combined page could not be made.

## New in 0.1.20

- **Quality reports ticked but FastQC not installed**: Run now asks to install FastQC + MultiQC first (or to run without the reports) instead of skipping them silently. Installing FastQC also installs MultiQC. The results line says why there are no FastQC files.
- **Plot studio**: the PNG / PDF / SVG format boxes are on separate lines, so SVG is no longer cut off.
- **Plot studio**: each setting's explanation (opacity, point size, DPI, …) is shown under it. Color map and Palette are greyed out when the current figure doesn't use them (Color map is only for the QC scatter coloured by a number).
- **Plot studio**: new Show X-axis label / Show Y-axis label tick boxes, like Show title.
- **Plot studio**: new Text section: font, base font size, title / axis-label / tick-label sizes and a bold title.
- **Multi-panel figures** (as in ursoUMAP): click saved figures in order to make Figure 1, 2 … with panel letters A, B, C, at a journal width (89, 120 or 183 mm). Saved as PNG + PDF and added to the report with an automatic legend.
- **Word reports in the installed app**: the package report (and Word report) failed with "No such file or directory … docx/parts/../templates/default-footer.xml". Fixed.

## New in 0.1.19

- **Combining several samples failed with "Reindexing only valid with uniquely valued Index objects"**: some gene names (e.g. SNORD116, SNORD115 in human) repeat, and making them unique could still leave two genes with the same name. Gene names are now always unique.

## New in 0.1.18

- **STARsolo / STAR on macOS read 0 reads**: the FASTQ were opened with `zcat`, which on macOS cannot open .gz files, so STAR finished with an empty result and the run stopped with "Solo.out/Gene/filtered not found". STAR now opens them with `gzip -cd`, and a run that reads 0 reads stops with a clear message.

## New in 0.1.17

- **No more crash when ticking samples**: ticking or unticking a sample, a data folder or a VDJ folder could make the app quit at once (most often with GEX and TCR/BCR FASTQ together). Fixed.

## New in 0.1.16

- **FastQC in the installed app**: tools now start with the settings `conda activate` would give them (Java home, a UTF-8 locale) and without the app's internal library paths, which could make FastQC fail at once (exit 2).
- **A FastQC problem no longer stops a run**: the run logs a warning and continues without the quality report.
- **Genome with only the sequence downloaded**: a run no longer stops with KeyError 'gtf'; it skips gene annotation and says so.

## New in 0.1.15

- **Faster start**: the plotting library and AnnData now load only when Plot studio or a run needs them, so the window opens noticeably sooner.

## New in 0.1.14

- **Single-cell FASTQ recognised correctly**: FASTQ files with a long Read 1 (150 bp) were taken for bulk RNA-seq. Single-cell is now recognised from 10x-style names (GEX, VDJ, TCR, BCR) or from the reads themselves (barcode + UMI followed by a poly-T or template-switch sequence).
- **TCR / BCR libraries named as VDJ** are marked as VDJ even when few of their reads match the human constant-region sequences (for example in xenografts).

## New in 0.1.13

- **Index table**: under the genome list, the aligner indexes of the chosen genome (or combined genome) are listed with what each is used for, whether it is built, and the time and memory it takes. Each row has **Build**, **Install + build** (when the tool is missing) or **Open folder**; the index your run uses is marked ▶. Only the indexes for your experiment are shown (single-cell or bulk). The genome table gets an **Indexes** column.
- **Index builds fixed**: STAR gets enough memory (and a lower-memory index on 16-48 GB computers), kb no longer stops on a leftover `tmp` folder, simpleaf is set up automatically, and a half-built index from a failed attempt is cleaned up.
- **Pipeline output (Cell Ranger, STARsolo, kb, alevin-fry, Parse, Space Ranger …)**: the reference genome is marked **optional** and can be skipped; index, threads / memory and other FASTQ-only options are hidden, and only the options for the detected output type are shown.

## New in 0.1.12

- **Genome table keeps its layout after downloads**: the Release, Status and button columns have fixed widths, every genome row stays visible, and downloaded genomes get an **Open folder** button.

## New in 0.1.11

- **Seurat v5 (R) shown correctly**: the tools list kept Seurat red with an Install button even when it was installed, because the app's background check never reported back to the window. It now turns green, and when Seurat really is missing the log says why.
- **Safer Install buttons**: installing a tool into the running environment keeps its Python version, so it can no longer remove the desktop app's packages.

## New in 0.1.10

- **Rat genome download fixed**: Ensembl replaced the rat assembly mRatBN7.2 with **GRCr8**, so the old download link gave "HTTP Error 404". The built-in rat reference is now GRCr8 (Ensembl 115).

- **Package report** on the Report & export page (Word or PDF, like R's `sessionInfo()`): operating system, Python and R versions, and every Python package, R package and command-line tool (STAR, kb, FastQC …) this run used, with versions, plus the run's methods and settings. A tick box lists everything ursoDATA can use instead. Also `ud packages <output folder>`.

## New in 0.1.9

- **Plot studio** (Tools): QC figures of a finished run (cells per sample, UMI / gene / % mt violins, QC scatter, UMIs per cell ranked, top genes, FastQC summary) with journal settings, saved as PNG / PDF / SVG at **600 DPI** by default. A sharp live preview.
- **Report & export** (Tools): PowerPoint and Word reports with a data summary, your figures with captions, and a Methods paragraph with checked references and a link to ursoDATA (.ris for EndNote / Zotero). The MultiQC report opens from a link.
- **Your data first**: pick a folder, or **drag folders or files** onto the window, and the experiment (single-cell / bulk / spatial, FASTQ or pipeline output) is set for you.
- **Parse Biosciences** split-pipe output (DGE_filtered) is read directly, with its cell metadata.
- **GEX vs TCR / BCR FASTQ** are told apart automatically; VDJ samples get a badge and are left out of the gene-expression run. BCR / TCR clonotypes from Cell Ranger VDJ output are added to each cell.
- **Chemistry "auto" really detects it** from the FASTQ (R1 length, poly-T vs 5' TSO, and which 10x barcode list the reads match). Also `ud chemistry <fastq folder>`.
- **Barcode whitelist** right under your samples, with a **Download** button for the matching list (saved in `~/.ursodata/whitelists`, checked after download). Also `ud whitelist`.
- **Threads and memory are set from your computer** (all cores but one, about 85% of memory).
- **Clearer reference page**: why an index is needed, how long it takes, and the right index tool picked for you. Choose the genome folder (for example an external drive).
- **Sample sheet**: + Row / − Row / + Column / − Column; "sex" is no longer a default column.
- Number boxes have their own up / down buttons and no longer change when you scroll past them. Files on OneDrive / iCloud that are not downloaded yet are reported instead of hanging.
- **Downloads resume** after a dropped connection instead of failing.

## New in 0.1.8

- **Transparent app icon:** the U-bear now sits in the Dock without a white tile.
- **Genome downloads work on university, hospital and company networks.** The app now trusts the same security certificates as your web browser, which fixes "CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain".

## New in 0.1.7

- **Download files are named by platform** (`linux-…`, `mac-…`, `windows-…`), so they sort together on this page.

## New in 0.1.6

- **Two more Linux downloads:** a **.deb** for Ubuntu, Debian, Mint and Pop!_OS (normal install with an app-menu icon and the `ursodata` command) and a **.tar.gz** folder that needs no installation.

## What's new since 0.1.1

- **About this step** box at the top of every step: what goes in → what the step does → what comes out, with *Why*, *What it does* and *What to check*.
- **New sidebar:** numbered steps with a status line under each, drag the thin line to make it wider, A / A / A text sizes, Light / Auto / Dark, **Packages in this machine** with Install buttons.
- **New U-bear look:** app icon, logo in the app and web UI, and a Mac installer window with an arrow to Applications.
- **Progress bar at the bottom** while a run or download is working; the run log is on the Run page.
