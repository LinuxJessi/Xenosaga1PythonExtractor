#!/usr/bin/env python3
"""teximport.py — edited PNGs back into a copy of the disc (texture import).

``browse --kinds textures`` decodes every ``.xtx`` sheet to a PNG. Edit a
PNG in any paint program, give the folder to ``texture-import``, and every
PNG that differs from what the disc decodes to is written back into a copy
of the image. A PNG that matches the disc is ignored, so a folder holding
only the edited files works the same as the whole tree.

What it reads: ``<tree>/chainN/<toc path>.png`` for the object
``<toc path>.xtx`` on chain N — the layout ``browse`` writes under
``browse/textures_png`` (give that folder, the ``browse`` folder or the
``extract`` output folder). The pictures ``browse`` lifts out of other
containers (``textures_png/_embedded``) are not read; see "copies" below.

How a pixel goes back. An Episode I sheet is a block of GS memory: 8-bit
indices, the 256-colour palettes (CLUTs) that colour them parked as 16x16
tiles in the same block, and here and there true-colour regions
(docs/FORMATS.md). Nothing in the file says which palette colours which
region; the model that uses the sheet does (``.lex`` materials), or the
overlay that draws it, and where neither is known the exporter picks one by
how the result looks. The importer therefore works from the export itself:

1. The object is decoded exactly as ``browse`` decodes it (same model
   files beside it, same overlay hints when ``--code`` is given).
2. Every pixel of that decode is *explained*: it is the colour its index
   has in one of the palette tiles of the sheet (the tile is found, with a
   vote over the 16x16 block when several tiles fit), or the true-colour
   pixel stored at that place, or part of a blanked palette tile.
3. An edited pixel explained by a palette gets the index of the nearest
   colour in that palette (the same index when the colour is in it: a
   repaint with the sheet's own colours is exact). An edited true-colour
   pixel is stored as it is; one stored pixel covers 2x2 picture pixels,
   so the block's top-left pixel decides. Palettes are not changed: other
   regions and other sheets share them.
4. The new object is decoded again. Every pixel that was not edited must
   come out as before and every edited one as planned; if not (the
   exporter's palette choice for some block moved with the new pixels) the
   sheet is refused and nothing is written for it.

Refused, with the reason printed: a PNG of another size; edits on pixels
no palette explains or on a palette tile; edits where the palette was
*guessed* by the exporter rather than named by the embedded tile, a model
material or an overlay descriptor (``--guessed`` allows them: the picture
will match the PNG in this kit's decode, which is not proof the game uses
that palette there); grayscale exports (no palette was found at all).

Copies. The disc stores many pictures more than once. After the edit, every
other ``.xtx`` object with the same bytes gets the same new bytes, and so
does every byte-identical copy found inside another object (``--sweep
files``, the default; ``--sweep none`` writes only the named object).
Copies inside the compressed members of scene archives (``scene\\cf*.a``
and the like) are found and counted but not written: the archive's member
table is not rebuilt by this kit. The report says where they are.

    python teximport.py --iso GAME.iso --tree EDITED --out MODDED.iso [--dry-run]
    python teximport.py --iso GAME.iso --verify-roundtrip [--limit N]
    python teximport.py --self-test
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import arx                                                 # noqa: E402
import browse                                              # noqa: E402
import statfont                                            # noqa: E402
from chains import CHAINS, ChainReader, available_chains    # noqa: E402
from iso9660 import IsoImage                               # noqa: E402
from pngread import PngError, read_png                     # noqa: E402
from toc import parse_toc                                  # noqa: E402

MAX_CANDIDATES = 96           # palette tiles tried per sheet (named ones first)
_NO_CARRIER = ("pss", "ipu", "vds", "vdm", "jpg", "jpeg", "txt", "uml", "evt", "swd", "smd")


class TexImportError(ValueError):
    pass


# --- explaining a decode ---------------------------------------------------------------

def _t8_offsets(w: int, h: int, tw: int) -> np.ndarray:
    """Canvas byte offset of every PSMT8 index pixel (statfont._t8_offset, as an array)."""
    y, x = np.mgrid[0:h, 0:w]
    block_row = (y & ~0xF) * tw
    swap = (((y + 2) >> 2) & 1) * 4
    col_row = ((((y & ~3) >> 1) + (y & 1)) & 7) * tw * 2
    return block_row + (x & ~0xF) * 2 + col_row + ((x + swap) & 7) * 4 + ((y >> 1) & 1) + ((x >> 2) & 2)


def _block_support(match: np.ndarray, size: int = 16) -> np.ndarray:
    """For each pixel, how many pixels of its ``size`` block ``match`` holds."""
    h, w = match.shape
    hh, ww = -(-h // size) * size, -(-w // size) * size
    pad = np.zeros((hh, ww), np.int32)
    pad[:h, :w] = match
    sums = pad.reshape(hh // size, size, ww // size, size).sum(axis=(1, 3))
    return np.repeat(np.repeat(sums, size, axis=0), size, axis=1)[:h, :w]


@dataclass
class Sheet:
    """One decoded .xtx with every pixel explained."""
    data: bytes
    w: int
    h: int
    rgba: np.ndarray                       # (h, w, 4) the decode
    source: str                            # browse's palette source
    canvas: bytearray
    clen: int
    subs: list
    off: np.ndarray                        # (h, w) canvas byte offset of each index
    idx: np.ndarray                        # (h, w) the indices
    cls: np.ndarray                        # (h, w) palette number >= 0, -1 true colour, -2 blank, -3 unexplained
    palettes: List[np.ndarray]             # (256, 4) each, display colours
    tiles: List[Tuple[int, int]]           # canvas coordinates of each palette's tile
    named: List[bool]                      # the palette is named by the file, a model or an overlay
    raw_named: np.ndarray                  # (h, w) true-colour pixel inside a rect a model names
    args: tuple = field(default=())        # (lexes, cbps, rects) the decode was called with


def explain(data: bytes, lexes: Sequence[bytes] = (), cbps=None, rects=None) -> Optional[Sheet]:
    """Decode ``data`` as browse does and explain every pixel. None when the
    object does not decode."""
    lexes = list(lexes)
    dec = browse.decode_xtx(data, lexes, cbps, rects)
    if dec is None:
        return None
    w, h, rgba, source = dec
    out = np.frombuffer(rgba, np.uint8).reshape(h, w, 4)
    canvas, clen, subs = statfont.xtx_canvas(data)
    cv = np.frombuffer(bytes(canvas), np.uint8)
    off = _t8_offsets(w, h, clen * 2)
    idx = cv[off]

    # palette tiles: the ones something names first, then every tile that reads as a CLUT
    cands: List[Tuple[Tuple[int, int], bool]] = []

    def add(xy, named):
        if all(xy != c[0] for c in cands):
            cands.append((xy, named))

    placed = []
    for sw, _bw, sh, gs, _addr in subs:
        placed.append((sw, sh, (gs % (clen * 32)) // 32, (gs // (clen * 32)) * 32))
    if len(subs) > 1:
        for sw, sh, x0, y0 in placed:
            if sw == 16 and sh == 16:
                add((x0, y0), True)
    for lx in lexes:
        for palx, paly, *_ in browse.lex_materials(lx):
            add((palx, paly), True)
    for cbp in cbps or ():
        add(browse._cbp_to_xy(cbp, clen), True)
    for _pal, xy in browse._scan_for_clut(canvas, clen):
        if len(cands) >= MAX_CANDIDATES:
            break
        add(xy, False)

    palettes, tiles, named, scores = [], [], [], []
    seen: Dict[bytes, int] = {}
    for prio, (xy, is_named) in enumerate(cands):
        pal = browse._clut_at(canvas, clen, *xy)
        if pal is None:
            continue
        p = np.frombuffer(b"".join(pal), np.uint8).reshape(256, 4)
        key = p.tobytes()
        if key in seen:
            if is_named:
                named[seen[key]] = True
            continue
        match = (p[idx] == out).all(axis=2)
        if not match.any():
            continue
        seen[key] = len(palettes)
        palettes.append(p)
        tiles.append(xy)
        named.append(is_named)
        # a pixel takes the palette that explains most of its 16x16 block; ties go
        # to the palette met first (the named ones)
        scores.append(np.where(match, _block_support(match) * 256 + (255 - min(prio, 255)), -1))

    cls = np.full((h, w), -3, np.int32)
    best = np.full((h, w), -1, np.int64)
    for k, sc in enumerate(scores):
        take = sc > best
        cls[take] = k
        best[take] = sc[take]

    # true colour: the stored CT32 pixel, each covering 2x2 picture pixels
    y, x = np.mgrid[0:h, 0:w]
    c32 = cv.reshape(clen, clen, 4)[np.minimum(y // 2, clen - 1), np.minimum(x // 2, clen - 1)].copy()
    c32[..., 3] = np.minimum(c32[..., 3].astype(np.int32) * 2, 255).astype(np.uint8)
    is_raw = (c32 == out).all(axis=2)
    raw_score = np.where(is_raw, _block_support(is_raw) * 256 + 128, -1)
    take = raw_score > best
    cls[take] = -1
    raw_named = np.zeros((h, w), bool)
    for lx in lexes:
        for cu0, cu1, cv0, cv1, _lash in browse.lex_truecolor_rects(lx):
            raw_named[max(0, cv0 * 2):max(0, cv1 * 2), max(0, cu0 * 2):max(0, cu1 * 2)] = True
    # blanked palette tiles: transparent black that nothing else explains
    cls[(cls == -3) & (out == 0).all(axis=2)] = -2
    return Sheet(data, w, h, out, source, canvas, clen, subs, off, idx, cls, palettes, tiles, named, raw_named,
                 (lexes, cbps, rects))


# --- encoding an edit ------------------------------------------------------------------

@dataclass
class Result:
    data: Optional[bytes]                  # the new object, None when nothing is written
    edited: int = 0
    exact: int = 0                         # edited pixels whose colour is in the palette / stored as given
    max_err: int = 0                       # largest per-channel difference of a quantised pixel
    problem: str = ""
    planned: Optional[np.ndarray] = None   # (h, w, 4) what the new object decodes to


def _same(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pixel equality under the alpha-0 rule (fully transparent pixels are equal whatever their colour)."""
    return (a == b).all(axis=2) | ((a[..., 3] == 0) & (b[..., 3] == 0))


