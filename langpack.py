"""langpack.py — translate into scripts the disc never had (Arabic, Hebrew,
Devanagari, …): shape, wrap, order, and encode text for the game's font.

The engine draws left-to-right, one cell per two-byte code, with no idea of
joining, reordering or bidi. So all of that happens here, at build time,
and the game only ever sees a stream of glyph codes — the approach every
console fan translation of a right-to-left language has used. Pipeline:

    text-export / evt-export       -> logical UTF-8 tree (translate it)
    langpack scan   TREE           -> glyphset.json + font0.tex + font1.tex
    langpack encode TREE -> TREE2  -> same tree, target script as ⟦XX⟧ codes
    text-import / evt-import TREE2 -> patched ISO (plus the two fonts)

``scan`` shapes every string with HarfBuzz (via ``glyphs.TTFRenderer``),
collects the glyphs the translation actually uses, gives each a slot in the
font (proportional slots first, kanji cells for the overflow — see
``glyphs.py``) and rasterises them from a TrueType font into both faces.
``encode`` shapes each word again, measures it with the new metrics,
wraps to a pixel width, puts each line in visual order (the Unicode
Bidirectional Algorithm, UAX #9: ``bidi_levels`` resolves the paragraph's
embedding levels character by character — rules W1-W7, N0-N2 with paired
brackets, I1-I2 — and ``reorder`` applies L2 per line; brackets are mirrored
by L4; the same code as the Episode III kit), optionally right-aligns,
and writes the glyph codes as the ``⟦XX⟧`` byte markers the importers
already understand. Control codes (``⟦15⟧⟦02⟧…``) ride along in logical
order and are emitted ahead of the word they precede.

Without ``uharfbuzz``/``fonttools`` a simpler path still works: letters
become ``u:<char>`` keys (Arabic through the built-in presentation-form
table), and the cells come from a hand-drawn PNG sheet (``--cells`` +
``--keys``) instead of a TrueType font.

Joining letters (``scan --tight``, the translation editor's "letters touch"):
the printer draws a blank column on each side of every proportional glyph
(``glyphs.py``), so joined Arabic letters show a 2 px gap. With ``tight`` the
shaper asks the font which sides of each glyph join a neighbour
(``HBShaper.joins``) and those sides get their ink on the drawn edge column;
sides that do not join keep the blank column.

Verify without the game: ``langpack preview`` renders an encoded line with
the rebuilt font cells to a PNG, drawing the columns the printer draws.
Self-test: ``python3 langpack.py --self-test``.

Usage:
    python langpack.py scan   --iso GAME.iso --text AR/ --font Amiri.ttf --script Arab --rtl --tight --out ARFONT/
    python langpack.py encode --text AR/ --glyphset ARFONT/glyphset.json --out AR-enc/ --width 400 --align right
    python langpack.py preview --glyphset ARFONT/glyphset.json --font0 ARFONT/font0.tex --text "…" --out line.png
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import font as fontmod
from font import Font, ascii_to_code, glyph_cell, prop_index
from glyphs import Glyph, GlyphSet, GlyphError, from_png, sides_text
from textpack import _ESC_RE

MARK = re.compile(r"(?:⟦[0-9A-Fa-f]{2}⟧)+")
# Bidi_Paired_Bracket pairs (UAX #9 BD14-BD16, BidiBrackets.txt) for the characters
# this kit can meet, and Bidi_Mirroring_Glyph (rule L4) for those plus the angle
# quotes and less/greater-than (mirrored, but not paired brackets).
# U+2329/U+232A are canonically equivalent to U+3008/U+3009 and BD16 pairs
# canonical equivalents. ICU does it by pushing an angle opener twice: the
# equivalent closer first, then its own (``_BRACKET_ALT``), so a closer that
# matches the top entry leaves the other one on the stack — ICU 78 output,
# kept as is.
_BRACKETS = "()[]{}（）［］｛｝〈〉《》「」『』【】〔〕〖〗〘〙〚〛｟｠｢｣⁅⁆⁽⁾₍₎\u2329\u232a"
_OPEN = {_BRACKETS[i]: _BRACKETS[i + 1] for i in range(0, len(_BRACKETS), 2)}
_CLOSE = {v: k for k, v in _OPEN.items()}
_BRACKET_ALT = {"\u232a": "\u3009", "\u3009": "\u232a"}
MIRROR = dict(_OPEN, **_CLOSE)
MIRROR.update({"<": ">", ">": "<", "«": "»", "»": "«", "‹": "›", "›": "‹", "≤": "≥", "≥": "≤"})
DEFAULT_SPACE_PX = 8          # engine default advance for the blank slot


# --- Arabic presentation forms (fallback shaper, no dependencies) ----------------

# letter -> (isolated, final, initial, medial); two entries = right-joining only
_ARABIC = {
    0x0621: (0xFE80,), 0x0622: (0xFE81, 0xFE82), 0x0623: (0xFE83, 0xFE84),
    0x0624: (0xFE85, 0xFE86), 0x0625: (0xFE87, 0xFE88),
    0x0626: (0xFE89, 0xFE8A, 0xFE8B, 0xFE8C), 0x0627: (0xFE8D, 0xFE8E),
    0x0628: (0xFE8F, 0xFE90, 0xFE91, 0xFE92), 0x0629: (0xFE93, 0xFE94),
    0x062A: (0xFE95, 0xFE96, 0xFE97, 0xFE98), 0x062B: (0xFE99, 0xFE9A, 0xFE9B, 0xFE9C),
    0x062C: (0xFE9D, 0xFE9E, 0xFE9F, 0xFEA0), 0x062D: (0xFEA1, 0xFEA2, 0xFEA3, 0xFEA4),
    0x062E: (0xFEA5, 0xFEA6, 0xFEA7, 0xFEA8), 0x062F: (0xFEA9, 0xFEAA),
    0x0630: (0xFEAB, 0xFEAC), 0x0631: (0xFEAD, 0xFEAE), 0x0632: (0xFEAF, 0xFEB0),
    0x0633: (0xFEB1, 0xFEB2, 0xFEB3, 0xFEB4), 0x0634: (0xFEB5, 0xFEB6, 0xFEB7, 0xFEB8),
    0x0635: (0xFEB9, 0xFEBA, 0xFEBB, 0xFEBC), 0x0636: (0xFEBD, 0xFEBE, 0xFEBF, 0xFEC0),
    0x0637: (0xFEC1, 0xFEC2, 0xFEC3, 0xFEC4), 0x0638: (0xFEC5, 0xFEC6, 0xFEC7, 0xFEC8),
    0x0639: (0xFEC9, 0xFECA, 0xFECB, 0xFECC), 0x063A: (0xFECD, 0xFECE, 0xFECF, 0xFED0),
    0x0640: (0x0640, 0x0640, 0x0640, 0x0640),
    0x0641: (0xFED1, 0xFED2, 0xFED3, 0xFED4), 0x0642: (0xFED5, 0xFED6, 0xFED7, 0xFED8),
    0x0643: (0xFED9, 0xFEDA, 0xFEDB, 0xFEDC), 0x0644: (0xFEDD, 0xFEDE, 0xFEDF, 0xFEE0),
    0x0645: (0xFEE1, 0xFEE2, 0xFEE3, 0xFEE4), 0x0646: (0xFEE5, 0xFEE6, 0xFEE7, 0xFEE8),
    0x0647: (0xFEE9, 0xFEEA, 0xFEEB, 0xFEEC), 0x0648: (0xFEED, 0xFEEE),
    0x0649: (0xFEEF, 0xFEF0), 0x064A: (0xFEF1, 0xFEF2, 0xFEF3, 0xFEF4),
}
_LAM_ALEF = {0x0622: (0xFEF5, 0xFEF6), 0x0623: (0xFEF7, 0xFEF8),
             0x0625: (0xFEF9, 0xFEFA), 0x0627: (0xFEFB, 0xFEFC)}


def arabic_forms(word: str) -> List[str]:
    """Contextual presentation forms for one word, logical order; marks
    (harakat) are dropped. Lam-alef becomes one ligature form."""
    letters = [c for c in word if not (0x064B <= ord(c) <= 0x0652 or ord(c) == 0x0670)]
    out: List[str] = []
    i = 0
    prev_joins = False            # does the previous emitted letter join forward?
    while i < len(letters):
        c = letters[i]
        o = ord(c)
        forms = _ARABIC.get(o)
        if forms is None:
            out.append(c)
            prev_joins = False
            i += 1
            continue
        nxt = ord(letters[i + 1]) if i + 1 < len(letters) else None
        if o == 0x0644 and nxt in _LAM_ALEF:
            iso, fin = _LAM_ALEF[nxt]
            out.append(chr(fin if prev_joins else iso))
            prev_joins = False
            i += 2
            continue
        dual = len(forms) == 4
        next_joins = nxt in _ARABIC
        if prev_joins and dual and next_joins:
            f = forms[3]
        elif prev_joins:
            f = forms[1] if len(forms) > 1 else forms[0]
        elif dual and next_joins:
            f = forms[2]
        else:
            f = forms[0]
        out.append(chr(f))
        prev_joins = dual and next_joins
        i += 1
    return out


# --- shaping back-ends -----------------------------------------------------------

# presentation form -> which logical neighbours it joins: 1 the next letter, 2 the previous one
_FORM_JOINS: Dict[int, int] = {0x0640: 3}
for _forms in _ARABIC.values():
    if _forms[0] != 0x0640:
        for _i, _cp in enumerate(_forms):
            _FORM_JOINS[_cp] = (0, 2, 1, 3)[_i]
for _iso, _fin in _LAM_ALEF.values():
    _FORM_JOINS[_iso], _FORM_JOINS[_fin] = 0, 2

LEFT, RIGHT = 1, 2      # shaper.joins bits: the glyph joins its visual neighbour on that side


def _side_text(bits: int) -> str:
    return sides_text(bits & LEFT, bits & RIGHT)


class SimpleShaper:
    """No HarfBuzz: one key per character (presentation forms for Arabic).

    ``joins`` (with ``tight``): key -> LEFT | RIGHT, the visual sides where a
    cell joins its neighbour, from the Arabic presentation forms (an initial
    form joins on its left in a right-to-left word, a final form on its right).
    A cell of any other script is taken as joining on both sides: there is no
    font to ask."""
    name = "simple"

    def __init__(self, rtl: bool, tight: bool = False):
        self.rtl = rtl
        self.tight = tight
        self.joins: Dict[str, int] = {}

    def keys(self, word: str, rtl: bool) -> List[str]:
        if any(0x0600 <= ord(c) <= 0x06FF for c in word):
            forms = arabic_forms(word)
            seq = [f"u:{f}" for f in forms]
            if self.tight:
                nxt, prev = (LEFT, RIGHT) if rtl else (RIGHT, LEFT)
                for f, k in zip(forms, seq):
                    lg = _FORM_JOINS.get(ord(f), 0)        # logical: 1 next, 2 previous
                    self.joins[k] = self.joins.get(k, 0) | (nxt if lg & 1 else 0) | (prev if lg & 2 else 0)
        else:
            seq = [f"u:{c}" for c in word if unicodedata.category(c) != "Mn"]
            if self.tight:
                for k in seq:
                    self.joins[k] = LEFT | RIGHT
        return seq[::-1] if rtl else seq      # visual order, like HarfBuzz

    def glyph(self, key: str):
        return None


JOIN_PX = 0.35          # both glyphs' ink within this many px of the pen boundary on one row = they meet there
JOIN_STEP = 4           # rows sampled per pixel by HBShaper._touch
JOIN_ROWS = 3           # they join when they meet on this many sampled rows in a run (half a pixel of height)
# A letter of each joining script that joins on both sides (a headline letter for the
# Indic three). With ``tight`` every cluster of the text is also shaped between two of
# them, after one and before one, so a glyph gets every side the font can join it on,
# whatever else the scanned text holds (HBShaper.keys).
JOIN_PARTNER = {"Arab": "\u0628", "Syrc": "\u0712", "Nkoo": "\u07de", "Adlm": "\U0001e922", "Mand": "\u0841",
                "Rohg": "\U00010d01", "Mong": "\u1820", "Deva": "\u0928", "Beng": "\u09a8", "Guru": "\u0a28"}


def _script_of(text: str) -> str:
    """ISO 15924 script of the first character of ``text`` that has one (not
    Common or Inherited), or ""."""
    from fontTools import unicodedata as fu
    for ch in text:
        tag = fu.script(ch)
        if tag not in ("Zyyy", "Zinh", "Zzzz"):
            return tag
    return ""


class HBShaper:
    """HarfBuzz shaping through glyphs.TTFRenderer; keys name glyph ids.

    With ``tight`` the shaper also records ``joins``: key -> LEFT | RIGHT, the
    visual sides where the font itself joins a glyph to its neighbour. Two
    neighbours meet on a row when the left glyph's ink reaches the pen boundary
    between them and the right glyph's ink starts there (both within
    ``JOIN_PX``). They join when they meet on ``JOIN_ROWS`` sampled rows in a
    run: a joining stroke (Arabic, Syriac, N'Ko, Adlam, Mandaic, Hanifi Rohingya,
    Mongolian) or a headline (Devanagari, Bengali, Gurmukhi) is a pixel or more
    thick. A letter that does not join (alef, dal, reh, waw, the Arabic comma)
    has its side bearing there, so that side keeps its gap. The Episode II and
    III kits take one row as enough; here that called reh and waw joined in
    Geeza Pro and Damascus, whose tails cross the pen boundary at one height
    (true joins meet on 5 to 9 rows in the ten fonts measured, those two on 1).

    A font may draw two forms with one glyph (Arial: isolated and final reh,
    initial and medial beh), and a headline letter joins on its left only when
    it is not first in its word. The sides of a glyph would then depend on which
    words were shaped, and the editor's preview of one line would space it
    differently from a build of the whole project. So each cluster is also
    shaped between two ``JOIN_PARTNER`` letters of its script, after one and
    before one: a glyph gets the union of the sides the font joins it on, from
    the font alone (the Episode III kit's answer)."""
    name = "harfbuzz"

    def __init__(self, renderer, script: Optional[str], language: Optional[str],
                 max_cluster_px: int = 18, tight: bool = False):
        self.r = renderer
        self.script = script
        self.language = language
        self.max_cluster = max_cluster_px
        self.tight = tight
        self.joins: Dict[str, int] = {}
        self._rows: Dict[int, list] = {}
        self._probed: set = set()
        self._cmap: Optional[set] = None
        self._parts: Dict[str, list] = {}
        self.notdef: set = set()        # words the font had no glyph for

    def _row_extents(self, gid: int) -> list:
        """(min x, max x) of the outline's crossings on each sampled row, font units
        (None: no ink on that row). Rows run from 0.4 em below the baseline to
        1.1 em above it, ``JOIN_STEP`` per pixel."""
        got = self._rows.get(gid)
        if got is not None:
            return got
        r = self.r
        step = r.upem / (r.px * JOIN_STEP)
        n = int(1.5 * r.px * JOIN_STEP) + 1
        edges = []
        for c in r.contours(gid):
            for i in range(len(c)):
                (x0, y0), (x1, y1) = c[i], c[(i + 1) % len(c)]
                if y0 != y1:
                    edges.append((x0, y0, x1, y1))
        out = []
        for k in range(n):
            y = -0.4 * r.upem + (k + 0.5) * step
            xs = [x0 + (y - y0) * (x1 - x0) / (y1 - y0) for x0, y0, x1, y1 in edges
                  if (y0 <= y < y1) or (y1 <= y < y0)]
            out.append((min(xs), max(xs)) if xs else None)
        self._rows[gid] = out
        return out

    def _touch(self, a: list, b: list, boundary: float) -> bool:
        """Do the glyphs ``a`` (left) and ``b`` (right), lists of (gid, x) in font
        units, both reach the pen ``boundary`` between them on ``JOIN_ROWS``
        sampled rows in a run?"""
        e = JOIN_PX / self.r.sx

        def ext(parts):
            rows = None
            for gid, dx in parts:
                ex = self._row_extents(gid)
                if rows is None:
                    rows = [None] * len(ex)
                for k, v in enumerate(ex):
                    if v is not None:
                        lo, hi = v[0] + dx, v[1] + dx
                        rows[k] = (lo, hi) if rows[k] is None else (min(rows[k][0], lo), max(rows[k][1], hi))
            return rows or []
        run = 0
        for va, vb in zip(ext(a), ext(b)):
            if va is not None and vb is not None and va[1] >= boundary - e and vb[0] <= boundary + e:
                run += 1
                if run >= JOIN_ROWS:
                    return True
            else:
                run = 0
        return False

    def covers(self, word: str) -> bool:
        """Does the font have every character of ``word``?"""
        if self._cmap is None:
            self._cmap = set(self.r.tt.getBestCmap() or {})
        return all(ord(c) in self._cmap for c in word)

    def keys(self, word: str, rtl: bool, _probe: bool = False) -> List[str]:
        r = self.r
        glyphs = r.shape(word, "rtl" if rtl else "ltr", self.script, self.language)
        if any(g[0] == 0 for g in glyphs) and not _probe:
            self.notdef.add(word)
        # group consecutive glyphs by cluster
        groups: List[list] = []
        for g in glyphs:
            if groups and groups[-1][0][1] == g[1]:
                groups[-1].append(g)
            else:
                groups.append([g])
        out = []
        placed: List[Tuple[list, float]] = []      # per key: [(gid, x)], the pen at its start (font units)
        at = 0.0
        for grp in groups:
            if len(grp) == 1:
                gid, _, adv, xo, _yo = grp[0]
                out.append(f"g:{r.name}:{gid}")
                placed.append(([(gid, at + xo)], at))
                at += adv
                continue
            pen = 0.0
            parts = []
            for gid, _, adv, xo, yo in grp:
                parts.append((gid, (pen + xo) * r.sx, yo * r.scale))
                pen += adv
            if pen * r.sx <= self.max_cluster:
                key = "c:%s:%s" % (r.name, ";".join(
                    f"{gid}@{dx:.1f},{dy:.1f}" for gid, dx, dy in parts))
                self._parts[key] = parts
                out.append(key)
                x, xs = at, []
                for gid, _, adv, xo, _yo in grp:
                    xs.append((gid, x + xo))
                    x += adv
                placed.append((xs, at))
            else:
                x = at
                for gid, _, adv, xo, _yo in grp:
                    out.append(f"g:{r.name}:{gid}")
                    placed.append(([(gid, x + xo)], x))
                    x += adv
            at += pen
        if self.tight:
            for i in range(len(out) - 1):
                if self._touch(placed[i][0], placed[i + 1][0], placed[i + 1][1]):
                    self.joins[out[i]] = self.joins.get(out[i], 0) | RIGHT
                    self.joins[out[i + 1]] = self.joins.get(out[i + 1], 0) | LEFT
            if not _probe:
                # each cluster's own characters between two partner letters, after one, before one
                starts = sorted({grp[0][1] for grp in groups}) + [len(word)]
                for a, b in zip(starts, starts[1:]):
                    piece = word[a:b]
                    if (piece, rtl) in self._probed:
                        continue
                    self._probed.add((piece, rtl))
                    partner = JOIN_PARTNER.get(_script_of(piece) or self.script or "")
                    if partner and self.covers(partner):
                        for ctx in (partner + piece + partner, partner + piece, piece + partner):
                            self.keys(ctx, rtl, _probe=True)
        return out

    def glyph(self, key: str) -> Glyph:
        kind, _, rest = key.partition(":")
        if kind == "g":
            return self.r.render_gid(int(rest.split(":")[1]))
        if kind == "c":
            parts = self._parts.get(key)
            if parts is None:
                parts = []
                for p in rest.split(":", 1)[1].split(";"):
                    gid, _, off = p.partition("@")
                    dx, dy = off.split(",")
                    parts.append((int(gid), float(dx), float(dy)))
            return self.r.render_cluster(parts, key)
        return self.r.render_text(rest, key)


# --- the encoder ---------------------------------------------------------------

def _char_class(c: str, keep_latin: bool, native=None) -> str:
    o = ord(c)
    if o < 0x80:
        if not keep_latin:
            return "x"
        return "a" if c.isalnum() else "p"
    return "n" if (native or _is_native)(c) else "s"


def _runs(tok: str, keep_latin: bool, native=None) -> List[str]:
    out, cur, cls = [], "", None
    for c in tok:
        k = _char_class(c, keep_latin, native)
        if k != cls and cur:
            out.append(cur)
            cur = ""
        cur += c
        cls = k
    if cur:
        out.append(cur)
    return out


def _direction(word: str) -> str:
    """R (right-to-left strong), L (left-to-right strong), E (numbers), N."""
    classes = {unicodedata.bidirectional(c) for c in word}
    if classes & {"R", "AL"}:
        return "R"
    if "L" in classes:
        return "L"
    if classes & {"EN", "AN"}:
        return "E"
    return "N"


def _strong(t: str) -> Optional[str]:
    """Strong direction for N0-N2: L, or R (EN and AN count as R)."""
    return "L" if t == "L" else ("R" if t in ("R", "AL", "EN", "AN") else None)


def bidi_levels(chars: Sequence[str], base: int, classes: Optional[Sequence[str]] = None) -> List[int]:
    """Embedding levels of one paragraph (UAX #9 rules W1-W7, N0-N2, I1-I2) with no
    explicit embeddings or isolates: game text has none, so the paragraph is one
    isolating run sequence with sos = eos = the paragraph direction. ``chars`` are
    the paragraph's characters in logical order (an item that stands for an
    escape or a control may be given as "" with its class in ``classes``).
    Boundary neutrals (BN: joiners, format characters) are removed (X9) and take
    the level of the character after them (the paragraph level at the end), as
    ICU 78 places them. Rule L1 (trailing white space) is a
    per-line rule: see ``Encoder._emit``. (The same function as the Episode III
    kit's, which was checked there against ICU 78.)"""
    n = len(chars)
    cls = list(classes) if classes is not None else [unicodedata.bidirectional(c) or "L" for c in chars]
    keep = [i for i in range(n) if cls[i] not in ("BN", "LRE", "RLE", "LRO", "RLO", "PDF")]
    t = [("ON" if cls[i] in ("LRI", "RLI", "FSI", "PDI") else cls[i]) for i in keep]
    orig = list(t)
    e = "R" if base & 1 else "L"
    m = len(t)
    # W1: NSM takes the type of the character before it (sos at the start)
    for i in range(m):
        if t[i] == "NSM":
            t[i] = t[i - 1] if i else e
    # W2: EN after AL (last strong) is AN; W3: AL is R
    last = e
    for i in range(m):
        if t[i] in ("L", "R", "AL"):
            last = t[i]
        elif t[i] == "EN" and last == "AL":
            t[i] = "AN"
    t = ["R" if x == "AL" else x for x in t]
    # W4: one ES between ENs, one CS between two numbers of the same type
    for i in range(1, m - 1):
        if t[i] == "ES" and t[i - 1] == "EN" and t[i + 1] == "EN":
            t[i] = "EN"
        elif t[i] == "CS" and t[i - 1] == t[i + 1] and t[i - 1] in ("EN", "AN"):
            t[i] = t[i - 1]
    # W5: a sequence of ETs next to an EN becomes EN
    i = 0
    while i < m:
        if t[i] != "ET":
            i += 1
            continue
        j = i
        while j < m and t[j] == "ET":
            j += 1
        if (i and t[i - 1] == "EN") or (j < m and t[j] == "EN"):
            t[i:j] = ["EN"] * (j - i)
        i = j
    # W6: remaining separators and terminators are ON; W7: EN after L is L
    t = ["ON" if x in ("ES", "ET", "CS") else x for x in t]
    last = e
    for i in range(m):
        if t[i] in ("L", "R"):
            last = t[i]
        elif t[i] == "EN" and last == "L":
            t[i] = "L"
    # N0: paired brackets (BD16: a stack of 63, mismatches skipped)
    ch = [chars[i] for i in keep]
    pairs, stack = [], []
    for i in range(m):
        if t[i] != "ON":
            continue
        c = ch[i]
        if c in _OPEN:
            if len(stack) == 63:
                break
            if _OPEN[c] in _BRACKET_ALT:
                stack.append((i, _BRACKET_ALT[_OPEN[c]]))
            stack.append((i, _OPEN[c]))
        elif c in _CLOSE:
            for k in range(len(stack) - 1, -1, -1):
                if stack[k][1] == c:
                    o = stack[k][0]
                    pairs.append((o, i))
                    if any(_strong(x) for x in t[o + 1:i]):
                        while k and stack[k - 1][0] == o:     # ICU: a resolved pair drops
                            k -= 1                            # the opener's synonym too,
                    del stack[k:]                             # an N0d pair keeps it
                    break
    for o, c in sorted(pairs):
        inside = {_strong(x) for x in t[o + 1:c]} - {None}
        if e in inside:
            new = e
        elif inside:
            new = next((_strong(t[k]) for k in range(o - 1, -1, -1) if _strong(t[k])), e)   # N0 c
        else:
            continue
        # UAX #9 also gives marks right after a resolved bracket the bracket's
        # type; ICU 78 does not (the mark stays the neutral W1 made it), and the
        # kit follows ICU
        for b in (o, c):
            t[b] = new
    # N1 / N2: neutrals take the direction around them, else the embedding's
    i = 0
    while i < m:
        if t[i] not in ("B", "S", "WS", "ON"):
            i += 1
            continue
        j = i
        while j < m and t[j] in ("B", "S", "WS", "ON"):
            j += 1
        left = _strong(t[i - 1]) if i else e
        right = _strong(t[j]) if j < m else e
        t[i:j] = [left if left == right else e] * (j - i)
        i = j
    # I1 / I2
    lv = []
    for x in t:
        if base & 1:
            lv.append(base + 1 if x in ("L", "EN", "AN") else base)
        else:
            lv.append(base + (1 if x == "R" else 2 if x in ("EN", "AN") else 0))
    out = [base] * n
    nxt = base
    pos = {k: j for j, k in enumerate(keep)}
    for i in range(n - 1, -1, -1):
        if i in pos:
            nxt = out[i] = lv[pos[i]]
        else:
            out[i] = nxt
    return out


def reorder(levels: Sequence[int]) -> List[int]:
    """Rule L2: the visual order (indices) of one line from its levels."""
    order = list(range(len(levels)))
    if not order:
        return order
    hi = max(levels)
    lo = min(lv for lv in levels if lv & 1) if any(lv & 1 for lv in levels) else hi + 1
    for lvl in range(hi, lo - 1, -1):
        i = 0
        while i < len(order):
            if levels[order[i]] >= lvl:
                j = i
                while j < len(order) and levels[order[j]] >= lvl:
                    j += 1
                order[i:j] = order[i:j][::-1]
                i = j
            else:
                i += 1
    return order


def _is_ascii(s: str) -> bool:
    return all(0x20 <= ord(c) < 0x7F for c in s)


def _is_native(s: str) -> bool:
    """The disc's own Japanese (kana, kanji, full-width forms): left alone,
    the importers re-encode it as EUC-JP. Debug prints in the scripts are
    full of it and must not be shaped as the target script."""
    return any(0x3000 <= ord(c) <= 0x30FF or 0x3400 <= ord(c) <= 0x9FFF
               or 0xFF00 <= ord(c) <= 0xFFEF or 0x2500 <= ord(c) <= 0x25FF
               for c in s)


class _Item:
    """One piece of a paragraph: ``kind`` space / ascii (ASCII or text the
    disc's font already draws) / keys (a shaped run, already in visual order)
    / ctrl (control codes with no word after them); ``text`` is the logical
    characters the bidi pass classifies; ``level`` its embedding level."""
    __slots__ = ("kind", "payload", "d", "width", "ctrl", "text", "level", "block_l")

    def __init__(self, kind, payload, d, width, ctrl, text):
        self.kind, self.payload, self.d, self.width = kind, payload, d, width
        self.ctrl, self.text, self.level, self.block_l = ctrl, text, 0, False


def _target_runs(tok: str) -> List[Tuple[str, str]]:
    """A target-script run split by bidi class: sR right-to-left letters, sL
    left-to-right letters, sD digits (Arabic-Indic: AN / EN), sN a neutral
    (one character per run). Marks and joiners stay with the run before them."""
    out: List[Tuple[str, str]] = []
    for c in tok:
        bd = unicodedata.bidirectional(c)
        if bd in ("NSM", "BN", "") and out:
            k = out[-1][0]
        elif bd in ("R", "AL"):
            k = "sR"
        elif bd in ("L", "NSM", "BN", ""):
            k = "sL"
        elif bd in ("EN", "AN"):
            k = "sD"
        else:
            k = "sN"
        if out and out[-1][0] == k and (k != "sN" or bd in ("NSM", "BN")):
            out[-1] = (k, out[-1][1] + c)
        else:
            out.append((k, c))
    return out


class Encoder:
    """``native`` (optional) decides which non-ASCII characters the disc's
    font already draws and are passed through as text instead of shaped
    (default ``_is_native``: kana, kanji, full-width forms, box drawing);
    ``native_width(run) -> px`` measures such a run (default 20 px a char).
    The translation editor's build (txtarget) passes the retail font's real
    coverage: the accent block, every JIS X 0208 code the font draws."""

    def __init__(self, glyphset: GlyphSet, shaper, font0: Font, rtl: bool,
                 keep_latin: bool = True, width: int = 0, align: str = "left",
                 space_px: int = DEFAULT_SPACE_PX, collect: bool = False,
                 native=None, native_width=None):
        self.native = native or _is_native
        self.native_width = native_width or (lambda run: 20 * len(run))
        self.gs = glyphset
        self.shaper = shaper
        self.font = font0
        self.rtl = rtl
        self.keep_latin = keep_latin
        self.width = width
        self.align = align
        self.space_px = space_px
        self.collect = collect          # scan mode: gather keys, emit nothing
        self.counts: Counter = Counter()
        self.missing: Counter = Counter()

    # measuring
    def _ascii_width(self, s: str) -> int:
        return self.font.width_of_bytes(s.encode("ascii"))

    def _key_width(self, key: str) -> int:
        if key in self.gs.slots:
            return self.gs.width(key)
        return 20

    # one paragraph (no newlines) -> list of encoded lines
    def paragraph(self, text: str) -> List[str]:
        items: List[_Item] = []
        pending_ctrl = ""
        # control codes come as ⟦XX⟧ markers or as raw C0 characters (a
        # mail's "\r\x02" subject marker); both pass through untouched
        for m in re.finditer(r"(?:⟦[0-9A-Fa-f]{2}⟧|[\x00-\x08\x0b-\x1f])+|[ 　]+|[^ 　⟦\x00-\x1f]+", text):
            tok = m.group(0)
            if tok.startswith("⟦") or ord(tok[0]) < 0x20:
                pending_ctrl += tok
                continue
            if tok[0] in " 　":
                items.append(_Item("space", tok, "N", self.space_px * len(tok), pending_ctrl, tok))
            else:
                # a token is split into runs: ASCII letters/digits, ASCII
                # punctuation, the disc's own Japanese symbols, and target
                # script — so a Hebrew prefix glued to a Latin name, brackets
                # around a number, or a ■ bullet before a word each get the
                # right treatment
                for part in _runs(tok, self.keep_latin, self.native):
                    items += self._word(part, pending_ctrl)
                    pending_ctrl = ""
            pending_ctrl = ""
        if pending_ctrl:
            items.append(_Item("ctrl", "", "N", 0, pending_ctrl, ""))
        # a paragraph with no right-to-left letters (an untranslated English
        # line, a bare number) stays left-to-right even in an RTL project
        has_r = any(it.d == "R" for it in items)
        base_rtl = has_r if self.rtl is None or self.rtl else False
        # UAX #9: the whole paragraph is resolved before it is wrapped, so
        # brackets pair and numbers bind across what becomes a line break
        items = self._resolve(items, 1 if base_rtl else 0)
        if self.collect:
            return []
        lines = self._wrap(items) if self.width else [items]
        return [self._emit(line, base_rtl) for line in lines]

    def _shape(self, tok: str, rtl: bool) -> Tuple[List[str], int]:
        keys = self.shaper.keys(tok, rtl)
        if self.collect:
            self.counts.update(keys)
            return keys, 0
        w = 0
        for k in keys:
            if k not in self.gs.slots:
                self.missing[k] += 1
            w += self._key_width(k)
        return keys, w

    def _word(self, tok: str, ctrl: str) -> List["_Item"]:
        d = _direction(tok)
        if _is_ascii(tok) and self.keep_latin:
            return [_Item("ascii", tok, d, self._ascii_width(tok), ctrl, tok)]
        if all(self.native(c) for c in tok):
            # the default ``native`` is the disc's own Japanese: one
            # left-to-right block whatever it holds (as before). A custom
            # ``native`` keeps each character's own class, so « … — stay
            # neutral inside right-to-left text.
            it = _Item("ascii", tok, "L" if self.native is _is_native else d,
                       self.native_width(tok), ctrl, tok)
            it.block_l = self.native is _is_native
            return [it]
        classes = {unicodedata.bidirectional(c) for c in tok}
        if not classes & {"R", "AL", "AN"}:
            # no right-to-left letter or Arabic digit: one shaped run, as ever
            keys, w = self._shape(tok, False)
            return [_Item("keys", keys, d, w, ctrl, tok)]
        # target script with right-to-left content: one shaped run per bidi
        # class, so a run never straddles two embedding levels
        out = []
        for k, s in _target_runs(tok):
            if k == "sN":
                # a neutral: shaped once its level is known (rule L4 mirrors
                # it on an odd level) — see ``_resolve``
                it = _Item("keys", None, "N", 0, ctrl, s)
            else:
                keys, w = self._shape(s, k == "sR")
                it = _Item("keys", keys, _direction(s), w, ctrl, s)
            ctrl = ""
            out.append(it)
        return out

    def _resolve(self, items: List["_Item"], base: int) -> List["_Item"]:
        """Resolve the paragraph's embedding levels (``bidi_levels``, UAX #9)
        over all its items at once. An ASCII or native item whose characters
        land on different levels is split there (each piece re-measured); a
        shaped run is one level by construction (``_target_runs``)."""
        chars: List[str] = []
        classes: List[str] = []
        owner: List[int] = []
        for n, it in enumerate(items):
            if it.kind == "space":
                units = [(c, "WS") for c in it.text]
            elif it.kind == "ctrl":
                units = [("", "BN")]                        # codes at the paragraph's end
            elif it.block_l:
                units = [(c, "L") for c in it.text]
            else:
                units = [(c, unicodedata.bidirectional(c) or "L") for c in it.text]
            for c, k in units:
                chars.append(c)
                classes.append(k)
                owner.append(n)
        lv = bidi_levels(chars, base, classes)
        per: List[List[int]] = [[] for _ in items]
        own: List[List[int]] = [[] for _ in items]
        for n, v, k in zip(owner, lv, classes):
            per[n].append(v)
            if k != "BN":
                own[n].append(v)
        out: List[_Item] = []
        for it, levels, mine in zip(items, per, own):
            if it.kind == "ascii" and len(set(levels)) > 1:
                i = 0
                while i < len(levels):
                    j = i
                    while j < len(levels) and levels[j] == levels[i]:
                        j += 1
                    sub = it.payload[i:j]
                    w = self._ascii_width(sub) if _is_ascii(sub) else self.native_width(sub)
                    piece = _Item("ascii", sub, _direction(sub), w, it.ctrl if i == 0 else "", sub)
                    piece.level = levels[i]
                    out.append(piece)
                    i = j
                continue
            # a joiner (BN) sits on the next character's level, but it was
            # shaped into this run, so the run's own characters decide
            it.level = max(mine or levels) if levels else base
            if it.kind == "keys" and it.payload is None:
                s = it.text
                if it.level & 1:                            # L4: mirrored glyph
                    s = "".join(MIRROR.get(c, c) for c in s)
                it.payload, it.width = self._shape(s, False)
            out.append(it)
        return out

    def _wrap(self, items):
        """Greedy fill; breaks only at spaces, so a word and the punctuation
        or control codes glued to it always travel together."""
        groups, grp = [], []           # runs of non-space items
        for it in items:
            if it.kind == "space":
                if grp:
                    groups.append(grp)
                groups.append([it])
                grp = []
            else:
                grp.append(it)
        if grp:
            groups.append(grp)
        lines, cur, cur_w = [], [], 0
        for g in groups:
            w = sum(it.width for it in g)
            if g[0].kind == "space":
                if cur:
                    cur += g
                    cur_w += w
                continue
            if cur and cur_w + w > self.width:
                while cur and cur[-1].kind == "space":
                    cur.pop()
                lines.append(cur)
                cur, cur_w = [], 0
            cur += g
            cur_w += w
        while cur and cur[-1].kind == "space":
            cur.pop()
        if cur or not lines:
            lines.append(cur)
        return lines

    def _emit(self, items, base_rtl: bool) -> str:
        base = 1 if base_rtl else 0
        levels = [it.level for it in items]
        k = len(items)                  # L1: trailing white space (and codes after it)
        while k and items[k - 1].kind in ("space", "ctrl"):
            k -= 1
            levels[k] = base
        order = reorder(levels)         # L2
        out = []
        line_w = 0
        lead = items[0].ctrl if items else ""   # control codes before the first word
        if lead:
            out.append(lead)
        for idx in order:
            it = items[idx]
            if idx != 0:
                out.append(it.ctrl)
            line_w += it.width
            if it.kind == "space":
                out.append(it.payload)
            elif it.kind == "ascii":
                s = it.payload
                if levels[idx] & 1:     # L2 inside the piece, L4 mirroring
                    s = "".join(MIRROR.get(c, c) for c in s[::-1])
                out.append(s)
            elif it.kind == "keys":
                out.append("".join(self._code_text(k) for k in it.payload))
        text = "".join(out)
        if self.width and self.align == "right" and base_rtl and line_w < self.width:
            text = " " * ((self.width - line_w) // self.space_px) + text
        return text

    def _code_text(self, key: str) -> str:
        if key not in self.gs.slots:
            return "⟦A1⟧⟦A2⟧"          # visible tofu: JIS row-1 cell 2 (、)
        b = self.gs.code_bytes(key)
        return f"⟦{b[0]:02X}⟧⟦{b[1]:02X}⟧"

    def _para(self, p: str) -> str:
        if not p.strip():
            return p
        # leading/trailing spaces are the scripts' manual centering: keep them
        # where they are instead of letting the bidi pass flip them
        head = p[:len(p) - len(p.lstrip(" "))]
        tail = p[len(p.rstrip(" ")):]
        body = p.strip(" ")
        return head + "\n".join(self.paragraph(body) or [""]) + tail

    def string(self, text: str) -> str:
        """Whole logical string (may contain newlines) -> encoded string."""
        return "\n".join(self._para(p) for p in text.split("\n"))


def selftest() -> int:
    """The bidi pass on fixed cases (no disc, no font): embedding levels by
    UAX #9, and whole lines through the encoder in visual order."""
    bad = []
    for text, base, want in (
            ("ابج KOS-MOS (3).", 1, [1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1]),   # W7, N0 c
            ("50%", 1, [2, 2, 2]),                                                       # W5
            ("(ابج 3)", 1, [1, 1, 1, 1, 1, 2, 1]),                                       # N0 b
            ("abc ابج 12", 0, [0, 0, 0, 0, 1, 1, 1, 1, 2, 2]),                           # W2, N1
            ("אב-12", 1, [1, 1, 1, 2, 2])):
        got = bidi_levels(list(text), base)
        if got != want:
            bad.append(f"levels {text!r}: {got}, want {want}")
    if reorder([1, 1, 1, 2, 2, 2, 1]) != [6, 3, 4, 5, 2, 1, 0]:
        bad.append("reorder (L2)")

    class _Slots(dict):
        def __contains__(self, k):
            return True

    class _GS:
        slots = _Slots()

        def width(self, k):
            return 10

    class _Font:
        def width_of_bytes(self, b):
            return 10 * len(b)

    class _Enc(Encoder):
        def _code_text(self, key):
            return key[2:]

    for text, kw, want in (
            ("אבג KOS-MOS (3).", {}, ".KOS-MOS (3) גבא"),
            ("(אבג 3)", {}, "(3 גבא)"),
            ("«אב» 50%", {}, "50% «בא»"),
            ("no right-to-left here (1).", {}, "no right-to-left here (1)."),
            ("⟦15⟧⟦02⟧אב גד", {}, "⟦15⟧⟦02⟧דג בא"),
            ("אב גד הו", {"width": 50}, "דג בא\nוה")):
        got = "\n".join(_Enc(_GS(), SimpleShaper(True), _Font(), True, **kw).paragraph(text))
        if got != want:
            bad.append(f"line {text!r}: {got!r}, want {want!r}")
    for b in bad:
        print("FAIL", b)
    print(f"langpack: bidi self-test, {11 + 1 - len(bad)} of 12 cases right")
    joins_bad = _joins_selftest()
    print("self-test", "passed" if not (bad or joins_bad) else "FAILED")
    return 1 if bad or joins_bad else 0


def _printed(gs: GlyphSet, font: Font, keys: Sequence[str]):
    """The keys printed side by side by ``line_columns``: (columns with ink per
    row set, the pen position where each key starts)."""
    data = b"".join(gs.code_bytes(k) for k in keys)
    img, width = line_columns(font, data)
    pens, pen = [], 0
    for k in keys:
        pens.append(pen)
        pen += gs.width(k)
    return img, pens + [pen]


def _gap(img, x: int) -> Optional[int]:
    """Blank columns between the ink left of pen position ``x`` and the ink right
    of it, on the row where they come closest (None: no row has ink on both sides)."""
    best = None
    for row in img:
        a = next((c for c in range(x - 1, -1, -1) if row[c]), None)
        b = next((c for c in range(x, len(row)) if row[c]), None)
        if a is not None and b is not None:
            best = b - a - 1 if best is None else min(best, b - a - 1)
    return best


def _joins_selftest() -> int:
    """Joining sides and what the printer draws with them: the cell forms (no
    font), then Arabic, N'Ko and Devanagari with fonts of this machine."""
    import glyphs as glyphmod
    from glyphs import TTFRenderer
    ok = [0, 0]

    def check(cond, what):
        ok[0 if cond else 1] += 1
        if not cond:
            print("FAIL", what)

    # hand-drawn cells: sides from the presentation forms
    ss = SimpleShaper(True, tight=True)
    sk = ss.keys("\u0628\u0628\u0627", True)[::-1]       # logical: initial beh, medial beh, final alef
    ss.keys("\u062f\u0648", True)
    sj = [ss.joins.get(k, 0) for k in sk]
    check(sj == [LEFT, LEFT | RIGHT, RIGHT] and ss.joins.get("u:\ufea9") == 0 and ss.joins.get("u:\ufeed") == 0
          and len(sk) == 3,
          f"cells: initial joins on its left, medial on both, final on its right; isolated dal and waw on neither {sj}")
    check(SimpleShaper(True).keys("\u0628\u0628", True) == ss.keys("\u0628\u0628", True)
          and not SimpleShaper(True).joins, "cells: tight changes no key, and nothing is recorded without it")

    # the printer's columns: a glyph with ink outside its metrics is cut to left - 1 .. right + 1
    f = glyphmod._blank_font()
    gs0 = GlyphSet("clip")
    gs0.add(Glyph("u:a", glyphmod._box(3, 8)))
    gs0.allocate(["u:a"])
    gs0.apply(f)
    cell = gs0.slots["u:a"]["cell"]
    bm = f.cell(cell)
    for y in range(8, 20):
        bm[y][0] = bm[y][12] = 3                       # stray ink the game never shows
    f.set_cell(cell, bm)
    img, _w = line_columns(f, gs0.code_bytes("u:a") * 2)
    cols = sorted({x for row in img for x, v in enumerate(row) if v})
    check(cols == [1, 2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14],
          f"the preview draws only the columns the printer draws (left - 1 .. right + 1), 2 px between plain glyphs {cols}")

    def scan(path, face, px, base, xs, script, lang, words, rtl, tight=True):
        """Shape ``words``, place the glyphs (tight sides from the shaper), draw them
        into a blank font. -> (shaper, glyph set, font, keys per word)."""
        r = TTFRenderer(path, px, base, face, xscale=xs)
        sh = HBShaper(r, script, lang, tight=tight)
        per = [sh.keys(w, rtl) for w in words]
        order = list(dict.fromkeys(k for ks in per for k in ks))
        g = GlyphSet(str(path))
        for k in order:
            g.add(sh.glyph(k))
        g.allocate(order, tight={k: _side_text(sh.joins.get(k, 0)) for k in order} if tight else False)
        fnt = glyphmod._blank_font()
        g.apply(fnt)
        return sh, g, fnt, per

    def joined(sh, g, fnt, keys):
        """Per neighbouring pair: (the shaper says both sides join, blank columns drawn between them)."""
        img, pens = _printed(g, fnt, keys)
        out = []
        for i in range(len(keys) - 1):
            both = bool(sh.joins.get(keys[i], 0) & RIGHT) and bool(sh.joins.get(keys[i + 1], 0) & LEFT)
            out.append((both, _gap(img, pens[i + 1])))
        return out

    arial = Path("/System/Library/Fonts/Supplemental/Arial.ttf")
    if arial.exists():
        words = ["\u0645\u0631\u062d\u0628\u0627", "\u0628\u0643\u0645", "\u060c", "\u0648\u0631\u062f",
                 "\u062f\u0627\u0631", "\u0625\u0646\u0647\u0627\u0621", "\u0633\u0644\u0627\u0645"]
        sh, g, fnt, per = scan(arial, 0, 20.0, 18, 0.8, "Arab", "ar", words, True)
        name = lambda k: sh.r.gid_name(int(k.split(":")[2]))
        side = {name(k): sh.joins.get(k, 0) for ks in per for k in ks}
        # alef, hamza and the comma never join; a final alef joins on its right only. Arial
        # draws isolated and final reh, dal and waw with one glyph, which so joins on its
        # right, and initial and medial meem with one glyph, which joins on both sides
        want = {"uni0627": 0, "uni0621": 0, "uni060C": 0, "uni0625": 0, "uni0627.fina": RIGHT,
                "uni0631": RIGHT, "uni062F": RIGHT, "uni0648": RIGHT, "uni0645.init": LEFT | RIGHT}
        diff = {n: (side.get(n), v) for n, v in want.items() if side.get(n) != v}
        check(not diff, f"Arial: joining sides follow the font's forms; alef, hamza and the comma join on "
                        f"neither side ({diff or 'all as expected'})")
        check(g.verify(fnt) == [], f"Arial: every glyph's ink is inside its drawn columns ({g.verify(fnt)[:3]})")
        res = [x for ks in per for x in joined(sh, g, fnt, ks)]
        check(res and all(gap == 0 for both, gap in res if both) and all((gap or 0) >= 1 for both, gap in res if not both),
              f"Arial: joined letters are drawn with no blank column between them, the others with one or two ({res})")
        _sh0, g0, f0, per0 = scan(arial, 0, 20.0, 18, 0.8, "Arab", "ar", words, True, tight=False)
        res0 = [gap for ks in per0 for _b, gap in joined(_sh0, g0, f0, ks)]
        check(res0 and min(res0) >= 2 and all("tight" not in s_ for s_ in g0.slots.values()),
              f"Arial without tight: 2 px or more between all letters, as the game draws them today ({res0})")
        # a glyph's sides come from the font alone: one word on its own gets what a whole text gets
        alone = {}
        for w_ in words:
            sh1 = HBShaper(TTFRenderer(arial, 20.0, 18, 0, xscale=0.8), "Arab", "ar", tight=True)
            for k in sh1.keys(w_, True):
                alone[k] = sh1.joins.get(k, 0)
        whole = {k: sh.joins.get(k, 0) for k in alone}
        check(alone == whole, "Arial: a line shaped alone (the preview) gets the sides a whole project gets "
                              f"({ {k: (alone[k], whole[k]) for k in alone if alone[k] != whole[k]} })")
    else:
        print("not run: font not found (/System/Library/Fonts/Supplemental/Arial.ttf)")
    geeza = Path("/System/Library/Fonts/GeezaPro.ttc")
    if geeza.exists():
        # reh and waw do not join; their tails cross the pen boundary at one height in this font
        sh, g, fnt, per = scan(geeza, 0, 20.0, 18, 0.8, "Arab", "ar",
                               ["\u0648\u0631\u062f", "\u0645\u0631\u062d\u0628\u0627"], True)
        res = [x for ks in per for x in joined(sh, g, fnt, ks)]
        side = {sh.r.gid_name(int(k.split(":")[2])): sh.joins.get(k, 0) for ks in per for k in ks}
        check(not side.get("u0648.waw", 0) & LEFT and [b for b, _ in res] == [False, False, True, True, False, True]
              and all(gap == 0 for both, gap in res if both),
              f"Geeza Pro: reh and waw, whose tails only cross the pen line, are not taken as joined ({side}, {res})")
    else:
        print("not run: font not found (/System/Library/Fonts/GeezaPro.ttc)")
    nko = Path("/System/Library/Fonts/Supplemental/NotoSansNKo-Regular.ttf")
    if nko.exists():
        word = "\u07de\u07de\u07de"
        sh, g, fnt, per = scan(nko, 0, 20.0, 18, 0.8, "Nkoo", "nqo", [word, "\u07d2\u07de\u07cf", "\u060c", "\u061f"], True)
        kk = per[0]
        check([sh.joins.get(k, 0) for k in kk] == [RIGHT, LEFT | RIGHT, LEFT],
              f"Noto Sans NKo: the three forms of ka join right, both, left ({[sh.joins.get(k, 0) for k in kk]})")
        res = [x for ks in per[:2] for x in joined(sh, g, fnt, ks)]
        check(res and all(both and gap == 0 for both, gap in res) and g.verify(fnt) == [],
              f"Noto Sans NKo: joined letters are drawn with no blank column between them ({res})")
        check(not sh.notdef and all(sh.joins.get(k, 0) == 0 for ks in per[2:] for k in ks),
              "Noto Sans NKo: the Arabic comma and question mark of a N'Ko line are drawn from the font and join nothing")
    else:
        print("not run: font not found (/System/Library/Fonts/Supplemental/NotoSansNKo-Regular.ttf)")
    koh = Path("/System/Library/Fonts/Kohinoor.ttc")
    if koh.exists():
        sh, g, fnt, per = scan(koh, 0, 18.0, 16, 0.8, "Deva", "hi", ["\u0928\u092e\u0938\u094d\u0924\u0947"], False)
        dj = [sh.joins.get(k, 0) for k in per[0]]
        res = joined(sh, g, fnt, per[0])
        check(dj and all(j == LEFT | RIGHT for j in dj) and all(gap == 0 for _b, gap in res),
              f"Kohinoor: the headline joins every cell of the word, drawn with no gap ({dj}, {res})")
    else:
        print("not run: font not found (/System/Library/Fonts/Kohinoor.ttc)")
    print(f"langpack: joining self-test, {ok[0]} of {ok[0] + ok[1]} checks right")
    return ok[1]


# --- trees ---------------------------------------------------------------------

def _iter_tree(tree: Path):
    for p in sorted(tree.rglob("*")):
        if p.is_file() and p.suffix == ".txt":
            yield p


def _transform_file(path: Path, fn) -> str:
    with open(path, encoding="utf-8-sig", newline="") as fh:   # keep \r as a control byte
        text = fh.read()
    if text.startswith(("# evttext", "# ovltext")):
        from evttext import _escape, _unescape
        out = []
        for line in text.split("\n"):
            if line.startswith("@") and "\t" in line:
                key, _, body = line.partition("\t")
                out.append(key + "\t" + _escape(fn(_unescape(body))))
            else:
                out.append(line)
        return "\n".join(out)
    return fn(text)


def _load_disc_fonts(iso: Optional[str], font0: Optional[str], font1: Optional[str]):
    if iso:
        from repack import read_entry
        return (Font.from_bytes(read_entry(iso, 0, "font0.tex")),
                Font.from_bytes(read_entry(iso, 0, "font1.tex")))
    if not font0:
        raise GlyphError("give --iso, or --font0 (and --font1)")
    f0 = Font.load(font0)
    return f0, (Font.load(font1) if font1 else Font.from_bytes(f0.to_bytes()))


def _make_shaper(cfg: dict, joins: bool = False):
    """The shaper of one langpack config. ``joins``: also record which sides of each
    glyph join (scan with a tight config; encoding needs no such record)."""
    tight = joins and bool(cfg.get("tight"))
    if cfg.get("ttf"):
        from glyphs import TTFRenderer
        r = TTFRenderer(cfg["ttf"], cfg.get("px", 20.0), cfg.get("baseline", 17),
                        cfg.get("face", 0), xscale=cfg.get("xscale", 1.0))
        return HBShaper(r, cfg.get("script"), cfg.get("language"), tight=tight)
    return SimpleShaper(bool(cfg.get("rtl")), tight=tight)


def cmd_scan(a) -> int:
    f0, f1 = _load_disc_fonts(a.iso, a.font0, a.font1)
    cfg = {"ttf": a.font, "px": a.px, "baseline": a.baseline, "face": a.face,
           "script": a.script, "language": a.language, "rtl": a.rtl,
           "keep_latin": not a.reclaim_latin}
    if a.tight:
        cfg["tight"] = True
    shaper = _make_shaper(cfg, joins=True)
    gs = GlyphSet(a.font or a.cells or "")
    if a.extend:
        # a second script into the same fonts: keep every slot already
        # given out (pass the first run's font0/font1 as --font0/--font1)
        gs = GlyphSet.load(a.extend)
        gs.source += f" + {a.font or a.cells}"
    if a.cells:
        keys = Path(a.keys).read_text(encoding="utf-8").split("\n")
        keys = [k if k.startswith(("u:", "g:", "c:")) else f"u:{k}" for k in keys if k]
        drawn = from_png(a.cells, keys, a.cells)
        for g in drawn.glyphs.values():
            gs.add(g)
    enc = Encoder(gs, shaper, f0, a.rtl, keep_latin=not a.reclaim_latin, collect=True)
    tree = Path(a.text)
    n = 0
    for p in _iter_tree(tree):
        _transform_file(p, enc.string)
        n += 1
    order = [k for k, _ in enc.counts.most_common()]
    missing = [k for k in order if k not in gs.glyphs]
    if missing and not a.cells:
        for k in missing:
            gs.add(shaper.glyph(k))
    elif missing:
        raise GlyphError(f"{len(missing)} keys have no cell in {a.cells}: {missing[:8]}")
    # --tight: the sides where the font joins each glyph to its neighbour (shaper.joins)
    tight = {k: _side_text(shaper.joins.get(k, 0)) for k in order} if cfg.get("tight") else False
    gs.allocate(order, keep_latin=not a.reclaim_latin, prop_only=a.prop_only,
                wide_only=a.wide_only, tight=tight)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for f, name in ((f0, "font0.tex"), (f1, "font1.tex")):
        gs.apply(f)
        (out / name).write_bytes(f.to_bytes())
        (out / f"{name[:-4]}_preview.png").write_bytes(fontmod.sheet_to_png(f.sheets[3]))
    gs.save(out / "glyphset.json")
    (out / "langpack.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    if getattr(shaper, "notdef", None):
        print(f"warning: {len(shaper.notdef)} word(s) use characters this font "
              f"lacks (drawn as the font's .notdef): {sorted(shaper.notdef)[:6]}")
    tiers = Counter(v["tier"] for v in gs.slots.values())
    print(f"scanned {n} files: {sum(enc.counts.values())} glyph uses, "
          f"{len(order)} distinct glyphs -> {tiers.get('prop', 0)} proportional slots, "
          f"{tiers.get('wide', 0)} wide cells")
    if tight:
        print(tight_report(gs, order))
    print(f"wrote {out / 'glyphset.json'}, font0.tex, font1.tex (+ sheet previews)")
    print("patch the fonts with: cli.py patch --set chain0:font0.tex=... --set chain0:font1.tex=...")
    return 0


def cmd_encode(a) -> int:
    gs = GlyphSet.load(a.glyphset)
    cfgp = Path(a.glyphset).with_name("langpack.json")
    cfg = json.loads(cfgp.read_text(encoding="utf-8")) if cfgp.exists() else {}
    f0 = Font.load(a.font0) if a.font0 else Font.load(Path(a.glyphset).with_name("font0.tex"))
    shaper = _make_shaper(cfg)
    rtl = cfg.get("rtl") if a.rtl is None else a.rtl
    enc = Encoder(gs, shaper, f0, rtl, keep_latin=cfg.get("keep_latin", True),
                  width=a.width, align=a.align, space_px=a.space_px)
    src, dst = Path(a.text), Path(a.out)
    if dst.resolve() == src.resolve() or src.resolve() in dst.resolve().parents:
        raise SystemExit("--out must be a different folder, outside --text: encoding in place would overwrite the translation")
    n = 0
    for p in _iter_tree(src):
        rel = p.relative_to(src)
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="") as fh:
            fh.write(_transform_file(p, enc.string))
        n += 1
    for p in src.rglob("*"):
        if p.is_file() and p.suffix != ".txt":
            d = dst / p.relative_to(src)
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_bytes(p.read_bytes())
    print(f"encoded {n} files -> {dst}")
    if enc.missing:
        print(f"warning: {sum(enc.missing.values())} glyph uses had no slot "
              f"(re-run scan): {list(enc.missing)[:6]}")
        return 1
    return 0


def tight_report(gs: GlyphSet, keys: Sequence[str]) -> str:
    """One log line: how many placed glyphs join on which sides."""
    n = Counter(gs.slots[k].get("tight", "") for k in keys if k in gs.slots and gs.slots[k]["tier"] == "prop")
    wide = sum(1 for k in keys if k in gs.slots and gs.slots[k]["tier"] != "prop")
    return (f"tight: {n['lr']} glyphs join on both sides, {n['l']} on the left only, {n['r']} on the right "
            f"only, {n['']} on neither (a side that does not join keeps its blank column)"
            + (f"; {wide} in 20 px kanji cells, which cannot join" if wide else ""))


def line_columns(font: Font, data: bytes) -> Tuple[List[List[int]], int]:
    """One text line as the printer draws it: (24 rows of pixel values, width).
    ``xglFontFlushCore`` draws a proportional glyph from cell column left - 1 to
    right + 1 and advances right - left + 3 (the pair plus 0x00FF from
    ``xglFontGetProportionalSize``); a column past the cell's last is the next
    cell's first, as in the texture. Other codes draw their whole 20 px cell."""
    pen, cells = 0, []
    i = 0
    while i < len(data):
        b = data[i]
        if b < 0x20:
            i += fontmod.control_length(data, i)
            continue
        if b < 0x80:
            code = ascii_to_code(b)
            i += 1
        else:
            code = (b << 8) | data[i + 1]
            i += 2
        p = prop_index(code)
        cell = glyph_cell(code)
        if 0 <= p < len(font.metrics) and font.metrics[p][0] != 0:
            left, right = font.metrics[p]
            cells.append((cell, pen, left - 1, right + 1))
            pen += right - left + 3
        elif p >= 0:          # blank/space slot
            pen += DEFAULT_SPACE_PX
        else:
            cells.append((cell, pen, 0, fontmod.CELL_W - 1))
            pen += 20
    W = max(pen + 2, 1)
    img = [[0] * W for _ in range(fontmod.CELL_H)]
    for cell, x0, c0, c1 in cells:
        bm = font.cell(cell)
        nxt = None
        for c in range(c0, c1 + 1):
            if c < fontmod.CELL_W:
                src, col = bm, c
            elif (cell + 1) % fontmod.CELLS_PER_ROW:
                if nxt is None:
                    nxt = font.cell(cell + 1)
                src, col = nxt, c - fontmod.CELL_W
            else:
                continue
            x = x0 + c - c0
            if 0 <= x < W:
                for y in range(fontmod.CELL_H):
                    if src[y][col]:
                        img[y][x] = max(img[y][x], src[y][col])
    return img, W


def render_line(font: Font, data: bytes, scale: int = 2) -> bytes:
    """PNG of one text line drawn from the font's cells the way the printer
    draws it (``line_columns``): only the columns the game shows of each glyph."""
    img, W = line_columns(font, data)
    flat = bytearray()
    for row in img:
        for _ in range(scale):
            for v in row:
                flat += bytes([v]) * scale
    return fontmod.sheet_to_png(flat, W * scale, fontmod.CELL_H * scale)


def cmd_preview(a) -> int:
    gs = GlyphSet.load(a.glyphset)
    cfgp = Path(a.glyphset).with_name("langpack.json")
    cfg = json.loads(cfgp.read_text(encoding="utf-8")) if cfgp.exists() else {}
    f0 = Font.load(a.font0 or Path(a.glyphset).with_name("font0.tex"))
    enc = Encoder(gs, _make_shaper(cfg), f0, cfg.get("rtl") if a.rtl is None else a.rtl,
                  keep_latin=cfg.get("keep_latin", True), width=a.width, align=a.align)
    from textpack import encode_text
    encoded = enc.string(a.text)
    print(encoded)
    lines = [encode_text(l) for l in encoded.split("\n")]
    pngs = [render_line(f0, l, a.scale) for l in lines]
    if len(pngs) == 1:
        Path(a.out).write_bytes(pngs[0])
    else:
        for i, p in enumerate(pngs):
            Path(a.out).with_name(f"{Path(a.out).stem}_{i}{Path(a.out).suffix}").write_bytes(p)
    print(f"preview -> {a.out} ({len(lines)} line(s))")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("scan")
    ps.add_argument("--iso", help="retail ISO (source of the two fonts)")
    ps.add_argument("--font0"); ps.add_argument("--font1")
    ps.add_argument("--text", required=True, help="translated tree (logical order)")
    ps.add_argument("--font", help="TrueType/OpenType font to rasterise from")
    ps.add_argument("--face", type=int, default=0, help="face index inside a .ttc")
    ps.add_argument("--px", type=float, default=20.0, help="em size in pixels")
    ps.add_argument("--baseline", type=int, default=17, help="baseline row in the 24 px cell")
    ps.add_argument("--script", help="HarfBuzz script tag: Arab, Hebr, Deva, Cyrl, …")
    ps.add_argument("--language", help="BCP-47 language for shaping (ar, he, hi, …)")
    ps.add_argument("--rtl", action="store_true", help="right-to-left paragraphs")
    ps.add_argument("--cells", help="PNG sheet of hand-drawn cells instead of --font")
    ps.add_argument("--keys", help="text file, one key per line, matching --cells order")
    ps.add_argument("--reclaim-latin", action="store_true",
                    help="free the A-Z/a-z slots too (translation uses no Latin)")
    ps.add_argument("--extend", help="glyphset.json from an earlier scan (another "
                    "script/font) to add to instead of starting fresh")
    ps.add_argument("--prop-only", action="store_true")
    ps.add_argument("--tight", action="store_true",
                    help="joining letters touch: where the font joins two glyphs (a joining stroke or a "
                         "headline), their ink runs to the drawn edge on that side; other sides keep the "
                         "game's blank column")
    ps.add_argument("--wide-only", action="store_true")
    ps.add_argument("--out", required=True)
    pe = sub.add_parser("encode")
    pe.add_argument("--text", required=True)
    pe.add_argument("--glyphset", required=True)
    pe.add_argument("--font0")
    pe.add_argument("--out", required=True)
    pe.add_argument("--width", type=int, default=0, help="wrap width in pixels (0 = none)")
    pe.add_argument("--align", choices=("left", "right"), default="left")
    pe.add_argument("--space-px", type=int, default=DEFAULT_SPACE_PX)
    pe.add_argument("--rtl", dest="rtl", action="store_true", default=None)
    pe.add_argument("--ltr", dest="rtl", action="store_false")
    pp = sub.add_parser("preview")
    pp.add_argument("--glyphset", required=True)
    pp.add_argument("--font0")
    pp.add_argument("--text", required=True)
    pp.add_argument("--out", required=True)
    pp.add_argument("--width", type=int, default=0)
    pp.add_argument("--align", choices=("left", "right"), default="left")
    pp.add_argument("--scale", type=int, default=2)
    pp.add_argument("--rtl", dest="rtl", action="store_true", default=None)
    pp.add_argument("--ltr", dest="rtl", action="store_false")
    if argv is None:
        argv = sys.argv[1:]
    if list(argv) == ["--self-test"]:
        return selftest()
    a = ap.parse_args(argv)
    try:
        return {"scan": cmd_scan, "encode": cmd_encode, "preview": cmd_preview}[a.cmd](a)
    except GlyphError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
