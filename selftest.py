#!/usr/bin/env python3
"""selftest.py — the kit's own checks, run by ``python cli.py self-test``.

Two layers, the same shape as the Episode II and III kits:

* **Without a disc** every module must import (a missing requirement is a
  failure, never a skip), the codecs must round-trip made-up data, and the
  translation editor's server must answer every route on a real socket with
  its built-in fake catalog.
* **With a disc** (``--iso``, or the ``XS1_ISO`` environment variable) the
  claims the kit's write path rests on are re-proved on that image, read-only:
  the tables of contents parse, the ARX compressor reproduces the disc's own
  compressed objects byte for byte, the fonts and the dialogue containers
  rebuild to their retail bytes, and the editor's catalog loads from it.
  ``--full`` adds the checks that build patched copy-on-write clones of the
  image in a scratch folder (minutes, and the clones need a volume that can
  clone files: APFS, or enough free space for full copies).

Nothing here writes to the image it is given.
"""
from __future__ import annotations

import importlib
import os
import random
import struct
import sys
import time
import traceback
from typing import Callable, List, Optional, Tuple

# Every module of the kit. All of them must import: the app bundle carries the
# same list, so a module that cannot import here cannot run there either.
MODULES = (
    "iso9660", "chains", "toc", "arx", "carve", "evt", "evt_unpack", "class_map",
    "repack", "textpack", "evttext", "ovltext", "font", "glyphs", "langpack",
    "statfont", "subs", "ssd", "ssd_render", "lex", "browse", "pinkhair",
    "pseudoloc", "dump_symbols", "region", "dialogue", "coverage", "pngread", "teximport",
    "fcv",
    "txcodec", "txlangs", "txtarget", "txsource", "txspeakers", "txbackup",
    "txproject", "txcatalog", "txfam_umn", "txfam_evt", "txfam_ovl", "txfam_fix",
    "txbuild", "txeditor_page", "txserver", "playtest", "gui",
)

# The packages in requirements.txt, by import name. All required.
REQUIREMENTS = (("numpy", "music rendering (ssd_render.py)"),
                ("fontTools", "glyph outlines for new scripts (glyphs.py)"),
                ("uharfbuzz", "text shaping for new scripts (glyphs.py, langpack.py)"),
                ("zstandard", "PCSX2 save states for Play in PCSX2 (playtest.py)"))

_REQ_HINT = "install the requirements: python -m pip install -r requirements.txt"


class _Run:
    def __init__(self) -> None:
        self.failed: List[str] = []
        self.count = 0

    def check(self, cond, what: str) -> bool:
        self.count += 1
        print(("ok    " if cond else "FAIL  ") + what, flush=True)
        if not cond:
            self.failed.append(what)
        return bool(cond)

    def step(self, what: str, fn: Callable[[], object]) -> None:
        """Run ``fn``; it passes when it returns a falsy value (the modules'
        own self-tests return 0) and fails on a truthy one or an exception."""
        self.count += 1
        t0 = time.time()
        try:
            rc = fn()
        except SystemExit as e:                     # argparse or sys.exit inside a test
            rc = e.code
        except Exception as e:                      # a crash is a failure, not a skip
            traceback.print_exc()
            rc = f"{type(e).__name__}: {e}"
        dt = time.time() - t0
        if rc:
            print(f"FAIL  {what} ({rc}; {dt:.1f} s)", flush=True)
            self.failed.append(what)
        else:
            print(f"ok    {what} ({dt:.1f} s)", flush=True)


def _quiet(fn: Callable[[], object]) -> Callable[[], object]:
    """Run a module's chatty self-test with its output held back unless it
    fails, so the summary stays one line per check."""
    def run():
        import contextlib
        import io
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = fn()
        except BaseException:
            sys.stdout.write(buf.getvalue())
            raise
        if rc:
            sys.stdout.write(buf.getvalue())
        return rc
    return run


# ---------------------------------------------------------------------------
# without a disc
# ---------------------------------------------------------------------------

