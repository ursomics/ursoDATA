#!/usr/bin/env Rscript
# ursoDATA: build a Seurat v5 object (layer-based Assay5) from staged files.
# Usage: Rscript to_seurat.R <stage_dir> <out.rds>
suppressPackageStartupMessages({
  library(Matrix); library(jsonlite)
  if (!requireNamespace("Seurat", quietly = TRUE)) stop("R package 'Seurat' (>= 5.0) is required: install.packages('Seurat')")
  library(Seurat); library(SeuratObject)
})
args <- commandArgs(trailingOnly = TRUE)
stage <- args[1]; out <- args[2]
if (packageVersion("Seurat") < "5.0.0") stop("Seurat >= 5.0.0 required (found ", as.character(packageVersion("Seurat")), ")")
options(Seurat.object.assay.version = "v5")
mf <- fromJSON(file.path(stage, "manifest.json"), simplifyVector = TRUE)

rd <- function(f) as(readMM(file.path(stage, f)), "CsparseMatrix")
barcodes <- readLines(file.path(stage, "barcodes.tsv"))
feat <- read.delim(file.path(stage, "features.tsv"), header = FALSE, stringsAsFactors = FALSE)
gene_names <- make.unique(feat[[2]])
meta <- read.csv(file.path(stage, "meta.csv"), row.names = 1, check.names = FALSE, stringsAsFactors = FALSE)
meta <- meta[barcodes, , drop = FALSE]
# Seurat dislikes '_' in feature names: keep original but make a safe copy
safe <- gsub("_", "-", gene_names)

set_dn <- function(m) { m <- m[, seq_along(barcodes), drop = FALSE]; rownames(m) <- safe; colnames(m) <- barcodes; m }
counts <- set_dn(rd("counts.mtx"))
assay_name <- if (nzchar(mf$assay)) mf$assay else "RNA"
split_by <- mf$split_by

obj <- NULL
own <- isTRUE(mf$spatial_own)  # Visium HD: counts, positions and outlines come from the staged files
if (!own && length(mf$spatial) > 0 && !is.null(mf$spatial$samples) && nrow(as.data.frame(mf$spatial$samples)) > 0) {
  # ---- spatial: use Seurat's own loader so images/coordinates are native Seurat objects
  sp <- as.data.frame(mf$spatial$samples)
  objs <- lapply(seq_len(nrow(sp)), function(i) {
    s <- sp[i, ]
    o <- Load10X_Spatial(data.dir = s$outs, filename = "filtered_feature_bc_matrix.h5", slice = s$sample_id)
    o$sample_id <- s$sample_id
    o
  })
  names(objs) <- sp$sample_id
  obj <- if (length(objs) == 1) objs[[1]] else merge(objs[[1]], y = objs[-1], add.cell.ids = sp$sample_id, project = mf$project)
  assay_name <- DefaultAssay(obj)
  if (length(objs) > 1) {  # name the per-sample layers after the sample (counts.<sample>) instead of counts.1, counts.2
    obj <- JoinLayers(obj, assay = assay_name)
    obj[[assay_name]] <- split(obj[[assay_name]], f = obj$sample_id)
  }
  # attach metadata by cell name (cells absent from Seurat load are ignored)
  keep <- intersect(colnames(obj), rownames(meta))
  extra_cols <- setdiff(colnames(meta), colnames(obj@meta.data))
  if (length(extra_cols) > 0) obj <- AddMetaData(obj, meta[keep, extra_cols, drop = FALSE])
  if (!is.null(mf$layers) && length(mf$layers) > 0) message("note: spliced/unspliced layers are not added to spatial Seurat objects")
} else {
  obj <- CreateSeuratObject(counts = counts, meta.data = meta, assay = assay_name, project = mf$project, min.cells = 0, min.features = 0)
  # extra layers (same features/cells) -> nested layers inside the same Assay5
  for (ly in mf$layers) {
    m <- set_dn(rd(paste0("layer_", ly, ".mtx")))
    LayerData(obj[[assay_name]], layer = ly) <- m
  }
  # gene metadata (symbols/ids/biotype)
  vm <- read.csv(file.path(stage, "var_meta.csv"), row.names = 1, check.names = FALSE, stringsAsFactors = FALSE)
  rownames(vm) <- safe
  obj[[assay_name]] <- AddMetaData(obj[[assay_name]], vm[Features(obj[[assay_name]]), , drop = FALSE])
  # one layer set per sample: counts.<sample>, spliced.<sample>, ...
  if (nzchar(split_by) && split_by %in% colnames(obj@meta.data) && all(table(obj@meta.data[[split_by]]) >= 2)) {
    obj[[assay_name]] <- split(obj[[assay_name]], f = obj@meta.data[[split_by]], layers = c("counts", as.character(mf$layers)))
  }
  # extra assays (e.g. Antibody Capture)
  for (ea in mf$extra_assays) {
    df <- read.csv(file.path(stage, paste0("assay_", ea, ".csv")), row.names = 1, check.names = FALSE)
    if (ncol(df) < 2) {  # Seurat cannot build an assay from a single feature: keep as a metadata column
      colnames(df) <- paste0("ctrl_", gsub("[^A-Za-z0-9]", "_", ea))
      rownames(df) <- barcodes
      obj <- AddMetaData(obj, df)
    } else {
      m <- as(t(as.matrix(df)), "CsparseMatrix"); colnames(m) <- barcodes
      obj[[gsub("[^A-Za-z0-9]", "", ea)]] <- CreateAssay5Object(counts = m)
    }
  }
  # ATAC peaks of the same nuclei (Cell Ranger ARC): one assay, peaks named chr1-100-200 like in Signac
  if (isTRUE(mf$atac)) {
    pk <- read.csv(file.path(stage, "atac_peaks.csv"), row.names = 1, check.names = FALSE, stringsAsFactors = FALSE)
    m <- rd("atac.mtx"); rownames(m) <- gsub("_", "-", rownames(pk)); colnames(m) <- barcodes; rownames(pk) <- rownames(m)
    obj[["ATAC"]] <- CreateAssay5Object(counts = m)
    obj[["ATAC"]] <- AddMetaData(obj[["ATAC"]], pk[Features(obj[["ATAC"]]), , drop = FALSE])
    Misc(obj, slot = "atac_fragments") <- unlist(fromJSON(file.path(stage, "atac_fragments.json")))
  }
}
DefaultAssay(obj) <- assay_name