def _nearest(px: np.ndarray, pal: np.ndarray) -> np.ndarray:
    """Index of the nearest palette colour for each pixel (n, 4): exact matches
    first, else least squared distance with alpha weighted like a colour channel."""
    out = np.empty(len(px), np.int64)
    p = pal.astype(np.int32)
    for i in range(0, len(px), 4096):
        d = ((px[i:i + 4096, None, :].astype(np.int32) - p[None, :, :]) ** 2).sum(axis=2)
        out[i:i + 4096] = d.argmin(axis=1)
    return out


def encode(sheet: Sheet, target: np.ndarray, guessed: bool = False) -> Result:
    """Write ``target`` (h, w, 4) into the sheet. -> Result (data None = no change or refused)."""
    if target.shape != sheet.rgba.shape:
        return Result(None, problem=f"the PNG is {target.shape[1]}x{target.shape[0]}, the sheet decodes to "
                                    f"{sheet.w}x{sheet.h}")
    diff = ~_same(target, sheet.rgba)
    n = int(diff.sum())
    if not n:
        return Result(None)
    if sheet.source == "gray":
        return Result(None, n, problem="no palette was found for this sheet (it is exported in grayscale)")
    cls = sheet.cls
    bad = diff & (cls <= -2)
    if bad.any():
        ys, xs = np.nonzero(bad)
        what = "a palette tile" if (cls[bad] == -2).all() else "pixels no palette of the sheet explains"
        return Result(None, n, problem=f"{int(bad.sum())} edited pixels are on {what} (first at {xs[0]},{ys[0]})")
    if not guessed:
        unsure = np.zeros_like(diff)
        for k, is_named in enumerate(sheet.named):
            if not is_named:
                unsure |= diff & (cls == k)
        unsure |= diff & (cls == -1) & ~sheet.raw_named
        if unsure.any():
            ys, xs = np.nonzero(unsure)
            return Result(None, n, problem=f"{int(unsure.sum())} edited pixels are in a region whose palette the "
                                           f"exporter guessed (first at {xs[0]},{ys[0]}); --guessed writes them anyway")
    canvas = bytearray(sheet.canvas)
    cv = np.frombuffer(canvas, np.uint8)       # a view: writes go to the bytearray
    planned = sheet.rgba.copy()
    # canvas bytes that hold the palettes in use: an index written there would recolour them
    guard = np.zeros(len(canvas), bool)
    for k in sorted(set(int(v) for v in np.unique(cls) if v >= 0)):
        tx, ty = sheet.tiles[k]
        for row in range(16):
            o = ((ty + row) * sheet.clen + tx) * 4
            guard[o:o + 64] = True
    exact = 0
    max_err = 0
    for k, pal in enumerate(sheet.palettes):
        m = diff & (cls == k)
        if not m.any():
            continue
        offs = sheet.off[m]
        if guard[offs].any():
            return Result(None, n, problem="edited pixels lie on the bytes of a palette the sheet uses")
        want = target[m]
        new = _nearest(want, pal)
        got = pal[new]
        exact += int((got == want).all(axis=1).sum())
        if len(want):
            max_err = max(max_err, int(np.abs(got.astype(np.int32) - want.astype(np.int32)).max()))
        cv[offs] = new.astype(np.uint8)
        planned[m] = got
    m = diff & (cls == -1)
    if m.any():
        ys, xs = np.nonzero(m)
        by, bx = np.unique(np.stack([ys // 2, xs // 2], axis=1), axis=0).T
        src = target[np.minimum(by * 2, sheet.h - 1), np.minimum(bx * 2, sheet.w - 1)].astype(np.int32)
        stored = src.copy()
        stored[:, 3] = np.minimum((src[:, 3] + 1) // 2, 128)
        o = (by * sheet.clen + bx) * 4
        if guard[o].any():
            return Result(None, n, problem="edited true-colour pixels lie on the bytes of a palette the sheet uses")
        for c in range(4):
            cv[o + c] = stored[:, c].astype(np.uint8)
        shown = stored.copy()
        shown[:, 3] = np.minimum(stored[:, 3] * 2, 255)
        for dy in (0, 1):
            for dx in (0, 1):
                yy, xx = by * 2 + dy, bx * 2 + dx
                ok = (yy < sheet.h) & (xx < sheet.w)
                planned[yy[ok], xx[ok]] = shown[ok].astype(np.uint8)
        d = np.abs(planned[m].astype(np.int32) - target[m].astype(np.int32))
        exact += int((d.max(axis=1) == 0).sum())
        max_err = max(max_err, int(d.max()))
    new_data = statfont.xtx_store(sheet.data, canvas, sheet.subs)
    lexes, cbps, rects = sheet.args
    again = browse.decode_xtx(new_data, lexes, cbps, rects)
    if again is None or (again[0], again[1]) != (sheet.w, sheet.h):
        return Result(None, n, problem="the new object does not decode to the same size")
    got = np.frombuffer(again[2], np.uint8).reshape(sheet.h, sheet.w, 4)
    wrong = ~_same(got, planned)
    if wrong.any():
        ys, xs = np.nonzero(wrong)
        return Result(None, n, problem=f"decoding the new object, {int(wrong.sum())} pixels do not come out as "
                                       f"planned (first at {xs[0]},{ys[0]}): the exporter's palette choice for "
                                       f"that block depends on the pixels edited")
    return Result(new_data, n, exact, max_err, planned=planned)


# --- the disc --------------------------------------------------------------------------

class Disc:
    """Read access to the image's TOC objects (uncompressed content)."""

    def __init__(self, iso_path: str):
        self.path = str(iso_path)
        self.iso = IsoImage(iso_path)
        self.readers = {}
        self.entries: Dict[Tuple[int, str], object] = {}
        self.by_dir: Dict[Tuple[int, str], List[str]] = {}
        for chain in available_chains(self.iso):
            self.readers[chain] = ChainReader(self.iso, chain)
            for e in parse_toc(self.readers[chain].toc_bytes(), CHAINS[chain][0]):
                key = (chain, e.path.lower())
                self.entries[key] = e
                d = e.path.lower().rsplit("\\", 1)[0] if "\\" in e.path else ""
                self.by_dir.setdefault((chain, d), []).append(e.path.lower())

    def close(self) -> None:
        self.iso.close()

    def read(self, chain: int, path: str) -> bytes:
        e = self.entries[(chain, path.lower())]
        raw = b"".join(self.readers[chain].read_iter(e.byte_offset, e.size))
        return arx.decompress(raw) if e.compressed else raw

    def lexes_for(self, chain: int, path: str) -> List[bytes]:
        """The model files browse pairs with a sheet: its own ``.lex``, then the
        ``.lex`` files of the folder that have no sheet of their own and whose
        name starts with this sheet's (the longest such sheet wins)."""
        p = path.lower()
        d = p.rsplit("\\", 1)[0] if "\\" in p else ""
        stem = p.rsplit("\\", 1)[-1][:-4]
        names = self.by_dir.get((chain, d), [])
        base = lambda n: n.rsplit("\\", 1)[-1]
        xtx_stems = [base(n)[:-4] for n in names if n.endswith(".xtx")]
        out = []
        own = p[:-4] + ".lex"
        if (chain, own) in self.entries:
            out.append(self.read(chain, own))
        for n in sorted(names):
            if not n.endswith(".lex"):
                continue
            ls = base(n)[:-4]
            if ls in xtx_stems:
                continue
            owners = [t for t in xtx_stems if ls.startswith(t)]
            if owners and max(owners, key=len) == stem:
                out.append(self.read(chain, n))
        return out


def overlay_hints(code_dir: Optional[str]):
    """({sheet file name: [cbp]}, {sheet file name: [descriptor]}) from an
    ``extract --code`` folder, as browse builds them; empty without one."""
    if not code_dir:
        return {}, {}
    rect_index = browse.scan_ovl_descriptors(Path(code_dir))
    cbp_index: Dict[str, List[int]] = {}
    for name, descs in rect_index.items():
        cbps = cbp_index.setdefault(name, [])
        for d in descs:
            if d[4] not in cbps:
                cbps.append(d[4])
    return cbp_index, rect_index


def find_root(tree: str) -> Path:
    """The folder that holds ``chainN`` sub-folders of PNGs."""
    t = Path(tree)
    for cand in (t, t / "textures_png", t / "browse" / "textures_png"):
        if any((cand / f"chain{c}").is_dir() for c in CHAINS):
            return cand
    raise TexImportError(f"{tree}: no chain0/chain1/chain2 folder of PNGs here, in textures_png or in "
                         f"browse/textures_png")


def scan_tree(tree: str) -> List[Tuple[int, str, Path]]:
    """(chain, toc path of the .xtx, PNG file) for every PNG of the tree."""
    root = find_root(tree)
    out = []
    for chain in sorted(CHAINS):
        base = root / f"chain{chain}"
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*.png")):
            rel = f.relative_to(base)
            out.append((chain, "\\".join(rel.with_suffix(".xtx").parts), f))
    return out


@dataclass
class Edit:
    chain: int
    path: str
    file: str
    result: Result
    old: bytes = b""


def plan(disc: Disc, tree: str, guessed: bool = False, code_dir: Optional[str] = None, log=print) -> List[Edit]:
    cbp_index, rect_index = overlay_hints(code_dir)
    edits: List[Edit] = []
    files = scan_tree(tree)
    unknown = 0
    for chain, path, f in files:
        if (chain, path.lower()) not in disc.entries:
            unknown += 1
            log(f"  ? {f}: no object chain{chain} {path} on this disc")
            continue
        try:
            w, h, rgba = read_png(f.read_bytes())
        except PngError as e:
            edits.append(Edit(chain, path, str(f), Result(None, problem=f"not a readable PNG ({e})")))
            continue
        data = disc.read(chain, path)
        name = path.lower().rsplit("\\", 1)[-1]
        # the cheap test first: a PNG identical to the plain decode is not an edit
        lexes = disc.lexes_for(chain, path)
        dec = browse.decode_xtx(data, lexes, cbp_index.get(name), rect_index.get(name))
        if dec is None:
            edits.append(Edit(chain, path, str(f), Result(None, problem="the object does not decode")))
            continue
        target = np.frombuffer(rgba, np.uint8).reshape(h, w, 4)
        if (w, h) == (dec[0], dec[1]) and _same(target, np.frombuffer(dec[2], np.uint8).reshape(h, w, 4)).all():
            continue
        sheet = explain(data, lexes, cbp_index.get(name), rect_index.get(name))
        res = encode(sheet, target, guessed)
        edits.append(Edit(chain, path, str(f), res, data))
    log(f"{len(files)} PNGs read" + (f", {unknown} with no object on the disc" if unknown else "")
        + f": {sum(1 for e in edits if e.result.data)} to write, "
          f"{sum(1 for e in edits if e.result.problem)} refused, the rest unchanged")
    return edits


def sweep(disc: Disc, edits: List[Edit], log=print):
    """Byte-identical copies of the edited objects elsewhere on the disc.
    -> (replacements {(chain, path): new bytes}, [(where, what)] copies not written)."""
    olds = {e.old: e for e in edits if e.result.data}
    repl: Dict[Tuple[int, str], bytes] = {}
    skipped: List[Tuple[str, str]] = []
    named = {(e.chain, e.path.lower()) for e in edits}
    n = 0
    for (chain, path), entry in sorted(disc.entries.items()):
        if (chain, path) in named or entry.ext.lower() in _NO_CARRIER:
            continue
        data = disc.read(chain, path)
        n += 1
        if n % 2000 == 0:
            log(f"  ... {n} objects compared")
        if data in olds:
            repl[(chain, entry.path)] = olds[data].result.data
            continue
        if len(data) < min(len(o) for o in olds):
            continue
        new = None
        for old, e in olds.items():
            if old in (new if new is not None else data):
                new = (new if new is not None else data).replace(old, e.result.data)
        if new is not None:
            repl[(chain, entry.path)] = new
        if arx.MAGIC in data:
            for o, _span, payload in browse.iter_arx_containers(data):
                for old, e in olds.items():
                    if old in payload:
                        skipped.append((f"chain{chain} {entry.path} (compressed member at 0x{o:x})",
                                        f"chain{e.chain} {e.path}"))
    return repl, skipped


def run(iso_path: str, tree: str, out: Optional[str], dry_run: bool = False, guessed: bool = False,
        sweep_mode: str = "files", code_dir: Optional[str] = None, grow: bool = False, log=print) -> int:
    from repack import patch_iso
    if out and Path(out).resolve() == Path(iso_path).resolve():
        raise TexImportError("--out is the image given with --iso; the original is never written")
    if not out and not dry_run:
        raise TexImportError("give --out (the patched copy to write) or --dry-run")
    disc = Disc(iso_path)
    try:
        edits = plan(disc, tree, guessed, code_dir, log)
        for e in edits:
            r = e.result
            if r.problem:
                log(f"  refused  chain{e.chain} {e.path}: {r.problem}")
            elif r.data:
                log(f"  write    chain{e.chain} {e.path}: {r.edited} pixels edited, {r.exact} exact, "
                    f"{r.edited - r.exact} to the nearest palette colour (largest channel error {r.max_err})")
        todo = {(e.chain, e.path): e.result.data for e in edits if e.result.data}
        skipped: List[Tuple[str, str]] = []
        if todo and sweep_mode != "none":
            log("looking for copies of the edited sheets ...")
            repl, skipped = sweep(disc, edits, log)
            for (chain, path) in sorted(repl):
                log(f"  copy     chain{chain} {path}")
            todo.update(repl)
            for where, what in skipped:
                log(f"  NOT WRITTEN  a copy of {what} inside {where}")
    finally:
        disc.close()
    refused = sum(1 for e in edits if e.result.problem)
    if not todo:
        log("nothing to write" + (f" ({refused} refused)" if refused else ""))
        return 1 if refused else 0
    if dry_run:
        log(f"dry run: {len(todo)} objects would be written" + (f", {refused} PNGs refused" if refused else ""))
        return 1 if refused else 0
    tmp = Path(str(out) + ".part")
    log(f"copying {Path(iso_path).name} -> {tmp.name} ...")
    shutil.copyfile(iso_path, tmp)
    try:
        patch_iso(tmp, todo, verbose=False, grow=grow)
        # read every object back out of the copy before it takes the --out name
        back = Disc(str(tmp))
        try:
            for (chain, path), data in todo.items():
                if back.read(chain, path) != data:
                    raise TexImportError(f"chain{chain} {path} does not read back from the copy")
        finally:
            back.close()
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(tmp, out)
    log(f"wrote {out}: {len(todo)} objects" + (f"; {refused} PNGs refused" if refused else "")
        + (f"; {len(skipped)} copies inside compressed archive members were not written" if skipped else ""))
    return 1 if refused else 0


# --- proofs ----------------------------------------------------------------------------

def _probe(sheet: Sheet, rng) -> Optional[np.ndarray]:
    """A test edit of a sheet: an 8x8 patch in a region a named palette colours,
    half repainted with other colours of that palette, half with colours that
    are not in it. None when the sheet has no such region."""
    ok = np.zeros(sheet.cls.shape, bool)
    for k, is_named in enumerate(sheet.named):
        if is_named:
            ok |= sheet.cls == k
    h, w = ok.shape
    for _ in range(200):
        y, x = int(rng.integers(0, max(1, h - 8))), int(rng.integers(0, max(1, w - 8)))
        if ok[y:y + 8, x:x + 8].all() and len(np.unique(sheet.cls[y:y + 8, x:x + 8])) == 1:
            pal = sheet.palettes[int(sheet.cls[y, x])]
            target = sheet.rgba.copy()
            target[y:y + 8, x:x + 4] = pal[rng.integers(0, 256, (8, 4))]
            noise = rng.integers(0, 256, (8, 4, 4)).astype(np.uint8)
            noise[..., 3] = 255
            target[y:y + 8, x + 4:x + 8] = noise
            return target
    return None


def verify_roundtrip(iso_path: str, limit: int = 40, seed: int = 1, log=print) -> int:
    """On sheets of the disc: (1) the canvas written back unchanged gives the
    object's own bytes; (2) every pixel of the decode is explained; (3) the
    decode itself imports as no change; (4) a test edit lands: the new object
    decodes to the planned picture and nowhere else differs."""
    rng = np.random.default_rng(seed)
    disc = Disc(iso_path)
    bad: List[str] = []
    stats = {"sheets": 0, "identity": 0, "pixels": 0, "explained": 0, "noop": 0, "probed": 0, "landed": 0,
             "refused": 0, "no_named_region": 0, "undecodable": 0}
    reasons: Dict[str, int] = {}
    try:
        names = sorted(k for k, e in disc.entries.items() if e.ext.lower() == "xtx")
        pick = names if limit <= 0 or limit >= len(names) else \
            [names[i] for i in sorted(rng.choice(len(names), limit, replace=False))]
        for n, (chain, path) in enumerate(pick, 1):
            data = disc.read(chain, path)
            sheet = explain(data, disc.lexes_for(chain, path))
            if sheet is None:
                stats["undecodable"] += 1
                continue
            stats["sheets"] += 1
            if statfont.xtx_store(data, sheet.canvas, sheet.subs) == data:
                stats["identity"] += 1
            else:
                bad.append(f"chain{chain} {path}: the canvas written back is not the object")
            stats["pixels"] += sheet.w * sheet.h
            stats["explained"] += int((sheet.cls != -3).sum())
            r = encode(sheet, sheet.rgba.copy())
            if r.data is None and not r.problem and not r.edited:
                stats["noop"] += 1
            else:
                bad.append(f"chain{chain} {path}: its own decode is not a no-op ({r.problem or r.edited})")
            target = _probe(sheet, rng)
            if target is None:
                stats["no_named_region"] += 1
            else:
                stats["probed"] += 1
                r = encode(sheet, target)
                if r.data:
                    # encode() has already decoded the new object and compared it with the plan
                    stats["landed"] += 1
                else:
                    stats["refused"] += 1
                    key = r.problem.split(",")[-1].split(":")[-1].strip()[:70] if r.problem else "?"
                    reasons[key] = reasons.get(key, 0) + 1
            if n % 10 == 0:
                log(f"  {n}/{len(pick)} sheets")
    finally:
        disc.close()
    pct = 100.0 * stats["explained"] / max(1, stats["pixels"])
    log(f"{stats['sheets']} sheets decoded ({stats['undecodable']} do not decode): "
        f"{stats['identity']} write back byte-identical; {stats['explained']:,} of {stats['pixels']:,} pixels "
        f"explained ({pct:.2f}%); {stats['noop']} import their own decode as no change")
    log(f"test edits: {stats['probed']} sheets have a region a named palette colours "
        f"({stats['no_named_region']} do not): {stats['landed']} edits landed and decode as planned, "
        f"{stats['refused']} were refused" + (f" ({reasons})" if reasons else ""))
    for b in bad[:10]:
        log("FAIL " + b)
    return 1 if bad else 0


def _synthetic_xtx(rng) -> bytes:
    """A hand-made sheet: one 128x128 CT32 sub-image at the origin (the indices
    of a 256x256 picture) and its palette parked as a 16x16 tile beside it."""
    w = h = 128
    pal = rng.integers(0, 256, (256, 4)).astype(np.uint8)
    pal[:, 3] = 0x80
    pal[:, :3] = (np.arange(256)[:, None] * np.array([1, 3, 7]) % 256).astype(np.uint8)
    img = rng.integers(0, 256, (h, w, 4)).astype(np.uint8)
    hdr_addr = 0x10
    a0 = hdr_addr + 2 * 20
    a1 = a0 + 32 + w * h * 4
    total = a1 + 32 + 16 * 16 * 4
    out = bytearray(total)
    out[:4] = b"XTX\x00"
    struct.pack_into("<III", out, 4, total, 2, hdr_addr)
    struct.pack_into("<HHHxxIII", out, hdr_addr, w, 4, h, 0, w * h * 4, a0)
    # the tile parked at canvas (128, 0): gs offset 32 per pixel column
    struct.pack_into("<HHHxxIII", out, hdr_addr + 20, 16, 4, 16, 128 * 32, 16 * 16 * 4, a1)
    out[a0 + 32:a0 + 32 + w * h * 4] = img.tobytes()
    # CSM1 storage order is its own inverse: swap the same entries browse._clut_at swaps
    st = pal.copy()
    for g in range(8):
        for j in range(8):
            k, m = g * 32 + 8 + j, g * 32 + 16 + j
            st[[k, m]] = st[[m, k]]
    out[a1 + 32:a1 + 32 + 1024] = st.tobytes()
    return bytes(out)


def self_test(iso_path: Optional[str] = None) -> int:
    bad: List[str] = []
    rng = np.random.default_rng(5)
    data = _synthetic_xtx(rng)
    sheet = explain(data)
    if sheet is None:
        bad.append("the hand-made sheet does not decode")
    else:
        if sheet.source != "embedded" or (sheet.cls != 0).any() or not sheet.named[0]:
            bad.append(f"hand-made sheet: source {sheet.source}, classes {np.unique(sheet.cls)}")
        if statfont.xtx_store(data, sheet.canvas, sheet.subs) != data:
            bad.append("hand-made sheet: canvas does not write back")
        if encode(sheet, sheet.rgba.copy()).data is not None:
            bad.append("hand-made sheet: its own decode is not a no-op")
        t = sheet.rgba.copy()
        t[10:20, 30:50] = sheet.palettes[0][7]                 # a palette colour: exact
        t[40, 40] = (1, 2, 3, 255)                             # not in the palette: nearest
        r = encode(sheet, t)
        if r.data is None or r.edited != int((~_same(t, sheet.rgba)).sum()) or r.exact < r.edited - 1:
            bad.append(f"hand-made sheet: edit refused or miscounted ({r.problem}, {r.edited}, {r.exact})")
        else:
            again = browse.decode_xtx(r.data)
            got = np.frombuffer(again[2], np.uint8).reshape(sheet.h, sheet.w, 4)
            if not (got[10:20, 30:50] == sheet.palettes[0][7]).all() or not _same(got, r.planned).all():
                bad.append("hand-made sheet: the edit does not decode as planned")
            changed = ~_same(got, sheet.rgba)
            changed[10:20, 30:50] = False
            changed[40, 40] = False
            if changed.any():
                bad.append("hand-made sheet: pixels outside the edit changed")
        small = np.zeros((4, 4, 4), np.uint8)
        if not encode(sheet, small).problem:
            bad.append("a PNG of another size is not refused")
    print("teximport: hand-made sheet (explain, no-op, exact and nearest edits, refusals) "
          + ("WRONG" if bad else "ok"))
    if iso_path:
        rc = verify_roundtrip(iso_path, limit=12, log=lambda s: print("teximport: " + s.strip()))
        if rc:
            bad.append("round trip on the disc")
    for b in bad:
        print("FAIL", b)
    print("teximport: self-test " + ("FAILED" if bad else "ok"))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iso")
    ap.add_argument("--tree", help="folder of edited PNGs (a browse/textures_png tree)")
    ap.add_argument("--out", help="patched copy of the image to write")
    ap.add_argument("--dry-run", action="store_true", help="report what would be written; write nothing")
    ap.add_argument("--guessed", action="store_true",
                    help="also write edits where the exporter guessed the palette")
    ap.add_argument("--sweep", choices=("files", "none"), default="files",
                    help="files: also write byte-identical copies in other objects (default); none: only the "
                         "named objects")
    ap.add_argument("--code", help="the extract --code folder (browse/code), when the PNGs were exported with it")
    ap.add_argument("--grow", action="store_true",
                    help="relocate an object that no longer fits its sectors after recompression")
    ap.add_argument("--verify-roundtrip", action="store_true")
    ap.add_argument("--limit", type=int, default=40, help="sheets --verify-roundtrip samples (0 = all)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test(a.iso)
        if not a.iso:
            ap.error("--iso is required")
        if a.verify_roundtrip:
            return verify_roundtrip(a.iso, a.limit)
        if not a.tree:
            ap.error("--tree is required")
        return run(a.iso, a.tree, a.out, a.dry_run, a.guessed, a.sweep, a.code, a.grow)
    except TexImportError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
