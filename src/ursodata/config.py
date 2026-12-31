"""Job description shared by CLI, web UI and desktop app (JSON/YAML serialisable)."""
from __future__ import annotations
import json
from dataclasses import dataclass, field, asdict, fields
from pathlib import Path

VDJ_STEP = "Assembling BCR and TCR"          # a step of the run


def genes_step(source):
    """The step after reading: gene annotation for FASTQ runs. Results of another program already have their genes, so it is named after what it adds."""
    return "Annotating" if source == "fastq" else "Genes and QC"
ZARR_STEP = "Writing .zarr (SpatialData)"

# chemistry -> (cb_len, umi_len, whitelist file name, kb tech, simpleaf chemistry)
CHEMISTRIES = {
    "SC3Pv2": (16, 10, "737K-august-2016.txt", "10XV2", "10xv2"),
    "SC3Pv3": (16, 12, "3M-february-2018.txt", "10XV3", "10xv3"),
    "SC3Pv4": (16, 12, "3M-3pgex-may-2023.txt", "10XV3", "10xv3"),
    "SC5P-R2": (16, 10, "737K-august-2016.txt", "10XV2", "10xv2"),
    "SC5P-PE": (16, 10, "737K-august-2016.txt", "10XV2", "10xv2"),
    "SC5P-PE-v3": (16, 12, "3M-5pgex-jan-2023.txt", "10XV3", "10xv3"),
}
CHEM_ALIASES = {"10xv2": "SC3Pv2", "10xv3": "SC3Pv3", "10xv4": "SC3Pv4", "5prime": "SC5P-PE", "auto": "SC3Pv3"}


def norm_chem(c: str) -> str:
    c = (c or "SC3Pv3").strip()
    return CHEM_ALIASES.get(c.lower(), c) if c.lower() in CHEM_ALIASES else c


def hd_list(v) -> list:
    """The Visium HD choice as a list: 0 -> [], "cells,8" -> ["cells", "8"]."""
    return list(dict.fromkeys(x for x in str(v or "").replace(" ", "").split(",") if x not in ("", "0")))


def hd_label(x) -> str: return "Cells" if x == "cells" else f"{x} µm bins"


@dataclass
class Job:
    name: str = "project"
    file_name: str = ""                  # output file base name (<file_name>.rds / .h5ad); empty = project name
    outdir: str = "ursodata_out"
    assay: str = "singlecell"            # singlecell | spatial | bulk
    source: str = "cellranger"           # cellranger | starsolo | kallisto | alevin | spaceranger | counts | fastq
    backend: str = "starsolo"            # FASTQ aligner: starsolo|kallisto|alevin | star|hisat2|salmon|kallisto
    samples: list = field(default_factory=list)   # list of dict rows (metadata sheet)
    # reference
    reference: str = "human"             # name in reference store; "auto" = from the gene IDs (results of another program)
    gtf: str = ""                        # optional override annotation (GTF) for gene annotation
    fasta: str = ""                      # optional custom FASTA (with gtf) -> registered as custom reference
    # run
    threads: int = field(default_factory=lambda: __import__('ursodata.sysinfo', fromlist=['x']).default_threads())   # all cores but one
    mem_gb: int = field(default_factory=lambda: __import__('ursodata.sysinfo', fromlist=['x']).default_mem_gb())     # ~85% of this computer's memory
    dry_run: bool = False
    fastqc: bool = True
    # processed-input options
    matrix: str = "filtered"             # filtered | raw
    hd_bin: int | str = 0                # Visium HD: 0 = automatic (8 µm), a bin size in µm, or "cells"; several with commas ("cells,8,16") = one set of files for each
    # backend options
    include_unspliced: bool = True       # velocity layers (spliced/unspliced/ambiguous)
    kb_workflow: str = "nac"             # standard | nac | lamanno
    kb_filter: bool = True               # bustools cell filtering
    alevin_resolution: str = "cr-like"   # cr-like | cr-like-em | parsimony | trivial
    alevin_cells: str = "unfiltered-pl"  # unfiltered-pl | knee | expect-cells | forced-cells
    expect_cells: int = 0
    whitelist_dir: str = ""
    star_bam: bool = False
    # cr_include_introns / cr_create_bam: removed (Cell Ranger / Space Ranger are not run by this package)
    bulk_strand: str = "unstranded"
    # outputs
    formats: list = field(default_factory=lambda: ["h5ad", "rds"])      # and "zarr" (SpatialData) for spatial data
    split_layers: bool = True            # Seurat v5: one counts.<sample> layer per sample (nested layers)
    normalize: bool = True               # add Seurat 'data' layers (NormalizeData)
    save_figures: bool = True            # desktop app: save the standard figures when the run is done
    rscript: str = "Rscript"
    # annotation
    annotate_genes: bool = True
    gene_names: str = "symbol"           # row names in the objects: symbol | ensembl | any GTF gene attribute (entrez_id, ...)
    celltype_reference: str = ""         # labelled .h5ad reference for cell-type annotation
    celltype_label_key: str = "cell_type"
    celltype_markers: str = ""           # JSON {cell_type: [genes]}
    cell_metadata: str = ""              # optional per-cell CSV/TSV merged by barcode

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Job":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})

    def save(self, path):
        Path(path).write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path):
        p = Path(path)
        txt = p.read_text()
        if p.suffix in (".yml", ".yaml"):
            import yaml
            return cls.from_dict(yaml.safe_load(txt))
        return cls.from_dict(json.loads(txt))
