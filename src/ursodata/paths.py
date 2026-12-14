"""Where ursoDATA keeps its data (reference genomes, tools env, settings)."""
from __future__ import annotations
import os
from pathlib import Path


def data_home() -> Path:
    """~/.ursodata, or the older ~/.ursoobject if that is what exists (so installed genomes keep working). URSO_HOME overrides."""
    if os.environ.get("URSO_HOME"):
        return Path(os.environ["URSO_HOME"]).expanduser()
    new, old = Path.home() / ".ursodata", Path.home() / ".ursoobject"
    return old if old.exists() and not new.exists() else new
