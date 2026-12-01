#!/usr/bin/env python3
"""coverage.py — every place Episode I keeps text a player reads, and what the kit does with it.

``text-coverage`` prints one row per text source of a disc: what it is, the
command that exports and imports it, its count on this disc and its status.
Every count is taken from the image given, with the code the commands
themselves run (``textpack``, ``evttext``, ``ovltext``, the translation
editor's catalog), so the report is a measurement of that disc, not a list
kept by hand.

Statuses:

* ``editable``: exported to a UTF-8 tree and imported back at any length
  (the object is rebuilt, and relocated with ``--grow`` when it outgrows
  its sectors).
* ``in place``: exported and imported, each string within its slot or its
  fixed-size record.
* ``editor only``: read and written by the translation editor
  (``editor`` / ``tx-build``); no export tree of its own.
* ``picture``: words drawn into a texture or a movie frame. They need
  picture or video editing; the row names the tool that writes the result
  back.
* ``not text``: listed so nobody has to look again.

``--scan`` measures what the tools do *not* reach. It reads every object in
the tables of contents (ARX objects unpacked; movies and sound streams left
out), the boot executable and the overlays, and looks for runs that read
like English prose (a capitalised word followed by two or more words).
Each run is then checked against the tools: inside a ``text-export`` file,
inside an ``.evt`` string literal, inside a string ``ovl-export`` lists
(one the code points at). A run outside those is looked up in the
translation editor's catalog (USA disc), which also reads the fixed-size
tables; what no tool has is printed per file type with examples. It is a
heuristic for *finding* text, so it over-counts (debug format strings read
like prose too, and so does the odd run of bytes in a binary file) and it
cannot see words drawn as pixels; what it gives is a ceiling on the prose
the tools miss.

    python cli.py text-coverage --iso GAME.iso [--scan] [--tsv OUT.tsv]
    python coverage.py --self-test [--iso GAME.iso]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import arx                                            # noqa: E402
import region                                         # noqa: E402
from chains import CHAINS, ChainReader, available_chains  # noqa: E402
from iso9660 import IsoImage                          # noqa: E402
from toc import parse_toc                             # noqa: E402


@dataclass
class Row:
    group: str        # "text", "font", "picture", "other"
    source: str
    where: str
    command: str
    count: str
    status: str
    note: str = ""


# the translation editor's families: where the text is stored, the command
# line tools that reach the same bytes, and how an edit is written back
FAMILY = {
    "evt": ("scene\\*.evt (Java class constant pools)", "evt-export / evt-import; dialogue; editor", "editable",
            "any length: the class and its FL00 container are rebuilt (evttext.py)"),
    "umn": ("*.txt, *.uml objects", "text-export / text-import; editor", "editable",
            "grows to the object's sectors, past them with --grow (textpack.py)"),
    "ovl": ("boot executable and OV*.OVL (C string literals)", "ovl-export / ovl-import; editor", "in place",
            "within the slot, or moved to the end of the overlay / a new boot-ELF segment with --grow "
            "(ovltext.py)"),
    "fix": ("fixed-size record tables in data files", "editor / tx-build", "editor only",
            "each text within its record's field (txfam_fix.py)"),
}

# extensions the scan does not read: video, sound streams, and sequenced-music banks
SCAN_SKIP = {"pss", "ipu", "vds", "vdm", "swd", "smd"}
_PROSE = re.compile(rb"[A-Z][a-z']+,?(?: [A-Za-z][A-Za-z'\-]*[,.!?]?){2,}")


def _toc(iso: IsoImage):
    """(chain, reader, entry) for every object in the tables of contents."""
    for chain in available_chains(iso):
        reader = ChainReader(iso, chain)
        for e in parse_toc(reader.toc_bytes(), CHAINS[chain][0]):
            yield chain, reader, e


def _file_rows(iso: IsoImage, iso_path: str) -> List[Row]:
    import evttext
    import ovltext
    rows: List[Row] = []
    ext = Counter()
    for _chain, _reader, e in _toc(iso):
        ext[(e.ext, e.compressed)] += 1
    n_txt, n_uml = ext[("txt", False)], ext[("uml", False)]
    rows.append(Row("text", "whole-file text: scene planner files, U.M.N. chat and database pages",
                    "*.txt", "text-export / text-import", f"{n_txt} files", "editable",
                    "EUC-JP; a file may grow to its sector allocation, past it with --grow"))
    rows.append(Row("text", "U.M.N. mail", "*.uml", "text-export / text-import", f"{n_uml} files", "editable",
                    "the text grows, the attached pictures are shifted and their pointers fixed"))
    cons = lits = 0
    skipped = []
    for _chain, path, data, _alloc in evttext.iter_containers(iso):
        try:
            evttext.fl00_rebuild(data, {})
        except evttext.EvtTextError:
            skipped.append(path)
            continue
        cons += 1
        lits += len(evttext.strings_of(data))
    rows.append(Row("text", "scene scripts: every string literal (dialogue, choices, debug prints, identifiers)",
                    "scene\\*.evt", "evt-export / evt-import", f"{lits} literals in {cons} containers", "editable",
                    "any length. " + (f"{', '.join(skipped)} hold the class library, not scenes, and are not "
                                      "rebuilt" if skipped else "")))
    try:
        import dialogue
        dcons = dialogue.read_containers(iso_path)
        spoken = sum(m.spoken for c in dcons.values() for m in c.methods)
        rows.append(Row("text", "scene scripts: lines and choices a script method draws", "scene\\*.evt",
                        "dialogue (read-only transcripts)", f"{spoken} in {sum(1 for c in dcons.values() if any(m.spoken for m in c.methods))} containers",
                        "editable", "the same literals as the row above, in script order with speakers"))
    except Exception as ex:                            # a build the bytecode reader does not know
        rows.append(Row("text", "scene scripts: lines a script draws", "scene\\*.evt", "dialogue", "not counted",
                        "editable", f"{type(ex).__name__}: {ex}"))
    total = 0
    parts = []
    inplace = []
    for name in ovltext.executables(iso):
        ov = ovltext.Overlay(name, bytes(iso.read_file(name)))
        ovltext.set_zone(ov, iso)
        total += len(ov.strings)
        parts.append(f"{name} {len(ov.strings)}")
        if not ov.growable:
            inplace.append(name)
    rows.append(Row("text", "strings in the code: menus, item / skill / enemy names and descriptions, battle words",
                    "boot executable, OV*.OVL", "ovl-export / ovl-import", f"{total} strings the code points at",
                    "in place", "; ".join(parts) + ". A longer string is moved with --grow"
                    + (f" (not in {', '.join(inplace)}: in place only)" if inplace else "")))
    return rows


def _editor_rows(iso_path: str) -> List[Row]:
    info = region.info(iso_path)
    if info.build != "usa":
        return [Row("editor", "translation editor catalog", "-", "editor", "not counted", "editor only",
                    f"the editor's rows are keyed to the USA disc (SLUS_204.69); this is {info.label}")]
    import txcatalog
    cat = txcatalog.build_catalog(iso_path)
    per: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    for r in cat["rows"]:
        per[(r["fam"], r["cat"])]["locked" if r.get("lock") else "hidden" if r.get("hide") else "offered"] += 1
    rows = []
    tot = Counter()
    for (fam, name), c in sorted(per.items()):
        where, command, status, note = FAMILY.get(fam, ("?", "editor", "editor only", ""))
        tot.update(c)
        rows.append(Row("editor", name, where, command,
                        f"{c['offered']} offered, {c['locked']} locked, {c['hidden']} hidden", status, note))
    rows.append(Row("editor", "all categories", "-", "editor / tx-build",
                    f"{tot['offered']} offered, {tot['locked']} locked, {tot['hidden']} hidden", "",
                    "offered: lines a player sees. locked: names the code looks up at run time, control-only "
                    "strings. hidden: debug prints and developer text (still editable)"))
    return rows


def _font_rows(iso: IsoImage) -> List[Row]:
    import statfont
    names = {e.path.lower(): e for _c, _r, e in _toc(iso)}
    rows = []
    have = [n for n in ("font0.tex", "font1.tex") if n in names]
    rows.append(Row("font", "dialogue and menu fonts (proportional Latin block + JIS kanji cells)",
                    ", ".join(have) or "not on this disc", "font-extract / font-rebuild; lang scan",
                    f"{len(have)} of 2", "editable",
                    "new glyphs are drawn into free slots and kanji cells (glyphs.py, langpack.py)"))
    stat = statfont.SHEET.lower() in names
    rows.append(Row("font", "battle HUD font (a cell grid on a texture sheet + a byte table in the code)",
                    statfont.SHEET if stat else "not on this disc", "statfont extract / scan / encode",
                    "1 sheet" if stat else "0", "editable", f"{len(statfont.FREE)} free cells for new letters"))
    return rows


def _picture_rows(iso: IsoImage) -> List[Row]:
    ext = Counter(e.ext for _c, _r, e in _toc(iso))
    rows = [
        Row("picture", "movies (subtitles are part of the picture: the USA disc's English ones)", "*.pss",
            "subs-template / subs-burn; layer1-list / layer1-patch", f"{ext['pss']} in the tables of contents",
            "picture", "new subtitles are drawn over a black band and the video re-encoded into the same "
            "slot (subs.py); the movies on layer 1 are reached with layer1-*"),
        Row("picture", "texture sheets (logos, title screens, HUD words drawn as pixels)", "*.xtx",
            "browse --kinds textures; texture-import", f"{ext['xtx']} .xtx objects", "picture",
            "texture-import writes an edited PNG back into the sheet. Which sheets carry words has not "
            "been inventoried on this disc"),
        Row("picture", "pictures attached to U.M.N. mails", "*.uml (JPEG after the text)",
            "text-export keeps them; patch replaces a whole .uml", f"{ext['uml']} mails", "picture",
            "ride along unchanged through text-import"),
    ]
    return rows


# --- the scan --------------------------------------------------------------------------

def _spans_evt(data: bytes) -> List[Tuple[int, int]]:
    """Byte ranges of the string literals inside an FL00 container."""
    import evttext
    import struct
    out = []
    for _no, _nl, do, ds in evttext.fl00_entries(data):
        cls = data[do:do + ds]
        if ds <= 24 or cls[:4] != evttext.CAFEBABE:
            continue
        (count,) = struct.unpack_from(">H", cls, 8)
        p, i = 10, 1
        utf_at = {}
        strings = []
        while i < count:
            tag = cls[p]
            if tag == 1:
                (n,) = struct.unpack_from(">H", cls, p + 1)
                utf_at[i] = (do + p + 3, do + p + 3 + n)
                p += 3 + n
            elif tag == 8:
                strings.append(struct.unpack_from(">H", cls, p + 1)[0])
                p += 3
            elif tag in (5, 6):
                p += 9
                i += 1
            else:
                p += 1 + evttext._FIXED[tag]
            i += 1
        out += [utf_at[s] for s in strings if s in utf_at]
    return out


def _inside(spans: List[Tuple[int, int]], a: int, b: int) -> bool:
    return any(s <= a and b <= e for s, e in spans)


_COMMON = {b"the", b"a", b"an", b"to", b"of", b"you", b"your", b"is", b"are", b"and", b"or", b"in", b"on",
           b"for", b"it", b"this", b"that", b"with", b"be", b"not", b"have", b"has", b"will", b"can", b"i",
           b"all", b"from", b"at", b"by", b"no", b"was", b"what", b"do"}


def _prose(data: bytes):
    """Prose-like runs of ``data``: the pattern, then one of two tests that
    bytes of a binary file rarely pass by chance: a common English word, or
    three words of four letters or more."""
    for m in _PROSE.finditer(data):
        words = re.findall(rb"[A-Za-z']+", m.group(0))
        if any(w.lower() in _COMMON for w in words[1:]) or sum(1 for w in words if len(w) >= 4) >= 3:
            yield m


def scan(iso_path: str, examples: int = 4, log=None) -> Tuple[List[Row], Dict[str, int]]:
    """Prose-like runs on the disc against what the text tools reach.
    -> (report rows, totals {"runs", "reached", "editor", "left"})."""
    import ovltext
    editor_text = ""
    if region.info(iso_path).build == "usa":
        import txcatalog
        editor_text = "\n".join(r["src"] for r in txcatalog.build_catalog(iso_path)["rows"])
    iso = IsoImage(iso_path)
    reached = Counter()
    editor = Counter()
    left = Counter()
    files_left = Counter()
    shown: Dict[str, List[str]] = defaultdict(list)
    errors = 0
    try:
        def tally(kind: str, label: str, data: bytes, spans, whole: bool) -> None:
            hit = False
            for m in _prose(data):
                # (a class file's string is preceded by its length; when the low
                # byte of the length is a capital letter the run starts on it)
                if whole or _inside(spans, m.start(), m.end()) or \
                        (kind == "evt" and _inside(spans, m.start() + 1, m.end())):
                    reached[kind] += 1
                elif editor_text and m.group(0).decode("ascii") in editor_text:
                    editor[kind] += 1
                else:
                    left[kind] += 1
                    hit = True
                    if len(shown[kind]) < examples:
                        shown[kind].append(f"{label}: {m.group(0)[:60].decode('ascii')!r}")
            files_left[kind] += hit

        n = 0
        for chain, reader, e in _toc(iso):
            ext = e.ext.lower()
            if ext in SCAN_SKIP:
                continue
            raw = b"".join(reader.read_iter(e.byte_offset, e.size))
            if e.compressed:
                try:
                    raw = arx.decompress(raw)
                except Exception:
                    errors += 1
                    continue
            label = f"chain{chain} {e.path}"
            if ext in ("txt", "uml") and not e.compressed:
                tally(ext, label, raw, None, True)
            elif ext == "evt":
                try:
                    spans = _spans_evt(raw)
                except Exception:
                    spans = []
                tally("evt", label, raw, spans, False)
            else:
                tally(ext or "(none)", label, raw, [], False)
            n += 1
            if log and n % 2000 == 0:
                log(f"  ... {n} objects read")
        for name in ovltext.executables(iso):
            data = bytes(iso.read_file(name))
            ov = ovltext.Overlay(name, data)
            spans = []
            for va, s in ov.strings.items():
                off = ov.va_to_off(va)
                if off is not None:
                    spans.append((off, off + len(s.raw) + 1))
            tally("executables", name, data, spans, False)
    finally:
        iso.close()
    rows = []
    claimed = ("txt", "uml", "evt", "executables")
    names = {"txt": "*.txt (text-export)", "uml": "*.uml (text-export)", "evt": "*.evt string literals (evt-export)",
             "executables": "boot executable and overlays (ovl-export)"}
    for k in claimed:
        tot = reached[k] + editor[k] + left[k]
        if not tot:
            continue
        note = ""
        if left[k]:
            note = "in no tool: " + "; ".join(shown[k])
        rows.append(Row("scan", names[k], "-", "-",
                        f"{reached[k]} of {tot} prose runs inside the exported strings"
                        + (f", {editor[k]} more in the editor's catalog" if editor[k] else "")
                        + (f", {left[k]} in no tool" if left[k] else ""),
                        "reached" if not left[k] else "partly", note))
    others = sorted((k for k in set(left) | set(editor) if k not in claimed), key=lambda k: -(left[k] + editor[k]))
    for k in others:
        rows.append(Row("scan", f"*.{k} (no export tree for this type)", "-", "-",
                        f"{editor[k]} prose runs in the editor's catalog, {left[k]} in no tool"
                        + (f" ({files_left[k]} files)" if left[k] else ""),
                        "editor only" if not left[k] else ("partly" if editor[k] else "not reached"),
                        "in no tool: " + "; ".join(shown[k]) if left[k] else ""))
    totals = {"runs": sum(reached.values()) + sum(editor.values()) + sum(left.values()),
              "reached": sum(reached.values()), "editor": sum(editor.values()),
              "left": sum(left.values()), "unreadable": errors}
    return rows, totals


# --- report ----------------------------------------------------------------------------

def report(iso_path: str, do_scan: bool = False, log=None) -> Tuple[List[Row], Optional[Dict[str, int]]]:
    iso = IsoImage(iso_path)
    try:
        rows = _file_rows(iso, iso_path)
        rows += _font_rows(iso)
        rows += _picture_rows(iso)
    finally:
        iso.close()
    rows += _editor_rows(iso_path)
    totals = None
    if do_scan:
        srows, totals = scan(iso_path, log=log)
        rows += srows
    return rows, totals


_TITLES = {"text": "Text stored as text (export trees)", "font": "Fonts",
           "picture": "Words that are pictures", "editor": "The translation editor's catalog, by category",
           "scan": "Scan: prose-like runs on the disc against what the tools reach"}


def format_rows(rows: List[Row]) -> str:
    out = []
    for group in ("text", "editor", "font", "picture", "scan"):
        part = [r for r in rows if r.group == group]
        if not part:
            continue
        out.append(f"== {_TITLES[group]}")
        for r in part:
            head = f"  {r.source}"
            out.append(head)
            bits = [b for b in (r.count, r.status) if b]
            out.append(f"      {' | '.join(bits)}")
            if r.where != "-" or r.command != "-":
                out.append(f"      where: {r.where}   tool: {r.command}")
            if r.note:
                out.append(f"      {r.note}")
        out.append("")
    return "\n".join(out)


def cmd(iso_path: str, do_scan: bool = False, tsv: Optional[str] = None) -> int:
    info = region.info(iso_path)
    print(f"text coverage of {iso_path} ({info.label})")
    rows, totals = report(iso_path, do_scan, log=print if do_scan else None)
    print(format_rows(rows))
    if totals:
        print(f"scan: {totals['runs']} prose-like runs; {totals['reached']} inside what the export tools write, "
              f"{totals['editor']} more in the translation editor's catalog, {totals['left']} in no tool" + (f"; {totals['unreadable']} objects did not unpack"
                                             if totals["unreadable"] else ""))
    if tsv:
        with open(tsv, "w", encoding="utf-8", newline="") as fh:
            fh.write("group\tsource\twhere\ttool\tcount\tstatus\tnote\n")
            for r in rows:
                fh.write("\t".join(x.replace("\t", " ").replace("\n", " ") for x in
                                   (r.group, r.source, r.where, r.command, r.count, r.status, r.note)) + "\n")
        print(f"wrote {tsv}")
    return 0


def self_test(iso_path: Optional[str] = None) -> int:
    bad = []
    # the prose pattern: sentences yes, identifiers and format strings no
    yes = (b"Chief, which program shall I boot up?", b"You obtained the key.", b"Target input complete.")
    no = (b"act18_shion", b"MC_VOK21", b"%d %s", b"NEEDLE", b"Talk_npc1", b"xeno/util/Runtime", b"Ki YKY YYY",
          b"Jut swu tu")
    for s in yes:
        if not list(_prose(s)):
            bad.append(f"prose pattern misses {s!r}")
    for s in no:
        if list(_prose(s)):
            bad.append(f"prose pattern takes {s!r}")
    if not _inside([(10, 20)], 12, 20) or _inside([(10, 20)], 12, 21):
        bad.append("span test")
    print("coverage: prose pattern and span checks " + ("WRONG" if bad else "ok"))
    if iso_path:
        rows, _ = report(iso_path)
        by = {r.source: r for r in rows}
        need = ("U.M.N. mail", "scene scripts: every string literal (dialogue, choices, debug prints, identifiers)")
        for n in need:
            r = by.get(n)
            if r is None or not re.match(r"[1-9]", r.count):
                bad.append(f"row {n!r}: {r.count if r else 'missing'}")
        print(f"coverage: {len(rows)} rows from the disc")
    for b in bad:
        print("FAIL", b)
    print("coverage: self-test " + ("FAILED" if bad else "ok"))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iso")
    ap.add_argument("--scan", action="store_true", help="also measure prose the text tools do not reach (minutes)")
    ap.add_argument("--tsv", help="also write the rows as a tab-separated file")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test(a.iso)
    if not a.iso:
        ap.error("--iso is required")
    return cmd(a.iso, a.scan, a.tsv)


if __name__ == "__main__":
    raise SystemExit(main())