def _imports(r: _Run) -> None:
    for mod, why in REQUIREMENTS:
        try:
            m = importlib.import_module(mod)
            r.check(True, f"requirement {mod} {getattr(m, '__version__', getattr(m, 'version', ''))}".rstrip())
        except ImportError as e:
            r.check(False, f"requirement {mod} ({why}) does not import: {e}; {_REQ_HINT}")
    bad = []
    # in the app bundle the window is its own program: xeno-cli does not carry gui
    names = [n for n in MODULES if not (n == "gui" and getattr(sys, "frozen", False))]
    for name in names:
        try:
            importlib.import_module(name)
        except Exception as e:                      # ImportError, or an error at import time
            bad.append(f"{name} ({type(e).__name__}: {e})")
    r.check(not bad, f"all {len(names)} modules import" + (": " + "; ".join(bad) if bad else ""))


def _arx_synthetic(r: _Run) -> None:
    import arx
    rng = random.Random(1)
    cases = {
        "empty": b"",
        "one byte": b"\x7f",
        "a run": b"\x00" * 5000,
        "text": (b"KOS-MOS, Shion, chaos, Jr., MOMO, Ziggy. " * 200),
        "noise": bytes(rng.randrange(256) for _ in range(4096)),
        "mixed": b"".join(bytes([rng.randrange(4)]) * rng.randrange(1, 40) for _ in range(600)),
    }
    bad = []
    for name, payload in cases.items():
        try:
            packed = arx.compress(payload)
            if not arx.is_arx(packed) or arx.decompress(packed) != payload:
                bad.append(name)
        except Exception as e:
            bad.append(f"{name} ({type(e).__name__}: {e})")
    r.check(not bad, f"arx: compress then decompress returns the input ({len(cases)} payloads)"
            + (": " + ", ".join(bad) if bad else ""))


def _text_synthetic(r: _Run) -> None:
    import textpack
    samples = ["Shion Uzuki", "U.M.N. Mail\nline two", "グノーシス", "KOS-MOS『相転移砲』", "100% ok?"]
    bad = []
    for s in samples:
        try:
            if textpack.decode_text(textpack.encode_text(s)) != s:
                bad.append(repr(s))
        except Exception as e:
            bad.append(f"{s!r} ({type(e).__name__}: {e})")
    r.check(not bad, f"textpack: text encodes and decodes back ({len(samples)} samples)"
            + (": " + ", ".join(bad) if bad else ""))


def _font_synthetic(r: _Run) -> None:
    import font
    rng = random.Random(2)
    # the sheet codec: a PNG written by the kit reads back to the same grey levels
    w, h = 64, 48
    sheet = bytearray(rng.randrange(4) * 85 for _ in range(w * h))
    try:
        png = font.sheet_to_png(sheet, w, h)
        rw, rh, grey = font.png_to_gray(png)
        r.check((rw, rh) == (w, h) and bytes(grey) == bytes(sheet),
                "font: a sheet written as PNG reads back to the same pixels")
    except Exception as e:
        r.check(False, f"font: PNG sheet round trip ({type(e).__name__}: {e})")


def _music_synthetic(r: _Run) -> None:
    import ssd
    ok = (ssd._vlq(0) == b"\x00" and ssd._vlq(0x7F) == b"\x7f" and ssd._vlq(0x80) == b"\x81\x00"
          and ssd._vlq(0x3FFF) == b"\xff\x7f" and ssd._vlq(0x200000) == b"\x81\x80\x80\x00")
    r.check(ok, "ssd: MIDI variable-length numbers")
    r.check(ssd.parse_bank(b"", "x") is None and ssd.parse_sequence(b"", "x") is None,
            "ssd: an empty file is not a bank or a sequence")


def _region_synthetic(r: _Run) -> None:
    import region
    r.step("region: build identification", _quiet(lambda: region.self_test(None)))


def _motion_synthetic(r: _Run) -> None:
    import fcv
    r.step("motion: hand-made pack, curves, a solved chain, glTF animation (fcv)",
           _quiet(lambda: fcv.selftest(None)))


