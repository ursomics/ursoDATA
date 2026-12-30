"""ursoDATA desktop app (Tkinter), VS Code Dark Modern look: activity bar, project side bar, editor tabs, bottom panel, status bar.

Run:  ud desktop   (or  ursodata-desktop,  python -m ursodata.desktop.app)
Zoom: Ctrl/Cmd + / - / 0.  Side bar: Ctrl/Cmd+B.  Bottom panel: Ctrl/Cmd+J.  Command palette: Ctrl/Cmd+Shift+P.
"""
from __future__ import annotations
import os, shutil, subprocess, sys, threading, time
from pathlib import Path
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog

import pandas as pd

from .. import metadata as M, references as R, jobs as J
from ..config import Job
from ..tools import detect_tools, TOOLS, r_has_seurat

MAC, WIN = sys.platform == "darwin", sys.platform.startswith("win")
# VS Code "Dark Modern" palette
C = dict(bg="#1f1f1f", side="#181818", act="#181818", border="#2b2b2b", fg="#cccccc", bright="#e7e7e7", dim="#9d9d9d",
         accent="#0078d4", accent_h="#026ec1", tab="#181818", input="#313131", input_b="#3c3c3c", sel="#04395e", hover="#2a2d2e",
         btn="#313131", btn_h="#3c3c3c", err="#f85149", warn="#cca700", ok="#89d185", status="#0078d4", link="#4daafc")
BADGE = {"FASTQ": ("#89d185", "#1d3320"), "H5": ("#e2a36b", "#3b2a1a"), "H5AD": ("#e2a36b", "#3b2a1a"), "MTX": ("#4fc1ff", "#13304a"),
         "Visium": ("#4ec9b0", "#123a33"), "Visium HD": ("#4ec9b0", "#123a33"), "Xenium": ("#4ec9b0", "#123a33"), "Atera": ("#4ec9b0", "#123a33"), "CosMx": ("#4ec9b0", "#123a33"), "Stereo-seq": ("#4ec9b0", "#123a33"),
         "BCR": ("#4fc1ff", "#13304a"), "TCR": ("#d7a2d6", "#3a2440")}
UI = "SF Pro Text" if MAC else "Segoe UI" if WIN else "DejaVu Sans"
MONO = "Menlo" if MAC else "Consolas" if WIN else "DejaVu Sans Mono"
BASE = int(os.environ.get("URSO_FONT_SIZE", 14 if MAC else 11))

BACKENDS = {
    "singlecell": [("starsolo", "STARsolo"), ("kallisto", "Kallisto | bustools"), ("alevin", "Alevin-fry (simpleaf)")],
    "spatial": [],
    "bulk": [("star", "STAR (GeneCounts)"), ("hisat2", "HISAT2 + featureCounts"), ("salmon", "Salmon"), ("kallisto", "Kallisto")],
}
SOURCES = {
    "singlecell": [("cellranger", "Cell Ranger output"), ("starsolo", "STARsolo (Solo.out)"), ("kallisto", "Kallisto | bustools (kb count)"), ("alevin", "Alevin-fry / simpleaf (af_quant)")],
    "spatial": [("spaceranger", "Space Ranger output (Visium / Visium HD)"), ("xenium", "10x Xenium bundle"), ("atera", "10x Atera output"), ("cosmx", "CosMx flat files"), ("stereoseq", "Stereo-seq (SAW output)")],
    "bulk": [("counts", "Counts table (genes x samples)"), ("star", "STAR ReadsPerGene.out.tab"), ("salmon", "Salmon quant.sf"), ("kallisto", "Kallisto abundance.tsv")],
}
SRC_HINT = {
    "cellranger": "the Cell Ranger run folder, its outs/ folder, the filtered_feature_bc_matrix/ folder, or filtered_feature_bc_matrix.h5. Any of these works; the filtered matrix is used.",
    "starsolo": "the STARsolo output folder that contains Solo.out/.", "kallisto": "the kb count output folder (with counts_filtered/).",
    "alevin": "the simpleaf / alevin-fry output folder (with af_quant/).", "spaceranger": "the Space Ranger run folder or its outs/ folder.",
    "xenium": "the Xenium output bundle folder.", "atera": "the Atera output folder.", "cosmx": "the CosMx flat-file folder (exprMat + metadata files).", "stereoseq": "the SAW output folder, or one .gef or .gem.gz file.",
    "counts": "the folder with the counts table.", "star": "the folder with ReadsPerGene.out.tab files.", "salmon": "the folder with one quant.sf per sample.",
}
STEPS = [("data", "📂", "Data", "Data & outputs", "What are you starting from, and what do you want out?"),
         ("refs", "🧬", "Reference", "Reference genome", "Pick the genome used for alignment and gene annotation."),
         ("samples", "📋", "Samples", "Sample info", "One row per sample. Add condition, batch and other details; everything here is attached to every cell."),
         ("options", "🎛", "Options", "Options", "Spliced/unspliced layers, annotation and resources."),
         ("run", "▶", "Run", "Review & run", "Check the summary, preview the commands, then run.")]


def _clean(v):
    return "" if v is None or (isinstance(v, float) and v != v) else v


def skey(r):
    return (str(r.get("path") or r.get("fastq_dir") or r.get("fastq_1") or ""), str(r.get("fastq_prefix") or ""))


# ---------------------------------------------------------------------------------------------- styling helpers
class Fonts:
    def __init__(self, root):
        self.base = BASE
        mk = lambda **k: tkfont.Font(root=root, **k)
        self.f = mk(family=UI, size=BASE); self.b = mk(family=UI, size=BASE, weight="bold"); self.s = mk(family=UI, size=BASE - 2)
        self.sb = mk(family=UI, size=BASE - 3, weight="bold"); self.h = mk(family=UI, size=BASE + 9, weight="bold")
        self.h2 = mk(family=UI, size=BASE + 3, weight="bold"); self.icon = mk(family=UI, size=BASE + 8); self.big = mk(family=UI, size=BASE + 1, weight="bold")
        self.m = mk(family=MONO, size=BASE - 1)
        for n in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try: tkfont.nametofont(n).configure(family=UI, size=BASE)
            except tk.TclError: pass

    def zoom(self, d):
        self.base = BASE if d == 0 else max(9, min(26, self.base + d)); b = self.base
        for f, s in ((self.f, b), (self.b, b), (self.s, b - 2), (self.sb, b - 3), (self.h, b + 9), (self.h2, b + 3), (self.icon, b + 8), (self.big, b + 1), (self.m, b - 1)):
            f.configure(size=s)
        for n in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try: tkfont.nametofont(n).configure(size=b)
            except tk.TclError: pass


