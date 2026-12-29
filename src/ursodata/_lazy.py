"""Packages that load at their first use, so the app window opens without waiting for them."""
from __future__ import annotations
import importlib


class Lazy:
    """Stands for a package: pd = Lazy("pandas") loads pandas at the first pd.something."""
    def __init__(self, name): self.__dict__["_name"] = name

    def __getattr__(self, k):
        m = importlib.import_module(self._name); self.__dict__.update(m.__dict__); return getattr(m, k)


def preload(names=("pandas", "anndata", "matplotlib.pyplot", "ursodata.build", "ursodata.report.plots")):
    """Load the slow packages after the window is open, one by one; what fails here is reported where it is used."""
    for n in names:
        try: importlib.import_module(n)
        except Exception: pass