def _models_synthetic(r: _Run) -> None:
    """A model's material fields are GS register values; the three ways the
    reader once got them wrong on maps are pinned here without a disc."""
    import lex

    def clamp(wms, wmt, a, b, c, d):
        return (wms | wmt << 2 | a << 4 | b << 14 | c << 24 | d << 34).to_bytes(8, "little") + bytes(8)

    def tex0(psm, cbp):
        return (16 << 14 | psm << 20 | 10 << 26 | 9 << 30 | cbp << 37).to_bytes(8, "little") + bytes(8)
    got = [lex._uv_rect(clamp(2, 2, 904, 911, 352, 383)),      # REGION_CLAMP: min..max
           lex._uv_rect(clamp(3, 3, 127, 128, 15, 112)),       # REGION_REPEAT: mask, origin
           lex._uv_rect(clamp(3, 2, 63, 512, 128, 255))]       # one of each
    want = [(904, 912, 352, 384, True), (128, 256, 112, 128, True), (512, 576, 128, 256, True)]
    r.check(got == want, "models: a material's rectangle is read as a GS CLAMP register"
            + ("" if got == want else f" (got {got})"))
    paletted = lex._material(clamp(2, 2, 0, 63, 0, 63), tex0(0x13, 2044), b"")
    true_colour = lex._material(clamp(2, 2, 0, 63, 0, 63), tex0(0, 16383), b"")
    r.check(not paletted.true_color and true_colour.true_color,
            "models: a PSMT8 material with its CLUT at CBP 2044 is not taken for true colour")


def _maps(iso_path: str, usa: bool) -> None:
    """Three maps of the disc convert whole: the Durandal bridge (second
    upload of four floats, CLUTs at CBP 2040-2047), a U.M.N. room (every
    batch one upload) and a map with vertex-format-0x30 meshes."""
    import browse
    import lex
    from repack import read_entry
    want = {"MC_DYU04": (553, 19981), "MC_UMN02": (277, 13517), "MC_KUK12": (129, 11738)}
    for stem, counts in want.items():
        data = read_entry(iso_path, 0, f"map\\{stem}.lex")
        model = lex.parse_lex(data)
        got = (len([m for m in model.meshes if m.triangles]), model.triangle_count)
        print(f"  {stem}: {got[0]} meshes, {got[1]:,} triangles, {len(model.warnings)} warnings")
        assert not model.warnings, f"{stem}: {model.warnings[:2]}"
        assert got == counts if usa else got[1] > 0, f"{stem}: {got}, expected {counts}"
        if stem != "MC_DYU04":
            continue
        # every textured triangle sits inside its material's rectangle
        SW, SH = model.tex_size or (1024, 512)
        out = total = 0
        for mesh in model.meshes:
            ku, kv = (2, 2) if mesh.uv_texels else (SW, SH)
            for i0, i1, i2, mat in mesh.triangles:
                lm = model.materials[mat]
                if not lm.has_texture:
                    continue
                lo_u, hi_u, lo_v, hi_v = lex._mat_rect(lm)
                total += 1
                out += not (all(lo_u - 1.5 <= mesh.uvs[i][0] * ku <= hi_u + 1.5 for i in (i0, i1, i2))
                            and all(lo_v - 1.5 <= mesh.uvs[i][1] * kv <= hi_v + 1.5 for i in (i0, i1, i2)))
        print(f"  {stem}: {total - out:,} of {total:,} textured triangles inside their rectangle")
        assert total and out * 1000 <= total, f"{stem}: {out} of {total} triangles off their texture"
        dec = browse.decode_xtx(read_entry(iso_path, 0, f"map\\{stem}.xtx"), [data])
        assert dec is not None and (dec[0], dec[1]) == (1024, 512), f"{stem}.xtx: {dec and dec[:2]}"
        glb = lex.to_glb(model, browse.png_bytes(dec[0], dec[1], dec[2]), (dec[0], dec[1]), name=stem)
        assert glb[:4] == b"glTF"
        print(f"  {stem}: atlas {dec[0]} x {dec[1]}, .glb {len(glb):,} bytes")


def _repack_synthetic(r: _Run) -> None:
    import repack
    r.step("repack: grown objects and a grown file on hand-made one- and two-layer images are "
           "where the console reads them", _quiet(repack.selftest))


def _reading_synthetic(r: _Run) -> None:
    import coverage
    import dialogue
    import langpack
    import pngread
    import teximport
    r.step("langpack: right-to-left ordering (UAX #9 levels, whole lines)", _quiet(langpack.selftest))
    r.step("dialogue: the bytecode walk on a hand-made method", _quiet(lambda: dialogue.selftest(None)))
    r.step("text-coverage: prose pattern and span checks", _quiet(lambda: coverage.self_test(None)))
    r.step("pngread: every PNG colour type, depth, filter and interlace", _quiet(pngread.self_test))
    r.step("texture-import: a hand-made sheet (no-op, exact and nearest edits, refusals)",
           _quiet(lambda: teximport.self_test(None)))