# ---- positions: one image per sample. Visium HD: tissue picture + bins or cell outlines. Xenium / CosMx: cell centers and outlines
if (isTRUE(mf$coords) && file.exists(file.path(stage, "coords.csv"))) {
  cd <- read.csv(file.path(stage, "coords.csv"), stringsAsFactors = FALSE)
  cd$sample <- as.character(cd$sample); cd$cell <- as.character(cd$cell); ol <- NULL
  if (file.exists(file.path(stage, "outlines.csv"))) { ol <- read.csv(file.path(stage, "outlines.csv"), colClasses = c("character", "numeric", "numeric")); ol <- split(ol, cd$sample[match(ol$cell, cd$cell)]) }
  outline <- function(sid, cells) {
    d <- ol[[sid]]
    if (is.null(d)) return(NULL)
    d <- d[d$cell %in% cells, c("x", "y", "cell")]
    if (nrow(d) == 0) NULL else CreateSegmentation(d)
  }
  sps <- if (own) as.data.frame(mf$spatial$samples) else NULL
  for (sid in unique(cd$sample)) {
    sub <- cd[cd$sample == sid & cd$cell %in% colnames(obj), c("x", "y", "cell")]
    if (nrow(sub) == 0) next
    if (own) {
      s <- sps[as.character(sps$sample_id) == sid, ][1, ]; sf <- fromJSON(s$scales); num <- function(k) if (is.null(sf[[k]])) numeric(0) else as.numeric(sf[[k]])
      cells <- s$hd_bin == "cells"
      cen <- if (cells) CreateCentroids(sub, nsides = Inf, radius = NULL, theta = 0) else CreateCentroids(sub, nsides = Inf, radius = num("spot_diameter_fullres"), theta = 0)
      b <- list(centroids = cen); seg <- if (cells) outline(sid, sub$cell) else NULL
      if (!is.null(seg)) b$segmentations <- seg
      obj[[sid]] <- new(Class = "VisiumV2", boundaries = b, assay = assay_name, key = Key(sid, quiet = TRUE), image = png::readPNG(s$image), coords_x_orientation = "horizontal",
                        scale.factors = scalefactors(spot = num("spot_diameter_fullres"), fiducial = num("fiducial_diameter_fullres"), hires = num("tissue_hires_scalef"), lowres = num("tissue_lowres_scalef")))
      next
    }
    key <- paste0(gsub("[^A-Za-z0-9]", "", sid), "_")
    nm <- gsub("[^A-Za-z0-9]", "", sid)
    parts <- list(centroids = CreateCentroids(sub)); seg <- outline(sid, sub$cell)
    if (!is.null(seg)) parts$segmentation <- seg
    fov <- CreateFOV(coords = parts, type = names(parts), assay = assay_name, key = key)
    obj[[nm]] <- fov
  }
}

if (isTRUE(mf$normalize)) {
  obj <- NormalizeData(obj, verbose = FALSE)
}
# embeddings computed in Python (optional)
for (e in mf$embeddings) {
  em <- as.matrix(read.csv(file.path(stage, paste0("emb_", e, ".csv")), row.names = 1, check.names = FALSE))
  em <- em[intersect(rownames(em), colnames(obj)), , drop = FALSE]
  rn <- e
  k <- paste0(gsub("[^A-Za-z0-9]", "", toupper(rn)), "_")
  colnames(em) <- paste0(k, seq_len(ncol(em)))
  obj[[rn]] <- CreateDimReducObject(embeddings = em, key = k, assay = assay_name)
}
Idents(obj) <- if (nzchar(split_by) && split_by %in% colnames(obj@meta.data)) split_by else Idents(obj)
message("Layers in ", assay_name, ": ", paste(Layers(obj[[assay_name]]), collapse = ", "))
saveRDS(obj, out)
message("Wrote ", out, " (", ncol(obj), " cells x ", nrow(obj), " features)")
