"""Parts of a large microscope picture (TIFF, BigTIFF, .btf, .svs, PNG, JPEG) without reading all of it. Only numpy and Pillow are needed."""
from __future__ import annotations
import io
import struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4, 16: 8, 17: 8, 18: 8}
CODE = {1: "B", 3: "H", 4: "I", 6: "b", 8: "h", 9: "i", 11: "f", 12: "d", 13: "I", 16: "Q", 17: "q", 18: "Q"}
KEEP = (530, 532, 317, 338, 339)          # tags that a compressed part needs to be read right
CACHE = 400_000_000                       # bytes of decoded parts that are kept, so that moving around is quick


class BigPicture:
    """size = (width, height); region() returns a part as RGB."""
    def __init__(self, path):
        self.path = Path(path); self._cache = {}; self.levels = []
        with open(self.path, "rb") as f: head = f.read(4)
        if head in (b"II*\0", b"MM\0*", b"II+\0", b"MM\0+"): self._tiff()
        else:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = None
            with Image.open(self.path) as im: self.levels = [dict(w=im.width, h=im.height)]
        self.size = (self.levels[0]["w"], self.levels[0]["h"])

    # ---- TIFF
    def _tiff(self):
        with open(self.path, "rb") as f:
            h = f.read(16); self.e = e = "<" if h[:2] == b"II" else ">"; self.big = big = h[2:4] in (b"+\0", b"\0+"); at = struct.unpack(e + ("Q" if big else "I"), h[8:16] if big else h[4:8])[0]; seen = set(); pages = []
            while at and at not in seen and len(pages) < 100: seen.add(at); t, at = self._ifd(f, at); pages.append(t)
            for s in list(pages[0].get(330, ())) if pages else []: pages.append(self._ifd(f, s)[0])
        for t in pages:
            if 256 not in t or 257 not in t or not (324 in t or 273 in t): continue
            w, h = t[256][0], t[257][0]; tiled = 324 in t; L = dict(w=w, h=h, tw=t[322][0] if tiled else w, th=t[323][0] if tiled else min(h, t.get(278, (h,))[0]), at=t[324] if tiled else t[273], n=t.get(325) if tiled else t.get(279), tiled=tiled, tags=t,
                                                    comp=t.get(259, (1,))[0], spp=t.get(277, (1,))[0], bits=t.get(258, (1,))[0], photo=t.get(262, (1,))[0], planar=t.get(284, (1,))[0])
            if not self.levels: self.levels.append(L); continue
            a = self.levels[0]; k = w / a["w"]          # smaller copies of the first page; labels and other pictures are left out
            if w < self.levels[-1]["w"] and abs(h / a["h"] - k) < .02 * k + 2 / a["h"] and L["spp"] == a["spp"] and L["bits"] == a["bits"]: self.levels.append(L)
        a = self.levels[0] if self.levels else None
        if a is None or a["planar"] != 1 and a["spp"] > 1 or a["bits"] not in (8, 16) or not a["n"]: raise ValueError("This kind of TIFF can't be read. Save it as an 8-bit RGB TIFF, for example with ImageJ or QuPath.")

    def _ifd(self, f, at):
        e, big = self.e, self.big; f.seek(at); n = struct.unpack(e + ("Q" if big else "H"), f.read(8 if big else 2))[0]; w = 20 if big else 12; raw = f.read(n * w); nxt = struct.unpack(e + ("Q" if big else "I"), f.read(8 if big else 4))[0]; out = {}; room = 8 if big else 4
        for i in range(min(n, len(raw) // w)):
            r = raw[i * w:(i + 1) * w]; tag, ty = struct.unpack(e + "HH", r[:4]); c = struct.unpack(e + ("Q" if big else "I"), r[4:4 + room])[0]; size = SIZE.get(ty, 0) * c
            if not size: continue
            d = r[4 + room:]
            if size > room: f.seek(struct.unpack(e + ("Q" if big else "I"), d)[0]); d = f.read(size)
            d = d[:size]
            if ty in CODE and len(d) == size: out[tag] = np.frombuffer(d, e + {"B": "u1", "H": "u2", "I": "u4", "b": "i1", "h": "i2", "i": "i4", "f": "f4", "d": "f8", "Q": "u8", "q": "i8"}[CODE[ty]]).tolist()
            else: out[tag] = d
            if ty == 5: out[tag] = d
        return out, nxt

    def _part(self, f, li, i):
        """One tile or strip, decoded: height x width x colors."""
        if (li, i) in self._cache: return self._cache[(li, i)]
        L = self.levels[li]; h = L["th"] if L["tiled"] else min(L["th"], L["h"] - i * L["th"]); w = L["tw"]; f.seek(L["at"][i]); d = f.read(L["n"][i]); return (d, w, h)

    def _decode(self, L, d, w, h):
        from PIL import Image
        t, e = L["tags"], self.e; many = L["spp"]
        if not d: return np.full((h, w, many), 255, np.uint8)
        if L["comp"] == 1:
            a = np.frombuffer(d, np.uint8 if L["bits"] == 8 else e + "u2")[:h * w * many]; b = np.zeros(h * w * many, a.dtype); b[:len(a)] = a; a = b.reshape(h, w, many)
            if L["photo"] == 6: a = np.asarray(Image.fromarray(a[..., :3], "YCbCr").convert("RGB"))
        elif L["comp"] in (33003, 33005, 34712):
            im = Image.open(io.BytesIO(d)); a = np.asarray(Image.merge("YCbCr", im.split()[:3]).convert("RGB") if L["comp"] == 33003 and len(im.getbands()) >= 3 else im)
        else:                                       # a small TIFF around this part, which Pillow then reads
            tags = {256: ("I", [w]), 257: ("I", [h]), 258: ("H", [L["bits"]] * many), 259: ("H", [L["comp"]]), 262: ("H", [L["photo"]]), 273: ("I", [8]), 277: ("H", [many]), 278: ("I", [h]), 279: ("I", [len(d)]), 284: ("H", [1])}
            tags.update({k: ("H", t[k]) for k in KEEP if k in t and isinstance(t[k], list)})
            extra = d + b"\0" * (len(d) % 2); heap = b""; n = len(tags) + (347 in t); start = 8 + len(extra); after = start + 2 + n * 12 + 4; rows = []
            if 347 in t: tags[347] = ("raw", t[347])
            for k, (c, v) in sorted(tags.items()):
                b = v if c == "raw" and isinstance(v, bytes) else bytes(v) if c == "raw" else struct.pack(e + c * len(v), *v); cnt = len(b) if c == "raw" else len(v); ty = {"I": 4, "H": 3, "raw": 7}[c]
                if len(b) <= 4: q = b.ljust(4, b"\0")
                else: q = struct.pack(e + "I", after + len(heap)); heap += b + b"\0" * (len(b) % 2)
                rows.append(struct.pack(e + "HHI", k, ty, cnt) + q)
            tif = (b"II*\0" if e == "<" else b"MM\0*") + struct.pack(e + "I", start) + extra + struct.pack(e + "H", n) + b"".join(rows) + b"\0\0\0\0" + heap; im = Image.open(io.BytesIO(tif)); a = np.asarray(im.convert("RGB") if im.mode in ("YCbCr", "CMYK", "P", "1") else im)
        a = a[..., None] if a.ndim == 2 else a
        if L["photo"] == 0: a = a.max() - a if a.dtype != np.uint8 else 255 - a
        return a

    def region(self, x0, y0, x1, y1, px=2600, most=60_000_000):
        """The part between these corners (pixels of the full picture), from the smallest copy that still gives px pixels: (RGB, left, top, pixels per full pixel).
        None when that part is too large to read at once."""
        W, H = self.size; x0, x1 = (int(np.clip(v, 0, W)) for v in (np.floor(x0), np.ceil(x1))); y0, y1 = (int(np.clip(v, 0, H)) for v in (np.floor(y0), np.ceil(y1)))
        if x1 <= x0 or y1 <= y0: return None
        li = 0
        for i, L in enumerate(self.levels):
            if max(x1 - x0, y1 - y0) * L["w"] / W >= px: li = i
        L = self.levels[li]; k = L["w"] / W; a0, b0 = int(x0 * k), int(y0 * k); a1, b1 = min(L["w"], int(np.ceil(x1 * k))), min(L["h"], int(np.ceil(y1 * k)))
        if (a1 - a0) * (b1 - b0) > most: return None
        if "at" not in L:
            if "all" not in self._cache:
                from PIL import Image
                Image.MAX_IMAGE_PIXELS = None; self._cache["all"] = np.asarray(Image.open(self.path).convert("RGB"))
            return self._cache["all"][b0:b1, a0:a1], a0 / k, b0 / k, k
        tw, th = L["tw"], L["th"]; across = -(-L["w"] // tw) if L["tiled"] else 1; todo = [(j, i) for j in range(b0 // th, (b1 - 1) // th + 1) for i in range(a0 // tw, (a1 - 1) // tw + 1)]
        if tw * th * L["spp"] * L["bits"] // 8 > 3_000_000_000: raise ValueError("This picture is saved in one large piece. Save it as a tiled TIFF, for example with QuPath.")
        out = np.full((b1 - b0, a1 - a0, L["spp"]), 255, np.uint8 if L["bits"] == 8 else np.uint16)
        def put(ji, a):
            j, i = ji; y, x = j * th - b0, i * tw - a0; ya, xa = max(0, y), max(0, x); yb, xb = min(b1 - b0, y + a.shape[0]), min(a1 - a0, x + a.shape[1]); q = a[ya - y:yb - y, xa - x:xb - x]
            if q.shape[2] < out.shape[2]: out[ya:yb, xa:xb] = q[..., :1] if q.shape[2] == 1 else np.dstack([q, np.full(q.shape[:2] + (out.shape[2] - q.shape[2],), 255, out.dtype)])
            else: out[ya:yb, xa:xb] = q[..., :out.shape[2]]
        with open(self.path, "rb") as f, ThreadPoolExecutor(4) as ex:
            for n in range(0, len(todo), 32):
                some = todo[n:n + 32]; got = [self._part(f, li, j * across + i) for j, i in some]
                for ji, a in zip(some, ex.map(lambda g: g if isinstance(g, np.ndarray) else self._decode(L, *g), got)): put(ji, a); self._cache[(li, ji[0] * across + ji[1])] = a
        size = 0
        for key in reversed(list(self._cache)):
            size += self._cache[key].nbytes
            if size > CACHE: del self._cache[key]
        if out.dtype != np.uint8: top = max(1, float(np.percentile(out[::8, ::8], 99.9))); out = (np.clip(out / top, 0, 1) * 255).astype(np.uint8)
        return (np.repeat(out[..., :1], 3, 2) if out.shape[2] < 3 else out[..., :3]), a0 / k, b0 / k, k