def _editor_synthetic(r: _Run) -> None:
    import txbackup
    import txcatalog
    import txproject
    import txserver
    r.step("translation editor: backups (txbackup)", _quiet(txbackup.selftest))
    r.step("translation editor: project files (txproject)", _quiet(lambda: txproject.selftest(None)))
    r.step("translation editor: catalog shape (txcatalog)", _quiet(lambda: txcatalog.selftest(None)))
    r.step("translation editor: every server route on a socket, fake catalog (txserver)",
           _quiet(lambda: txserver.selftest(None)))
    import playtest
    r.step("translation editor: Play in PCSX2, synthetic save states (playtest)", _quiet(playtest.selftest))


# ---------------------------------------------------------------------------
# with a disc (read-only)
# ---------------------------------------------------------------------------

def _disc(r: _Run, iso_path: str, full: bool, scratch: Optional[str]) -> None:
    import arx
    import evttext
    import font
    from chains import CHAINS, ChainReader, available_chains
    from iso9660 import IsoImage
    from toc import parse_toc

    import region
    iso = IsoImage(iso_path)
    boot = iso.boot_elf_name()
    r.check(bool(boot), f"disc: boot executable {boot} ({region.info(iso_path).label})")
    chains = available_chains(iso)
    r.check(0 in chains, f"disc: data chains present {chains}")
    packed: List[Tuple[int, object]] = []
    total = 0
    for chain in chains:
        reader = ChainReader(iso, chain)
        try:
            entries = parse_toc(reader.toc_bytes(), CHAINS[chain][0])
        except Exception as e:
            r.check(False, f"disc: chain {chain} table of contents ({type(e).__name__}: {e})")
            continue
        total += len(entries)
        seen = len({e.path.lower() for e in entries})
        r.check(len(entries) > 0 and seen == len(entries),
                f"disc: chain {chain} table of contents, {len(entries)} objects, no path twice")
        packed += [(chain, e) for e in entries if e.compressed]

    # the compressor is a clone of the game's: recompressing what the disc
    # stores must give the disc's bytes back
    rng = random.Random(3)
    sample = packed if full else rng.sample(packed, min(60, len(packed)))
    readers = {c: ChainReader(iso, c) for c in chains}
    bad: List[str] = []
    ties: List[str] = []
    nbytes = 0
    for chain, e in sample:
        raw = readers[chain].read(e.byte_offset, e.size)
        nbytes += len(raw)
        try:
            plain = arx.decompress(raw)
            again = arx.compress(plain)
        except Exception as ex:
            bad.append(f"chain{chain} {e.path} ({type(ex).__name__})")
            continue
        if e.usize and len(plain) != e.usize:
            bad.append(f"chain{chain} {e.path} (unpacks to {len(plain)}, the TOC says {e.usize})")
        elif again == raw[:len(again)]:             # the stored object may carry padding after the stream
            pass
        elif len(again) == struct.unpack_from("<I", raw, 8)[0] and arx.decompress(again) == plain:
            # same length, same content, another order among equally common
            # words in the header table: docs/FORMATS.md, "Compressor"
            ties.append(f"chain{chain} {e.path}")
        else:
            bad.append(f"chain{chain} {e.path} (recompressed to {len(again)} B)")
    r.check(sample and not bad,
            f"arx: {len(sample) - len(ties) - len(bad)} of {len(sample)} compressed objects "
            f"(the disc has {len(packed)}) recompress to the disc's own bytes ({nbytes:,} B)"
            + (f"; {len(ties)} more are the same size and content with tied table words in another "
               f"order ({', '.join(ties)})" if ties else "")
            + (f"; WRONG: {'; '.join(bad[:5])}" if bad else ""))

    # fonts: parse and write back
    from repack import read_entry
    for name in ("font0.tex", "font1.tex"):
        try:
            data = read_entry(iso_path, 0, name)
            r.check(font.Font.from_bytes(data).to_bytes() == data,
                    f"font: {name} parses and writes back byte-identically ({len(data):,} B)")
        except Exception as e:
            r.check(False, f"font: {name} ({type(e).__name__}: {e})")

    r.step("evttext: every dialogue container rebuilds to its retail bytes",
           _quiet(lambda: evttext.selftest(iso_path)))

    import fcv
    r.step("motion: the party's field packs read to their last byte, line up with their "
           "skeletons, solved chains land on their targets, KOS-MOS's hair and Jr.'s coat "
           "stay clear of the body", _quiet(lambda: fcv.selftest(iso_path)))

    r.step("models: three maps convert whole, textured, every triangle on its texture",
           _quiet(lambda: _maps(iso_path, region.info(iso_path).build == "usa")))

    import coverage
    import dialogue
    import teximport
    r.step("dialogue: transcripts, reading order, every line the editor offers is placed",
           _quiet(lambda: dialogue.selftest(iso_path)))
    r.step("text-coverage: the report counts this disc", _quiet(lambda: coverage.self_test(iso_path)))
    r.step("texture-import: sheets of this disc write back, explain, and take a test edit"
           + (" (a sample of 120)" if full else " (a sample of 12)"),
           _quiet(lambda: teximport.verify_roundtrip(iso_path, limit=120 if full else 12)))

    if region.info(iso_path).build != "usa":
        # the editor's rows are keyed to the USA disc (txsource.py); on another
        # build these checks would test the wrong thing
        print("skip  translation editor disc checks (they are keyed to the USA disc, SLUS_204.69)", flush=True)
        return
    import txcodec
    import txfam_umn
    import txcatalog
    import txproject
    import txserver
    r.step("translation editor: codec against the disc's fonts (txcodec)",
           _quiet(lambda: txcodec.selftest(iso_path)))
    r.step("translation editor: menus and mails read and rebuild (txfam_umn)",
           _quiet(lambda: txfam_umn.selftest(iso_path)))
    r.step("translation editor: catalog from the disc (txcatalog)",
           _quiet(lambda: txcatalog.selftest(iso_path)))
    r.step("translation editor: project against the disc (txproject)",
           _quiet(lambda: txproject.selftest(iso_path)))
    r.step("translation editor: every server route on a socket, real catalog (txserver)",
           _quiet(lambda: txserver.selftest(iso_path)))

    if full:
        import txbuild
        import txfam_evt
        import txfam_fix
        import txfam_ovl
        r.step("translation editor: cutscene lines on a clone (txfam_evt)",
               _quiet(lambda: txfam_evt.selftest(iso_path, scratch)))
        r.step("translation editor: executable strings on a clone (txfam_ovl)",
               _quiet(lambda: txfam_ovl.selftest(iso_path, scratch)))
        r.step("translation editor: fixed-size tables on a clone (txfam_fix)",
               _quiet(lambda: txfam_fix.selftest(iso_path, scratch)))
        r.step("translation editor: a whole project built and read back (txbuild)",
               _quiet(lambda: txbuild.selftest(iso_path, scratch)))


