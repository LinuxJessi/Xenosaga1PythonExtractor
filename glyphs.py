"""glyphs.py — put a new script's glyphs into the game's fonts.

The dialogue font has two kinds of room for a translation that needs
letters the disc never had (Arabic, Hebrew, Devanagari, Cyrillic, …):

* **proportional slots** — the 256-entry block the printer uses for Latin
  text (``font.py``: cells 3776..4031, metrics at 0x78040). Each slot has
  its own (left, right) ink bounds, so glyphs get real proportional
  spacing. Slots the English game needs (digits, A-Z, a-z, space, basic
  punctuation) stay reserved by default; the Latin-1 accents and the
  symbol rows (~160 slots) are free.
* **wide cells** — the 2,992 kanji cells (codes 0xB0A1..0xCFEE), drawn at
  a fixed 20 px. Overflow goes here; fine for scripts whose letters are
  near-uniform in width, or for rare conjuncts.

A ``GlyphSet`` maps *glyph keys* to slots and bitmaps and is saved as
``glyphset.json`` so ``langpack.py`` can encode text with it and so a
later run can keep the same codes. Keys are the strings ``langpack``
produces: ``u:<text>`` for a unit of text rendered as a whole (a letter, a
presentation form, a syllable), ``g:<font>:<gid>`` for one glyph id and
``c:<font>:<gid>@<dx>,<dy>;…`` for a base+mark cluster drawn as one cell.

Bitmaps come from one of two sources:

1. A TrueType/OpenType font, rasterised here (``TTFRenderer``). Needs
   ``fonttools`` (outlines) and ``uharfbuzz`` (shaping), required kit
   packages (requirements.txt; the launchers install them). Everything else — the scanline
   rasteriser, quantisation, cell packing — is standard library, like the
   rest of the kit.
2. A PNG sheet of hand-drawn 20x24 cells plus a key list (``from_png``),
   for a translator working in an image editor; no extra packages.

Joining letters (``tight``). The printer (``xglFontFlushCore``, 0x219BE8)
draws a proportional glyph from column left - 1 to column right + 1 of its
cell and moves the pen by right - left + 3: ``xglFontGetProportionalSize``
returns the metric pair plus 0x00FF, which is (left - 1, right + 1), and
``xglFontFlushSub`` advances by the width it drew. A glyph whose ink sits at
left..right therefore has a blank column on each side, and two joined
Arabic letters show a 2 px gap. A slot with ``"tight": "l"``, ``"r"`` or
``"lr"`` has its ink on the drawn edge column on those sides and advances
one column less per side; ``langpack`` gives a side only where the font
itself joins the glyph to its neighbour, so letters that do not join (alef,
dal, reh, waw, the comma) keep their gap. A tight slot holds 19 columns of
ink with one tight side and 20 with two. Kanji cells are drawn whole, 20 px
wide, whatever their metrics: a glyph that overflows into one cannot join.

Self-test: ``python3 glyphs.py --self-test``.

XS1KOR (https://github.com/poketony/XS1KOR), poketony's Korean
localisation of the Japanese disc, is the proof this works: 2,048 Hangul
cells rendered from a TTF into the kanji area, in exactly these sheets.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import font as fontmod
from font import (ASCII2EUC, CELL_H, CELL_W, Font, cell_of_code, cell_of_prop,
                  code_of_prop, prop_index, PROP_SLOTS)

WIDE_FIRST, WIDE_LAST = 752, 3743       # kanji cells, rows 16..47
KANJI_ROW_BASE = 752
MAX_PROP_INK = 18                       # ink columns of a proportional slot with a blank column each side
MAX_RIGHT = 18                          # tight sets: right + 1, the last drawn column, stays inside the cell


class GlyphError(ValueError):
    pass


def tight_sides(spec) -> Tuple[int, int]:
    """(left, right) of a tight setting, each 0 or 1. A slot stores ``"l"``, ``"r"``
    or ``"lr"``: the sides where the glyph joins its neighbour, so its ink runs to
    the drawn edge column there. ``True`` is both sides; a (left, right) pair is
    taken as it is."""
    if spec is True:
        return 1, 1
    if not spec:
        return 0, 0
    if isinstance(spec, str):
        return int("l" in spec), int("r" in spec)
    lt, rt = spec
    return int(bool(lt)), int(bool(rt))


def sides_text(lt, rt) -> str:
    return ("l" if lt else "") + ("r" if rt else "")


def prop_ink_limit(sides=(0, 0)) -> int:
    """The widest ink a proportional slot holds: 18 columns, one more for each tight side."""
    lt, rt = tight_sides(sides)
    return MAX_PROP_INK + lt + rt


def code_of_wide_cell(cell: int) -> int:
    """EUC code that selects a kanji-area cell through the kanji path."""
    n = cell - KANJI_ROW_BASE
    if not (0 <= n <= WIDE_LAST - WIDE_FIRST):
        raise GlyphError(f"cell {cell} is not in the kanji area")
    return ((0xB0 + n // 94) << 8) | (0xA1 + n % 94)


# Proportional slots retail USA text draws OUTSIDE the ASCII table: the
# #XX / raw-code accent and symbol cells (ä ê é — ™ © ® ß … · ç ...) and the
# JIS codes the printer maps into the block (A1A5 ・ -> slot 10; A7A1/A7A3/
# A7A6, Cyrillic А В Е, -> slots 64-66). Measured over every string the four
# translation-editor families show from the USA disc (``txtarget.retail_usage``;
# its selftest re-measures and compares). A new script must not take these,
# or untranslated English lines would draw its letters.
RETAIL_PROP_SLOTS = frozenset({10, 64, 65, 66, 77, 102, 107, 113, 115, 130, 147, 167, 168,
                               169, 195, 199})


def reserved_prop_slots(keep_latin: bool = True) -> set:
    """Slots the retail English text draws from: the engine's ASCII table
    (A-Z/a-z only with ``keep_latin``) plus RETAIL_PROP_SLOTS."""
    keep = set(RETAIL_PROP_SLOTS)
    for ch in range(0x20, 0x7F):
        if not keep_latin and (0x41 <= ch <= 0x5A or 0x61 <= ch <= 0x7A):
            continue
        p = prop_index(ASCII2EUC[ch - 0x20])
        if p >= 0:
            keep.add(p)
    return keep


# --- bitmaps ---------------------------------------------------------------

Bitmap = List[List[int]]        # CELL_H rows of CELL_W values 0..3


def blank() -> Bitmap:
    return [[0] * CELL_W for _ in range(CELL_H)]


def ink_bounds(bm: Bitmap) -> Optional[Tuple[int, int]]:
    cols = [x for x in range(CELL_W) if any(row[x] for row in bm)]
    return (cols[0], cols[-1]) if cols else None


def shift_x(bm: Bitmap, dx: int) -> Bitmap:
    out = blank()
    for y in range(CELL_H):
        for x in range(CELL_W):
            if 0 <= x - dx < CELL_W:
                out[y][x] = bm[y][x - dx]
    return out


class Glyph:
    def __init__(self, key: str, bitmap: Bitmap, advance_hint: Optional[int] = None):
        self.key = key
        self.bitmap = bitmap
        self.bounds = ink_bounds(bitmap)
        self.advance_hint = advance_hint    # for blank glyphs (spaces)

    @property
    def ink_width(self) -> int:
        return self.bounds[1] - self.bounds[0] + 1 if self.bounds else 0


# --- allocation --------------------------------------------------------------

class GlyphSet:
    def __init__(self, source: str = ""):
        self.source = source
        self.glyphs: Dict[str, Glyph] = {}
        self.slots: Dict[str, dict] = {}     # key -> {tier, slot|cell, code, left, right[, tight "l"/"r"/"lr"]}

    def add(self, g: Glyph) -> None:
        self.glyphs[g.key] = g

    def allocate(self, order: Sequence[str], keep_latin: bool = True,
                 prop_only: bool = False, wide_only: bool = False,
                 reserved_prop: Iterable[int] = (), reserved_wide: Iterable[int] = (),
                 wide_from_end: bool = False, tight=False) -> None:
        """Give every key in ``order`` (most frequent first) a slot: free
        proportional slots first, then kanji cells. Keys already placed keep
        their place. ``reserved_prop`` / ``reserved_wide`` are slots / cells
        still in use (accent letters a translation keeps, kanji it draws
        natively) on top of reserved_prop_slots; ``wide_from_end`` hands out
        kanji cells from the last row backwards (the rarest level-1 kanji).
        ``tight`` is False (every glyph as before: ink at left..right), True
        (every glyph tight on both sides) or {key: sides} with sides "l", "r",
        "lr" or "" (``tight_sides``): the sides where a glyph joins its
        neighbour (``langpack.HBShaper.joins``)."""
        used_prop = reserved_prop_slots(keep_latin) | set(reserved_prop) | {
            v["slot"] for v in self.slots.values() if v["tier"] == "prop"}
        used_wide = set(reserved_wide) | {
            v["cell"] for v in self.slots.values() if v["tier"] == "wide"}
        free_prop = [p for p in range(PROP_SLOTS) if p not in used_prop]
        free_wide = [c for c in range(WIDE_FIRST, WIDE_LAST + 1) if c not in used_wide]
        if wide_from_end:
            free_wide.reverse()

        def sides(k):
            if isinstance(tight, dict):
                return tight_sides(tight.get(k))
            return tight_sides(bool(tight))
        for key in order:
            if key in self.slots:
                continue
            g = self.glyphs.get(key)
            if g is None:
                raise GlyphError(f"no bitmap for key {key!r}")
            limit = prop_ink_limit(sides(key)) if tight else MAX_PROP_INK
            if not wide_only and free_prop and (g.ink_width <= limit or prop_only):
                p = free_prop.pop(0)
                slot = {"tier": "prop", "slot": p, "cell": cell_of_prop(p), "code": code_of_prop(p)}
                if tight:
                    left, right, t = self._tight_metrics(g, sides(key))
                    slot.update(left=left, right=right)
                    if t:
                        slot["tight"] = t
                else:
                    left, right = self._prop_metrics(g)
                    slot.update(left=left, right=right)
                self.slots[key] = slot
            elif not prop_only and free_wide:
                c = free_wide.pop(0)
                self.slots[key] = {"tier": "wide", "cell": c, "code": code_of_wide_cell(c),
                                   "left": 0, "right": 19}
            else:
                raise GlyphError(f"out of font cells at key {key!r} "
                                 f"({len(self.slots)} placed)")

    @staticmethod
    def _prop_metrics(g: Glyph) -> Tuple[int, int]:
        """(left, right) for a proportional slot. The engine reads left == 0
        as "no metrics, use the default width", so ink always starts at
        column 1 (``apply`` shifts the bitmap to match) and ends by 19."""
        if g.bounds is None:
            w = max(2, min(18, (g.advance_hint or 6) - 2))
            return 1, w                       # blank slot with a usable advance
        left, right = g.bounds
        shift = 1 - left if left < 1 else 0
        return 1 if shift else left, min(19, right + shift)

    @staticmethod
    def _tight_metrics(g: Glyph, sides=(0, 0)) -> Tuple[int, int, str]:
        """(left, right, tight sides) for a proportional slot of a tight set.
        The printer draws columns left - 1 .. right + 1 and advances
        right - left + 3 (``xglFontFlushCore``). A tight side moves that edge of
        the ink onto the drawn edge column, so a joining stroke meets its
        neighbour's and the advance is one column less; the other side keeps
        its blank column. left is at least 1 (0 means "no metrics") and right at
        most 18, so the drawn columns never leave the cell. A glyph too narrow
        to hold its sides (ink of 1 or 2 columns) drops them. Ink goes to
        column 0 only when it is too wide to start at column 1."""
        if g.bounds is None:
            left, right = GlyphSet._prop_metrics(g)
            return left, min(MAX_RIGHT, right), ""
        w = g.ink_width
        lt, rt = tight_sides(sides)
        if lt and rt and w < 3:
            rt = 0                      # right >= left needs 1 + tight sides columns of ink
        if (lt or rt) and w < 2:
            lt = rt = 0
        # ink at columns s..s+w-1; left = s + lt, right = s + w - 1 - rt
        hi = MAX_RIGHT + 1 - w + rt     # right <= 18
        lo = 1 if hi >= 1 else 1 - lt   # left >= 1, and column 0 stays clear when it can
        s = max(lo, min(g.bounds[0], hi))
        return s + lt, min(MAX_RIGHT, s + w - 1 - rt), sides_text(lt, rt)

    def drawn(self, key: str) -> Tuple[int, int]:
        """(first, last) cell column the printer draws for a placed key."""
        s = self.slots[key]
        if s["tier"] != "prop":
            return 0, CELL_W - 1
        return s["left"] - 1, s["right"] + 1

    def width(self, key: str) -> int:
        s = self.slots[key]
        return fontmod.advance((s["left"], s["right"])) if s["tier"] == "prop" else 20

    # applying
    def apply(self, font: Font) -> None:
        """Draw every placed glyph into ``font`` (cells + metrics)."""
        for key, s in self.slots.items():
            g = self.glyphs[key]
            bm = g.bitmap
            if s["tier"] == "prop":
                # the slot's metrics are the ink bounds (one column further out on a
                # tight side); move the ink to them
                x = s["left"] - tight_sides(s.get("tight"))[0]
                if g.bounds and g.bounds[0] != x:
                    bm = shift_x(bm, x - g.bounds[0])
                font.set_metrics(s["slot"], s["left"], s["right"])
            else:
                if g.bounds:   # centre in the 20 px cell
                    w = g.ink_width
                    bm = shift_x(bm, (CELL_W - w) // 2 - g.bounds[0])
            font.set_cell(s["cell"], bm)

    def verify(self, font: Font) -> List[str]:
        """Check an applied font against the slots: metrics as placed, and every
        proportional glyph's ink inside the columns the printer draws, on the
        edge column exactly where a side is tight. -> problems (empty = fine)."""
        bad = []
        for key, s in self.slots.items():
            ib = font.ink_bounds(s["cell"])
            if s["tier"] != "prop":
                continue
            if tuple(font.metrics[s["slot"]]) != (s["left"], s["right"]):
                bad.append(f"{key}: metrics {font.metrics[s['slot']]}, placed {(s['left'], s['right'])}")
            if ib is None:
                continue
            lt, rt = tight_sides(s.get("tight"))
            lo, hi = s["left"] - lt, s["right"] + rt
            if ib[0] < s["left"] - 1 or ib[1] > s["right"] + 1:
                bad.append(f"{key}: ink {ib} outside the drawn columns {s['left'] - 1}..{s['right'] + 1}")
            elif (lt and ib[0] != lo) or (rt and ib[1] != hi) or (not lt and ib[0] < s["left"]) \
                    or (not rt and ib[1] > s["right"]):
                bad.append(f"{key}: ink {ib} does not match tight {s.get('tight', '')!r} of ({s['left']}, {s['right']})")
        return bad

    # persistence
    def to_json(self) -> str:
        return json.dumps({
            "source": self.source,
            "slots": {k: dict(v, code=f"{v['code']:04X}") for k, v in self.slots.items()},
            "bitmaps": {k: ["".join(str(v) for v in row) for row in g.bitmap]
                        for k, g in self.glyphs.items()},
        }, ensure_ascii=False, indent=0)

    @classmethod
    def from_json(cls, text: str) -> "GlyphSet":
        d = json.loads(text)
        gs = cls(d.get("source", ""))
        for k, rows in d.get("bitmaps", {}).items():
            gs.add(Glyph(k, [[int(ch) for ch in row] for row in rows]))
        for k, v in d.get("slots", {}).items():
            gs.slots[k] = dict(v, code=int(v["code"], 16))
        return gs

    def save(self, path) -> None:
        Path(path).write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path) -> "GlyphSet":
        return cls.from_json(Path(path).read_text(encoding="utf-8"))

    def code_bytes(self, key: str) -> bytes:
        c = self.slots[key]["code"]
        return bytes((c >> 8, c & 0xFF))


# --- PNG cells (no dependencies) -----------------------------------------------

def from_png(png_path, keys: Iterable[str], source: str = "") -> GlyphSet:
    """Cells read left-to-right, top-to-bottom from a 20x24-grid PNG."""
    w, h, gray = fontmod.png_to_gray(Path(png_path).read_bytes())
    if w % CELL_W or h % CELL_H:
        raise GlyphError(f"sheet {w}x{h} is not a multiple of {CELL_W}x{CELL_H}")
    q = fontmod.quantize(gray)
    per_row = w // CELL_W
    gs = GlyphSet(source or str(png_path))
    for i, key in enumerate(keys):
        cx, cy = (i % per_row) * CELL_W, (i // per_row) * CELL_H
        if cy + CELL_H > h:
            raise GlyphError("more keys than cells in the sheet")
        bm = [list(q[(cy + r) * w + cx:(cy + r) * w + cx + CELL_W]) for r in range(CELL_H)]
        gs.add(Glyph(key, bm))
    return gs


# --- TrueType rendering (fonttools + uharfbuzz) -------------------------------------

class TTFRenderer:
    """Shape text with HarfBuzz and rasterise glyph outlines into cells.

    ``px`` is the em size in pixels (20 fits most scripts in a 24 px cell;
    Devanagari with stacked marks may want 16-18), ``baseline`` the cell
    row the baseline sits on (default 17: six rows for descenders).
    """

    def __init__(self, path, px: float = 20.0, baseline: int = 17,
                 face_index: int = 0, features: Optional[dict] = None,
                 supersample: int = 4, xscale: float = 1.0):
        try:
            from fontTools.ttLib import TTFont, TTCollection
            import uharfbuzz as hb
        except ImportError as ex:   # pragma: no cover
            raise GlyphError("TrueType rendering needs the kit's fonttools and uharfbuzz "
                             "packages (requirements.txt; the launcher installs them): "
                             "python3 -m pip install --user -r requirements.txt") from ex
        self.hb = hb
        p = Path(path)
        data = p.read_bytes()
        if p.suffix.lower() == ".ttc":
            self.tt = TTCollection(str(p)).fonts[face_index]
        else:
            self.tt = TTFont(str(p))
        self.upem = self.tt["head"].unitsPerEm
        self.glyph_set = self.tt.getGlyphSet()
        self.glyph_order = self.tt.getGlyphOrder()
        face = hb.Face(data, face_index)
        self.hbfont = hb.Font(face)
        self.hbfont.scale = (self.upem, self.upem)
        self.px = px
        self.baseline = baseline
        # one cell per glyph: keep required ligatures (lam-alef, conjuncts)
        # but not the optional wide ones a 20 px cell cannot hold
        self.features = {"liga": False, "dlig": False, "calt": False} if features is None else features
        self.ss = supersample
        self.name = p.stem
        self.scale = px / self.upem
        # horizontal squeeze: the retail Latin is condensed (an H is 7 px wide
        # and 15 px tall), so a TrueType face drawn at xscale 1 looks twice as
        # wide as the English around it. ``sx`` is the x scale in px/unit.
        self.xscale = xscale
        self.sx = self.scale * xscale

    # shaping
    def shape(self, text: str, direction: str = "ltr", script: Optional[str] = None,
              language: Optional[str] = None):
        """-> list of (gid, cluster, x_advance, x_offset, y_offset) in font units."""
        hb = self.hb
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        buf.direction = direction
        if script:
            buf.script = script
        if language:
            buf.language = language
        hb.shape(self.hbfont, buf, self.features)
        return [(i.codepoint, i.cluster, p.x_advance, p.x_offset, p.y_offset)
                for i, p in zip(buf.glyph_infos, buf.glyph_positions)]

    def gid_name(self, gid: int) -> str:
        return self.glyph_order[gid]

    def advance_px(self, gid: int) -> float:
        return self.hbfont.get_glyph_h_advance(gid) * self.sx

    # outlines
    def contours(self, gid: int) -> List[List[Tuple[float, float]]]:
        """Flattened closed contours in font units."""
        from fontTools.pens.recordingPen import DecomposingRecordingPen
        pen = DecomposingRecordingPen(self.glyph_set)   # flattens TrueType components
        self.glyph_set[self.gid_name(gid)].draw(pen)
        out: List[List[Tuple[float, float]]] = []
        cur: List[Tuple[float, float]] = []
        last = (0.0, 0.0)
        for op, args in pen.value:
            if op == "moveTo":
                if cur:
                    out.append(cur)
                cur = [args[0]]
                last = args[0]
            elif op == "lineTo":
                cur.append(args[0])
                last = args[0]
            elif op == "qCurveTo":
                pts = list(args)
                if pts[-1] is None:          # TrueType implied on-curve start
                    pts = pts[:-1]
                # expand implied on-curve points between consecutive off-curves
                ctrls = pts[:-1]
                end = pts[-1]
                p0 = last
                for i, c in enumerate(ctrls):
                    nxt = ctrls[i + 1] if i + 1 < len(ctrls) else end
                    p2 = nxt if i + 1 == len(ctrls) else ((c[0] + nxt[0]) / 2, (c[1] + nxt[1]) / 2)
                    for t in range(1, 9):
                        u = t / 8
                        x = (1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * c[0] + u * u * p2[0]
                        y = (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * c[1] + u * u * p2[1]
                        cur.append((x, y))
                    p0 = p2
                last = end
            elif op == "curveTo":
                c1, c2, end = args[-3], args[-2], args[-1]
                p0 = last
                for t in range(1, 9):
                    u = t / 8
                    x = ((1 - u) ** 3 * p0[0] + 3 * (1 - u) ** 2 * u * c1[0]
                         + 3 * (1 - u) * u * u * c2[0] + u ** 3 * end[0])
                    y = ((1 - u) ** 3 * p0[1] + 3 * (1 - u) ** 2 * u * c1[1]
                         + 3 * (1 - u) * u * u * c2[1] + u ** 3 * end[1])
                    cur.append((x, y))
                last = end
            elif op in ("closePath", "endPath"):
                if cur:
                    out.append(cur)
                cur = []
        if cur:
            out.append(cur)
        return out

    # rasterising
    def raster(self, placements: Sequence[Tuple[int, float, float]],
               x_origin: float = 1.0) -> Bitmap:
        """Draw glyphs (gid, x_px, y_px offsets from the pen) into one cell.
        Even-odd scanline fill at ``supersample`` x resolution, then averaged
        to the four levels the font supports."""
        ss = self.ss
        W, H = CELL_W * ss, CELL_H * ss
        cov = [[0] * W for _ in range(H)]
        edges = []
        for gid, dx, dy in placements:
            for contour in self.contours(gid):
                pts = [((x_origin + dx + x * self.sx) * ss,
                        (self.baseline - dy - y * self.scale) * ss) for x, y in contour]
                for i in range(len(pts)):
                    x0, y0 = pts[i]
                    x1, y1 = pts[(i + 1) % len(pts)]
                    if y0 != y1:
                        edges.append((x0, y0, x1, y1))
        for sy in range(H):
            yc = sy + 0.5
            xs = []
            for x0, y0, x1, y1 in edges:
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                a, b = int(math.floor(xs[i] + 0.5)), int(math.floor(xs[i + 1] + 0.5))
                for sx in range(max(a, 0), min(b, W)):
                    cov[sy][sx] = 1
        bm = blank()
        n = ss * ss
        for y in range(CELL_H):
            for x in range(CELL_W):
                s = sum(cov[y * ss + j][x * ss + i] for j in range(ss) for i in range(ss))
                bm[y][x] = min(3, (s * 4 + n // 2) // n) if s else 0
        return bm

    def render_gid(self, gid: int) -> Glyph:
        bm = self.raster([(gid, 0.0, 0.0)])
        return Glyph(f"g:{self.name}:{gid}", bm, round(self.advance_px(gid)))

    def render_cluster(self, parts: Sequence[Tuple[int, float, float]], key: str) -> Glyph:
        return Glyph(key, self.raster(parts))

    def render_text(self, text: str, key: str, direction: str = "ltr",
                    script: Optional[str] = None) -> Glyph:
        """Shape ``text`` as one unit and draw it into one cell (left-aligned)."""
        pen = 0.0
        parts = []
        for gid, _, adv, xo, yo in self.shape(text, direction, script):
            parts.append((gid, (pen + xo) * self.sx, yo * self.scale))
            pen += adv
        return Glyph(key, self.raster(parts), round(pen * self.sx))


# --- self-test -------------------------------------------------------------------

def _blank_font() -> Font:
    return Font([bytes(fontmod.HEADER)] * 2,
                [bytearray(fontmod.SHEET_W * fontmod.SHEET_H) for _ in range(4)],
                [fontmod.FULLWIDTH] * PROP_SLOTS)


def _box(a: int, b: int, rows=(8, 20)) -> Bitmap:
    """A test bitmap with ink in columns a..b."""
    bm = blank()
    for y in range(*rows):
        for x in range(a, b + 1):
            bm[y][x] = 3
    return bm


def selftest() -> int:
    """The slot metrics, with and without tight sides, on hand-made bitmaps (no disc,
    no TrueType font)."""
    ok = [0, 0]

    def check(cond, what):
        ok[0 if cond else 1] += 1
        if not cond:
            print("FAIL", what)

    # the plain path (tight off) is the one every non-joining language builds with
    old = {b: GlyphSet._prop_metrics(Glyph("u:x", _box(*b))) for b in ((1, 8), (0, 9), (2, 19), (5, 5), (0, 19))}
    check(old == {(1, 8): (1, 8), (0, 9): (1, 10), (2, 19): (2, 19), (5, 5): (5, 5), (0, 19): (1, 19)},
          f"without tight the metrics are the ink columns, as before ({old})")
    check(GlyphSet._prop_metrics(Glyph("u:sp", blank(), 8)) == (1, 6), "a blank glyph keeps its advance")
    # per-side metrics: a tight side's ink sits on the drawn edge column, the advance is one less
    j8 = Glyph("u:j", _box(1, 8))
    pm = {sd: GlyphSet._tight_metrics(j8, sd) for sd in ("", "l", "r", "lr")}
    check(pm[""] == (1, 8, "") and pm["l"] == (2, 8, "l") and pm["r"] == (1, 7, "r") and pm["lr"] == (2, 7, "lr")
          and GlyphSet._tight_metrics(j8, True) == pm["lr"],
          f"per-side metrics of an 8 px glyph: none {pm['']}, left {pm['l']}, right {pm['r']}, both {pm['lr']}")
    check([fontmod.advance((l, r)) for l, r, _ in pm.values()] == [10, 9, 9, 8],
          "advance 10 / 9 / 9 / 8: one column less for each joining side")
    check(GlyphSet._tight_metrics(Glyph("u:1", _box(4, 4)), "lr")[2] == ""
          and GlyphSet._tight_metrics(Glyph("u:2", _box(4, 5)), "lr")[2] == "l",
          "ink of one column drops its sides, ink of two keeps one")
    # every width, position and side: left >= 1, right <= 18, the drawn columns stay in the cell,
    # the ink fits between them, and column 0 is used only by ink too wide to avoid it
    bad = []
    for w in range(1, CELL_W + 1):
        for b0 in range(0, CELL_W - w + 1):
            for sd in ("", "l", "r", "lr"):
                if w > prop_ink_limit(sd):
                    continue
                g = Glyph("u:t", _box(b0, b0 + w - 1))
                left, right, t = GlyphSet._tight_metrics(g, sd)
                lt, rt = tight_sides(t)
                s = left - lt
                if not (1 <= left <= right <= MAX_RIGHT and s >= 0 and s + w - 1 == right + rt
                        and (s >= 1 or w > MAX_PROP_INK + rt)):
                    bad.append((w, b0, sd, left, right, t))
    check(not bad, f"tight metrics keep left >= 1, right <= 18 and the ink inside the drawn columns ({bad[:4]})")
    check(prop_ink_limit() == 18 and prop_ink_limit("l") == 19 and prop_ink_limit("r") == 19
          and prop_ink_limit("lr") == 20, "a slot holds 18 columns of ink, 19 with one tight side, 20 with two")
    # a whole set: allocate, apply, verify, and what the printer would draw
    gs = GlyphSet("self-test")
    boxes = {"u:init": (1, 8), "u:alef": (1, 3), "u:medi": (2, 9), "u:fina": (1, 6), "u:lig": (0, 19),
             "u:lig1": (0, 18), "u:wide": (0, 19)}
    for k, (a, b) in boxes.items():
        gs.add(Glyph(k, _box(a, b)))
    want = {"u:init": "l", "u:medi": "lr", "u:fina": "r", "u:lig": "lr", "u:lig1": "r", "u:alef": "", "u:wide": ""}
    gs.allocate(list(boxes), tight=dict(want))
    f = _blank_font()
    gs.apply(f)
    ink = {k: f.ink_bounds(s["cell"]) for k, s in gs.slots.items()}
    win = {k: gs.drawn(k) for k in gs.slots}
    check(all(ink[k][0] == win[k][0] for k in ("u:init", "u:medi", "u:lig"))
          and all(ink[k][1] == win[k][1] for k in ("u:fina", "u:medi", "u:lig", "u:lig1"))
          and ink["u:alef"] == (win["u:alef"][0] + 1, win["u:alef"][1] - 1)
          and ink["u:init"][1] == win["u:init"][1] - 1 and ink["u:fina"][0] == win["u:fina"][0] + 1
          and "tight" not in gs.slots["u:alef"],
          "a joining side's ink reaches the drawn edge column; a side that does not join "
          f"(alef, init's right, fina's left) keeps one blank column ({ink}, {win})")
    check(gs.slots["u:lig"]["tier"] == "prop" and gs.slots["u:lig1"]["tier"] == "prop"
          and gs.slots["u:wide"]["tier"] == "wide" and gs.verify(f) == [],
          "a 20 px ligature tight on both sides and a 19 px one tight on one side stay proportional; "
          f"20 px with no tight side goes to a kanji cell; verify passes ({gs.verify(f)[:3]})")
    check([gs.width(k) for k in ("u:init", "u:medi", "u:fina", "u:alef")] == [9, 8, 7, 5],
          "widths follow the metrics: ink + 2 less one per tight side")
    back = GlyphSet.from_json(gs.to_json())
    check(back.slots == gs.slots and back.slots["u:medi"]["tight"] == "lr", "glyphset.json keeps the tight sides")
    # tight off: the same set allocates exactly as it always did (no "tight" key, old metrics)
    plain = GlyphSet("self-test")
    for k, (a, b) in boxes.items():
        plain.add(Glyph(k, _box(a, b)))
    plain.allocate(list(boxes))
    f2 = _blank_font()
    plain.apply(f2)
    check(all("tight" not in s for s in plain.slots.values())
          and plain.slots["u:medi"]["left"] == 2 and plain.slots["u:medi"]["right"] == 9
          and plain.slots["u:lig1"]["tier"] == "wide" and plain.slots["u:lig"]["tier"] == "wide"
          and [plain.width(k) for k in ("u:init", "u:medi", "u:fina", "u:alef")] == [10, 10, 8, 5]
          and plain.verify(f2) == [],
          "with tight off nothing changes: ink at left..right, advance ink + 2, ink over 18 px in a kanji cell")
    print(f"glyphs: self-test, {ok[0]} of {ok[0] + ok[1]} checks right")
    print("self-test", "passed" if not ok[1] else "FAILED")
    return 1 if ok[1] else 0


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--self-test", action="store_true", help="check the slot metrics on hand-made bitmaps")
    a = ap.parse_args(argv)
    if a.self_test:
        return selftest()
    ap.print_help()
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
