"""playtest.py — see a translated line in the game: PCSX2 + the patched disc + a checkpoint (Episode I).

The editor's "Play in PCSX2" button ends here. It starts PCSX2 on the patched
copy that Build wrote, already at the place where the line is shown, so the
translator sees the result in a few seconds instead of playing up to it.
(Ported from the Episode III kit's playtest.py; only the game adapter at the
top, the executables step and the map id differ.)

How it gets there
-----------------
A PCSX2 save state (``.p2s``) is a zip of the whole machine; ``eeMemory.bin``
is the game's 32 MB of RAM. A state taken on the retail disc holds the retail
text that was in RAM at that moment, so a state alone never shows a new
translation. Two things fix that, and both are measured, not guessed:

1. **Checkpoints from before the text loads.** The kit keeps a library of
   states (``PCSX2 checkpoints/`` next to the retail image), each tagged with
   the map id. For the line being tested the kit looks for its text in each
   checkpoint's RAM, in the order they were taken: the newest checkpoint
   WITHOUT the text that comes right before one WITH it is the place just
   before the scene loads. From there the game reads the scene from the
   patched disc itself.
2. **The state is brought up to date with the patched disc** (a copy; the
   checkpoint is never changed):
   * the three chain TOCs XENOSAGA.00 / .10 / .20 sit verbatim in RAM (their
     entries, not the MONOLITHSOFT filler: at 0xA80000, 0xAA9140 and
     0xAAAD80 in all ten USA states measured, PCSX2 v2.7, 2026-11-30) and the
     game finds every file through them (``xglCdGetFilePos``), so the patched
     disc's sector and size fields are written over them; without this a
     grown or moved object is read at its old size or place;
   * changed bytes of the boot executable and of the overlays (OV01/02/10/11/
     12.OVL: the ``ovl:`` rows) are written where RAM still holds the retail
     bytes; an overlay segment counts only while its first 4 KB are in RAM at
     its address (the overlays share 0x9FF000-0xA5C0F4, and the boot ELF's
     third segment there is a copy of OV02);
   * a changed text object that is ALREADY in RAM is swapped in place when that
     is safe: the whole object when RAM holds it verbatim together with the
     rest of its last disc sector (the loader reads whole sectors), or when it
     sits in a fixed buffer named by the symbols (``EvtItemTbl`` 0x370BB0,
     32,640 bytes, holds karakama\evtitem.dat; ``thinkBuf`` 0x436F40, 16,384
     bytes, holds a yamamoto\think file; card.dat goes to 0x1000000, 0xC000
     bytes, txfam_fix.CARD_MAX), else each changed run of equal length whose
     surroundings are found exactly once, all of an object's runs or none
     (unlike the Episode III kit: a grown string also changes its length
     field, an equal-length run, and patching that alone would leave a script
     that disagrees with itself).
     Scene scripts (``.evt``, FL00) are never verbatim in RAM: ``loadScriptCD``
     reads them into one of two 0x2D000-byte class images (0xB37590 and
     0xB64590, ``SCRIPT_init``) and the loader turns every offset into an
     address in place (FL00 flag byte 0 -> 1). Their strings stay byte for
     byte, so a script whose changes are all the same length is swapped; one
     with a longer line also has new offsets, and is listed.
   Whatever could not be swapped is listed, so the translator knows to leave
   the area and come back, or to record a checkpoint earlier.

A scene line needs no checkpoint
--------------------------------
A scene script belongs to the scene list that names it (``scene\cfNNNN.txt`` /
``evNNNN.txt``), and that list enters one map. For such a line with no checkpoint
from just before its scene, Play boots the patched disc and, over PINE while the
logos play, makes the title return straight into the game at that scene (the
path New Game takes, with the line's scene id instead of the opening's; see
TITLE_FN). ``points`` lists every load point (docs/LOAD-POINTS.md).

Making checkpoints
------------------
* **Record while playing**: with PINE on (PCSX2 Settings > Advanced), the kit
  watches the map number (``GameLoopState.map_no``, a s16 at 0x3386D0: the
  struct at 0x338680 from the symbols, +0x50 from ``MapChange2`` /
  ``MapGetName`` in the decomp) and saves a checkpoint each time a new map has
  settled. The translator plays normally once; the library fills.
* **Checkpoint now**: one state, on demand.
* **Import**: states saved with PCSX2's own slots (F1) for this game are
  copied in.
States are never shipped with the kit or a patch: they hold the game's code.

    python3 playtest.py list    --iso RETAIL.iso
    python3 playtest.py import  --iso RETAIL.iso [--from SSTATES_DIR]
    python3 playtest.py play    --iso RETAIL.iso --built OUT.iso [--row ID] [--checkpoint FILE] [--dry-run]
    python3 playtest.py record  --iso RETAIL.iso
    python3 playtest.py points  --iso RETAIL.iso [--out docs/LOAD-POINTS.md]
    python3 playtest.py selftest
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# ===========================================================================
# game adapter: the only Episode I-specific part (the Episode III kit carries
# the same module with this section changed).
# ===========================================================================

GAME = "Xenosaga Episode I"
GAME_STATE = 0x00338680           # GameLoopState (symbols: OBJECT, 172,080 bytes)
MAP_ID_ADDR = GAME_STATE + 0x50   # .map_no, s16 (MapChange2 / MapGetName, upstream decomp map_1.c)
MAP_COUNT = 0x71F                 # MapGetName: map_no < 0x71F
MAPTBL = 0x00362DD8               # maptbl[20] = {char **names; int count} (map_no / 100, map_no % 100)
INDEX_NAMES = {0: "XENOSAGA.00", 1: "XENOSAGA.10", 2: "XENOSAGA.20"}
OVERLAY_AREA = 0x009FF000         # segments from here on are swapped in and out (OVxx.OVL, boot's OV02 copy)
# known fixed buffers (symbols / decomp): object -> (RAM address, size)
KNOWN_BUFFERS = {"karakama\\evtitem.dat": (0x00370BB0, 32640),        # EvtItemTbl
                 "carddata\\card.dat": (0x01000000, 0xC000)}           # CARD_DATA_BUFFER (txfam_fix)
THINK_BUFFER = (0x00436F40, 0x4000)                                     # thinkBuf: one yamamoto\think\*.bin
# the objects the editor's families write (txfam_evt / txfam_umn / txfam_fix)
TEXT_OBJECT = re.compile(r"(\.evt$|^umn\\|^karakama\\evtitem\.dat$|^endou\\savemap\.bin$|^endou\\umn\\umntxt\.bin$|"
                         r"^endou\\mapex\.bin$|^carddata\\card\.dat$|^tanaka\\casino\.res$|^yamamoto\\think\\)")
EXECUTABLE = re.compile(r"^OV\d\d\.OVL$", re.I)


def _norm(path: str) -> str:
    return path.replace("/", "\\").lstrip("\\").lower()


def known_buffer(path: str) -> Optional[Tuple[int, int]]:
    if path.startswith("yamamoto\\think\\"):
        return THINK_BUFFER
    return KNOWN_BUFFERS.get(path)


def map_of(mem: bytes) -> Optional[int]:
    """The map number in a RAM image, or None when it is not a map."""
    mp = struct.unpack_from("<h", mem, MAP_ID_ADDR)[0]
    return mp if 0 <= mp < MAP_COUNT else None


def map_name(mem: bytes, mp: Optional[int]) -> str:
    """``MC_VOK21`` for map 36: maptbl[mp // 100].names[mp % 100], read from the same RAM."""
    if mp is None:
        return ""
    try:
        names, count = struct.unpack_from("<Ii", mem, MAPTBL + 8 * (mp // 100))
        if not (0 < names < len(mem)) or mp % 100 >= count:
            return ""
        p = struct.unpack_from("<I", mem, names + 4 * (mp % 100))[0]
        if not 0 < p < len(mem):
            return ""
        s = mem[p:p + 32].split(b"\0")[0]
        return s.decode("ascii") if s and all(32 < c < 127 for c in s) else ""
    except struct.error:
        return ""


def map_live(pine) -> Optional[int]:
    v = pine.read16(MAP_ID_ADDR)
    v = v - 0x10000 if v & 0x8000 else v
    return v if 0 <= v < MAP_COUNT else None


# Starting the game straight at a scene (the game's own path, kept in retail; all
# from the symbols and the upstream decomp). ControlEntry (0x218240, main/
# control_entry.c) calls Title (0xA00E18, OV02) and runs what it returns: overlay
# number in the top byte, address below. New Game runs TitleGameInit (0xA017A0:
# clears GameLoopState, the flags, the party), stores the scene id 0x100003E8 in
# GameLoopState.current_event_id (+0x18) and returns 0x01245C58 (OV01, Game);
# Title's item 3 does the same with scene id 0. Game (0x245C58, main/game.c) calls
# Java_xeno_util_Runtime_jump_sub(current_event_id), which reads the scene's
# resource list (GameResourceLoad / RES_getScenePath, main/res_get_path.c):
# scene\cfNNNN.txt, or evNNNN.txt for an id with 0x10000000 set. Its "loadmap
# MC_xxx" line loads the map (command_loadmap: the number is the name's place in
# maptbl, 100 per group; a "-" before the name loads without entering it) and its
# "script STxxxx" line the scene script scene\STxxxx.evt (command_script). So a
# scene script's line starts in the map of the one cf/ev file naming the script.
# The kit writes "TitleGameInit(); current_event_id = scene; return Game" over
# Title's entry while the logos play (OV02 is in RAM from boot: the boot ELF
# carries a copy and xglCdInitial sets loaded_overlay to 2, so xglCdLoadOverlay(2)
# does not read it again before the title), so the title is skipped. Game loads
# OV01 over OV02, which drops the stub; a return to the title reads OV02 again.
TITLE_FN, TITLE_FIRST = 0x00A00E18, 0x27BDFF40      # Title; its first instruction (addiu sp,sp,-0xC0)
TITLE_GAME_INIT, GAME_ENTRY = 0x00A017A0, 0x01245C58
LOADED_OVERLAY = 0x004DC6DC                         # xgl_cd.c loaded_overlay (u8)
EVENT_ID = GAME_STATE + 0x18                        # .current_event_id
SCENE_EV = 0x10000000                               # RES_getScenePath: evNNNN.txt above, cfNNNN.txt below
SCENE_TXT = re.compile(r"^scene\\(cf|ev)(\d{4})\.txt$")


def title_stub(scene: int) -> Tuple[int, ...]:
    """Title's entry replaced: TitleGameInit(); current_event_id = scene; kindDetail = 0; return Game."""
    return (0x27BDFFF0, 0xFFBF0000,                                   # addiu sp,-16; sd ra,0(sp)
            0x0C000000 | (TITLE_GAME_INIT >> 2), 0x00000000,          # jal TitleGameInit; nop
            0x3C030000 | ((GAME_STATE + 0x8000) >> 16) & 0xFFFF,      # v1 = &GameLoopState
            0x24630000 | (GAME_STATE & 0xFFFF),
            0x3C040000 | (scene >> 16) & 0xFFFF,                      # a0 = scene
            0x34840000 | (scene & 0xFFFF),
            0xAC640018, 0xA460000E,                                   # sw a0,0x18(v1); sh zero,0xE(v1)
            0xDFBF0000,                                               # ld ra,0(sp)
            0x3C020000 | (GAME_ENTRY >> 16), 0x34420000 | (GAME_ENTRY & 0xFFFF),   # v0 = Game
            0x03E00008, 0x27BD0010)                                   # jr ra; addiu sp,16


def elf_maps(elf: bytes) -> Dict[str, int]:
    """Map name -> number from the boot ELF's maptbl (the first hit wins, as in command_loadmap)."""
    segs = _elf_segments(elf)

    def rd(va: int, n: int) -> Optional[bytes]:
        for off, a, fs in segs:                  # up to n bytes, cut at the segment's end
            if a <= va < a + fs:
                return elf[off + va - a:off + min(va + n, a + fs) - a]
        return None
    out: Dict[str, int] = {}
    for g in range(MAP_COUNT // 100 + 1):
        b = rd(MAPTBL + 8 * g, 8)
        if not b or len(b) < 8:
            break
        names, count = struct.unpack("<Ii", b)
        if not names:
            break
        for i in range(max(0, count)):
            p = rd(names + 4 * i, 4)
            s = rd(struct.unpack("<I", p)[0], 32) if p and len(p) == 4 else None
            if s:
                out.setdefault(s.split(b"\0")[0].decode("latin-1"), 100 * g + i)
    return out


def scene_txt(text: str) -> Tuple[List[str], Optional[str]]:
    """A scene resource list -> (scripts, the map it enters): GameResourceLoad's reading
    (an optional number, a command, its argument; ``#end`` stops it)."""
    scripts, entered = [], None
    for line in text.splitlines()[1:]:
        if line.startswith("#end"):
            break
        m = re.match(r"[ \t]*\d*[ \t]*([A-Za-z_]+)[ \t]+(\S+)", line)
        if not m:
            continue
        if m.group(1) == "script":
            scripts.append(m.group(2))
        elif m.group(1) == "loadmap" and not m.group(2).startswith("-"):
            entered = m.group(2)
    return scripts, entered


def scene_points(view: "DiscView") -> Dict[str, dict]:
    """Every scene script that ▶ In game can start at:
    ``scene\\st0210.evt`` -> {scene, txt, map, map_name} (scripts whose list enters a map)."""
    names = elf_maps(view.read(view.boot)) if view.boot else {}
    out: Dict[str, dict] = {}
    for path in sorted(view.entries):
        m = SCENE_TXT.match(path)
        if not m:
            continue
        scripts, entered = scene_txt(view.read(path).decode("latin-1"))
        mp = names.get(entered) if entered else None
        if mp is None or mp >= 0x71E:
            continue
        num = int(m.group(2))
        scene = num | (SCENE_EV if m.group(1) == "ev" else 0)
        for s in scripts:
            key = _norm(f"scene\\{s}.evt")
            old = out.get(key)
            # cf9998/cf9999 are special starts (jump_sub sets flags for them): another list wins
            if old is None or (old["scene"] & 0xFFFF) in (9998, 9999) and num not in (9998, 9999):
                out[key] = {"scene": scene, "txt": path, "map": mp, "map_name": entered}
    return out


def map_of_row(rid: str, points: Dict[str, dict]) -> Optional[int]:
    """The map a scene line starts in: ``evt:0|scene\\ST0210.evt|3|244`` -> its map (None for menus etc.)."""
    if not (rid or "").startswith("evt:"):
        return None
    p = points.get(object_of_row(rid) or "")
    return p["map"] if p else None


_FAMILY_OBJECT = (
    (re.compile(r"^umn:mail:(\d+):"), lambda m: f"umn\\{m.group(1)}.uml"),
    (re.compile(r"^umn:db:(\d+):"), lambda m: f"umn\\{m.group(1)}.uml"),
    (re.compile(r"^umn:chat:([^:]+):"), lambda m: f"umn\\{m.group(1)}.txt"),
    (re.compile(r"^fix:evtitem:"), lambda m: "karakama\\evtitem.dat"),
    (re.compile(r"^fix:savemap:"), lambda m: "endou\\savemap.bin"),
    (re.compile(r"^fix:umntxt:"), lambda m: "endou\\umn\\umntxt.bin"),
    (re.compile(r"^fix:mapex:"), lambda m: "endou\\mapex.bin"),
    (re.compile(r"^fix:card:"), lambda m: "carddata\\card.dat"),
    (re.compile(r"^fix:casino:"), lambda m: "tanaka\\casino.res"),
    (re.compile(r"^fix:(think\d+):"), lambda m: f"yamamoto\\think\\{m.group(1)}.bin"),
)


def object_of_row(rid: str) -> Optional[str]:
    """The object a row's text lives in (row id formats: txfam_evt / _ovl / _umn / _fix):
    ``evt:0|scene\\ST0210.evt|3|244`` -> ``scene\\st0210.evt``; ``ovl:OV01.OVL:a4b2c0`` ->
    ``ov01.ovl``; ``umn:mail:0062:body`` -> ``umn\\0062.uml``; ``fix:card:3:name`` ->
    ``carddata\\card.dat``. umn/fix names are matched to the TOC by their tail."""
    rid = rid or ""
    m = re.match(r"^evt:\d+\|([^|]+)\|", rid)
    if m:
        return _norm(m.group(1))
    m = re.match(r"^ovl:([^:]+):[0-9a-fA-F]+$", rid)
    if m:
        return _norm(m.group(1))
    for rx, fn in _FAMILY_OBJECT:
        m = rx.match(rid)
        if m:
            return _norm(fn(m))
    return None


class DiscView:
    """What playtest needs from one image: indexes, executables, text objects."""

    def __init__(self, iso: str):
        from chains import ChainReader, available_chains
        from iso9660 import IsoImage
        from toc import parse_toc
        self.path = str(iso)
        self.iso = IsoImage(iso)
        self.readers = {c: ChainReader(self.iso, c) for c in available_chains(self.iso)}
        self.tocs = {c: r.toc_bytes() for c, r in self.readers.items()}
        self.entries = {}
        for c, t in self.tocs.items():
            for e in parse_toc(t, self.readers[c].names[0]):
                self.entries[_norm(e.path)] = (c, e)
        self.number = 1                                       # one disc
        self.boot = self.iso.boot_elf_name() or ""

    def close(self):
        self.iso.close()

    def serial(self) -> str:
        """``SLUS_204.69`` -> ``SLUS-20469`` (how PCSX2 names its state files)."""
        return self.boot.replace("_", "-").replace(".", "")

    def indexes(self) -> Dict[str, bytes]:
        return {INDEX_NAMES.get(c, f"index{c}"): bytes(d) for c, d in self.tocs.items()}

    def executables(self) -> Dict[str, bytes]:
        """The boot ELF and the overlays, by ISO9660 name."""
        names = [self.boot] if self.boot else []
        names += sorted(n for n in self.iso.files if EXECUTABLE.match(n))
        return {_norm(n): bytes(self.iso.read_file(n)) for n in names}

    def _lookup(self, obj: str):
        k = _norm(obj)
        if k in self.entries:
            return k, self.entries[k]
        hits = [p for p in self.entries if p.endswith("\\" + k)]
        return (hits[0], self.entries[hits[0]]) if len(hits) == 1 else (None, None)

    def full_path(self, obj: str) -> Optional[str]:
        k = _norm(obj)
        if any(_norm(n) == k for n in self.iso.files):
            return k
        return self._lookup(obj)[0]

    def has(self, obj: str) -> bool:
        return self.full_path(obj) is not None

    def read(self, obj: str) -> bytes:
        k = _norm(obj)
        for n in self.iso.files:
            if _norm(n) == k:
                return bytes(self.iso.read_file(n))
        k, hit = self._lookup(obj)
        if hit is None:
            raise KeyError(obj)
        c, e = hit
        data = b"".join(self.readers[c].read_iter(e.byte_offset, e.size))
        if e.compressed:
            import arx
            data = arx.decompress(data)
        return data

    def sector_tail(self, obj: str) -> bytes:
        """The bytes after the object up to the end of its last sector, as on the disc
        (none for an ARX object: RAM holds it expanded)."""
        k, hit = self._lookup(obj)
        if hit is None or hit[1].compressed:
            return b""
        c, e = hit
        end = -(-e.size // 2048) * 2048
        return b"".join(self.readers[c].read_iter(e.byte_offset + e.size, end - e.size)) if end > e.size else b""

    def text_objects(self) -> Dict[str, bytes]:
        return {k: self.read(k) for k in sorted(self.entries) if TEXT_OBJECT.search(k)}


def retail_pair(iso: str) -> List[str]:
    return [str(iso)]                                         # Episode I is one disc


# ===========================================================================
# .p2s: read and rewrite PCSX2 save states (zip, entries zstd = method 93)
# ===========================================================================

ZSTD = 93


def _zstd():
    try:
        import zstandard
    except ImportError as e:            # a required dependency (requirements.txt): no fallback
        raise RuntimeError("the zstandard package is missing (python -m pip install -r requirements.txt)") from e
    return zstandard


def _raw_entry(f, info: zipfile.ZipInfo) -> bytes:
    f.seek(info.header_offset)
    h = f.read(30)
    if h[:4] != b"PK\x03\x04":
        raise ValueError(f"{info.filename}: bad local header")
    n, m = struct.unpack("<HH", h[26:30])
    f.seek(info.header_offset + 30 + n + m)
    return f.read(info.compress_size)


def state_read(path, name: str = "eeMemory.bin") -> bytes:
    """One entry of a save state, decompressed."""
    with zipfile.ZipFile(path) as z, open(path, "rb") as f:
        info = z.getinfo(name)
        raw = _raw_entry(f, info)
    if info.compress_type == ZSTD:
        return _zstd().ZstdDecompressor().decompress(raw, max_output_size=info.file_size)
    if info.compress_type == zipfile.ZIP_STORED:
        return raw
    if info.compress_type == zipfile.ZIP_DEFLATED:
        return zlib.decompress(raw, -15)
    raise ValueError(f"{name}: compression method {info.compress_type} is not known")


def state_version(path) -> str:
    """The PCSX2 version that wrote a state (``v2.9.175``), from ``PCSX2 Savestate Version.id``."""
    try:
        with zipfile.ZipFile(path) as z:
            b = z.read("PCSX2 Savestate Version.id")
        return b[4:].split(b"\0")[0].decode("ascii", "replace")
    except (OSError, KeyError, zipfile.BadZipFile):
        return ""


def pcsx2_version(exe: Optional[str]) -> str:
    """``v2.9.175`` from the app bundle / folder name, or '' when it does not say."""
    m = re.search(r"v?(\d+\.\d+\.\d+)", str(exe or ""))
    return "v" + m.group(1) if m else ""


def state_write(src, dst, replace: Dict[str, bytes]) -> None:
    """Copy a save state, replacing some entries (recompressed with zstd); every
    other entry is copied byte for byte, still compressed."""
    zs = _zstd()
    tmp = Path(str(dst) + ".partial")
    central = []
    with zipfile.ZipFile(src) as z, open(src, "rb") as f, open(tmp, "wb") as out:
        for info in z.infolist():
            name = info.filename.encode("utf-8")
            if info.filename in replace:
                data = replace[info.filename]
                method, crc, usize = ZSTD, zlib.crc32(data) & 0xFFFFFFFF, len(data)
                raw = zs.ZstdCompressor(level=3).compress(data)
            else:
                raw = _raw_entry(f, info)
                method, crc, usize = info.compress_type, info.CRC, info.file_size
            flags = info.flag_bits & ~0x08            # sizes in the header, no data descriptor
            dt = info.date_time
            dtime = (dt[3] << 11) | (dt[4] << 5) | (dt[5] // 2)
            ddate = ((dt[0] - 1980) << 9) | (dt[1] << 5) | dt[2]
            off = out.tell()
            ver = 63 if method == ZSTD else 20
            out.write(struct.pack("<4s5H3I2H", b"PK\x03\x04", ver, flags, method, dtime, ddate,
                                  crc, len(raw), usize, len(name), 0) + name)
            out.write(raw)
            central.append(struct.pack("<4s6H3I5H2I", b"PK\x01\x02", ver, ver, flags, method, dtime, ddate,
                                       crc, len(raw), usize, len(name), 0, 0, 0, 0,
                                       info.external_attr, off) + name)
        cd = out.tell()
        for c in central:
            out.write(c)
        out.write(struct.pack("<4s4H2IH", b"PK\x05\x06", 0, 0, len(central), len(central),
                              out.tell() - cd, cd, 0))
    os.replace(tmp, dst)


# ===========================================================================
# RAM: where the disc's data sits, and bringing it up to date
# ===========================================================================

def find_all(mem: bytes, needle: bytes, limit: int = 3) -> List[int]:
    out, i = [], mem.find(needle)
    while i >= 0 and len(out) < limit:
        out.append(i)
        i = mem.find(needle, i + 1)
    return out


def find_whole(mem: bytes, data: bytes) -> List[int]:
    """Every place RAM holds ``data`` verbatim (found by its head, then compared)."""
    head = data[:64]
    return [p for p in find_all(mem, head, 8) if mem[p:p + len(data)] == data]


def _runs(old: bytes, new: bytes) -> List[Tuple[int, int]]:
    """Byte runs [i, j) where two equal-length buffers differ."""
    out, i, n = [], 0, len(old)
    while i < n:
        if old[i] == new[i]:
            i += 1
            continue
        j = i
        while j < n and old[j] != new[j]:
            j += 1
        out.append((i, j))
        i = j
    return out


def _common_prefix(mem: bytes, p: int, data: bytes) -> int:
    """How many leading bytes of ``data`` RAM holds at ``p``."""
    n, step = 0, 4096
    while n < len(data):
        a, b = mem[p + n:p + n + step], data[n:n + step]
        if a == b:
            n += len(b)
            continue
        for k in range(min(len(a), len(b))):
            if a[k] != b[k]:
                return n + k
        return n + min(len(a), len(b))
    return n


_TOKEN = re.compile(rb"[^\x00\n ]{0,31}[\x00\n ]?", re.S)
BYTE_DIFF = 4_000_000                           # byte-level difflib only below this many cells


def _byte_hunks(old: bytes, new: bytes, i0: int, j0: int) -> List[Tuple[int, int, int, int]]:
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    return [(i0 + i1, i0 + i2, j0 + j1, j0 + j2) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def hunks(old: bytes, new: bytes) -> List[Tuple[int, int, int, int]]:
    """The changed runs between two versions of an object: (i1, i2, j1, j2).

    Same size: byte runs. Otherwise the common head and tail are cut off and
    the middle is compared byte by byte when small, else as tokens (pieces
    ending at a 0, newline or space; a scene script of 118 KB with grown
    strings took minutes byte by byte), each small changed stretch refined
    byte by byte."""
    if len(old) == len(new):                    # same size: byte runs (fast on a 400 KB overlay)
        return [(i, j, i, j) for i, j in _runs(old, new)]
    n = min(len(old), len(new))
    p = _common_prefix(old, 0, new) if old[:1] == new[:1] else 0
    q = 0
    while q < n - p and old[len(old) - 1 - q] == new[len(new) - 1 - q]:
        q += 1
    om, nm = old[p:len(old) - q], new[p:len(new) - q]
    if len(om) * len(nm) <= BYTE_DIFF:
        return _byte_hunks(om, nm, p, p)
    to = [m.group(0) for m in _TOKEN.finditer(om) if m.group(0)]
    tn = [m.group(0) for m in _TOKEN.finditer(nm) if m.group(0)]
    if len(to) * len(tn) > 1_000_000_000:      # too big to compare: one changed stretch
        return [(p, len(old) - q, p, len(new) - q)]
    po, pn = [0], [0]
    for t in to:
        po.append(po[-1] + len(t))
    for t in tn:
        pn.append(pn[-1] + len(t))
    out = []
    sm = difflib.SequenceMatcher(None, to, tn, autojunk=False)
    for tag, a1, a2, b1, b2 in sm.get_opcodes():
        if tag == "equal":
            continue
        i1, i2, j1, j2 = po[a1], po[a2], pn[b1], pn[b2]
        if (i2 - i1) * (j2 - j1) <= BYTE_DIFF and i2 > i1 and j2 > j1:
            out += _byte_hunks(om[i1:i2], nm[j1:j2], p + i1, p + j1)
        else:
            out.append((p + i1, p + i2, p + j1, p + j2))
    return out


CONTEXT = 16


def _needle(old: bytes, i1: int, i2: int) -> Tuple[bytes, int]:
    a = max(0, i1 - CONTEXT)
    return old[a:min(len(old), i2 + CONTEXT)], i1 - a


def resident(mem: bytes, old: bytes, hs: List[Tuple[int, int, int, int]]) -> bool:
    """Is the retail version of this object (its changed parts) in RAM?"""
    if hs:
        for i1, i2, _j1, _j2 in hs[:12]:
            nd, _ = _needle(old, max(i1, 0), max(i2, i1 + 8))
            if len(nd) >= 24 and mem.find(nd) >= 0:
                return True
        return False
    return bool(find_whole(mem, old))


class Change:
    """Everything a patched disc changes against the retail disc, for one disc."""

    def __init__(self, number: int, serial: str, built_iso: str):
        self.number, self.serial, self.built_iso = number, serial, built_iso
        self.indexes: Dict[str, Tuple[bytes, bytes]] = {}
        self.elfs: Dict[str, Tuple[bytes, bytes]] = {}   # boot ELF + overlays: name -> (old, new)
        self.objects: Dict[str, dict] = {}          # path -> {old, new, old_tail, new_tail, hunks}


def disc_changes(retail_iso: str, built_iso: str, log: Callable[[str], None] = lambda m: None) -> Change:
    r, b = DiscView(retail_iso), DiscView(built_iso)
    try:
        ch = Change(r.number, r.serial(), built_iso)
        ri, bi = r.indexes(), b.indexes()
        for k in ri:
            if k in bi and bi[k] != ri[k]:
                ch.indexes[k] = (ri[k], bi[k])
        bx = b.executables()
        for k, old in r.executables().items():
            if k in bx and bx[k] != old:
                ch.elfs[k] = (old, bx[k])
        ro, bo = r.text_objects(), b.text_objects()
        for k, old in ro.items():
            new = bo.get(k)
            if new is not None and new != old:
                ch.objects[k] = {"old": old, "new": new, "old_tail": r.sector_tail(k),
                                 "new_tail": b.sector_tail(k), "hunks": hunks(old, new)}
        log(f"disc {ch.number}: {len(ch.objects)} changed text object(s), "
            f"{len(ch.indexes)} changed index(es), {len(ch.elfs)} changed executable(s)")
        return ch
    finally:
        r.close()
        b.close()


def _elf_segments(elf: bytes) -> List[Tuple[int, int, int]]:
    """PT_LOAD segments of an ELF: (file offset, address, file size)."""
    if elf[:4] != b"\x7fELF":
        return []
    phoff, = struct.unpack_from("<I", elf, 0x1C)
    n, = struct.unpack_from("<H", elf, 0x2C)
    out = []
    for i in range(n):
        t, off, va, _pa, fs, _ms, _fl, _al = struct.unpack_from("<8I", elf, phoff + i * 32)
        if t == 1:
            out.append((off, va, fs))
    return out


def patch_ram(mem: bytearray, ch: Change, focus: Optional[str] = None) -> dict:
    """Bring a state's RAM up to date with the patched disc. -> report."""
    rep = {"indexes": [], "elf_runs": 0, "elf_skipped": 0, "swapped": [], "partly": [], "not_swapped": [],
           "focus_resident": None, "notes": []}
    # 1. disc indexes
    # (RAM keeps the records, not always the filler after them: every changed
    # byte must lie inside the part RAM holds verbatim)
    for name, (old, new) in ch.indexes.items():
        if len(new) != len(old):
            rep["notes"].append(f"{name} changed size; the copy in RAM was left alone")
            continue
        runs = _runs(old, new)
        done = 0
        for p in find_all(mem, old[:64], 8):
            n = _common_prefix(mem, p, old)
            if runs and runs[-1][1] <= n:
                for i, j in runs:
                    mem[p + i:p + j] = new[i:j]
                done += 1
        if done:
            rep["indexes"].append(name)
        else:
            rep["notes"].append(f"{name} is not in RAM in this state; the game reads it from the disc")
    # 2. executables (boot + overlays), run by run, only where RAM still holds the
    # retail bytes; a segment in the overlay area only while that overlay is loaded
    rep["elfs"] = []
    for name, (old, new) in ch.elfs.items():
        so_ = {va: (off, fs) for off, va, fs in _elf_segments(old)}
        hit = False
        for noff, va, nfs in _elf_segments(new):
            sn = new[noff:noff + nfs]
            if va not in so_:
                # a segment the build added (ovl --grow: strings moved to unused memory):
                # written whole when that memory is unused (zero) in this state
                if va + nfs <= len(mem) and not any(mem[va:va + nfs]):
                    mem[va:va + nfs] = sn
                    rep["elf_runs"] += 1
                    hit = True
                else:
                    rep["notes"].append(f"{name}: its added segment at 0x{va:x} overlaps memory in use; "
                                        f"left alone, so its moved strings are not in this state")
                continue
            off, fs = so_[va]
            so = old[off:off + fs]
            if so == sn:
                continue
            if va >= OVERLAY_AREA:
                k = min(fs, 0x1000)
                if mem[va:va + k] != so[:k]:
                    continue                    # another overlay (or none) is loaded there
            n = min(fs, nfs)
            if nfs > fs:                        # grown at its end (strings moved there)
                if va + nfs <= len(mem) and not any(mem[va + fs:va + nfs]):
                    mem[va + fs:va + nfs] = sn[fs:]
                    rep["elf_runs"] += 1
                else:
                    rep["notes"].append(f"{name}: the segment at 0x{va:x} grew over memory in use; "
                                        f"its new end was left alone")
            for i, j in _runs(so[:n], sn[:n]):
                a = va + i
                if a + (j - i) <= len(mem) and mem[a:a + (j - i)] == so[i:j]:
                    mem[a:a + (j - i)] = sn[i:j]
                    rep["elf_runs"] += 1
                    hit = True
                else:
                    rep["elf_skipped"] += 1
        if hit:
            rep["elfs"].append(name)
    # 3. text objects already in RAM
    for path, o in ch.objects.items():
        old, new, hs = o["old"], o["new"], o["hunks"]
        is_res = resident(mem, old, hs)
        if path == focus:
            rep["focus_resident"] = is_res
        if not is_res:
            continue
        whole = find_whole(mem, old)
        cap = None
        kb = known_buffer(path)
        if kb:
            addr, size = kb
            if addr in whole:
                cap = size
        if whole and cap is None:
            p = whole[0]
            tail = o["old_tail"]
            if tail and mem[p + len(old):p + len(old) + len(tail)] == tail:
                cap = len(old) + len(tail)          # the loader read whole sectors into this buffer
            elif not tail:
                cap = len(old)
        if whole and cap is not None:
            blob = new + o["new_tail"]
            blob = blob[:cap] if len(new) <= cap else None
            if blob is not None:
                for p in whole:
                    mem[p:p + len(blob)] = blob
                rep["swapped"].append(path)
                continue
        # every changed run, or none: a grown string also changes its length
        # field (an equal-length run that WOULD be found), and that alone
        # would leave a scene script that disagrees with itself in memory
        plan, left = [], 0
        for i1, i2, j1, j2 in hs:
            if i2 - i1 != j2 - j1:
                left += 1
                break
            nd, k = _needle(old, i1, i2)
            at = find_all(mem, nd, 2)
            if len(at) != 1:
                left += 1
                break
            plan.append((at[0] + k, new[j1:j2]))
        if plan and not left:
            for a, data in plan:
                mem[a:a + len(data)] = data
            rep["swapped"].append(path)
        else:
            rep["not_swapped"].append(path)
    return rep


# ===========================================================================
# checkpoint library
# ===========================================================================

STORE_NAME = "PCSX2 checkpoints"


class Store:
    """``PCSX2 checkpoints/`` next to the retail image: the states and checkpoints.json."""

    def __init__(self, retail_iso: str):
        env = os.environ.get("PLAYTEST_STORE")           # tests: keep the library somewhere else
        self.dir = Path(env) if env else Path(retail_iso).resolve().parent / STORE_NAME
        self.index = self.dir / "checkpoints.json"
        self._lock = threading.Lock()
        self._res: Dict[tuple, bool] = {}

    def load(self) -> List[dict]:
        try:
            items = json.loads(self.index.read_text("utf-8")).get("checkpoints", [])
        except (OSError, ValueError):
            items = []
        items = [c for c in items if (self.dir / c.get("file", "")).is_file()]
        for c in items:
            if "pcsx2" not in c:
                c["pcsx2"] = state_version(self.dir / c["file"])
        return items

    def save(self, items: List[dict]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.index.with_suffix(".tmp")
        tmp.write_text(json.dumps({"checkpoints": items}, indent=1, ensure_ascii=False), "utf-8")
        os.replace(tmp, self.index)

    def add(self, src: Path, how: str, label: str = "", move: bool = False,
            discs: Optional[Dict[int, bytes]] = None) -> Optional[dict]:
        """Copy (or move) one state in. -> the new entry, or None when it is already there."""
        with self._lock:
            items = self.load()
            sha = _sha1(src)
            if any(c.get("sha1") == sha for c in items):
                if move:
                    src.unlink(missing_ok=True)
                return None
            self.dir.mkdir(parents=True, exist_ok=True)
            mem = state_read(src)
            mp = map_of(mem)
            mname = map_name(mem, mp)
            disc = disc_of(mem, discs or {})
            taken = datetime.fromtimestamp(src.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            n = 1 + max([int(c["file"][:4]) for c in items if c.get("file", "")[:4].isdigit()] or [0])
            name = f"{n:04d}" + (f" map {mp} {mname}".rstrip() if mp is not None else "") + ".p2s"
            (shutil.move if move else shutil.copy2)(str(src), str(self.dir / name))
            ent = {"file": name, "taken": taken, "disc": disc, "map": mp, "map_name": mname, "label": label, "from": how, "sha1": sha,
                   "pcsx2": state_version(src)}
            items.append(ent)
            items.sort(key=lambda c: (c.get("taken", ""), c["file"]))
            self.save(items)
            return ent

    def remove(self, name: str) -> bool:
        with self._lock:
            items = self.load()
            keep = [c for c in items if c["file"] != name]
            if len(keep) == len(items):
                return False
            (self.dir / name).unlink(missing_ok=True)
            self.save(keep)
            return True

    def relabel(self, name: str, label: str) -> bool:
        with self._lock:
            items = self.load()
            for c in items:
                if c["file"] == name:
                    c["label"] = label[:120]
                    self.save(items)
                    return True
            return False

    def resident(self, ent: dict, path: str, old: bytes, hs) -> bool:
        key = (ent["sha1"], path, hashlib.sha1(old).hexdigest(), len(hs))
        if key not in self._res:
            self._res[key] = resident(state_read(self.dir / ent["file"]), old, hs)
        return self._res[key]


_SHA_CACHE: Dict[tuple, str] = {}


def _sha1(p: Path) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def disc_signatures(retail_isos: List[str]) -> Dict[int, bytes]:
    """{disc number: the head of its chain-0 TOC} (in RAM in every state of this game)."""
    out = {}
    for iso in retail_isos:
        v = DiscView(iso)
        try:
            if 0 in v.tocs:
                out[v.number] = bytes(v.tocs[0][:256])
        finally:
            v.close()
    return out


def disc_of(mem: bytes, sigs: Dict[int, bytes]) -> int:
    for n, sig in sigs.items():
        if mem.find(sig) >= 0:
            return n
    return 0


# ===========================================================================
# PCSX2: where it is, where it keeps states, launching it
# ===========================================================================

def pcsx2_candidates() -> List[str]:
    out = []
    env = os.environ.get("PCSX2")
    if env:
        out.append(env)
    if sys.platform == "darwin":
        for base in ("/Applications", str(Path.home() / "Applications")):
            for app in sorted(Path(base).glob("PCSX2*.app"), reverse=True):
                exe = app / "Contents" / "MacOS"
                out += [str(p) for p in sorted(exe.glob("PCSX2*"))]
    elif sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", ""),
                     os.environ.get("LOCALAPPDATA", "")):
            if base:
                for p in Path(base).glob("PCSX2*/pcsx2-qt*.exe"):
                    out.append(str(p))
    else:
        for name in ("pcsx2-qt", "pcsx2", "PCSX2"):
            w = shutil.which(name)
            if w:
                out.append(w)
        for p in sorted(Path.home().glob("**/pcsx2*.AppImage"))[:4] if (Path.home() / "Applications").is_dir() else []:
            out.append(str(p))
    for name in ("pcsx2-qt", "pcsx2"):
        w = shutil.which(name)
        if w and w not in out:
            out.append(w)
    return [p for p in dict.fromkeys(out) if Path(p).exists()]


def pcsx2_datadir(exe: Optional[str] = None) -> Optional[Path]:
    """PCSX2's data folder (the one with inis/ and sstates/)."""
    if exe:
        d = Path(exe).resolve().parent
        if (d / "portable.ini").exists() or (d / "portable.txt").exists():
            return d
    if sys.platform == "darwin":
        c = [Path.home() / "Library" / "Application Support" / "PCSX2"]
    elif sys.platform == "win32":
        c = [Path.home() / "Documents" / "PCSX2", Path(os.environ.get("APPDATA", "")) / "PCSX2"]
    else:
        x = os.environ.get("XDG_CONFIG_HOME")
        c = ([Path(x) / "PCSX2"] if x else []) + [Path.home() / ".config" / "PCSX2",
                                                   Path.home() / ".var/app/net.pcsx2.PCSX2/config/PCSX2"]
    for d in c:
        if (d / "inis").is_dir() or (d / "sstates").is_dir():
            return d
    return None


def pcsx2_ini(data: Path) -> Dict[str, Dict[str, str]]:
    out: Dict[str, Dict[str, str]] = {}
    sec = ""
    try:
        for line in (data / "inis" / "PCSX2.ini").read_text("utf-8", "replace").splitlines():
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                sec = line[1:-1]
            elif "=" in line and sec:
                k, v = line.split("=", 1)
                out.setdefault(sec, {})[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def sstates_dir(exe: Optional[str] = None) -> Optional[Path]:
    data = pcsx2_datadir(exe)
    if not data:
        return None
    v = pcsx2_ini(data).get("Folders", {}).get("Savestates", "sstates")
    p = Path(v)
    return p if p.is_absolute() else data / p


def pine_enabled(exe: Optional[str] = None) -> Optional[bool]:
    data = pcsx2_datadir(exe)
    if not data:
        return None
    v = pcsx2_ini(data).get("EmuCore", {}).get("EnablePINE")
    return None if v is None else v.lower() == "true"


def launch(exe: str, iso: str, state: Optional[str]) -> subprocess.Popen:
    args = [exe]
    if state:
        args += ["-statefile", state]
    args += ["--", iso]
    kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200          # DETACHED_PROCESS | NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    return subprocess.Popen(args, **kw)


# ===========================================================================
# PINE (PCSX2 Settings > Advanced > PINE): stdlib client, enough for checkpoints
# ===========================================================================

class PineError(RuntimeError):
    pass


class PineRefused(PineError):
    """PCSX2 answered but would not do it: no game is running yet (BIOS, boot)."""


class Pine:
    def __init__(self, port: int = 28011, timeout: float = 3.0):
        self.sock = None
        errs = []
        paths = []
        if os.environ.get("PINE_SOCK"):
            paths.append(os.environ["PINE_SOCK"])
        elif sys.platform != "win32":
            name = "pcsx2.sock" if port == 28011 else f"pcsx2.sock.{port}"
            paths += [os.path.join(d, name) for d in (os.environ.get("XDG_RUNTIME_DIR"),
                                                       os.environ.get("TMPDIR"), "/tmp") if d]
        for p in paths:
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(timeout)
                s.connect(p)
                self.sock = s
                return
            except OSError as e:
                errs.append(f"{p}: {e}")
        try:
            self.sock = socket.create_connection((os.environ.get("PINE_HOST", "127.0.0.1"), port), timeout=1.5)
            self.sock.settimeout(timeout)
        except OSError as e:
            errs.append(f"127.0.0.1:{port}: {e}")
            raise PineError("PCSX2 does not answer. Turn on PINE (Settings > Advanced > Enable PINE) and start "
                            "the game; PINE only listens while a game runs.") from None

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None

    def _rt(self, payload: bytes) -> bytes:
        self.sock.sendall(struct.pack("<I", 4 + len(payload)) + payload)
        size, = struct.unpack("<I", self._recv(4))
        body = self._recv(size - 4)
        if not body or body[0] != 0:
            raise PineRefused("PCSX2 refused the request")
        return body[1:]

    def _recv(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            c = self.sock.recv(n - len(buf))
            if not c:
                raise PineError("PCSX2 closed the connection")
            buf += c
        return buf

    def read16(self, addr: int) -> int:
        return struct.unpack("<H", self._rt(struct.pack("<BI", 1, addr)))[0]

    def read32(self, addr: int) -> int:
        return struct.unpack("<I", self._rt(struct.pack("<BI", 2, addr)))[0]

    def write16(self, addr: int, v: int) -> None:
        self._rt(struct.pack("<BIH", 5, addr, v & 0xFFFF))

    def write32(self, addr: int, v: int) -> None:
        self._rt(struct.pack("<BII", 6, addr, v & 0xFFFFFFFF))

    def game_id(self) -> str:
        b = self._rt(b"\x0c")
        n, = struct.unpack("<I", b[:4])
        return b[4:4 + n].rstrip(b"\0").decode("utf-8", "replace")

    def status(self) -> int:              # 0 running, 1 paused, 2 shutdown
        return struct.unpack("<I", self._rt(b"\x0f")[:4])[0]

    def save_state(self, slot: int) -> None:
        self._rt(struct.pack("<BB", 9, slot))


RECORD_SLOT = 10          # PCSX2's F1/F3 slots are 1-10 in the menus; the kit's saves go here


def _wait_new_state(folder: Path, serials: List[str], since: float, timeout: float = 30.0) -> Optional[Path]:
    """The state file PCSX2 just wrote (newest for this game, written after ``since``, size settled)."""
    end = time.time() + timeout
    seen = None
    while time.time() < end:
        cands = [p for p in folder.glob("*.p2s") if any(p.name.startswith(s) for s in serials)
                 and p.stat().st_mtime >= since - 1]
        if cands:
            p = max(cands, key=lambda q: q.stat().st_mtime)
            sz = p.stat().st_size
            if seen == (p, sz):
                return p
            seen = (p, sz)
        time.sleep(0.7)
    return None


def checkpoint_now(store: Store, serials: List[str], sigs: Dict[int, bytes], how: str = "button",
                   label: str = "", exe: Optional[str] = None) -> dict:
    folder = sstates_dir(exe)
    if not folder:
        raise RuntimeError("PCSX2's save-state folder was not found")
    pine = Pine()
    try:
        gid = pine.game_id()
        if gid and serials and gid not in serials:
            raise RuntimeError(f"PCSX2 is running {gid}, not {GAME}")
        t = time.time()
        pine.save_state(RECORD_SLOT)
    finally:
        pine.close()
    p = _wait_new_state(folder, serials, t)
    if not p:
        raise RuntimeError("PCSX2 did not write the state (is the game running, not paused at the BIOS?)")
    ent = store.add(p, how, label, discs=sigs)
    return ent or {"duplicate": True}


class Recorder:
    """Saves a checkpoint each time the map id settles on a new value."""

    def __init__(self, store: Store, serials: List[str], sigs: Dict[int, bytes], exe: Optional[str] = None,
                 settle: float = 2.5):
        self.store, self.serials, self.sigs, self.exe, self.settle = store, serials, sigs, exe, settle
        self.stop = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.saved: List[dict] = []
        self.error = ""
        self.last_map: Optional[int] = None

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def _run(self):
        pine, end = None, time.time() + 90           # PCSX2 may still be starting: its socket comes up late
        while pine is None:
            try:
                pine = Pine()
            except PineError as e:
                if self.stop.is_set() or time.time() > end:
                    self.error = str(e)
                    return
                self.stop.wait(1.0)
        try:
            cur, since = None, 0.0
            while not self.stop.is_set():
                try:
                    st = pine.status()
                    mp = map_live(pine)
                except PineRefused:                 # up, but no game running yet: wait for it
                    self.stop.wait(1.0)
                    continue
                except (PineError, OSError) as e:
                    self.error = f"PCSX2 stopped answering: {e}"
                    return
                now = time.time()
                if mp != cur:
                    cur, since = mp, now
                elif st == 0 and mp is not None and mp != self.last_map and now - since >= self.settle:
                    try:
                        ent = checkpoint_now(self.store, self.serials, self.sigs, "recorder",
                                             f"map {mp}", self.exe)
                        self.saved.append(ent)
                    except Exception as e:                      # noqa: BLE001 - shown in the page, recording goes on
                        self.error = str(e)
                    self.last_map = mp
                self.stop.wait(0.5)
        finally:
            pine.close()


def import_states(store: Store, serials: List[str], sigs: Dict[int, bytes], folder: Optional[Path] = None,
                  exe: Optional[str] = None) -> List[dict]:
    folder = folder or sstates_dir(exe)
    if not folder or not folder.is_dir():
        raise RuntimeError("PCSX2's save-state folder was not found; give it with --from")
    out = []
    for p in sorted(folder.glob("*.p2s"), key=lambda q: q.stat().st_mtime):
        if any(p.name.startswith(s) for s in serials):
            m = re.search(r"\.(\d+|resume)\.p2s$", p.name)
            ent = store.add(p, f"PCSX2 slot {m.group(1)}" if m else "PCSX2", discs=sigs)
            if ent:
                out.append(ent)
    return out


# ===========================================================================
# choosing the checkpoint, making the state, starting PCSX2
# ===========================================================================

def built_images(retail: List[str], built) -> Dict[str, str]:
    """{retail image: its patched copy}: Build writes OUT/<each retail image's name>."""
    b = Path(built)
    out = {}
    for r in retail:
        cand = b / Path(r).name if b.is_dir() else b
        if cand.is_file():
            out[r] = str(cand)
    if not out:
        raise RuntimeError(f"no patched image at {b}: press Build first")
    return out


def choose(store: Store, items: List[dict], disc_ok, path: Optional[str], old: Optional[bytes], hs) -> Tuple[Optional[dict], str]:
    """-> (checkpoint, why). See the module docstring for the rule."""
    cands = [c for c in items if disc_ok(c.get("disc", 0))]
    if not cands:
        return None, "none"
    if path is None or old is None:
        return cands[-1], "newest"
    flags = [store.resident(c, path, old, hs) for c in cands]
    for i in range(len(cands) - 2, -1, -1):
        if not flags[i] and flags[i + 1]:
            return cands[i], "before"
    for i in range(len(cands) - 1, -1, -1):
        if flags[i]:
            return cands[i], "inside"
    return cands[-1], "unseen"


def _elf_focus(ch: Change, path: str) -> Optional[dict]:
    """An ``ovl:`` row's executable as a focus object: its changed runs say whether it is in RAM."""
    if path not in ch.elfs:
        return None
    old, new = ch.elfs[path]
    return {"old": old, "hunks": _elf_hunks(old, new)}


def _elf_hunks(old: bytes, new: bytes) -> List[Tuple[int, int, int, int]]:
    """Changed runs of an executable, segment by segment (file offsets): a grown
    overlay moves strings to its end and rewrites hundreds of pointers, which a
    whole-file diff takes minutes over."""
    so_ = {va: (off, fs) for off, va, fs in _elf_segments(old)}
    out = []
    for noff, va, nfs in _elf_segments(new):
        if va in so_:
            off, fs = so_[va]
            n = min(fs, nfs)
            out += [(off + i, off + j, noff + i, noff + j) for i, j in _runs(old[off:off + n], new[noff:noff + n])]
    return out


WHY = {
    "before": "the newest checkpoint taken just before the scene was in memory: play on from there and the game "
              "reads the scene from the patched disc",
    "inside": "this text is already in memory in this checkpoint; the new text was swapped in where it fits",
    "unseen": "no checkpoint has seen this text yet (record while playing up to it); this is the newest one",
    "newest": "the newest checkpoint",
    "chosen": "the checkpoint you picked",
    "none": "no checkpoint for this disc yet: the patched disc boots from the start",
    "jump": "the patched disc starts the game straight in this line's map, with its scene from the first line "
            "(no checkpoint needed)",
}


class Session:
    """Caches what playtest learns about one retail set + one build (the GUI keeps one)."""

    def __init__(self, retail_iso: str):
        self.retail = retail_pair(retail_iso)
        self.store = Store(self.retail[0])
        self._views = {r: DiscView(r) for r in self.retail}
        self.serials = [v.serial() for v in self._views.values()]
        self.numbers = {r: v.number for r, v in self._views.items()}
        for v in self._views.values():
            v.close()
        self._sigs: Optional[Dict[int, bytes]] = None
        self._changes: Dict[tuple, Change] = {}
        self.recorder: Optional[Recorder] = None
        self.jump: Optional[dict] = None
        self._points: Optional[Dict[str, dict]] = None

    def points(self) -> Dict[str, dict]:
        """Scene script -> its load point (scene_points), read once from the retail disc."""
        if self._points is None:
            v = DiscView(self.retail[0])
            try:
                self._points = scene_points(v)
            finally:
                v.close()
        return self._points

    def sigs(self) -> Dict[int, bytes]:
        if self._sigs is None:
            self._sigs = disc_signatures(self.retail)
        return self._sigs

    def changes(self, retail: str, built: str, log) -> Change:
        st = Path(built).stat()
        key = (retail, built, st.st_size, st.st_mtime)
        if key not in self._changes:
            self._changes = {k: v for k, v in self._changes.items() if k[1] != built}
            self._changes[key] = disc_changes(retail, built, log)
        return self._changes[key]

    def play(self, built, row: Optional[str] = None, checkpoint: Optional[str] = None,
             exe: Optional[str] = None, dry_run: bool = False, log: Callable[[str], None] = print) -> dict:
        exe = exe or next(iter(pcsx2_candidates()), None)
        if not exe and not dry_run:
            raise RuntimeError("PCSX2 was not found: give its path in the Play panel")
        pairs = built_images(self.retail, built)
        items = self.store.load()
        ver, notes = pcsx2_version(exe), []
        if ver and not checkpoint:
            same = [c for c in items if not c.get("pcsx2") or c["pcsx2"] == ver]
            if len(same) < len(items):
                notes.append(f"{len(items) - len(same)} checkpoint(s) made with another PCSX2 version were "
                             f"skipped: PCSX2 refuses a state whose format changed between versions "
                             f"(pick one with ▶ here to try it anyway)")
            items = same
        path = self._full(object_of_row(row)) if row else None
        ent, why, retail = None, "none", None
        if checkpoint:
            ent = next((c for c in items if c["file"] == checkpoint), None)
            if not ent:
                raise RuntimeError(f"no checkpoint {checkpoint}")
            why = "chosen"
            retail = next((r for r in pairs if self.numbers[r] == ent.get("disc")), next(iter(pairs)))
        else:
            # the disc that holds the line (chain 0 objects are on both: prefer the disc the newest checkpoint is on)
            holders = []
            for r in pairs:
                v = DiscView(r)
                try:
                    if path is None or v.has(path):
                        holders.append(r)
                finally:
                    v.close()
            holders = holders or list(pairs)
            best = None
            for r in holders:
                ch = self.changes(r, pairs[r], log)
                o = (ch.objects.get(path) or _elf_focus(ch, path)) if path else None
                old = o["old"] if o else (self._read(r, path) if path else None)
                c, w = choose(self.store, items, lambda d, n=self.numbers[r]: d == n, path, old, o["hunks"] if o else [])
                rank = {"before": 4, "inside": 3, "unseen": 2, "newest": 2, "none": 0}[w]
                if best is None or rank > best[0] or (rank == best[0] and c and best[1] and c["taken"] > best[1]["taken"]):
                    best = (rank, c, w, r)
            _rank, ent, why, retail = best
        point = self.points().get(path or "") if row and (row or "").startswith("evt:") else None
        if point and not checkpoint and why in ("unseen", "none", "newest", "inside"):
            ent, why = None, "jump"           # straight into the line's map from boot, no checkpoint needed
        ch = self.changes(retail, pairs[retail], log)
        rep = {"iso": pairs[retail], "disc": self.numbers[retail], "checkpoint": ent, "why": why,
               "explain": WHY[why], "pcsx2": exe, "version_notes": notes}
        if ent and ver and ent.get("pcsx2") and ent["pcsx2"] != ver:
            notes.append(f"this checkpoint was made with PCSX2 {ent['pcsx2']}, and {ver} may refuse it")
        state = None
        if ent:
            mem = bytearray(state_read(self.store.dir / ent["file"]))
            rep.update(patch_ram(mem, ch, path))
            state = self.store.dir / ".play" / "play.p2s"
            if not dry_run:
                state.parent.mkdir(parents=True, exist_ok=True)
                state_write(self.store.dir / ent["file"], state, {"eeMemory.bin": bytes(mem)})
            rep["state"] = str(state)
            if why == "inside" and path in rep["not_swapped"] + rep["partly"]:
                rep["explain"] += (". This line's object could not be swapped completely (its new text is longer): "
                                   "leave the area and come back, or record a checkpoint before this scene")
        if why == "jump":
            rep.update(map=point["map"], map_name=point["map_name"], scene=point["scene"], scene_list=point["txt"])
        if not dry_run:
            launch(exe, pairs[retail], str(state) if state else None)
            rep["launched"] = True
            if why == "jump":
                self.jump_start(point["scene"], point["map"])
        return rep

    def jump_start(self, scene: int, target: int) -> None:
        """Skip the title into the scene's start (see TITLE_FN), over PINE."""
        if self.recorder and self.recorder.running():
            self.recorder.stop.set()
        self.jump = st = {"scene": scene, "target": target, "state": "waiting for PCSX2", "error": ""}

        def run():
            pine = None
            try:
                end = time.time() + 90
                while True:
                    try:
                        pine = Pine()
                        pine.read32(0x00100000)
                        break
                    except (PineError, OSError):
                        if pine:
                            pine.close()
                            pine = None
                        if time.time() > end:
                            raise RuntimeError("PCSX2 did not answer on PINE (Settings > Advanced > Enable PINE)")
                        time.sleep(0.5)
                st["state"] = "waiting for the logos"
                end = time.time() + 120
                while not (pine.read32(TITLE_FN) == TITLE_FIRST and pine.read32(LOADED_OVERLAY) & 0xFF == 2):
                    if time.time() > end:
                        raise RuntimeError("the game never reached its logos")
                    time.sleep(0.03)
                orig = [pine.read32(TITLE_FN + 4 * i) for i in range(len(title_stub(scene)))]
                stub = title_stub(scene)
                for i in range(len(stub) - 1, -1, -1):       # the first word last: never half a stub
                    pine.write32(TITLE_FN + 4 * i, stub[i])
                st["state"] = f"starting the game in map {target}"
                end = time.time() + 180
                seen = 0
                while seen < 3:
                    if time.time() > end:
                        raise RuntimeError(f"the game did not reach map {target} (was the title already showing?)")
                    ok = pine.read32(EVENT_ID) == scene and map_live(pine) == target
                    seen = seen + 1 if ok else 0
                    time.sleep(0.25)
                # still the stub (OV02 not replaced yet)? put the title back
                if pine.read32(LOADED_OVERLAY) & 0xFF == 2 and pine.read32(TITLE_FN) == stub[0]:
                    for i, w in enumerate(orig):
                        pine.write32(TITLE_FN + 4 * i, w)
                st["state"] = f"done: map {target}"
            except Exception as e:                      # noqa: BLE001 - shown in the page
                st["error"] = str(e)
                st["state"] = "stopped"
            finally:
                if pine:
                    pine.close()
        threading.Thread(target=run, daemon=True).start()

    def play_fresh(self, built, row: Optional[str], exe: Optional[str]) -> dict:
        """Boot the patched disc from the start (no checkpoint): every file comes from the new disc."""
        exe = exe or next(iter(pcsx2_candidates()), None)
        if not exe:
            raise RuntimeError("PCSX2 was not found: give its path in the Play panel")
        pairs = built_images(self.retail, built)
        path = object_of_row(row) if row else None
        iso = next(iter(pairs.values()))
        for r, b in pairs.items():
            v = DiscView(b)
            try:
                if path and v.has(path):
                    iso = b
                    break
            finally:
                v.close()
        launch(exe, iso, None)
        return {"iso": iso, "why": "fresh", "explain": "the patched disc boots from the start", "launched": True,
                "pcsx2": exe}

    def _full(self, obj: Optional[str]) -> Optional[str]:
        """A row's object as the retail disc names it (umn/fix rows give the name's tail)."""
        if not obj:
            return None
        v = DiscView(self.retail[0])
        try:
            return v.full_path(obj) or obj
        finally:
            v.close()

    def _read(self, iso: str, path: str) -> Optional[bytes]:
        v = DiscView(iso)
        try:
            return v.read(path) if v.has(path) else None
        finally:
            v.close()

    def listing(self) -> dict:
        exe = next(iter(pcsx2_candidates()), None)
        ss = sstates_dir(exe)
        rec = self.recorder
        return {"store": str(self.store.dir), "checkpoints": self.store.load(), "pcsx2": exe,
                "pcsx2_found": pcsx2_candidates(), "sstates": str(ss) if ss else None,
                "pine": pine_enabled(exe), "serials": self.serials,
                "recording": bool(rec and rec.running()), "record_error": rec.error if rec else "",
                "record_saved": len(rec.saved) if rec else 0, "jump": self.jump,
                "importable": self._importable(ss)}

    def _importable(self, ss: Optional[Path]) -> int:
        """How many of PCSX2's own states for this game are not in the library yet."""
        if not ss or not ss.is_dir():
            return 0
        have = {c.get("sha1") for c in self.store.load()}
        n = 0
        for p in ss.glob("*.p2s"):
            if any(p.name.startswith(s) for s in self.serials):
                st = p.stat()
                key = (str(p), st.st_size, st.st_mtime)
                if key not in _SHA_CACHE:
                    _SHA_CACHE[key] = _sha1(p)
                n += _SHA_CACHE[key] not in have
        return n

    def record_start(self, exe: Optional[str] = None) -> None:
        if self.recorder and self.recorder.running():
            return
        self.recorder = Recorder(self.store, self.serials, self.sigs(), exe)
        self.recorder.start()

    def record_stop(self) -> None:
        if self.recorder:
            self.recorder.stop.set()


# ===========================================================================
# editor routes (txserver hands every /tx/play/* POST here)
# ===========================================================================

_SESSIONS: Dict[str, Session] = {}
_SLOCK = threading.Lock()


def session(iso: str) -> Session:
    key = str(Path(iso).resolve())
    with _SLOCK:
        s = _SESSIONS.get(key)
        if s is None:
            s = _SESSIONS[key] = Session(key)
        return s


def _exe(body: dict) -> Optional[str]:
    """The PCSX2 the page names: an existing file whose name says PCSX2 (the page is loopback + token only)."""
    p = (body.get("pcsx2") or "").strip()
    if not p:
        return None
    q = Path(p).expanduser()
    if q.suffix == ".app" and q.is_dir():
        q = next(iter(sorted((q / "Contents" / "MacOS").glob("PCSX2*"))), q)
    if not q.is_file() or "pcsx2" not in q.name.lower():
        raise ValueError(f"{p}: not a PCSX2 program")
    return str(q)


def handle(handler, path: str, body: dict) -> bool:
    iso = body.get("iso")
    if not iso:
        handler._send_json(409, {"error": "choose the disc first (step 1)"})
        return True
    try:
        s = session(str(iso))
        exe = _exe(body)
        op = path[len("/tx/play/"):]
        if op == "status":
            info = s.listing()
            if exe:
                info["pcsx2"] = exe
                info["sstates"] = str(sstates_dir(exe) or "") or None
                info["pine"] = pine_enabled(exe)
            info["version"] = pcsx2_version(info["pcsx2"])
            handler._send_json(200, info)
        elif op == "points":
            # load points for the page's marks: scene script -> [map, map name]
            handler._send_json(200, {"points": {k: [p["map"], p["map_name"]] for k, p in s.points().items()}})
        elif op == "import":
            got = import_states(s.store, s.serials, s.sigs(), exe=exe)
            handler._send_json(200, {"imported": len(got)})
        elif op == "checkpoint":
            handler._send_json(200, checkpoint_now(s.store, s.serials, s.sigs(), "button",
                                                   str(body.get("label") or "")[:120], exe))
        elif op == "record":
            if body.get("on"):
                s.record_start(exe)
            else:
                s.record_stop()
            handler._send_json(200, {"recording": bool(body.get("on"))})
        elif op == "remove":
            handler._send_json(200, {"removed": s.store.remove(str(body.get("file") or ""))})
        elif op == "label":
            handler._send_json(200, {"ok": s.store.relabel(str(body.get("file") or ""), str(body.get("label") or ""))})
        elif op == "go":
            built = (body.get("built") or "").strip()
            if not built:
                handler._send_json(400, {"error": "no output ISO: Build writes the patched disc there first"})
                return True
            logs: List[str] = []
            rep = s.play(built, body.get("row") or None, None if body.get("fresh") else (body.get("checkpoint") or None),
                         exe, log=logs.append) if not body.get("fresh") else s.play_fresh(built, body.get("row"), exe)
            rep["log"] = logs
            handler._send_json(200, rep)
        else:
            handler._send_json(404, {"error": f"no route {path}"})
    except (RuntimeError, ValueError, PineError, OSError) as e:
        handler._send_json(400, {"error": str(e)})
    return True


# ===========================================================================
# self-test (no PCSX2, no disc: a synthetic state and synthetic changes)
# ===========================================================================

def selftest() -> int:
    import tempfile
    fails = 0

    def check(cond, msg):
        nonlocal fails
        print(("ok   " if cond else "FAIL ") + msg)
        fails += 0 if cond else 1

    zs = _zstd()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        src = td / "a.p2s"
        mem = bytearray(os.urandom(1 << 20))
        index_old = b"IDX0" + bytes(range(256)) * 4
        index_new = b"IDX0" + bytes(range(255, -1, -1)) * 4
        obj_old = b"HEAD" + b"Hello there, Shion. " * 20 + b"END."
        obj_new = b"HEAD" + b"Bonjour toi, Shion. " * 20 + b"END."
        tail_old = b"MONOLITHSOFT" * 10
        grown_old = b"SCRIPT" + b"Line one.\x00Line two!\x00" * 8 + b"TAIL-OF-SCRIPT--" * 3
        grown_new = b"SCRIPT" + b"Ligne un.\x00Ligne deux, plus longue!\x00" * 8 + b"TAIL-OF-SCRIPT--" * 3
        mem[0x1000:0x1000 + len(index_old)] = index_old
        mem[0x8000:0x8000 + len(obj_old) + len(tail_old)] = obj_old + tail_old
        mem[0x20000:0x20000 + len(grown_old)] = grown_old
        mem[0x30000:0x30010] = b"\x00" * 16
        with zipfile.ZipFile(src, "w") as z:
            z.writestr("PCSX2 Savestate Version.id", b"v")
        # add a zstd entry by hand through state_write (replace adds nothing new): build one directly
        state_write(src, td / "b.p2s", {})
        check(zipfile.ZipFile(td / "b.p2s").namelist() == ["PCSX2 Savestate Version.id"], "copy keeps entries")
        # a state with eeMemory.bin stored, then rewritten as zstd
        with zipfile.ZipFile(src, "w") as z:
            z.writestr("PCSX2 Savestate Version.id", b"v")
            z.writestr("eeMemory.bin", bytes(mem))
            z.writestr("Screenshot.png", b"png")
        ch = Change(1, "SLUS-00000", "x.iso")
        ch.indexes["XENOSAGA.10"] = (index_old, index_new)
        ch.objects["a\\obj.txd"] = {"old": obj_old, "new": obj_new, "old_tail": tail_old,
                                    "new_tail": tail_old, "hunks": hunks(obj_old, obj_new)}
        ch.objects["a\\grown.sb"] = {"old": grown_old, "new": grown_new, "old_tail": b"", "new_tail": b"",
                                     "hunks": hunks(grown_old, grown_new)}
        m2 = bytearray(state_read(src))
        rep = patch_ram(m2, ch, "a\\grown.sb")
        check(rep["indexes"] == ["XENOSAGA.10"] and m2[0x1000:0x1000 + len(index_new)] == index_new, "index replaced in RAM")
        check("a\\obj.txd" in rep["swapped"] and m2[0x8000:0x8000 + len(obj_new)] == obj_new, "same-size object swapped")
        check(rep["focus_resident"] is True and "a\\grown.sb" in rep["not_swapped"],
              "grown object found but not swapped")
        check(m2[0x20000:0x20000 + len(grown_old)] == grown_old, "grown object left whole and intact (no partial patch)")
        state_write(src, td / "c.p2s", {"eeMemory.bin": bytes(m2)})
        z = zipfile.ZipFile(td / "c.p2s")
        info = z.getinfo("eeMemory.bin")
        check(info.compress_type == ZSTD, "rewritten entry is zstd")
        check(state_read(td / "c.p2s") == bytes(m2), "rewritten state reads back")
        check(z.read("Screenshot.png") == b"png", "other entries copied byte for byte")
        z.close()                         # Windows: an open file cannot be replaced later
        check(zs is not None, "zstandard importable")
        check(object_of_row("evt:0|scene\\ST0210.evt|3|244") == "scene\\st0210.evt", "row id -> object (evt)")
        check(object_of_row("ovl:OV01.OVL:a4b2c0") == "ov01.ovl", "row id -> object (ovl)")
        check(object_of_row("umn:mail:0062:body") == "umn\\0062.uml", "row id -> object (umn)")
        check(object_of_row("fix:think059:1a4") == "yamamoto\\think\\think059.bin", "row id -> object (fix)")
        check(object_of_row("nope") is None, "unknown row id -> None")
        # executables: a boot segment always, an overlay segment only while loaded
        def elf(segs):
            ph = 0x34
            hdr = bytearray(b"\x7fELF" + bytes(0x34 - 4))
            struct.pack_into("<I", hdr, 0x1C, ph)
            struct.pack_into("<H", hdr, 0x2C, len(segs))
            body = bytearray(hdr + bytes(32 * len(segs)))
            for i, (va, data) in enumerate(segs):
                off = len(body)
                struct.pack_into("<8I", body, ph + 32 * i, 1, off, va, va, len(data), len(data), 7, 16)
                body += data
            return bytes(body)
        boot_old, boot_new = b"BOOTDATA" * 64 + b"Old words.", b"BOOTDATA" * 64 + b"New words."
        ov_old, ov_new = b"OVLCODE!" * 600 + b"Attack", b"OVLCODE!" * 600 + b"Attaque"[:6]
        m3 = bytearray(1 << 24)
        m3[0x2000:0x2000 + len(boot_old)] = boot_old
        m3[0xA00000:0xA00000 + len(ov_old)] = ov_old
        ch3 = Change(1, "SLUS-00000", "x.iso")
        ch3.elfs["slus_000.00"] = (elf([(0x2000, boot_old)]), elf([(0x2000, boot_new)]))
        ch3.elfs["ov01.ovl"] = (elf([(0xA00000, ov_old)]), elf([(0xA00000, ov_new)]))
        r3 = patch_ram(m3, ch3)
        check(m3[0x2000:0x2000 + len(boot_new)] == boot_new and m3[0xA00000:0xA00000 + len(ov_new)] == ov_new
              and sorted(r3["elfs"]) == ["ov01.ovl", "slus_000.00"], "boot and loaded overlay patched")
        m4 = bytearray(1 << 24)
        m4[0xA00000:0xA00000 + len(ov_old)] = b"OTHEROVL" * 600 + b"Attack"
        patch_ram(m4, ch3)
        check(m4[0xA00000 + len(ov_old) - 6:0xA00000 + len(ov_old)] == b"Attack", "overlay not loaded: left alone")
        # map number + name from RAM (maptbl layout {names, count})
        m5 = bytearray(1 << 23)
        struct.pack_into("<h", m5, MAP_ID_ADDR, 36)
        struct.pack_into("<Ii", m5, MAPTBL, 0x500000, 40)
        struct.pack_into("<I", m5, 0x500000 + 4 * 36, 0x500400)
        m5[0x500400:0x500409] = b"MC_VOK21\0"
        check(map_of(m5) == 36 and map_name(m5, 36) == "MC_VOK21", "map number and name")
        struct.pack_into("<h", m5, MAP_ID_ADDR, -1)
        check(map_of(m5) is None, "no map: None")
        check(known_buffer("yamamoto\\think\\think059.bin") == THINK_BUFFER, "think files: thinkBuf")
        # the start at a scene: resource list, maptbl, row -> load point, the title stub
        sc, mp = scene_txt("#scn\nreset\t0\n18\t\tloadmap\t\tMC_VOK01\t;map\n19\tloadmap -MC_VOK02\n"
                           "script\tST0010\n#end\nscript ST9999\n")
        check(sc == ["ST0010"] and mp == "MC_VOK01", "scene list: script and the map it enters")
        names_va, str_va = 0x500100, 0x500200
        e = elf([(MAPTBL, struct.pack("<IiIi", names_va, 2, 0, 0)), (names_va, struct.pack("<II", str_va, str_va + 16)),
                 (str_va, b"araikabe\0".ljust(16, b"\0") + b"MC_TST01\0")])
        check(elf_maps(bytes(e)) == {"araikabe": 0, "MC_TST01": 1}, "maptbl: name -> number")
        pts = {"scene\\st0210.evt": {"scene": 210, "txt": "scene\\cf0210.txt", "map": 36, "map_name": "MC_VOK21"}}
        check(map_of_row("evt:0|scene\\ST0210.evt|3|244", pts) == 36 and map_of_row("ovl:OV01.OVL:a4b2c0", pts) is None,
              "row -> load point map")
        stub = title_stub(SCENE_EV | 1010)
        check(len(stub) == 15 and stub[2] == 0x0C2805E8 and stub[6] == 0x3C041000 and stub[7] == 0x348403F2
              and stub[11:13] == (0x3C020124, 0x34425C58), "title stub: TitleGameInit, scene id, return Game")
        # choose(): before / inside
        os.environ.pop("PLAYTEST_STORE", None)
        st = Store(str(td / "disc.iso"))

        class FakeStore:
            def __init__(self, flags):
                self.flags = flags

            def resident(self, c, *a):
                return self.flags[c["file"]]
        items = [{"file": f"{i}", "disc": 1, "taken": f"t{i}"} for i in range(4)]
        c, w = choose(FakeStore({"0": False, "1": False, "2": True, "3": False}), items, lambda d: d == 1, "p", b"x", [])
        check(w == "before" and c["file"] == "1", "choose: the checkpoint right before the scene")
        c, w = choose(FakeStore({"0": True, "1": True, "2": True, "3": True}), items, lambda d: d == 1, "p", b"x", [])
        check(w == "inside" and c["file"] == "3", "choose: inside when every checkpoint has it")
        c, w = choose(FakeStore({}), items, lambda d: d == 2, "p", b"x", [])
        check(c is None and w == "none", "choose: no checkpoint for the disc")
        check(st.load() == [], "empty store")
    print("playtest selftest:", "OK" if not fails else f"{fails} FAILED")
    return 1 if fails else 0


self_test = selftest          # cli.py `self-test`


def load_points(iso: str) -> List[dict]:
    """Every scene ▶ In game can start at: {map, map_name, scene, file, list, lines, first, speakers}."""
    import txcatalog
    import txspeakers
    cat = txcatalog.build_catalog(iso)
    rows = cat["rows"] if isinstance(cat, dict) else cat
    ja_en = txspeakers.load()

    def speaker(ctx: str) -> str:                   # the page's spkName: 【シオン】 -> Shion
        n = re.sub(r"^【(.*)】$", r"\1", (ctx or "").strip())
        n = ja_en.get(txspeakers.norm(n), txspeakers.norm(n)) if n else ""
        return "" if re.search(r"[\[(_]|label", n) else n
    v = DiscView(iso)
    try:
        pts = scene_points(v)
    finally:
        v.close()
    out: Dict[str, dict] = {}
    for row in rows:
        rid = row.get("id", "")
        path = object_of_row(rid) if rid.startswith("evt:") else None
        pt = pts.get(path or "")
        if pt is None or row.get("hide") or row.get("lock"):
            continue
        p = out.get(path)
        if p is None:
            p = out[path] = {"map": pt["map"], "map_name": pt["map_name"], "scene": pt["scene"],
                             "file": rid.split("|")[1].replace("\\", "/"), "list": pt["txt"].replace("\\", "/"),
                             "rows": [], "speakers": []}
        p["rows"].append(row)
        spk = speaker(row.get("ctx") or "")
        if spk and spk.lower() not in (k.lower() for k in p["speakers"]):
            p["speakers"].append(spk)
    files_of: Dict[str, set] = {}
    for p in out.values():
        for x in p["rows"]:
            files_of.setdefault(x.get("src", ""), set()).add(p["file"])
    stock = {src for src, f in files_of.items() if len(f) >= 20}     # "Yes / No"… in every scene file
    res = []
    for p in out.values():
        rs = sorted([x for x in p.pop("rows") if x.get("src", "") not in stock] or [{"src": ""}],
                    key=lambda x: x.get("ord", 0))
        p["speakers"] = [k for k in p["speakers"] if any(speaker(x.get("ctx") or "").lower() == k.lower() for x in rs)]
        first = re.sub(r"/?\[[^\]]*\]|<[^>]*>", "", rs[0].get("src", "")).replace("\n", " ").strip()
        p.update(lines=len(rs), first=first[:70] + ("…" if len(first) > 70 else ""))
        res.append(p)
    return sorted([p for p in res if p["first"]], key=lambda p: (p["map"], p["file"]))


def load_points_md(points: List[dict]) -> str:
    out = [f"# Load points: where ▶ In game starts ({GAME})", "",
           "Generated by `python3 playtest.py points --iso USA.iso --out docs/LOAD-POINTS.md`.", "",
           "**▶ In game** on a scene line starts the game straight at that scene, in its map, "
           "with the scene from its first line (the game's own start path: the title is skipped, "
           "see [TRANSLATION-EDITOR](TRANSLATION-EDITOR.md#play-in-pcsx2)). A scene script is tied "
           "to its map by the scene list that names it (`scene/cfNNNN.txt` or `evNNNN.txt`: its "
           "`loadmap` and `script` lines). One scene = one load point: a line deep in a long scene "
           "is that many presses of ✕ in. Menus, item and U.M.N. text, overlay strings and scenes "
           "whose list enters no map have no load point; for them Play uses a checkpoint.", "",
           "The game starts the scene with a fresh New Game's story state, so a scene that waits for "
           "a story point, a talk or a place to walk to may not play by itself. Several scenes can "
           "share a map (one row each).", "",
           f"{len(points)} load points.", ""]
    out += ["Stock lines that 20 or more scene files carry (\"Yes / No\"…) are left out of the counts.", "",
            "| map | scene file | scene list | lines | who speaks | first line |",
            "|---:|---|---|---:|---|---|"]
    for p in points:
        spk = ", ".join(p["speakers"][:4]) + (" …" if len(p["speakers"]) > 4 else "")
        first = p["first"].replace("|", "\\|")
        out.append(f"| {p['map']} {p['map_name']} | `{p['file']}` | `{p['list']}` | {p['lines']} | {spk} | {first} |")
    out.append("")
    return "\n".join(out)


def add_commands(subparsers) -> None:
    """cli.py ``tx-play ...``: the same commands as ``python3 playtest.py ...``."""
    p = subparsers.add_parser("tx-play", help="translation editor: see a line in PCSX2 (checkpoints: list / import / "
                                              "checkpoint / record; play --built OUT [--row ID])")
    p.add_argument("rest", nargs=argparse.REMAINDER, help="list|import|checkpoint|record|play ... (see playtest.py)")
    p.set_defaults(fn=lambda a: main(a.rest))


# ===========================================================================
# CLI
# ===========================================================================

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("list", "import", "play", "record", "checkpoint", "points"):
        p = sub.add_parser(name)
        p.add_argument("--iso", required=True, help="the untouched USA disc image")
        if name == "points":
            p.add_argument("--out", help="write the Markdown list here (default: print it)")
        if name == "import":
            p.add_argument("--from", dest="src", help="PCSX2's sstates folder (found by default)")
        if name == "play":
            p.add_argument("--built", required=True, help="the patched image Build wrote (or the folder holding it under the retail name)")
            p.add_argument("--row", help="the line to test (row id from the editor)")
            p.add_argument("--checkpoint", help="a checkpoint file name instead of the automatic choice")
            p.add_argument("--pcsx2", help="PCSX2 executable")
            p.add_argument("--dry-run", action="store_true", help="choose and patch, start nothing, write nothing")
    sub.add_parser("selftest")
    a = ap.parse_args(argv)
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "points":
        md = load_points_md(load_points(a.iso))
        if a.out:
            Path(a.out).write_text(md + "\n", "utf-8")
            print(f"wrote {a.out}")
        else:
            print(md)
        return 0
    s = Session(a.iso)
    if a.cmd == "list":
        info = s.listing()
        print(f"store: {info['store']}\nPCSX2: {info['pcsx2'] or 'not found'}   states: {info['sstates']}   PINE: {info['pine']}")
        for c in info["checkpoints"]:
            print(f"  {c['file']:28} map {c.get('map') if c.get('map') is not None else '?'} {c.get('map_name') or ''}  "
              f"{c['taken']}  {c.get('pcsx2', '')}  {c.get('from', '')}  {c.get('label', '')}")
        return 0
    if a.cmd == "import":
        got = import_states(s.store, s.serials, s.sigs(), Path(a.src) if a.src else None)
        print(f"imported {len(got)} state(s) into {s.store.dir}")
        return 0
    if a.cmd == "checkpoint":
        print(checkpoint_now(s.store, s.serials, s.sigs()))
        return 0
    if a.cmd == "record":
        s.record_start()
        print("recording a checkpoint at each new map; Ctrl+C stops")
        try:
            while s.recorder.running():
                time.sleep(1)
        except KeyboardInterrupt:
            s.record_stop()
        print(f"saved {len(s.recorder.saved)} checkpoint(s){'; ' + s.recorder.error if s.recorder.error else ''}")
        return 0
    rep = s.play(a.built, a.row, a.checkpoint, a.pcsx2 if a.cmd == "play" else None, a.dry_run)
    print(json.dumps({k: v for k, v in rep.items()}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
