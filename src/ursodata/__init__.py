"""ursoDATA - build Seurat v5 (.rds) and AnnData (.h5ad) objects from FASTQ or pipeline output."""
__version__ = "0.1.0"


def __getattr__(name):   # anndata / pandas load only when build_objects is used (faster app start)
    if name == "build_objects":
        from .build import build_objects
        return build_objects
    raise AttributeError(name)