def style_dark(root, F):
    s = ttk.Style(root)
    try: s.theme_use("clam")
    except tk.TclError: pass
    rh = F.f.metrics("linespace") + 12
    s.configure(".", background=C["bg"], foreground=C["fg"], fieldbackground=C["input"], bordercolor=C["input_b"], lightcolor=C["input"], darkcolor=C["input"],
                troughcolor=C["bg"], focuscolor=C["accent"], font=F.f, selectbackground=C["sel"], selectforeground="white")
    s.configure("TFrame", background=C["bg"]); s.configure("Side.TFrame", background=C["side"])
    s.configure("TLabel", background=C["bg"], foreground=C["fg"], font=F.f)
    for w in ("TCheckbutton", "TRadiobutton"):
        s.configure(w, background=C["bg"], foreground=C["fg"], font=F.f, indicatorbackground=C["input"], indicatorforeground="white",
                    upperbordercolor=C["input_b"], lowerbordercolor=C["input_b"], indicatorsize=F.f.metrics("ascent"), padding=(2, 3))
        s.map(w, background=[("active", C["bg"])], indicatorbackground=[("selected", C["accent"]), ("active", C["btn_h"])], foreground=[("disabled", C["dim"])])
    s.configure("TEntry", fieldbackground=C["input"], foreground=C["bright"], insertcolor=C["bright"], padding=(8, 6), bordercolor=C["input_b"])
    s.map("TEntry", bordercolor=[("focus", C["accent"])], lightcolor=[("focus", C["accent"])])
    s.configure("TCombobox", fieldbackground=C["input"], background=C["input"], foreground=C["bright"], arrowcolor=C["fg"], padding=(8, 5), bordercolor=C["input_b"])
    s.map("TCombobox", fieldbackground=[("readonly", C["input"])], foreground=[("readonly", C["bright"])], selectbackground=[("readonly", C["input"])],
          bordercolor=[("focus", C["accent"])], background=[("active", C["btn_h"])])
    s.configure("TSpinbox", fieldbackground=C["input"], foreground=C["bright"], arrowcolor=C["fg"], padding=(8, 5), background=C["input"])
    s.configure("TNotebook", background=C["side"], borderwidth=0, tabmargins=0)
    s.configure("TNotebook.Tab", background=C["side"], foreground=C["dim"], padding=(16, 7), borderwidth=0, font=F.s)
    s.map("TNotebook.Tab", background=[("selected", C["side"])], foreground=[("selected", C["bright"])], expand=[("selected", 0)])
    s.configure("Treeview", background=C["bg"], fieldbackground=C["bg"], foreground=C["fg"], rowheight=rh, borderwidth=0, font=F.f)
    s.configure("Treeview.Heading", background=C["side"], foreground=C["dim"], relief="flat", font=F.sb, padding=(8, 6))
    s.map("Treeview.Heading", background=[("active", C["hover"])])
    s.map("Treeview", background=[("selected", C["sel"])], foreground=[("selected", "white")])
    for o in ("Vertical", "Horizontal"):
        s.configure(f"{o}.TScrollbar", background="#424242", troughcolor=C["bg"], arrowcolor=C["dim"], bordercolor=C["bg"], gripcount=0, relief="flat", arrowsize=12)
        s.map(f"{o}.TScrollbar", background=[("active", "#4f4f4f")])
    s.configure("TPanedwindow", background=C["border"]); s.configure("Sash", sashthickness=4, background=C["border"])
    root.option_add("*TCombobox*Listbox.background", C["input"]); root.option_add("*TCombobox*Listbox.foreground", C["bright"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["accent"]); root.option_add("*TCombobox*Listbox.font", F.f)
    return s


class Btn(tk.Label):
    """Flat VS Code-style button (a Label, so colours work on macOS too)."""
    def __init__(self, master, text, command=None, kind="secondary", small=False, F=None, **kw):
        self.kind = kind; self.cmd = command; self.enabled = True
        bg, fg = self._cols()
        super().__init__(master, text=text, bg=bg, fg=fg, cursor="hand2", padx=10 if small else 14, pady=3 if small else 6,
                         font=(F.s if small else F.f) if F else None, **kw)
        self.bind("<Enter>", lambda e: self.enabled and self.configure(bg=self._cols(True)[0]))
        self.bind("<Leave>", lambda e: self.configure(bg=self._cols()[0]))
        self.bind("<Button-1>", lambda e: self.enabled and self.cmd and self.cmd())

    def _cols(self, hover=False):
        if not getattr(self, "enabled", True): return (C["btn"], "#6b6b6b")
        if self.kind == "primary": return (C["accent_h"] if hover else C["accent"], "white")
        if self.kind == "ghost": return (C["hover"] if hover else self.master.cget("bg"), C["fg"])
        return (C["btn_h"] if hover else C["btn"], C["bright"])

    def set_enabled(self, on):
        self.enabled = bool(on); bg, fg = self._cols(); self.configure(bg=bg, fg=fg, cursor="hand2" if on else "arrow")


def badge(parent, text, F, bg=None):
    fg, b = BADGE.get(text, (C["dim"], "#2d2d2d"))
    return tk.Label(parent, text=text, fg=fg, bg=b, font=F.sb, padx=6, pady=1, width=6)


class Scrolled(tk.Frame):
    """Vertically scrolling container; .body is where content goes."""
    def __init__(self, master, bg):
        super().__init__(master, bg=bg)
        self.cv = tk.Canvas(self, bg=bg, highlightthickness=0, borderwidth=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.body = tk.Frame(self.cv, bg=bg)
        self.body.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        win = self.cv.create_window((0, 0), window=self.body, anchor="nw")
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(win, width=e.width))
        self.cv.configure(yscrollcommand=sb.set); self.cv.pack(side="left", fill="both", expand=True); sb.pack(side="right", fill="y")
        self.bind("<Enter>", lambda e: self._wheel(True)); self.bind("<Leave>", lambda e: self._wheel(False))

    def _wheel(self, on):
        if on:
            self.bind_all("<MouseWheel>", lambda e: self.cv.yview_scroll(int(-e.delta if MAC else -e.delta / 120), "units"))
            self.bind_all("<Button-4>", lambda e: self.cv.yview_scroll(-3, "units")); self.bind_all("<Button-5>", lambda e: self.cv.yview_scroll(3, "units"))
        else:
            for k in ("<MouseWheel>", "<Button-4>", "<Button-5>"): self.unbind_all(k)


# ---------------------------------------------------------------------------------------------- sheet
class Sheet(ttk.Frame):
    """Excel-like grid: click a cell, type or F2/double-click to edit; Ctrl+V pastes from Excel; Ctrl+D fills down;
    Enter moves down; right-click for row/column actions; dropdown cells for controlled-vocabulary columns."""

    def __init__(self, master, F, on_change=None):
        super().__init__(master)
        self.F = F; self.cols, self.rows, self.spec = [], [], {}
        self.on_change = on_change
        self.tree = ttk.Treeview(self, show="tree headings", selectmode="browse")
        self.tree.column("#0", width=48, stretch=False, anchor="center")
        ys = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview); xs = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew"); ys.grid(row=0, column=1, sticky="ns"); xs.grid(row=1, column=0, sticky="ew")
        self.grid_rowconfigure(0, weight=1); self.grid_columnconfigure(0, weight=1)
        self.cur = (0, 0); self.editor = None; self.err_rows, self.warn_rows = set(), set()
        self.hl = [tk.Frame(self.tree, bg=C["accent"], bd=0) for _ in range(4)]
        self.tree.tag_configure("err", background="#4b1818"); self.tree.tag_configure("warn", background="#3d3200")
        self.tree.tag_configure("odd", background="#232323")
        self.tree.bind("<Button-1>", self._click); self.tree.bind("<Double-1>", lambda e: self.edit())
        self.tree.bind("<Key>", self._key); self.tree.bind("<Return>", lambda e: self._enter()); self.tree.bind("<F2>", lambda e: self.edit())
        for mod in ("Control", "Command"):
            self.tree.bind(f"<{mod}-v>", lambda e: self.paste()); self.tree.bind(f"<{mod}-d>", lambda e: self.fill_down()); self.tree.bind(f"<{mod}-c>", lambda e: self.copy())
        self.tree.bind("<Delete>", lambda e: self.set_cell(*self.cur, "")); self.tree.bind("<BackSpace>", lambda e: self.set_cell(*self.cur, ""))
        for k, d in (("Up", (-1, 0)), ("Down", (1, 0)), ("Left", (0, -1)), ("Right", (0, 1))):
            self.tree.bind(f"<{k}>", lambda e, d=d: (self.move(*d), "break")[1])
        self.tree.bind("<Tab>", lambda e: (self.move(0, 1), "break")[1])
        self.tree.bind("<Button-3>", self._menu); self.tree.bind("<Button-2>", self._menu); self.tree.bind("<Control-Button-1>", self._menu)
        self.tree.bind("<Configure>", lambda e: self._place())
        self.menu = tk.Menu(self, tearoff=0, bg=C["side"], fg=C["fg"], activebackground=C["accent"], activeforeground="white", font=F.f)

    def set_data(self, cols, rows, spec=None):
        self._cancel()
        self.cols, self.rows = list(cols), [dict(r) for r in rows]; self.spec = spec or self.spec
        self.tree["columns"] = [str(i) for i in range(len(self.cols))]
        cw = self.F.f.measure("0")
        for i, c in enumerate(self.cols):
            req = "  *" if self.spec.get(c, {}).get("required") else ""
            self.tree.heading(str(i), text=c.upper() + req, anchor="w"); self.tree.column(str(i), width=max(13 * cw, min(32 * cw, cw * len(c) + 8 * cw)), stretch=False)
        self.cur = (min(self.cur[0], max(len(self.rows) - 1, 0)), min(self.cur[1], max(len(self.cols) - 1, 0)))
        self.refresh()

    def get_rows(self):
        self._commit(); return [dict(r) for r in self.rows]

    def _tags(self, i):
        return ("err",) if i in self.err_rows else ("warn",) if i in self.warn_rows else ("odd",) if i % 2 else ()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rows):
            self.tree.insert("", "end", iid=str(i), text=str(i + 1), values=[_clean(r.get(c, "")) for c in self.cols], tags=self._tags(i))
        self._place()

    def mark(self, issues):
        self.err_rows = {x["row"] for x in issues if x["row"] is not None and x["level"] == "error"}
        self.warn_rows = {x["row"] for x in issues if x["row"] is not None and x["level"] != "error"} - self.err_rows
        for i in range(len(self.rows)):
            if self.tree.exists(str(i)): self.tree.item(str(i), tags=self._tags(i))

    def _changed(self):
        if self.on_change: self.on_change()

    def set_cell(self, i, j, v, refresh=True):
        if 0 <= i < len(self.rows) and 0 <= j < len(self.cols):
            self.rows[i][self.cols[j]] = v; self.tree.set(str(i), str(j), v); self._changed()

    def _cell_at(self, e):
        row = self.tree.identify_row(e.y); col = self.tree.identify_column(e.x)
        if not row: return None
        j = int(col[1:]) - 1
        return (int(row), j) if j >= 0 else (int(row), 0)

    def _click(self, e):
        self._commit(); c = self._cell_at(e)
        if c: self.cur = c; self.tree.selection_set(str(c[0])); self._place()
        self.tree.focus_set(); return "break"

    def move(self, di, dj):
        self._commit()
        if not self.rows: return
        i = max(0, min(len(self.rows) - 1, self.cur[0] + di)); j = max(0, min(len(self.cols) - 1, self.cur[1] + dj))
        self.cur = (i, j); self.tree.selection_set(str(i)); self.tree.see(str(i)); self._place()

    def _enter(self):
        if self.editor: self._commit(); self.move(1, 0)
        else: self.edit()
        return "break"

    def _key(self, e):
        if e.char and e.char.isprintable() and not (e.state & 0x4) and not (e.state & 0x8) and e.keysym not in ("Return", "Tab") and not self.editor and len(e.char) == 1:
            self.edit(initial=e.char)

    def _place(self):
        for h in self.hl: h.place_forget()
        if not self.rows or not self.cols: return
        bb = self.tree.bbox(str(self.cur[0]), str(self.cur[1]))
        if bb:
            x, y, w, h = bb; t = 2
            for f, (fx, fy, fw, fh) in zip(self.hl, ((x, y, w, t), (x, y + h - t, w, t), (x, y, t, h), (x + w - t, y, t, h))):
                f.place(x=fx, y=fy, width=fw, height=fh); f.lift()

    def edit(self, initial=None):
        if not self.rows or not self.cols or self.editor: return
        i, j = self.cur; bb = self.tree.bbox(str(i), str(j))
        if not bb: self.tree.see(str(i)); self.update_idletasks(); bb = self.tree.bbox(str(i), str(j))
        if not bb: return
        name = self.cols[j]; ch = self.spec.get(name, {}).get("choices"); cur = _clean(self.rows[i].get(name, ""))
        if ch:
            w = ttk.Combobox(self.tree, values=ch, state="normal", font=self.F.f); w.set(cur if initial is None else initial)
            w.bind("<<ComboboxSelected>>", lambda e: self._commit())
        else:
            w = tk.Entry(self.tree, bg=C["input"], fg=C["bright"], insertbackground=C["bright"], relief="flat", highlightthickness=2,
                         highlightbackground=C["accent"], highlightcolor=C["accent"], font=self.F.f)
            w.insert(0, cur if initial is None else initial)
        w.place(x=bb[0], y=bb[1], width=bb[2], height=bb[3]); w.focus_set()
        if hasattr(w, "icursor"): w.icursor("end")
        w.bind("<Return>", lambda e: (self._commit(), self.move(1, 0), "break")[2]); w.bind("<Escape>", lambda e: self._cancel())
        w.bind("<Tab>", lambda e: (self._commit(), self.move(0, 1), "break")[2])
        self.editor = (w, i, j)

    def _commit(self):
        if not self.editor: return
        w, i, j = self.editor; v = w.get(); self.editor = None; w.destroy()
        self.set_cell(i, j, v); self.tree.focus_set()

    def _cancel(self):
        if self.editor: self.editor[0].destroy(); self.editor = None; self.tree.focus_set()

    def paste(self):
        try: txt = self.clipboard_get()
        except tk.TclError: return "break"
        self._commit()
        data = [l.split("\t") for l in txt.replace("\r", "").rstrip("\n").split("\n")]
        i0, j0 = self.cur
        for di, line in enumerate(data):
            while i0 + di >= len(self.rows): self.add_row(refresh=False)
            for dj, v in enumerate(line):
                if j0 + dj < len(self.cols): self.rows[i0 + di][self.cols[j0 + dj]] = v.strip()
        self.refresh(); self._changed(); return "break"

    def copy(self):
        i, j = self.cur
        if self.rows: self.clipboard_clear(); self.clipboard_append(_clean(self.rows[i].get(self.cols[j], "")))
        return "break"

    def fill_down(self):
        i, j = self.cur
        if i > 0: self.set_cell(i, j, self.rows[i - 1].get(self.cols[j], ""))
        self.move(1, 0); return "break"

    def fill_column(self):
        j = self.cur[1]
        if self.rows:
            v = self.rows[self.cur[0]].get(self.cols[j], "")
            for i in range(len(self.rows)): self.rows[i][self.cols[j]] = v
            self.refresh(); self._changed()

    def add_row(self, refresh=True):
        r = {c: self.spec.get(c, {}).get("default", "") for c in self.cols}
        if "sample_id" in r: r["sample_id"] = f"sample{len(self.rows) + 1}"
        self.rows.append(r)
        if refresh: self.refresh(); self._changed()

    def delete_row(self):
        if self.rows: self._commit(); self.rows.pop(self.cur[0]); self.cur = (max(0, self.cur[0] - 1), self.cur[1]); self.refresh(); self._changed()

    def add_col(self, name):
        if name and name not in self.cols:
            self.cols.append(name)
            for r in self.rows: r[name] = ""
            self.set_data(self.cols, self.rows); self._changed()

    def delete_col(self):
        if self.cols:
            n = self.cols[self.cur[1]]
            if self.spec.get(n, {}).get("required") and not messagebox.askyesno("Delete column", f"'{n}' is required. Delete anyway?"): return
            self.cols.remove(n)
            for r in self.rows: r.pop(n, None)
            self.set_data(self.cols, self.rows); self._changed()

    def rename_col(self):
        n = self.cols[self.cur[1]]; new = simpledialog.askstring("Rename column", "New name", initialvalue=n, parent=self)
        if new and new not in self.cols:
            for r in self.rows: r[new] = r.pop(n, "")
            self.cols[self.cur[1]] = new; self.set_data(self.cols, self.rows); self._changed()

    def _menu(self, e):
        c = self._cell_at(e)
        if c: self.cur = c; self.tree.selection_set(str(c[0])); self._place()
        m = self.menu; m.delete(0, "end")
        for lbl, f in (("Edit cell", self.edit), ("Fill down (Ctrl+D)", self.fill_down), ("Fill whole column with this value", self.fill_column), (None, None),
                       ("Insert row", self.add_row), ("Delete row", self.delete_row), (None, None),
                       ("Add column…", lambda: self.add_col(simpledialog.askstring("New column", "Column name (e.g. donor, age, treatment)", parent=self))),
                       ("Rename column…", self.rename_col), ("Delete column", self.delete_col)):
            m.add_separator() if lbl is None else m.add_command(label=lbl, command=f)
        m.tk_popup(e.x_root, e.y_root)


