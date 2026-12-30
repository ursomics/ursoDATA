"""Readers: every reader returns an AnnData with RAW counts in .X and optional layers
("spliced", "unspliced", "ambiguous") plus .var['gene_ids'] where available."""
from .common import read_table_dir  # noqa: F401
from .cellranger import read_cellranger, find_cellranger_matrix  # noqa: F401
from .spatial import read_spatial  # noqa: F401
from .starsolo import read_starsolo  # noqa: F401
from .kallisto import read_kb  # noqa: F401
from .alevin import read_alevin_fry  # noqa: F401
from .bulk import read_bulk  # noqa: F401
from .imaging import read_xenium, read_cosmx  # noqa: F401
from .atera import read_atera, is_atera  # noqa: F401
from .stereoseq import read_stereoseq, is_stereoseq  # noqa: F401
from .parse import read_parse, is_parse, scan_parse  # noqa: F401
from .vdj import read_vdj, attach_vdj, is_vdj_folder  # noqa: F401
