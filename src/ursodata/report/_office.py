"""python-docx / python-pptx find their XML templates with  <module folder>/../templates/x.xml.
In the installed (PyInstaller) app the modules live inside the code archive, so folders such as
docx/parts/ do not exist on disk and that path fails ("No such file or directory: .../docx/parts/../templates/
default-footer.xml"). Point those modules at their package's templates folder instead, which is shipped."""
from __future__ import annotations
import importlib, os

_MODS = {"docx": ["docx.parts.settings", "docx.parts.hdrftr", "docx.parts.styles", "docx.parts.comments"],
         "pptx": ["pptx.oxml", "pptx.shapes.shapetree"]}


def fix_templates(pkg: str) -> None:
    try:
        root = os.path.dirname(importlib.import_module(pkg).__file__)
    except Exception:
        return
    tdir = os.path.join(root, "templates")
    if not os.path.isdir(tdir): return
    for name in _MODS.get(pkg, []):
        try: m = importlib.import_module(name)
        except Exception: continue
        here = os.path.dirname(getattr(m, "__file__", "") or "")
        if not os.path.isdir(os.path.join(here, "..", "templates")):   # only when the normal path is broken
            m.__file__ = os.path.join(tdir, os.path.basename(m.__file__ or "x.py"))
