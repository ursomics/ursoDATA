"""Multi-panel figures (Figure 1 with panels A, B, C ...) from saved Plot studio figures, as in a paper.
Panels in a row get the same height (each keeps its shape), white margins are trimmed, and the figure is made
at one final journal width. Saved as figures/Figure_<n>.png (+ .pdf) and added to the report list."""
from __future__ import annotations
import time
from pathlib import Path

MM = 1 / 25.4
WIDTHS = [(89, "Single column (89 mm)"), (120, "1.5 columns (120 mm)"), (183, "Double column (183 mm)")]


def _trim(im, pad=6):
    """Cut the white margin around a picture."""
    from PIL import ImageChops, Image
    bg = Image.new(im.mode, im.size, (255, 255, 255))
    box = ImageChops.difference(im, bg).getbbox()
    if not box: return im
    l, t, r, b = box
    return im.crop((max(0, l - pad), max(0, t - pad), min(im.width, r + pad), min(im.height, b + pad)))


def _rows(n, ncols):
    import math
    c = int(ncols) if ncols else (1 if n == 1 else 2 if n in (2, 4) else 3)
    c = max(1, min(c, n))
    return [list(range(i, min(i + c, n))) for i in range(0, n, c)], c


def _slots(rows, aspects, W, gap):
    """Justified rows: each row as wide as the figure, its panels the same height; a short last row is not blown up."""
    out = []
    for r in rows:
        a = [aspects[i] for i in r]
        h = (W - gap * (len(r) - 1)) / sum(a)
        if r is rows[-1] and len(rows) > 1:
            h = min(h, max(x[1] for x in out))
        h = min(h, W / 1.3)
        out.append((r, h, [x * h for x in a]))
    return out


def next_number(res):
    from .plots import figures
    used = [int(f["id"].split("_")[1]) for f in figures(res) if f.get("kind") == "composite" and f["id"].split("_")[-1].isdigit()]
    return (max(used) + 1) if used else 1


def compose(res, fig_ids, number=None, title="", ncols=None, width_mm=183, label_size=12, gap_mm=3.0, legend="", lowercase=False, log=print):
    """Put saved figures together as one figure with panel letters. Returns the new figure record."""
    import matplotlib
    import matplotlib.pyplot as plt
    from PIL import Image
    from .plots import figures, _write
    recs = {f["id"]: f for f in figures(res)}
    figs = [recs[i] for i in fig_ids if i in recs and recs[i].get("kind") != "composite"]
    figs = [f for f in figs if f.get("files", {}).get("png") and Path(f["files"]["png"]).exists()]
    if not figs:
        raise ValueError("Pick at least one saved figure for the panels (save figures in the Plot studio first).")
    number = int(number or next_number(res))
    imgs = [_trim(Image.open(f["files"]["png"]).convert("RGB")) for f in figs]
    aspects = [im.width / im.height for im in imgs]
    letters = [chr((97 if lowercase else 65) + i) for i in range(len(figs))]
    W = max(40.0, float(width_mm)) * MM; gap = max(0.0, float(gap_mm)) * MM; lab_h = label_size * 1.3 / 72
    rows, c = _rows(len(figs), ncols)
    plan = _slots(rows, aspects, W, gap)
    H = sum(h + lab_h for _, h, _ in plan) + gap * (len(plan) - 1)
    with matplotlib.rc_context({"font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"]}):
        fig = plt.figure(figsize=(W, H)); y = 0.0
        for r, h, ws in plan:
            x = (W - (sum(ws) + gap * (len(r) - 1))) / 2   # a short row is centred
            for i, w in zip(r, ws):
                top = y + lab_h
                ax = fig.add_axes([x / W, 1 - (top + h) / H, w / W, h / H]); ax.imshow(imgs[i], aspect="auto", interpolation="lanczos"); ax.set_axis_off()
                fig.text(x / W, 1 - y / H, letters[i], fontsize=label_size, fontweight="bold", va="top", ha="left")
                x += w + gap
            y += lab_h + h + gap
        d = res.outdir / "figures"; d.mkdir(parents=True, exist_ok=True)
        base = f"Figure_{number}"; files = {}
        for ext in ("png", "pdf"):
            p = d / f"{base}.{ext}"; fig.savefig(p, dpi=600, facecolor="white"); files[ext] = str(p)
        plt.close(fig)
    parts = list(dict.fromkeys(f["title"].split(" by ")[0].strip() for f in figs))
    parts = [parts[0]] + [x[:1].lower() + x[1:] if x[:2] != x[:2].upper() else x for x in parts[1:]]
    auto = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    t = (title or "").strip() or auto
    cap = (legend or "").strip() or " ".join(f"({L}) {f.get('caption') or f['title']}".strip() for L, f in zip(letters, figs))
    rec = dict(id=base, kind="composite", title=f"Figure {number}. {t}", caption=cap, files=files, panels=[f["id"] for f in figs],
               ncols=c, size_mm=[round(W / MM), round(H / MM)], args={}, style={}, at=time.strftime("%Y-%m-%d %H:%M"))
    _write(res, [r for r in figures(res) if r["id"] != base] + [rec])
    log(f"Made {base} ({rec['size_mm'][0]} × {rec['size_mm'][1]} mm): " + ", ".join(f"{L} = {f['id']}" for L, f in zip(letters, figs)))
    return rec