def self_test(iso: Optional[str] = None, full: bool = False, scratch: Optional[str] = None) -> int:
    r = _Run()
    iso = iso or os.environ.get("XS1_ISO") or None
    print("--- without a disc", flush=True)
    _imports(r)
    for part in (_arx_synthetic, _text_synthetic, _font_synthetic, _music_synthetic, _region_synthetic,
                 _motion_synthetic, _models_synthetic, _repack_synthetic, _reading_synthetic,
                 _editor_synthetic):
        try:
            part(r)
        except Exception as e:
            traceback.print_exc()
            r.check(False, f"{part.__name__} stopped with {type(e).__name__}: {e}")
    if iso:
        print(f"--- with the disc {iso}" + (" (full)" if full else ""), flush=True)
        try:
            _disc(r, iso, full, scratch)
        except Exception as e:
            traceback.print_exc()
            r.check(False, f"disc checks stopped with {type(e).__name__}: {e}")
    else:
        print("skip  disc checks (no --iso and XS1_ISO is not set)", flush=True)
    n = r.count
    print(f"=== self-test: {n - len(r.failed)}/{n} checks passed"
          + (f"; FAILED: {'; '.join(r.failed)}" if r.failed else ""), flush=True)
    return 1 if r.failed else 0


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iso", help="disc image for the read-only disc checks (default: $XS1_ISO)")
    ap.add_argument("--full", action="store_true",
                    help="every compressed object, and the checks that build patched clones")
    ap.add_argument("--scratch", help="folder for the clones --full builds (same volume as the image)")
    a = ap.parse_args(argv)
    return self_test(a.iso, a.full, a.scratch)


if __name__ == "__main__":
    raise SystemExit(main())
