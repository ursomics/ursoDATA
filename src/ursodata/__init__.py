"""ursoDATA - build Seurat v5 (.rds) and AnnData (.h5ad) objects from FASTQ or pipeline output."""

def __getattr__(name):   # anndata / pandas load only when build_objects is used (faster app start)
    if name == "build_objects":
        from .build import build_objects
        return build_objects
    if name == "__version__":            # pyproject.toml is the one place the version is written
        from .updates import current_version
        return current_version()
    raise AttributeError(name)