class FormRow:
    """label | widget | hint on one grid row; .show(on) hides it without losing its place."""
    def __init__(self, grid, r, label, widget_fn, hint, F):
        self.items = [tk.Label(grid, text=label, bg=C["bg"], fg=C["fg"], font=F.f, anchor="w")]
        self.w = widget_fn(grid); self.items.append(self.w)
        if hint: self.items.append(tk.Label(grid, text=hint, bg=C["bg"], fg=C["dim"], font=F.s, anchor="w"))
        self.items[0].grid(row=r, column=0, sticky="w", padx=(0, 16), pady=5); self.w.grid(row=r, column=1, sticky="ew", pady=5)
        if hint: self.items[2].grid(row=r, column=2, sticky="w", padx=(12, 0))

    def show(self, on):
        for w in self.items: w.grid() if on else w.grid_remove()


# ---------------------------------------------------------------------------------------------- app
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ursoDATA"); self.configure(bg=C["bg"])
        self.F = Fonts(self); style_dark(self, self.F)
        w, h = min(1500, self.winfo_screenwidth() - 80), min(980, self.winfo_screenheight() - 80)
        self.geometry(f"{w}x{h}"); self.minsize(1080, 700)
        self._icon()
        self.v = {}; self.kind = "singlecell_fastq"; self.job_rec = None; self._val_after = None; self.cur_view = "data"
        self.tools = detect_tools(); self.seurat = False; self.issues = []
        self.folders, self.scanned, self.src_of, self.type_of, self.vdj = [], [], {}, {}, []
        self.pick, self.mix_busy = [], False
        self._build_menu(); self._build_layout(); self._build_views()
        self.refresh_mode(); self.load_template(); self.refresh_refs(first=True); self.show("data")
        self.after(200, lambda: self.pw.sashpos(0, int(self.pw.winfo_height() * 0.78)))
        threading.Thread(target=lambda: setattr(self, "seurat", r_has_seurat()), daemon=True).start()
        self.after(1500, self.update_status)
        for mod in ("Control", "Command"):
            self.bind_all(f"<{mod}-Shift-P>", lambda e: self.palette()); self.bind_all(f"<{mod}-Shift-p>", lambda e: self.palette())
            self.bind_all(f"<{mod}-j>", lambda e: self.toggle_panel()); self.bind_all(f"<{mod}-b>", lambda e: self.toggle_side())
            self.bind_all(f"<{mod}-Return>", lambda e: self.run_job())
            for k, d in (("plus", 1), ("equal", 1), ("minus", -1), ("0", 0)): self.bind_all(f"<{mod}-{k}>", lambda e, d=d: self.zoom(d))
            for i, s in enumerate(STEPS): self.bind_all(f"<{mod}-Key-{i + 1}>", lambda e, k=s[0]: self.show(k))

    def _icon(self):
        p = Path(__file__).resolve().parents[1] / "web" / "static" / "logo.png"
        try:
            self._logo = tk.PhotoImage(file=str(p)); self.iconphoto(True, self._logo)
            f = max(1, self._logo.width() // 22); self._logo_s = self._logo.subsample(f, f)
        except Exception:
            self._logo = self._logo_s = None

    # ------------------------------------------------------------------ layout
    def var(self, name, default):
        v = tk.BooleanVar(value=default) if isinstance(default, bool) else tk.IntVar(value=default) if isinstance(default, int) else tk.StringVar(value=default)
        self.v[name] = v; return v

    def _build_menu(self):
        mk = lambda: tk.Menu(mb, tearoff=0, bg=C["side"], fg=C["fg"], activebackground=C["accent"], activeforeground="white")
        mb = tk.Menu(self, bg=C["side"], fg=C["fg"], activebackground=C["accent"], activeforeground="white", borderwidth=0)
        f = mk(); mb.add_cascade(label="File", menu=f)
        f.add_command(label="Open job file…", command=self.open_job); f.add_command(label="Save job file…", command=self.save_job); f.add_separator()
        f.add_command(label="Choose data folder…", command=lambda: self.choose_data(False)); f.add_command(label="Import sample sheet (CSV/TSV/Excel)…", command=self.import_sheet)
        for e in ("csv", "tsv", "xlsx"): f.add_command(label=f"Export sample sheet as {e.upper()}…", command=lambda e=e: self.export_sheet(e))
        f.add_separator(); f.add_command(label="Quit", command=self.destroy)
        r = mk(); mb.add_cascade(label="Run", menu=r)
        r.add_command(label="Preview commands (dry run)", command=lambda: self.run_job(True)); r.add_command(label="Run  (Ctrl/Cmd+Enter)", command=self.run_job)
        v = mk(); mb.add_cascade(label="View", menu=v)
        for i, s in enumerate(STEPS): v.add_command(label=f"{s[3]}  (Ctrl/Cmd+{i + 1})", command=lambda k=s[0]: self.show(k))
        v.add_separator()
        v.add_command(label="Toggle side bar  (Ctrl/Cmd+B)", command=self.toggle_side); v.add_command(label="Toggle bottom panel  (Ctrl/Cmd+J)", command=self.toggle_panel)
        v.add_command(label="Command palette  (Ctrl/Cmd+Shift+P)", command=self.palette); v.add_separator()
        v.add_command(label="Zoom in  (Ctrl/Cmd +)", command=lambda: self.zoom(1)); v.add_command(label="Zoom out  (Ctrl/Cmd −)", command=lambda: self.zoom(-1))
        v.add_command(label="Reset zoom  (Ctrl/Cmd 0)", command=lambda: self.zoom(0))
        h = mk(); mb.add_cascade(label="Help", menu=h)
        h.add_command(label="Tools & install…", command=self.show_tools); self.config(menu=mb)

    def zoom(self, d):
        self.F.zoom(d); style_dark(self, self.F); self.sheet.set_data(self.sheet.cols, self.sheet.rows)

    def _build_layout(self):
        F = self.F
        # status bar
        self.sb = tk.Frame(self, bg=C["status"]); self.sb.pack(side="bottom", fill="x")
        self.status = tk.Label(self.sb, text="Ready", bg=C["status"], fg="white", anchor="w", padx=10, pady=3, font=F.s); self.status.pack(side="left")
        self.status_r = tk.Label(self.sb, text="", bg=C["status"], fg="white", padx=10, font=F.s); self.status_r.pack(side="right")
        body = tk.Frame(self, bg=C["bg"]); body.pack(fill="both", expand=True)
        # activity bar
        self.activity = tk.Frame(body, bg=C["act"], width=76); self.activity.pack(side="left", fill="y"); self.activity.pack_propagate(False)
        tk.Frame(body, bg=C["border"], width=1).pack(side="left", fill="y")
        self.abtn = {}
        for key, icon, short, *_ in STEPS:
            self.abtn[key] = self._act_item(self.activity, icon, short, lambda k=key: self.show(k))
        bottom = tk.Frame(self.activity, bg=C["act"]); bottom.pack(side="bottom", fill="x", pady=6)
        self._act_item(bottom, "🧰", "Tools", self.show_tools)
        # side bar: project overview
        self.side = tk.Frame(body, bg=C["side"], width=300); self.side.pack(side="left", fill="y"); self.side.pack_propagate(False)
        self.side_sep = tk.Frame(body, bg=C["border"], width=1); self.side_sep.pack(side="left", fill="y")
        self._build_side()
        # editor + panel
        self.pw = ttk.PanedWindow(body, orient="vertical"); self.pw.pack(side="left", fill="both", expand=True)
        self.editor = tk.Frame(self.pw, bg=C["bg"]); self.pw.add(self.editor, weight=4)
        tabs = tk.Frame(self.editor, bg=C["tab"]); tabs.pack(fill="x")
        self.tab = tk.Frame(tabs, bg=C["bg"]); self.tab.pack(side="left")
        tk.Frame(self.tab, bg=C["accent"], height=2).pack(fill="x")
        self.tab_lbl = tk.Label(self.tab, text="", bg=C["bg"], fg=C["bright"], font=F.f, padx=16, pady=7); self.tab_lbl.pack()
        tk.Frame(self.editor, bg=C["border"], height=1).pack(fill="x")
        self.crumb = tk.Label(self.editor, text="", bg=C["bg"], fg=C["dim"], font=F.s, anchor="w", padx=20, pady=4); self.crumb.pack(fill="x")
        self.stack = tk.Frame(self.editor, bg=C["bg"]); self.stack.pack(fill="both", expand=True)
        self.panel = ttk.Notebook(self.pw); self.pw.add(self.panel, weight=1)
        mk = lambda: tk.Text(self.panel, bg=C["side"], fg="#d4d4d4", font=F.m, wrap="word", borderwidth=0, insertbackground="white", height=9, padx=12, pady=8, highlightthickness=0)
        self.log = mk(); self.panel.add(self.log, text="  OUTPUT  ")
        self.problems = mk(); self.panel.add(self.problems, text="  PROBLEMS  ")
        self.problems.tag_configure("error", foreground=C["err"]); self.problems.tag_configure("warning", foreground=C["warn"])
        self.ask = self._build_ask(); self.panel.add(self.ask, text="  ASK CLAUDE  ")
        self.panel_visible = True; self.side_visible = True

    def _act_item(self, parent, icon, text, cmd):
        fr = tk.Frame(parent, bg=C["act"], cursor="hand2"); fr.pack(fill="x", pady=2)
        bar = tk.Frame(fr, bg=C["act"], width=3); bar.pack(side="left", fill="y")
        inner = tk.Frame(fr, bg=C["act"]); inner.pack(side="left", fill="x", expand=True, pady=6)
        ic = tk.Label(inner, text=icon, bg=C["act"], fg=C["dim"], font=self.F.icon); ic.pack()
        tx = tk.Label(inner, text=text, bg=C["act"], fg=C["dim"], font=self.F.sb); tx.pack()
        for w in (fr, inner, ic, tx):
            w.bind("<Button-1>", lambda e: cmd())
            w.bind("<Enter>", lambda e: (ic.configure(fg=C["bright"]), tx.configure(fg=C["bright"])))
            w.bind("<Leave>", lambda e, k=text: (None if getattr(fr, "on", False) else (ic.configure(fg=C["dim"]), tx.configure(fg=C["dim"]))))
        fr.parts = (bar, ic, tx); return fr

    def _build_side(self):
        F, s = self.F, self.side
        top = tk.Frame(s, bg=C["side"]); top.pack(fill="x", padx=16, pady=(14, 6))
        if getattr(self, "_logo_s", None): tk.Label(top, image=self._logo_s, bg=C["side"]).pack(side="left", padx=(0, 8))
        tk.Label(top, text="ursoDATA", bg=C["side"], fg=C["bright"], font=F.big).pack(side="left")
        tk.Label(s, text="PROJECT", bg=C["side"], fg=C["dim"], font=F.sb, anchor="w").pack(fill="x", padx=16, pady=(10, 4))
        self.ov = {}
        for key, icon, label in (("data", "📂", "Data"), ("refs", "🧬", "Reference"), ("samples", "📋", "Sample info"), ("options", "🎛", "Options"), ("run", "💾", "Outputs")):
            fr = tk.Frame(s, bg=C["side"], cursor="hand2"); fr.pack(fill="x", padx=8, pady=1)
            ic = tk.Label(fr, text=icon, bg=C["side"], fg=C["fg"], font=F.f, width=2); ic.pack(side="left", anchor="n", padx=(6, 6), pady=6)
            col = tk.Frame(fr, bg=C["side"]); col.pack(side="left", fill="x", expand=True, pady=4)
            t = tk.Label(col, text=label, bg=C["side"], fg=C["bright"], font=F.b, anchor="w"); t.pack(fill="x")
            d = tk.Label(col, text="", bg=C["side"], fg=C["dim"], font=F.s, anchor="w", justify="left", wraplength=220); d.pack(fill="x")
            st = tk.Label(fr, text="", bg=C["side"], fg=C["ok"], font=F.f); st.pack(side="right", padx=8, anchor="n", pady=6)
            ws = (fr, ic, col, t, d, st)
            for w in ws:
                w.bind("<Button-1>", lambda e, k=key: self.show(k))
                w.bind("<Enter>", lambda e, ws=ws: [x.configure(bg=C["hover"]) for x in ws]); w.bind("<Leave>", lambda e, ws=ws: [x.configure(bg=C["side"]) for x in ws])
            self.ov[key] = (d, st)
        tk.Frame(s, bg=C["border"], height=1).pack(fill="x", padx=16, pady=12)
        self.side_run = Btn(s, "▶  Run", self.run_job, "primary", F=F); self.side_run.configure(font=F.b); self.side_run.pack(fill="x", padx=16)
        Btn(s, "Preview commands (dry run)", lambda: self.run_job(True), F=F).pack(fill="x", padx=16, pady=(6, 0))
        self.side_tools = tk.Label(s, text="", bg=C["side"], fg=C["dim"], font=F.s, anchor="w", justify="left", wraplength=260)
        self.side_tools.pack(side="bottom", fill="x", padx=16, pady=12)

    def toggle_panel(self):
        if self.panel_visible: self.pw.forget(self.panel)
        else: self.pw.add(self.panel, weight=1)
        self.panel_visible = not self.panel_visible

    def toggle_side(self):
        if self.side_visible: self.side.pack_forget(); self.side_sep.pack_forget()
        else: self.side.pack(side="left", fill="y", before=self.pw); self.side_sep.pack(side="left", fill="y", before=self.pw)
        self.side_visible = not self.side_visible

    def show(self, key):
        self.cur_view = key
        for k, f in self.views.items(): f.pack_forget()
        self.views[key].pack(fill="both", expand=True)
        for k, fr in self.abtn.items():
            bar, ic, tx = fr.parts; on = k == key; fr.on = on
            bar.configure(bg=C["accent"] if on else C["act"]); ic.configure(fg=C["bright"] if on else C["dim"]); tx.configure(fg=C["bright"] if on else C["dim"])
        i = [s[0] for s in STEPS].index(key); s = STEPS[i]
        self.tab_lbl.configure(text=f"{s[1]}  {s[3]}"); self.crumb.configure(text=f"ursoDATA  ›  Step {i + 1} of 5  ›  {s[3]}")
        if key == "run": self.update_summary()
        self.overview()

    # ---- content helpers
    def page(self, key):
        fr = tk.Frame(self.stack, bg=C["bg"]); self.views[key] = fr
        sc = Scrolled(fr, C["bg"]); sc.pack(fill="both", expand=True)
        b = tk.Frame(sc.body, bg=C["bg"]); b.pack(fill="both", expand=True, padx=36, pady=(8, 30))
        s = next(x for x in STEPS if x[0] == key)
        tk.Label(b, text=s[3], bg=C["bg"], fg=C["bright"], font=self.F.h, anchor="w").pack(fill="x", pady=(10, 2))
        self.para(b, s[4]).pack(fill="x", pady=(0, 6))
        return b

    def para(self, parent, text, dim=True, small=False):
        l = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=C["dim"] if dim else C["fg"], font=self.F.s if small else self.F.f, anchor="w", justify="left")
        l.bind("<Configure>", lambda e: l.configure(wraplength=max(200, e.width - 10))); return l

    def section(self, parent, icon, title, desc=None):
        tk.Frame(parent, bg=C["border"], height=1).pack(fill="x", pady=(18, 12))
        tk.Label(parent, text=f"{icon}  {title}", bg=C["bg"], fg=C["bright"], font=self.F.h2, anchor="w").pack(fill="x")
        if desc: self.para(parent, desc).pack(fill="x", pady=(2, 6))
        body = tk.Frame(parent, bg=C["bg"]); body.pack(fill="x", pady=(4, 0)); return body

    def form(self, parent):
        g = tk.Frame(parent, bg=C["bg"]); g.pack(fill="x"); g.grid_columnconfigure(1, weight=1, minsize=280); g._r = 0; return g

    def row(self, g, label, fn, hint=""):
        r = FormRow(g, g._r, label, fn, hint, self.F); g._r += 1; return r

    def nav(self, parent, back, nxt):
        fr = tk.Frame(parent, bg=C["bg"]); fr.pack(fill="x", pady=(26, 0))
        if back: Btn(fr, f"←  {back[1]}", lambda: self.show(back[0]), F=self.F).pack(side="left")
        if nxt: Btn(fr, f"Next: {nxt[1]}  →", lambda: self.show(nxt[0]), "primary", F=self.F).pack(side="left", padx=(8, 0))

    def _radios(self, f, name, default, items, cb):
        fr = tk.Frame(f, bg=C["bg"]); v = self.var(name, default)
        for val, lbl in items: ttk.Radiobutton(fr, text=lbl, value=val, variable=v, command=cb).pack(side="left", padx=(0, 18))
        return fr

    def _combo(self, f, name, values, cb, default=None, width=36):
        v = self.v.get(name) or self.var(name, default or (values[0] if values else ""))
        c = ttk.Combobox(f, textvariable=v, values=[x if isinstance(x, str) else x[0] for x in values], state="readonly", width=width, font=self.F.f)
        if cb: c.bind("<<ComboboxSelected>>", lambda e: cb())
        setattr(self, "cb_" + name, c); return c

    def _path(self, f, name, default, is_dir):
        fr = tk.Frame(f, bg=C["bg"]); ttk.Entry(fr, textvariable=self.var(name, default), font=self.F.f).pack(side="left", fill="x", expand=True)
        def pick():
            p = filedialog.askdirectory() if is_dir else filedialog.askopenfilename()
            if p: self.v[name].set(p)
        Btn(fr, "📁  Browse…", pick, F=self.F, small=True).pack(side="left", padx=(6, 0), ipady=2); return fr

    def _check(self, f, name, default, text):
        return ttk.Checkbutton(f, variable=self.var(name, default), text=text, command=self.overview)

    # ------------------------------------------------------------------ views
    def _build_views(self):
        self.views = {}; F = self.F
        # ----- 1 data & outputs
        p = self.page("data")
        s = self.section(p, "🧪", "Experiment")
        g = self.form(s)
        self.row(g, "Experiment type", lambda f: self._radios(f, "assay", "singlecell", [("bulk", "Bulk"), ("singlecell", "Single-cell"), ("spatial", "Spatial")], self.refresh_mode))
        self.row(g, "Start from", lambda f: self._radios(f, "start", "fastq", [("fastq", "FASTQ files"), ("processed", "Existing pipeline output")], self.refresh_mode))
        self.r_backend = self.row(g, "Quantification tool", lambda f: self._combo(f, "backend", [], self.refresh_opts))
        self.r_source = self.row(g, "Output type", lambda f: self._combo(f, "source", [], lambda: (self.refresh_opts(), self.render_data())))
        s = self.section(p, "📂", "Your data")
        self.in_desc = self.para(s, ""); self.in_desc.pack(fill="x")
        bar = tk.Frame(s, bg=C["bg"]); bar.pack(fill="x", pady=(10, 6))
        Btn(bar, "📂  Choose data folder…", lambda: self.choose_data(False), "primary", F=F).pack(side="left")
        Btn(bar, "＋  Add another folder", lambda: self.choose_data(True), F=F).pack(side="left", padx=6)
        self.b_clear = Btn(bar, "✕  Clear all", self.clear_data, F=F)
        self.in_folders = tk.Frame(s, bg=C["bg"]); self.in_folders.pack(fill="x")
        self.in_sum = tk.Label(s, text="", bg=C["bg"], fg=C["fg"], font=F.f, anchor="w", justify="left"); self.in_sum.pack(fill="x", pady=(8, 2))
        self.in_note = tk.Label(s, text="", bg=C["bg"], fg=C["warn"], font=F.s, anchor="w", justify="left"); self.in_note.pack(fill="x")
        self.in_sel = tk.Frame(s, bg=C["bg"])
        Btn(self.in_sel, "Select all", lambda: self.set_samples(True), F=F, small=True).pack(side="left")
        Btn(self.in_sel, "Unselect all", lambda: self.set_samples(False), F=F, small=True).pack(side="left", padx=6)
        self.in_list = tk.Frame(s, bg=C["bg"], highlightthickness=1, highlightbackground=C["border"])
        self.in_vdj = tk.Frame(s, bg=C["bg"]); self.in_vdj.pack(fill="x")
        s = self.section(p, "💾", "Project & outputs")
        g = self.form(s)
        self.row(g, "Project name", lambda f: ttk.Entry(f, textvariable=self.var("name", "project"), font=F.f))
        self.row(g, "Output folder", lambda f: self._path(f, "outdir", str(Path.home() / "ursodata_out"), True))
        self.row(g, "Seurat v5 (.rds)", lambda f: self._check(f, "f_rds", True, "layer-based assay, one counts layer per sample"))
        self.row(g, "AnnData (.h5ad)", lambda f: self._check(f, "f_h5ad", True, "for Scanpy / scverse"))
        self.nav(p, None, ("refs", "Reference genome"))

        # ----- 2 reference
        p = self.page("refs")
        s = self.section(p, "🧬", "Reference genome & annotation",
                         "Tick one species, or two or more if one sample has cells from several species (xenograft / barnyard). Built-in genomes download on demand (FASTA + GTF); the GTF also supplies gene symbols, biotypes and mitochondrial / ribosomal flags.")
        self.var("reference", "")
        u = tk.Frame(s, bg=C["bg"]); u.pack(fill="x", pady=(4, 6))
        tk.Label(u, text="Using", bg=C["bg"], fg=C["dim"], font=F.f).pack(side="left")
        self.ref_using = tk.Label(u, text="–", bg=C["bg"], fg=C["bright"], font=F.h2); self.ref_using.pack(side="left", padx=8)
        hint = tk.Frame(s, bg=C["bg"]); hint.pack(fill="x")
        self.ref_hint = self.para(hint, "", dim=False); self.ref_hint.pack(side="left", fill="x", expand=True)
        self.ref_build = Btn(hint, "Build combined reference", self.build_mix, "primary", F=F)
        self.reft = ttk.Treeview(s, columns=("use", "name", "species", "release", "status"), show="headings", height=6, selectmode="browse")
        for c, t, w in (("use", "USE", 60), ("name", "NAME", 380), ("species", "SPECIES", 170), ("release", "RELEASE", 110), ("status", "STATUS", 170)):
            self.reft.heading(c, text=t, anchor="w"); self.reft.column(c, width=w, anchor="center" if c == "use" else "w", stretch=c == "name")
        self.reft.tag_configure("on", background="#1b3a57"); self.reft.tag_configure("ready", foreground=C["ok"])
        self.reft.pack(fill="x", pady=(10, 6)); self.reft.bind("<Button-1>", self._ref_click)
        b = tk.Frame(s, bg=C["bg"]); b.pack(fill="x", pady=4)
        Btn(b, "⬇  Download", self.fetch_ref, F=F, small=True).pack(side="left")
        Btn(b, "⤒  Upload files…", self.upload_ref, F=F, small=True).pack(side="left", padx=6)
        tk.Label(b, text="   Build index:", bg=C["bg"], fg=C["dim"], font=F.s).pack(side="left")
        self.v["idx_tool"] = tk.StringVar(value="star")
        ttk.Combobox(b, textvariable=self.v["idx_tool"], values=["star", "hisat2", "salmon", "kallisto", "kb", "simpleaf"], width=10, state="readonly", font=F.s).pack(side="left", padx=6)
        Btn(b, "Build", self.build_idx, F=F, small=True).pack(side="left")
        self.para(s, "Select a row, then Download (from Ensembl / GENCODE) or Upload files (your own FASTA + GTF for that species). Click the USE box to tick a species.", small=True).pack(fill="x", pady=(6, 0))
        s = self.section(p, "➕", "Add your own genome", "A genome FASTA and a gene-level GTF (.gz accepted). Chromosome names must match between the two files.")
        g = self.form(s)
        self.row(g, "Name", lambda f: ttk.Entry(f, textvariable=self.var("cr_name", ""), font=F.f), "e.g. pig_custom")
        self.row(g, "Species label", lambda f: ttk.Entry(f, textvariable=self.var("cr_species", "other"), font=F.f))
        self.row(g, "Genome FASTA", lambda f: self._path(f, "cr_fasta", "", False), ".fa / .fa.gz")
        self.row(g, "Annotation GTF", lambda f: self._path(f, "cr_gtf", "", False), ".gtf / .gtf.gz")
        Btn(s, "Register reference", self.add_ref, "primary", F=F).pack(anchor="w", pady=10)
        self.nav(p, ("data", "Data & outputs"), ("samples", "Sample info"))

        # ----- 3 sample info
        sm = tk.Frame(self.stack, bg=C["bg"]); self.views["samples"] = sm
        hd = tk.Frame(sm, bg=C["bg"]); hd.pack(fill="x", padx=36, pady=(16, 4))
        tk.Label(hd, text="Sample info", bg=C["bg"], fg=C["bright"], font=F.h, anchor="w").pack(fill="x")
        self.para(hd, STEPS[2][4]).pack(fill="x")
        bar = tk.Frame(sm, bg=C["bg"]); bar.pack(fill="x", padx=36, pady=8)
        for t, f in (("＋ Row", lambda: self.sheet.add_row()), ("＋ Column", lambda: self.sheet.add_col(simpledialog.askstring("New column", "Column name (e.g. donor, age, treatment)", parent=self))),
                     ("📂 Fill from folder…", lambda: self.choose_data(False)), ("↺ Reset", self.load_template), ("⤓ Import…", self.import_sheet)):
            Btn(bar, t, f, F=F, small=True).pack(side="left", padx=(0, 6))
        ex = Btn(bar, "⤒ Export ▾", None, F=F, small=True); ex.pack(side="left")
        em = tk.Menu(self, tearoff=0, bg=C["side"], fg=C["fg"], activebackground=C["accent"], font=F.f)
        for e in ("csv", "tsv", "xlsx"): em.add_command(label={"csv": "CSV", "tsv": "TSV", "xlsx": "Excel (.xlsx)"}[e], command=lambda e=e: self.export_sheet(e))
        ex.cmd = lambda: em.tk_popup(ex.winfo_rootx(), ex.winfo_rooty() + ex.winfo_height())
        self.sheet = Sheet(sm, F, on_change=self.on_sheet_change); self.sheet.pack(fill="both", expand=True, padx=36)
        ft = tk.Frame(sm, bg=C["bg"]); ft.pack(fill="x", padx=36, pady=(6, 14))
        tk.Label(ft, text="Click a cell · type or F2 to edit · Ctrl/Cmd+V pastes from Excel · Ctrl/Cmd+D fills down · right-click for more",
                 bg=C["bg"], fg=C["dim"], font=F.s).pack(side="left")
        Btn(ft, "Next: Options  →", lambda: self.show("options"), "primary", F=F).pack(side="right")
        Btn(ft, "←  Reference", lambda: self.show("refs"), F=F).pack(side="right", padx=6)

        # ----- 4 options
        p = self.page("options")
        s = self.section(p, "⚗", "Quantification")
        g = self.form(s)
        self.o_unspl = self.row(g, "Spliced / unspliced layers", lambda f: self._check(f, "include_unspliced", True, "include spliced, unspliced, ambiguous (velocity)"))
        self.o_kb = self.row(g, "Kallisto workflow", lambda f: self._combo(f, "kb_workflow", ["nac", "lamanno", "standard"], None, "nac"))
        self.o_kbf = self.row(g, "bustools filtering", lambda f: self._check(f, "kb_filter", True, "remove empty droplets"))
        self.o_af1 = self.row(g, "Alevin-fry resolution", lambda f: self._combo(f, "alevin_resolution", ["cr-like", "cr-like-em", "parsimony", "trivial"], None, "cr-like"))
        self.o_af2 = self.row(g, "Alevin-fry cell calling", lambda f: self._combo(f, "alevin_cells", ["unfiltered-pl", "knee", "expect-cells", "forced-cells"], None, "unfiltered-pl"))
        self.o_star1 = self.row(g, "STARsolo BAM", lambda f: self._check(f, "star_bam", False, "write sorted BAM (slower)"))
        self.o_star2 = self.row(g, "Barcode whitelist folder", lambda f: self._path(f, "whitelist_dir", "", True))
        self.o_exp = self.row(g, "Expected cells", lambda f: ttk.Spinbox(f, from_=0, to=1000000, textvariable=self.var("expect_cells", 0), width=10, font=F.f), "0 = automatic")
        self.o_matrix = self.row(g, "Matrix to load", lambda f: self._combo(f, "matrix", ["filtered", "raw"], None, "filtered"))
        self.o_hd = self.row(g, "Cells or bin (µm)", lambda f: self._combo(f, "hd_bin", ["0", "cells", "2", "8", "16", "10", "25", "50", "100"], None, "0"), "0 = automatic")
        self.o_strand = self.row(g, "Bulk strandedness", lambda f: self._combo(f, "bulk_strand", ["unstranded", "forward", "reverse"], None, "unstranded"))
        self.o_fq = self.row(g, "FastQC + MultiQC", lambda f: self._check(f, "fastqc", True, "quality reports"))
        s = self.section(p, "🧩", "Objects & annotation")
        g = self.form(s)
        self.row(g, "Seurat split layers", lambda f: self._check(f, "split_layers", True, "counts.<sample>, data.<sample>, …"))
        self.row(g, "Seurat normalized layers", lambda f: self._check(f, "normalize", True, "NormalizeData"))
        self.row(g, "Annotate genes from GTF", lambda f: self._check(f, "annotate_genes", True, "symbols, biotype, MT/ribo flags, percent.mt"))
        self.row(g, "Cell-type reference", lambda f: self._path(f, "celltype_reference", "", False), ".h5ad, optional")
        self.row(g, "Label column", lambda f: ttk.Entry(f, textvariable=self.var("celltype_label_key", "cell_type"), font=F.f))
        self.row(g, "Marker genes", lambda f: self._path(f, "celltype_markers", "", False), ".json, optional")
        self.row(g, "Per-cell metadata", lambda f: self._path(f, "cell_metadata", "", False), ".csv / .tsv, optional")
        s = self.section(p, "⚡", "Resources")
        g = self.form(s)
        self.row(g, "Threads", lambda f: ttk.Spinbox(f, from_=1, to=256, textvariable=self.var("threads", max(1, (os.cpu_count() or 4) - 1)), width=8, font=F.f))
        self.row(g, "Memory (GB)", lambda f: ttk.Spinbox(f, from_=4, to=2048, textvariable=self.var("mem_gb", 32), width=8, font=F.f))
        self.nav(p, ("samples", "Sample info"), ("run", "Review & run"))

        # ----- 5 run
        p = self.page("run")
        s = self.section(p, "📝", "Summary")
        self.summary = tk.Label(s, text="", bg=C["bg"], fg=C["fg"], font=F.f, justify="left", anchor="w"); self.summary.pack(fill="x")
        self.summary_w = tk.Label(s, text="", bg=C["bg"], fg=C["warn"], font=F.f, justify="left", anchor="w"); self.summary_w.pack(fill="x", pady=(6, 0))
        br = tk.Frame(s, bg=C["bg"]); br.pack(anchor="w", pady=16)
        self.run_btn = Btn(br, "▶  Run", self.run_job, "primary", F=F); self.run_btn.configure(font=F.b); self.run_btn.pack(side="left")
        Btn(br, "Preview commands (dry run)", lambda: self.run_job(True), F=F).pack(side="left", padx=8)
        Btn(br, "📁  Open output folder", self.open_out, F=F).pack(side="left")
        s = self.section(p, "📦", "Results")
        self.res = tk.Label(s, text="Nothing run yet. Progress shows in the OUTPUT panel below.", bg=C["bg"], fg=C["dim"], font=F.f, justify="left", anchor="w")
        self.res.pack(fill="x")
        self.nav(p, ("options", "Options"), None)
        for k in ("name", "outdir", "f_rds", "f_h5ad"): self.v[k].trace_add("write", lambda *a: self.overview())

    # ------------------------------------------------------------------ mode
    def refresh_mode(self):
        if self.v["assay"].get() == "spatial": self.v["start"].set("processed")
        a, fq = self.v["assay"].get(), self.v["start"].get() == "fastq"
        self.cb_backend.configure(values=[b[0] for b in BACKENDS[a]]); self.cb_source.configure(values=[b[0] for b in SOURCES[a]])
        if BACKENDS[a] and self.v["backend"].get() not in [b[0] for b in BACKENDS[a]]: self.v["backend"].set(BACKENDS[a][0][0])
        if self.v["source"].get() not in [b[0] for b in SOURCES[a]]: self.v["source"].set(SOURCES[a][0][0])
        nk = {"singlecell": ("singlecell_fastq", "singlecell_processed"), "spatial": ("spatial", "spatial"), "bulk": ("bulk", "singlecell_processed")}[a][0 if fq else 1]
        if nk != self.kind: self.kind = nk; self.load_template()
        self.refresh_opts(); self.render_data()

    def refresh_opts(self):
        a, fq, b = self.v["assay"].get(), self.v["start"].get() == "fastq", self.v["backend"].get()
        self.r_backend.show(fq); self.r_source.show(not fq)
        sc = a == "singlecell"
        self.o_unspl.show(sc); self.o_kb.show(sc and fq and b == "kallisto"); self.o_kbf.show(sc and fq and b == "kallisto")
        self.o_af1.show(sc and fq and b == "alevin"); self.o_af2.show(sc and fq and b == "alevin")
        self.o_star1.show(sc and fq and b == "starsolo"); self.o_star2.show(sc and fq and b == "starsolo")
        self.o_exp.show(fq and b == "alevin"); self.o_hd.show(a == "spatial"); self.o_strand.show(a == "bulk"); self.o_fq.show(fq)
        self.overview()

    # ------------------------------------------------------------------ your data
    def _reset_data(self):
        self.folders, self.scanned, self.src_of, self.type_of, self.vdj = [], [], {}, {}, []
        if hasattr(self, "in_note"): self.in_note.configure(text="")

    def choose_data(self, add):
        fq = self.v["start"].get() == "fastq"
        d = filedialog.askdirectory(title="Folder with your FASTQ files" if fq else "Folder with your pipeline output (one sub-folder per sample)", mustexist=True)
        if not d: return
        self.show("data") if self.cur_view != "samples" else None
        try: self.scan_into(d, add)
        except Exception as e: messagebox.showerror("Your data", str(e))

    def scan_into(self, d, add):
        d = str(Path(d).expanduser())
        if add and d in self.folders: raise ValueError("That folder is already added.")
        self.configure(cursor="watch"); self.update_idletasks()
        try:
            df = M.scan_folder(self.kind, d)
            rows = [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]
            vdj = M.find_vdj(d, rows) if self.kind == "singlecell_processed" else []
            types = [M.input_type(self.kind, r) for r in rows]
        finally:
            self.configure(cursor="")
        if not rows and not vdj:
            raise ValueError(f"Nothing recognised in {d}. " + ("Pick a folder that contains FASTQ files." if self.v["start"].get() == "fastq" else "Pick a folder that contains one sub-folder per sample."))
        spec = self.spec()
        if not add or not self.folders:
            self._reset_data(); cols = list(df.columns) or list(self.sheet.cols); sheet_rows = []
        else:
            cols = list(self.sheet.cols); sheet_rows = self.sheet.get_rows()
        have = {skey(r) for r in self.scanned}; ids = {r.get("sample_id") for r in sheet_rows} | {r.get("sample_id") for r in self.scanned}
        dup = ren = 0; fresh = []
        for x, t in zip(rows, types):
            row = {c: spec.get(c, {}).get("default", "") for c in cols}; row.update(x)
            if skey(row) in have: dup += 1; continue
            if row.get("sample_id") in ids:
                k = 2
                while f"{row['sample_id']}_{k}" in ids: k += 1
                if not row.get("fastq_prefix") and "fastq_prefix" in cols: row["fastq_prefix"] = x.get("sample_id", "")
                row["sample_id"] = f"{row['sample_id']}_{k}"; ren += 1
            ids.add(row["sample_id"]); have.add(skey(row)); self.src_of[skey(row)] = d
            if t: self.type_of[skey(row)] = t
            fresh.append(row)
        self.scanned += fresh; self.folders.append(d)
        vp = {v["path"] for v in self.vdj}
        for v in vdj:
            if v["path"] not in vp: self.vdj.append(dict(name=v["name"], path=v["path"], chain=v["chain"], target=v.get("match_path") or "", on=False, src=d))
        for v in self.vdj: v["target"] = self.vdj_match(v)
        self.sheet.set_data(cols, sheet_rows + fresh, spec)
        note = "; ".join(x for x in (f"{ren} sample name{'s were' if ren > 1 else ' was'} already used, so _2, _3… was added (rename them in Sample info)" if ren else "",
                                     f"{dup} already listed" if dup else "") if x)
        self.in_note.configure(text=("Note: " + note + ".") if note else "")
        self.validate_soon(); self.render_data()

    def remove_folder(self, p):
        gone = {skey(r) for r in self.scanned if self.src_of.get(skey(r)) == p}
        self.vdj = [v for v in self.vdj if v["src"] != p]
        self.scanned = [r for r in self.scanned if skey(r) not in gone]
        rows = [r for r in self.sheet.get_rows() if skey(r) not in gone]
        self.folders.remove(p)
        for k in gone: self.src_of.pop(k, None); self.type_of.pop(k, None)
        for v in self.vdj:
            if not any(r.get("path") == v["target"] for r in self.scanned):
                v["target"] = self.vdj_match(dict(v, target=""))
                if not v["target"]: v["on"] = False
        if not self.folders: return self.clear_data()
        self.sheet.set_data(self.sheet.cols, rows); self.in_note.configure(text=""); self.vdj_apply()

    def clear_data(self):
        self.load_template()

    def rebuild_rows(self, keep):
        sk = {skey(r) for r in self.scanned}; cur = {skey(r): r for r in self.sheet.get_rows()}
        extra = [r for r in self.sheet.rows if skey(r) not in sk]
        self.sheet.set_data(self.sheet.cols, [cur.get(skey(r), r) for r in self.scanned if keep(r)] + extra)
        self.vdj_apply()

    def toggle_sample(self, r, on):
        live = {skey(x) for x in self.sheet.rows}
        self.rebuild_rows(lambda x: on if skey(x) == skey(r) else skey(x) in live)

    def set_samples(self, on):
        self.rebuild_rows(lambda x: on)

    def vdj_match(self, v):
        if v.get("target") and any(r.get("path") == v["target"] for r in self.scanned): return v["target"]
        b = M._base_name(v["name"]).lower()
        m = next((r for r in self.scanned if r.get("path") and M._base_name(Path(str(r["path"])).name).lower() == b), None)
        return m["path"] if m else ""

    def vdj_apply(self):
        vp = {v["path"] for v in self.vdj}
        for r in self.sheet.rows:
            for c in ("vdj_bcr", "vdj_tcr"):
                if c in r and r[c] in vp: r[c] = ""
        for v in self.vdj:
            if v["on"] and v["target"]:
                r = next((x for x in self.sheet.rows if x.get("path") == v["target"]), None)
                if r is not None: r["vdj_" + v["chain"].lower()] = v["path"]
        self.sheet.refresh(); self.validate_soon(); self.render_data()

    def render_data(self):
        if not hasattr(self, "in_list"): return
        F = self.F; fq = self.v["start"].get() == "fastq"; src = self.v["source"].get()
        self.in_desc.configure(text=("Pick the folder with your FASTQ files. Files are grouped by sample name, one row per sample. Samples spread over several folders? Use + Add another folder for each extra one."
                                     if fq else f"Pick the folder that holds your results, one sub-folder per sample. Each sample's folder can be {SRC_HINT.get(src, 'the output folder.')} Samples spread over several folders? Use + Add another folder."))
        for w in self.in_folders.winfo_children(): w.destroy()
        for f in self.folders:
            chip = tk.Frame(self.in_folders, bg=C["input"]); chip.pack(anchor="w", pady=2)
            tk.Label(chip, text=f"📁  {f}", bg=C["input"], fg=C["bright"], font=F.m, padx=8, pady=3).pack(side="left")
            x = tk.Label(chip, text="✕", bg=C["input"], fg=C["dim"], font=F.s, padx=8, cursor="hand2"); x.pack(side="left")
            x.bind("<Button-1>", lambda e, f=f: self.remove_folder(f)); x.bind("<Enter>", lambda e, x=x: x.configure(fg=C["err"])); x.bind("<Leave>", lambda e, x=x: x.configure(fg=C["dim"]))
        if self.folders: self.b_clear.pack(side="left")
        else: self.b_clear.pack_forget()
        for w in self.in_list.winfo_children(): w.destroy()
        live = {skey(r) for r in self.sheet.rows}; n = len(self.scanned); on = sum(1 for r in self.scanned if skey(r) in live)
        if not self.folders or not self.scanned:
            self.in_sum.configure(text="Only VDJ folders here. Add the gene-expression (GEX) folder too." if self.folders and self.vdj else "No data chosen yet.", fg=C["dim"])
            self.in_sel.pack_forget(); self.in_list.pack_forget()
        else:
            nf = len(self.folders)
            self.in_sum.configure(text=f"{on} of {n} sample{'s' if n > 1 else ''} selected from {nf} folder{'s' if nf > 1 else ''}. Untick any you don't want; add details (condition, batch, …) in Sample info.", fg=C["fg"])
            self.in_sel.pack(fill="x", pady=(6, 6), before=self.in_vdj); self.in_list.pack(fill="x", before=self.in_vdj)
            self._vars = []
            pc = next((c for c in ("path", "fastq_dir", "fastq_1") if c in self.sheet.cols), None)
            for i, r in enumerate(self.scanned[:300]):
                inc = skey(r) in live; bgc = C["bg"] if i % 2 == 0 else "#232323"
                fr = tk.Frame(self.in_list, bg=bgc); fr.pack(fill="x")
                v = tk.BooleanVar(value=inc); self._vars.append(v)
                cb = tk.Checkbutton(fr, variable=v, bg=bgc, activebackground=bgc, selectcolor=C["input"], fg=C["bright"], highlightthickness=0, bd=0,
                                    command=lambda r=r, v=v: self.toggle_sample(r, v.get()))
                cb.pack(side="left", padx=(10, 6), pady=4)
                t = self.type_of.get(skey(r))
                if t: badge(fr, t, F).pack(side="left", padx=(0, 10))
                fgc = C["bright"] if inc else "#6b6b6b"
                tk.Label(fr, text=str(r.get("sample_id") or "(no id)"), bg=bgc, fg=fgc, font=F.b).pack(side="left")
                val = str(r.get(pc, "")) if pc else ""; f0 = self.src_of.get(skey(r))
                if f0 and val.startswith(f0): val = (Path(f0).name + "/…" if nf > 1 else "…") + val[len(f0):]
                tk.Label(fr, text=val, bg=bgc, fg=C["dim"] if inc else "#555555", font=F.m).pack(side="left", padx=12)
            if n > 300: tk.Label(self.in_list, text=f"… and {n - 300} more (edit those in Sample info)", bg=C["bg"], fg=C["dim"], font=F.s).pack(anchor="w", padx=10, pady=4)
        self._render_vdj(); self.overview()

    def _render_vdj(self):
        F = self.F
        for w in self.in_vdj.winfo_children(): w.destroy()
        if not self.vdj: return
        on = sum(1 for v in self.vdj if v["on"]); samp = [r for r in self.scanned if r.get("path")]
        h = tk.Frame(self.in_vdj, bg=C["bg"]); h.pack(fill="x", pady=(18, 0))
        tk.Label(h, text="VDJ folders (BCR / TCR)", bg=C["bg"], fg=C["bright"], font=F.b).pack(side="left")
        tk.Label(h, text=f"  ·  {len(self.vdj)} found, {on} attached", bg=C["bg"], fg=C["dim"], font=F.s).pack(side="left")
        self.para(self.in_vdj, "These are immune-receptor results, not samples, so they're kept out of the list above. Tick one to add its clonotypes (bcr_* / tcr_* columns) to the cells of the sample it belongs to.", small=True).pack(fill="x", pady=(2, 6))
        bb = tk.Frame(self.in_vdj, bg=C["bg"]); bb.pack(fill="x", pady=(0, 6))
        def setall(x):
            for v in self.vdj: v["on"] = x and bool(v["target"])
            self.vdj_apply()
        Btn(bb, "Select all", lambda: setall(True), F=F, small=True).pack(side="left"); Btn(bb, "Unselect all", lambda: setall(False), F=F, small=True).pack(side="left", padx=6)
        lst = tk.Frame(self.in_vdj, bg=C["bg"], highlightthickness=1, highlightbackground=C["border"]); lst.pack(fill="x")
        names = ["(choose sample)"] + [str(r.get("sample_id")) for r in samp]; paths = [""] + [r["path"] for r in samp]
        self._vvars = []
        for i, v in enumerate(self.vdj):
            bgc = C["bg"] if i % 2 == 0 else "#232323"
            fr = tk.Frame(lst, bg=bgc); fr.pack(fill="x")
            bv = tk.BooleanVar(value=v["on"]); self._vvars.append(bv)
            def tog(v=v, bv=bv):
                if bv.get() and not v["target"]: bv.set(False); return messagebox.showinfo("VDJ", "Choose the sample this VDJ folder belongs to first.")
                v["on"] = bv.get(); self.vdj_apply()
            tk.Checkbutton(fr, variable=bv, bg=bgc, activebackground=bgc, selectcolor=C["input"], highlightthickness=0, bd=0, command=tog).pack(side="left", padx=(10, 6), pady=4)
            badge(fr, v["chain"], F).pack(side="left", padx=(0, 10))
            tk.Label(fr, text=v["name"], bg=bgc, fg=C["bright"] if v["on"] else C["dim"], font=F.b).pack(side="left")
            sv = tk.StringVar(value=names[paths.index(v["target"])] if v["target"] in paths else names[0])
            cb = ttk.Combobox(fr, textvariable=sv, values=names, state="readonly", width=28, font=F.s); cb.pack(side="right", padx=10, pady=3)
            tk.Label(fr, text="→", bg=bgc, fg=C["dim"], font=F.f).pack(side="right")
            cb.bind("<<ComboboxSelected>>", lambda e, v=v, sv=sv: (v.__setitem__("target", paths[names.index(sv.get())]), v.__setitem__("on", bool(v["target"])), self.vdj_apply()))

    # ------------------------------------------------------------------ sheet
    def spec(self): return {c["name"]: c for c in M.TEMPLATES[self.kind]}

    def load_template(self):
        self._reset_data()
        df = M.blank(self.kind, 4); self.sheet.set_data(list(df.columns), df.to_dict("records"), self.spec()); self.validate_soon(); self.render_data()

    def on_sheet_change(self): self.validate_soon()

    def validate_soon(self):
        if self._val_after: self.after_cancel(self._val_after)
        self._val_after = self.after(400, self.validate)

    def validate(self):
        rows = self.sheet.rows
        iss = M.validate(pd.DataFrame(rows, columns=self.sheet.cols), self.kind) if rows else []
        self.issues = iss; self.sheet.mark(iss)
        self.problems.delete("1.0", "end")
        for x in iss: self.problems.insert("end", f"{'⛔' if x['level'] == 'error' else '⚠'}  row {x['row'] + 1 if x['row'] is not None else '-'} · {x['column']}: {x['message']}\n", x["level"])
        if not iss: self.problems.insert("end", "✓  No problems in the sample sheet.\n")
        self.panel.tab(self.problems, text=f"  PROBLEMS ({len(iss)})  " if iss else "  PROBLEMS  "); self.overview(); return iss

    def import_sheet(self):
        p = filedialog.askopenfilename(filetypes=[("Sheets", "*.csv *.tsv *.txt *.xlsx"), ("All", "*.*")])
        if p:
            try: df = M.read_sheet(p)
            except Exception as e: return messagebox.showerror("Import", str(e))
            self.sheet.set_data(list(df.columns), df.to_dict("records"), self.spec()); self.show("samples"); self.validate_soon()

    def export_sheet(self, ext):
        p = filedialog.asksaveasfilename(defaultextension="." + ext, initialfile="sample_metadata." + ext)
        if p: M.write_sheet(pd.DataFrame(self.sheet.get_rows(), columns=self.sheet.cols), p); self.status.configure(text=f"Saved {p}")

    # ------------------------------------------------------------------ references
    def refresh_refs(self, first=False):
        self.refs = R.list_refs(); singles = [r for r in self.refs if not r.get("combined")]
        if first and not self.pick:
            r0 = next((r for r in singles if r["ready"]), None); self.pick = [r0["name"] if r0 else "human"]
        sel = self.reft.selection()
        self.reft.delete(*self.reft.get_children())
        for r in singles:
            on = r["name"] in self.pick
            self.reft.insert("", "end", iid=r["name"], values=("☑" if on else "☐", f"{r['name']}  —  {r['label']}", r["species"], r["release"], "✓ installed" if r["ready"] else "not downloaded"),
                             tags=(("on",) if on else ()) + (("ready",) if r["ready"] else ()))
        if sel and self.reft.exists(sel[0]): self.reft.selection_set(sel[0])
        self.apply_pick()

    def _ref_click(self, e):
        iid = self.reft.identify_row(e.y)
        if not iid or self.reft.identify_column(e.x) != "#1": return
        singles = [r["name"] for r in self.refs if not r.get("combined")]
        if iid in self.pick:
            if len(self.pick) == 1: return "break"
            self.pick = [x for x in self.pick if x != iid]
        else:
            self.pick = [x for x in singles if x == iid or x in self.pick]
        self.refresh_refs(); self.reft.selection_set(iid); return "break"

    def combo_of(self, p):
        return next((r for r in self.refs if r.get("combined") and len(r.get("parts") or []) == len(p) and all(x in r["parts"] for x in p)), None)

    def apply_pick(self):
        p = self.pick
        if len(p) == 1: self.v["reference"].set(p[0])
        else: c = self.combo_of(p); self.v["reference"].set(c["name"] if c else "")
        self.ref_using.configure(text=" + ".join(p) if p else "–")
        miss = [n for n in p if not next((r for r in self.refs if r["name"] == n), {}).get("ready")]
        self.ref_build.pack_forget(); txt, col = "", C["fg"]
        if len(p) == 1:
            if miss: txt, col = "⚠  Not installed yet. Download it, or install it from your own files with Upload files, before running a FASTQ job.", C["warn"]
            else: txt, col = "✓  Installed and ready.", C["ok"]
        elif p:
            c = self.combo_of(p)
            if c: txt, col = f"✓  Combined reference {c['name']} is ready. Chromosomes and genes carry a species prefix; each cell gets a species label (or mixed for doublets) plus frac_<genome> columns.", C["ok"]
            elif miss: txt, col = f"⚠  Install {', '.join(miss)} first (Download or Upload files), then build the combined reference.", C["warn"]
            else:
                txt = f"These {len(p)} genomes need to be combined into one reference once (a few minutes; aligning to it needs more memory, about 64 GB for human + mouse with Cell Ranger)."
                self.ref_build.configure(text="Building…" if self.mix_busy else f"Build {' + '.join(p)}"); self.ref_build.set_enabled(not self.mix_busy)
                self.ref_build.pack(side="right", padx=(10, 0))
        self.ref_hint.configure(text=txt, fg=col); self.overview()

    def set_ref(self, name):
        r = next((x for x in R.list_refs() if x["name"] == name), None)
        self.pick = (list(r.get("parts") or []) if r.get("combined") else [name]) if r else [name]; self.refresh_refs()

    def build_mix(self):
        parts = list(self.pick); self.mix_busy = True; self.apply_pick()
        def fn(log):
            try: R.build_combined(parts, log=log)
            finally: self.mix_busy = False
        self._bg("Combine references " + " + ".join(parts), fn)

    def _bg(self, title, fn, after=None):
        self.panel.select(self.log); self.log_write(f"▸ {title}"); self.status.configure(text=f"⟳  {title}…")
        def t():
            ok = True
            try: fn(lambda m: self.after(0, self.log_write, m)); self.after(0, self.log_write, f"✓ done: {title}")
            except BaseException as e: ok = False; self.after(0, self.log_write, f"✗ ERROR: {e}")
            self.after(0, lambda: (self.refresh_refs(), self.status.configure(text=("✓  " if ok else "✗  ") + title), after and after()))
        threading.Thread(target=t, daemon=True).start()

    def _sel_ref(self):
        s = self.reft.selection()
        if not s: messagebox.showinfo("Reference", "Select a genome in the table first."); return None
        return s[0]

    def fetch_ref(self):
        n = self._sel_ref()
        if n: self._bg(f"Download {n}", lambda log: R.fetch(n, log=log))

    def upload_ref(self):
        n = self._sel_ref()
        if not n: return
        r = next(x for x in self.refs if x["name"] == n)
        if not r.get("builtin"): return messagebox.showinfo("Upload files", "Upload files is for the built-in species. For your own genome use Add your own genome below.")
        F = self.F; w = tk.Toplevel(self, bg=C["bg"]); w.title(f"Install {r['label']} from your files"); w.transient(self); w.resizable(True, False)
        b = tk.Frame(w, bg=C["bg"]); b.pack(fill="both", expand=True, padx=24, pady=18)
        tk.Label(b, text=f"Install {r['label']}", bg=C["bg"], fg=C["bright"], font=F.h2, anchor="w").pack(fill="x")
        tk.Label(b, text="Use genome files you already have instead of downloading. They are installed as this built-in reference (.gz is fine).",
                 bg=C["bg"], fg=C["dim"], font=F.s, anchor="w", justify="left", wraplength=620).pack(fill="x", pady=(2, 10))
        g = self.form(b)
        self.row(g, "Genome FASTA", lambda f: self._path(f, "up_fasta", "", False))
        self.row(g, "Annotation GTF", lambda f: self._path(f, "up_gtf", "", False))
        def go():
            fa, gt = self.v["up_fasta"].get(), self.v["up_gtf"].get()
            if not (fa and gt): return messagebox.showwarning("Upload files", "Choose both a FASTA and a GTF file.", parent=w)
            w.destroy(); self._bg(f"Install {n} from your files", lambda log: R.install_builtin(n, fa, gt, log=log), after=lambda: self.set_ref(n))
        bb = tk.Frame(b, bg=C["bg"]); bb.pack(fill="x", pady=(14, 0))
        Btn(bb, "Install", go, "primary", F=F).pack(side="right"); Btn(bb, "Cancel", w.destroy, F=F).pack(side="right", padx=6)
        w.geometry("720x300"); w.grab_set()

    def build_idx(self):
        n = self._sel_ref()
        if n: self._bg(f"Index {n} ({self.v['idx_tool'].get()})", lambda log: R.build_index(n, self.v["idx_tool"].get(), int(self.v["threads"].get()), log=log))

    def add_ref(self):
        try: R.add_custom(self.v["cr_name"].get(), self.v["cr_fasta"].get(), self.v["cr_gtf"].get(), self.v["cr_species"].get(), log=self.log_write)
        except Exception as e: return messagebox.showerror("Add reference", str(e))
        self.set_ref(self.v["cr_name"].get()); self.status.configure(text="✓  Reference registered")

    # ------------------------------------------------------------------ job
    def build_job(self, dry=False) -> Job:
        g = lambda k: self.v[k].get(); a, fq = g("assay"), g("start") == "fastq"
        src = "fastq" if fq else g("source"); backend = g("backend") if fq else (g("source") if a == "bulk" else "cellranger")
        fm = [x for x, k in (("rds", "f_rds"), ("h5ad", "f_h5ad")) if g(k)]
        return Job(name=g("name"), outdir=g("outdir"), assay=a, source=src, backend=backend, samples=self.sheet.get_rows(), reference=g("reference"),
                   threads=int(g("threads")), mem_gb=int(g("mem_gb")), dry_run=dry, fastqc=g("fastqc"), matrix=g("matrix"), hd_bin="cells" if g("hd_bin") == "cells" else int(g("hd_bin")),
                   include_unspliced=g("include_unspliced"), kb_workflow=g("kb_workflow"), kb_filter=g("kb_filter"), alevin_resolution=g("alevin_resolution"),
                   alevin_cells=g("alevin_cells"), expect_cells=int(g("expect_cells")), whitelist_dir=g("whitelist_dir"), star_bam=g("star_bam"),
                   bulk_strand=g("bulk_strand"), formats=fm, split_layers=g("split_layers"), normalize=g("normalize"),
                   annotate_genes=g("annotate_genes"), celltype_reference=g("celltype_reference"), celltype_label_key=g("celltype_label_key"),
                   celltype_markers=g("celltype_markers"), cell_metadata=g("cell_metadata"))

    def apply_job(self, j: Job):
        d = j.to_dict()
        for k, v in d.items():
            if k in self.v and not isinstance(v, (list, dict)): self.v[k].set(v)
        self.v["f_rds"].set("rds" in j.formats); self.v["f_h5ad"].set("h5ad" in j.formats)
        self.v["assay"].set(j.assay); self.v["start"].set("fastq" if j.source == "fastq" else "processed")
        if j.source != "fastq": self.v["source"].set(j.source)
        self.refresh_mode()
        if j.reference: self.set_ref(j.reference)
        if j.samples:
            cols = list(pd.DataFrame(j.samples).columns); self.sheet.set_data(cols, j.samples, self.spec()); self.validate_soon()

    def open_job(self):
        p = filedialog.askopenfilename(filetypes=[("Job", "*.json *.yaml *.yml")])
        if p: self.apply_job(Job.load(p))

    def save_job(self):
        p = filedialog.asksaveasfilename(defaultextension=".json", initialfile="job.json")
        if p: self.build_job().save(p); self.status.configure(text=f"Saved {p}")

    def overview(self):
        if not hasattr(self, "ov") or not hasattr(self, "sheet"): return
        g = lambda k: self.v[k].get() if k in self.v else ""
        a = {"singlecell": "Single-cell", "spatial": "Spatial", "bulk": "Bulk"}.get(g("assay"), "")
        fq = g("start") == "fastq"
        n = len(self.scanned); live = {skey(r) for r in self.sheet.rows}; on = sum(1 for r in self.scanned if skey(r) in live)
        self.ov["data"][0].configure(text=f"{a} · {'FASTQ via ' + g('backend') if fq else g('source') + ' output'}\n" + (f"{on} of {n} samples · {len(self.folders)} folder{'s' if len(self.folders) != 1 else ''}" if n else "no folder chosen"))
        self.ov["data"][1].configure(text="✓" if on else "", fg=C["ok"])
        ref = g("reference"); rr = next((r for r in getattr(self, "refs", []) if r["name"] == ref), None)
        self.ov["refs"][0].configure(text=" + ".join(self.pick) or "–")
        self.ov["refs"][1].configure(text="✓" if rr and rr["ready"] else "!", fg=C["ok"] if rr and rr["ready"] else C["warn"])
        e = sum(1 for x in self.issues if x["level"] == "error")
        self.ov["samples"][0].configure(text=f"{len(self.sheet.rows)} row{'s' if len(self.sheet.rows) != 1 else ''}" + (f" · {e} error{'s' if e != 1 else ''}" if e else " · no errors"))
        self.ov["samples"][1].configure(text="!" if e else "✓", fg=C["err"] if e else C["ok"])
        self.ov["options"][0].configure(text=f"{g('threads')} threads · {g('mem_gb')} GB")
        fm = " + ".join(x for x, k in ((".rds", "f_rds"), (".h5ad", "f_h5ad")) if g(k)) or "none"
        self.ov["run"][0].configure(text=f"{fm}\n→ {str(g('outdir')).replace(str(Path.home()), '~')}")
        self.ov["run"][1].configure(text="" if fm != "none" else "!", fg=C["warn"])

    def update_summary(self):
        j = self.build_job(); n = sum(1 for x in (self.validate() or []) if x["level"] == "error")
        self.summary.configure(text=f"🧪  {j.assay} · {'FASTQ via ' + j.backend if j.source == 'fastq' else j.source + ' output'}\n"
                                    f"🧬  reference: {j.reference or ' + '.join(self.pick) + ' (not built yet)'}\n"
                                    f"📋  {len(j.samples)} sample(s)\n💾  {' + '.join(j.formats) or 'no outputs'}  →  {j.outdir}")
        w = []
        if n: w.append(f"⚠  {n} error(s) in the sample sheet (see PROBLEMS)")
        if not j.reference and len(self.pick) > 1: w.append("⚠  Build the combined reference first (Reference step)")
        if "rds" in j.formats and not self.seurat: w.append("⚠  Seurat v5 not detected: the .rds step will be skipped and staged files kept (see README)")
        self.summary_w.configure(text="\n".join(w))

    def log_write(self, m): self.log.insert("end", str(m) + "\n"); self.log.see("end")

    def run_job(self, dry=False):
        if self.job_rec and self.job_rec.status == "running": return messagebox.showinfo("Run", "A job is already running.")
        j = self.build_job(dry)
        if not j.formats: return messagebox.showwarning("Run", "Select at least one output format (.rds / .h5ad).")
        if not j.reference and len(self.pick) > 1: self.show("refs"); return messagebox.showwarning("Run", "Build the combined reference first: click Build in the Reference step.")
        self.show("run"); self.panel.select(self.log); self.log.delete("1.0", "end"); self.res.configure(text="Running…", fg=C["dim"])
        self.run_btn.set_enabled(False); self.side_run.set_enabled(False)
        self.job_rec = J.start(j); self._seen = 0; self.status.configure(text="⟳  Running…"); self.after(400, self.poll)

    def poll(self):
        r = self.job_rec.summary(self._seen); self._seen = r["n"]
        for l in r["log"]: self.log_write(l)
        if r["status"] in ("done", "failed"):
            self.run_btn.set_enabled(True); self.side_run.set_enabled(True)
            self.status.configure(text="✓  Finished" if r["status"] == "done" else "✗  Failed")
            if r["status"] == "done":
                self.res.configure(text="\n".join(f"✓  {k}: {v}" for k, v in r["outputs"].items()) + ("\n" + "\n".join("⚠  " + w for w in r["warnings"]) if r["warnings"] else ""), fg=C["ok"])
            else: self.res.configure(text="✗  " + str(r["error"]), fg=C["err"])
            return
        self.after(500, self.poll)

    def open_out(self):
        p = self.v["outdir"].get(); Path(p).mkdir(parents=True, exist_ok=True)
        if MAC: subprocess.Popen(["open", p])
        elif WIN: os.startfile(p)  # type: ignore
        else: subprocess.Popen(["xdg-open", p])

    # ------------------------------------------------------------------ tools
    def update_status(self):
        have = [k for k in ("STAR", "kb", "salmon", "simpleaf", "fastqc") if self.tools.get(k)]
        if not (self.job_rec and self.job_rec.status == "running"):
            self.status_r.configure(text=f"🧰 {', '.join(have) or 'no tools found'}   ·   R Seurat v5: {'✓' if self.seurat else '✗'}")
        miss = [k for k, v in self.tools.items() if not v]
        self.side_tools.configure(text=(f"🧰  {len(miss)} tool{'s' if len(miss) != 1 else ''} missing: {', '.join(miss)}. Click Tools to install." if miss else "🧰  All tools installed."))

    def show_tools(self):
        from ..tools import install_info, install_tools
        F = self.F; self.tools = detect_tools(); info = install_info()
        w = tk.Toplevel(self, bg=C["bg"]); w.title("Tools"); w.transient(self)
        b = tk.Frame(w, bg=C["bg"]); b.pack(fill="both", expand=True, padx=24, pady=18)
        tk.Label(b, text="🧰  Tools", bg=C["bg"], fg=C["bright"], font=F.h2, anchor="w").pack(fill="x", pady=(0, 8))
        miss = []
        for k, v in self.tools.items():
            fr = tk.Frame(b, bg=C["bg"]); fr.pack(fill="x", pady=2)
            tk.Label(fr, text="✓" if v else "✗", bg=C["bg"], fg=C["ok"] if v else C["err"], font=F.b, width=2).pack(side="left")
            tk.Label(fr, text=k, bg=C["bg"], fg=C["bright"], font=F.b, width=10, anchor="w").pack(side="left")
            tk.Label(fr, text=TOOLS.get(k, ""), bg=C["bg"], fg=C["dim"], font=F.s, anchor="w").pack(side="left")
            if not v and k in info.get("packages", {}):
                miss.append(k)
                Btn(fr, "Install", lambda k=k: (w.destroy(), self._install([k])), F=F, small=True).pack(side="right")
        fr = tk.Frame(b, bg=C["bg"]); fr.pack(fill="x", pady=2)
        tk.Label(fr, text="✓" if self.seurat else "✗", bg=C["bg"], fg=C["ok"] if self.seurat else C["err"], font=F.b, width=2).pack(side="left")
        tk.Label(fr, text="Seurat ≥ 5 (R)", bg=C["bg"], fg=C["bright"], font=F.b, anchor="w").pack(side="left")
        bb = tk.Frame(b, bg=C["bg"]); bb.pack(fill="x", pady=(16, 0))
        if miss and info["available"]:
            Btn(bb, f"Install all missing ({len(miss)})", lambda: (w.destroy(), self._install(miss)), "primary", F=F).pack(side="left")
        elif miss:
            tk.Label(b, text=info["reason"], bg=C["bg"], fg=C["warn"], font=F.s, wraplength=560, justify="left", anchor="w").pack(fill="x", pady=(8, 0))
        Btn(bb, "Close", w.destroy, F=F).pack(side="right")

    def _install(self, names):
        from ..tools import install_tools
        def done():
            self.tools = detect_tools(); self.update_status()
        self._bg("Install " + ", ".join(names), lambda log: install_tools(names, log=log), after=done)

    def palette(self):
        cmds = {"Run": self.run_job, "Dry run": lambda: self.run_job(True), "Choose data folder": lambda: self.choose_data(False),
                "Add another data folder": lambda: self.choose_data(True), "Import sample sheet": self.import_sheet, "Export sample sheet CSV": lambda: self.export_sheet("csv"),
                "Toggle bottom panel": self.toggle_panel, "Toggle side bar": self.toggle_side, "Tools & install": self.show_tools, "Open job": self.open_job, "Save job": self.save_job,
                "Zoom in": lambda: self.zoom(1), "Zoom out": lambda: self.zoom(-1)}
        for s in STEPS: cmds[f"Go to {s[3]}"] = lambda k=s[0]: self.show(k)
        F = self.F; w = tk.Toplevel(self, bg=C["side"], highlightthickness=1, highlightbackground=C["border"]); w.overrideredirect(True)
        w.geometry(f"620x340+{self.winfo_rootx() + self.winfo_width() // 2 - 310}+{self.winfo_rooty() + 60}")
        e = tk.Entry(w, bg=C["input"], fg=C["bright"], insertbackground="white", relief="flat", font=F.f, highlightthickness=1, highlightcolor=C["accent"]); e.pack(fill="x", padx=8, pady=8, ipady=6)
        lb = tk.Listbox(w, bg=C["side"], fg=C["fg"], selectbackground=C["sel"], selectforeground="white", borderwidth=0, font=F.f, activestyle="none", highlightthickness=0)
        lb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        def filt(*_):
            lb.delete(0, "end")
            for k in cmds:
                if e.get().lower() in k.lower(): lb.insert("end", "  " + k)
            if lb.size(): lb.selection_set(0)
        def go(*_):
            s = lb.get(lb.curselection()[0]).strip() if lb.curselection() else None; w.destroy()
            if s: cmds[s]()
        e.bind("<KeyRelease>", lambda ev: None if ev.keysym in ("Up", "Down") else filt()); e.bind("<Return>", go); lb.bind("<Double-1>", go); e.bind("<Escape>", lambda _: w.destroy())
        def mv(d):
            c = (lb.curselection() or (0,))[0]; n = max(0, min(lb.size() - 1, c + d)); lb.selection_clear(0, "end"); lb.selection_set(n); lb.see(n)
        e.bind("<Down>", lambda _: mv(1)); e.bind("<Up>", lambda _: mv(-1)); filt(); e.focus_set()

    # ---- Ask Claude (Claude Code CLI) --------------------------------------------------
    def _build_ask(self):
        fr = tk.Frame(self.panel, bg=C["side"])
        self.ask_out = tk.Text(fr, bg=C["side"], fg="#d4d4d4", font=self.F.m, wrap="word", borderwidth=0, height=8, padx=12, pady=8, highlightthickness=0); self.ask_out.pack(fill="both", expand=True)
        row = tk.Frame(fr, bg=C["side"]); row.pack(fill="x")
        self.ask_in = tk.Entry(row, bg=C["input"], fg=C["bright"], insertbackground="white", relief="flat", font=self.F.f); self.ask_in.pack(side="left", fill="x", expand=True, ipady=6, padx=(8, 6), pady=6)
        self.ask_in.bind("<Return>", lambda e: self.ask_claude())
        Btn(row, "Ask", self.ask_claude, "primary", F=self.F, small=True).pack(side="left", padx=8)
        self.ask_out.insert("end", "Ask Claude Code to change this app in plain English (e.g. \"add a 'donor' column to the sample sheet template\").\n"
                                   "A backup of the app's code is saved first; restart ursoDATA afterwards to see the change. Requires the 'claude' CLI.\n\n")
        return fr

    def ask_claude(self):
        prompt = self.ask_in.get().strip()
        if not prompt: return
        exe = shutil.which("claude")
        if not exe: return self.ask_out.insert("end", "Claude Code CLI ('claude') was not found on PATH. Install it from https://claude.com/claude-code\n")
        pkg = Path(__file__).resolve().parents[1]; bk = __import__("ursodata.paths", fromlist=["x"]).data_home() / "backups" / time.strftime("%Y%m%d-%H%M%S")
        shutil.copytree(pkg, bk, ignore=shutil.ignore_patterns("__pycache__"))
        self.ask_in.delete(0, "end"); self.ask_out.insert("end", f"\n> {prompt}\n(backup: {bk})\n"); self.ask_out.see("end")
        def t():
            try:
                p = subprocess.Popen([exe, "-p", prompt, "--permission-mode", "acceptEdits"], cwd=str(pkg), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for line in p.stdout: self.after(0, lambda l=line: (self.ask_out.insert("end", l), self.ask_out.see("end")))
                p.wait()
            except Exception as e: self.after(0, lambda: self.ask_out.insert("end", f"error: {e}\n"))
        threading.Thread(target=t, daemon=True).start()


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
