"""repack.py — write modified files back into an Episode I ISO.

The disc is unusually mod-friendly: plain ISO9660, all game data inside a
handful of contiguous bigfiles (chain 0 = XENOSAGA.00+.01+.02, chain 1 =
XENOSAGA.10-.13, chain 2 = XENOSAGA.20-.24 on the second layer, see
``chains.py``), every object addressed by a binary TOC whose grammar
``toc.py`` parses to the byte. So repacking never rebuilds the image — it
overwrites the object's bytes at their computed offsets and, when a stored
size changes, patches the TOC entry in place.

Constraint: an object cannot outgrow its allocation (the gap to the next
entry's sector, both TOC-relative) — **unless** ``grow=True``. The engine
reads objects by raw sector (``xglCdReadFile`` -> ``sceCdRead``, LBA = TOC
file LBA + entry sector), so an object may live anywhere on the image: a
grown object is appended after the last sector of the disc and its TOC
sector repointed there. The second layer's volume-space count is bumped
so the ISO9660 volume still covers every sector.

The sector written into the TOC is the console's, not the image's. On a
dual-layer disc the game's CD/DVD driver takes 16 off every sector number
at or past the first one of layer 1 (``iso9660.py`` has the trace), and
the appended sectors are layer 1. For chain 2 nothing changes: its TOC
file is on layer 1 too, both numbers carry the 16. For chains 0 and 1 the
TOC sector is the image sector plus 16, less the TOC file's. Until
2026-11-30 the 16 was missing: the game read a moved layer-0 object 16
sectors early and the scene never started (``SCE01001.evt``, seen on
PCSX2). ``console_read`` works the address out a second way, from the raw
volume descriptors, and every relocation is checked against it. The same
holds for a plain file moved by ``relocate_fs_file``. The idea of relocating
rather than rebuilding comes from poketony's XS1KOR workspace for the
Japanese disc (https://github.com/poketony/XS1KOR); the append strategy
here is this kit's own, chosen because every chain on the USA disc is
packed to the sector with no free gaps.

Usage (always work on a copy — patching is in-place):

    from repack import patch_iso
    patch_iso("copy.iso", {(0, "char\\\\pc\\\\kosmos.xtx"): new_payload_bytes})
    patch_iso("copy.iso", {(0, "scene\\\\ST0210.evt"): bigger}, grow=True)

Payloads are given *uncompressed*; entries the TOC marks compressed are
ARX-compressed automatically.
"""
from __future__ import annotations

import mmap
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import arx
from chains import CHAINS
from iso9660 import IsoImage
from toc import SECTOR, TocEntry, parse_toc

DVD9_SECTORS = 4_173_824          # 8,543,666,176 bytes, the single-sided DL ceiling


class RepackError(ValueError):
    pass


@dataclass
class PatchReport:
    chain: int
    path: str
    old_size: int
    new_size: int
    allocation: int
    compressed: bool
    relocated_lba: Optional[int] = None   # absolute sector, when grown


class ChainWriter:
    """Byte-addressed read/write view of one chain inside a writable ISO.

    Offsets are chain-relative (TOC file = offset 0). Inside the bigfiles
    they map through the ISO9660 extents; beyond them (relocated objects)
    through the engine's own rule, sector number = TOC file's + offset /
    2048, both in the console's count (``IsoImage.sector_of`` turns the
    result into a place in the image).
    """

    def __init__(self, mm: mmap.mmap, iso: IsoImage, chain: int):
        self.mm = mm
        self.names = CHAINS[chain]
        self.extents: List[Tuple[int, int]] = []  # (abs iso offset, size)
        for n in self.names:
            f = iso.files.get(n)
            if f is None:
                raise RepackError(f"{n} missing from ISO filesystem")
            self.extents.append((f.lba * SECTOR, f.size))
        self.total = sum(size for _, size in self.extents)
        self.toc_lba = iso.files[self.names[0]].lba
        self.toc_lsn = iso.lsn_of(self.toc_lba)     # as the console counts
        self._sector_of = iso.sector_of

    def _spans(self, offset: int, length: int) -> List[Tuple[int, int, int]]:
        """(abs_iso_offset, src_start, nbytes) spans covering the range,
        crossing bigfile boundaries as needed."""
        if offset < 0:
            raise RepackError(f"negative chain offset {offset}")
        if offset + length > self.total:
            start = (self._sector_of(self.toc_lsn + offset // SECTOR) * SECTOR
                     + offset % SECTOR)
            if start + length > len(self.mm):
                raise RepackError(
                    f"chain range {offset}+{length} outside the image")
            return [(start, 0, length)]
        spans, src = [], 0
        for base, size in self.extents:
            if offset >= size:
                offset -= size
                continue
            take = min(length - src, size - offset)
            spans.append((base + offset, src, take))
            src += take
            offset = 0
            if src == length:
                break
        return spans

    def read(self, offset: int, length: int) -> bytes:
        return b"".join(self.mm[a : a + n] for a, _, n in self._spans(offset, length))

    def write(self, offset: int, data: bytes) -> None:
        for abs_off, src, n in self._spans(offset, len(data)):
            self.mm[abs_off : abs_off + n] = data[src : src + n]


def _load_chain(mm, iso, chain):
    writer = ChainWriter(mm, iso, chain)
    toc_name = CHAINS[chain][0]
    entries = parse_toc(bytes(iso.read_file(toc_name)), toc_name)
    toc_base = iso.files[toc_name].lba * SECTOR  # TOC fields are patched here
    return writer, entries, toc_base


def _allocation(entry: TocEntry, entries: List[TocEntry], total: int) -> int:
    start = entry.byte_offset
    if start >= total:
        # already relocated past the chain: relocations of ALL chains are
        # appended there interleaved, so only its own sectors are known free
        return (entry.size + SECTOR - 1) // SECTOR * SECTOR
    following = [e.byte_offset for e in entries if e.byte_offset > start]
    end = min(following) if following else total
    return end - start


def read_entry(iso_path: str | Path, chain: int, path: str) -> bytes:
    """Read one object straight from the ISO, ARX-decompressed."""
    iso = IsoImage(iso_path)
    try:
        writer, entries, _ = _load_chain(iso.mm, iso, chain)
        entry = _find(entries, path)
        raw = writer.read(entry.byte_offset, entry.size)
        return arx.decompress(raw) if entry.compressed else raw
    finally:
        iso.close()


def _find(entries: List[TocEntry], path: str) -> TocEntry:
    want = path.lower()
    for e in entries:
        if e.path.lower() == want:
            return e
    raise RepackError(f"no TOC entry for {path!r}")


def _plan(iso: IsoImage, replacements) -> Tuple[Dict, int]:
    """Compress/validate every payload up front; return per-key blobs and the
    number of sectors that must be appended for the ones that don't fit."""
    plan = {}
    extra = 0
    loaded = {}
    for (chain, path), payload in replacements.items():
        if chain not in loaded:
            loaded[chain] = _load_chain(iso.mm, iso, chain)
        writer, entries, toc_base = loaded[chain]
        entry = _find(entries, path)
        alloc = _allocation(entry, entries, writer.total)
        blob = arx.compress(payload) if entry.compressed else payload
        if entry.compressed and arx.decompress(blob) != payload:
            raise RepackError(f"{path}: ARX self-check failed")
        if entry.compressed and len(payload) >= 1 << 24:
            raise RepackError(f"{path}: usize exceeds u24")
        fits = len(blob) <= alloc
        if not fits:
            extra += (len(blob) + SECTOR - 1) // SECTOR
        plan[(chain, path)] = (blob, len(payload), entry, alloc, fits, toc_base)
    return plan, extra


def patch_iso(iso_path: str | Path,
              replacements: Dict[Tuple[int, str], bytes],
              verbose: bool = True,
              grow: bool = False) -> List[PatchReport]:
    """Patch objects into ``iso_path`` **in place** (work on a copy!).

    ``replacements`` maps (chain, toc_path) -> uncompressed payload. Every
    write is verified by reading back and (for compressed entries) round-trip
    decompressing before the function returns.

    With ``grow=True`` an object larger than its allocation is appended to
    the end of the image (sector-aligned) and its TOC entry repointed;
    without it the same case raises ``RepackError`` and nothing is written.
    """
    iso = IsoImage(iso_path)
    reports: List[PatchReport] = []
    try:
        plan, extra_sectors = _plan(iso, replacements)
        too_big = [p for (c, p), v in plan.items() if not v[4]]
        if too_big and not grow:
            c, p = next(k for k, v in plan.items() if not v[4])
            blob, _, entry, alloc, _, _ = plan[(c, p)]
            raise RepackError(
                f"{p}: new size {len(blob)} exceeds allocation {alloc} "
                f"(old size {entry.size}); pass grow=True to relocate it")
        image_size = iso.image_size
        if image_size % SECTOR:
            raise RepackError("image size is not a multiple of 2048")
        if extra_sectors:
            with open(iso.path, "r+b") as fh:
                fh.truncate(image_size + extra_sectors * SECTOR)
            new_total = image_size // SECTOR + extra_sectors
            if new_total > DVD9_SECTORS and verbose:
                print(f"warning: image now {new_total} sectors, beyond the "
                      f"DVD-9 ceiling of {DVD9_SECTORS}; fine for emulators, "
                      f"not burnable")
        with open(iso.path, "r+b") as fh:
            mm = mmap.mmap(fh.fileno(), 0)
            writers = {c: ChainWriter(mm, iso, c) for c in {c for c, _ in plan}}
            append_sector = image_size // SECTOR
            for (chain, path), (blob, usize, entry, alloc, fits, toc_base) in plan.items():
                writer = writers[chain]
                if fits:
                    offset = entry.byte_offset
                    sector_field = None
                    relocated = None
                else:
                    relocated = append_sector
                    append_sector += (len(blob) + SECTOR - 1) // SECTOR
                    # the TOC holds the console's sector number, less the
                    # TOC file's: 16 more than the image's for an object
                    # of chain 0 or 1 that lands on layer 1
                    sector_field = iso.lsn_of(relocated) - writer.toc_lsn
                    if not 0 <= sector_field < 1 << 24:
                        raise RepackError(f"{path}: relocated sector exceeds u24")
                    offset = sector_field * SECTOR
                    if writer._spans(offset, len(blob)) != [(relocated * SECTOR, 0, len(blob))]:
                        raise RepackError(f"{path}: sector {relocated} is not where the "
                                          f"game would read TOC sector {sector_field}")
                writer.write(offset, blob)
                if fits and len(blob) < entry.size:  # clear the stale tail
                    writer.write(offset + len(blob), bytes(entry.size - len(blob)))

                f = toc_base + entry.fields_off
                if sector_field is not None:
                    mm[f:f + 3] = struct.pack("<I", sector_field)[:3]
                if entry.compressed:
                    mm[f + 3:f + 7] = struct.pack("<I", len(blob))
                    mm[f + 7:f + 10] = struct.pack("<I", usize)[:3]
                elif len(blob) != entry.size:
                    mm[f + 3:f + 7] = struct.pack("<I", len(blob))

                if writer.read(offset, len(blob)) != blob:
                    raise RepackError(f"{path}: read-back mismatch")
                reports.append(PatchReport(chain, path, entry.size, len(blob),
                                           alloc, entry.compressed, relocated))
                if verbose:
                    where = f" -> relocated to sector {relocated}" if relocated is not None else ""
                    print(f"patched chain{chain} {path}: "
                          f"{entry.size} -> {len(blob)} bytes "
                          f"(allocation {alloc}){where}")
            if extra_sectors:
                _bump_volume(mm, iso, extra_sectors)
            mm.flush()
            mm.close()
    finally:
        iso.close()
    for r in reports:                 # a moved object must be where the console looks
        if r.relocated_lba is not None:
            blob = plan[(r.chain, r.path)][0]
            if console_read(iso_path, r.chain, r.path) != blob:
                raise RepackError(
                    f"{r.path}: moved to sector {r.relocated_lba}, but the console's own "
                    f"sector arithmetic does not find it there; do not use this image")
    return reports


def fs_allocation(iso: IsoImage, name: str) -> int:
    """Bytes available to an ISO9660 file before the next extent starts."""
    f = iso.files[name]
    later = [g.lba for g in iso.files.values()
             if g.layer == f.layer and g.lba > f.lba]
    end = min(later) * SECTOR if later else iso.volume_end
    return end - f.lba * SECTOR


def patch_fs_file(iso_path: str | Path, name: str, data: bytes,
                  verbose: bool = True) -> None:
    """Replace a plain ISO9660 file (the boot ELF, an ``.OVL`` overlay, an
    IOP module) **in place**. The new content must fit before the next
    extent; the directory record's length is updated so the console's
    filesystem reads the new size. Work on a copy."""
    iso = IsoImage(iso_path)
    try:
        f = iso.files[name]
        alloc = fs_allocation(iso, name)
        if len(data) > alloc:
            raise RepackError(f"{name}: new size {len(data)} exceeds the "
                              f"{alloc} bytes before the next file")
        with open(iso.path, "r+b") as fh:
            mm = mmap.mmap(fh.fileno(), 0)
            start = f.lba * SECTOR
            mm[start:start + len(data)] = data
            if len(data) < f.size:          # clear the stale tail
                mm[start + len(data):start + f.size] = bytes(f.size - len(data))
            r = f.record_off
            mm[r + 10:r + 14] = struct.pack("<I", len(data))
            mm[r + 14:r + 18] = struct.pack(">I", len(data))
            if bytes(mm[start:start + len(data)]) != data:
                raise RepackError(f"{name}: read-back mismatch")
            mm.flush()
            mm.close()
        if verbose:
            print(f"patched {name}: {f.size} -> {len(data)} bytes (allocation {alloc})")
    finally:
        iso.close()


def relocate_fs_file(iso_path: str | Path, name: str, data: bytes,
                     verbose: bool = True) -> int:
    """Append a plain ISO9660 file's new content after the last sector of the
    image and repoint its directory record there (extent + length). The
    console's filesystem follows the record, so the place does not matter;
    the volume-space count is bumped as for grown TOC objects. The record
    holds the console's sector number: on a dual-layer image that is the
    image sector plus 16 for a layer-0 file moved to the end (see the
    module text). Returns the new image sector. Work on a copy."""
    iso = IsoImage(iso_path)
    try:
        f = iso.files[name]
        image_size = iso.image_size
        if image_size % SECTOR:
            raise RepackError("image size is not a multiple of 2048")
        sectors = (len(data) + SECTOR - 1) // SECTOR
        new_lba = image_size // SECTOR
        if new_lba + sectors > DVD9_SECTORS and verbose:
            print(f"warning: image now {new_lba + sectors} sectors, beyond the "
                  f"DVD-9 ceiling of {DVD9_SECTORS}; fine for emulators, not burnable")
        with open(iso.path, "r+b") as fh:
            fh.truncate(image_size + sectors * SECTOR)
            mm = mmap.mmap(fh.fileno(), 0)
            start = new_lba * SECTOR
            mm[start:start + len(data)] = data
            r = f.record_off
            rec_lba = new_lba - iso.layer2_base if f.layer else iso.lsn_of(new_lba)
            mm[r + 2:r + 6] = struct.pack("<I", rec_lba)
            mm[r + 6:r + 10] = struct.pack(">I", rec_lba)
            mm[r + 10:r + 14] = struct.pack("<I", len(data))
            mm[r + 14:r + 18] = struct.pack(">I", len(data))
            _bump_volume(mm, iso, sectors)
            if bytes(mm[start:start + len(data)]) != data:
                raise RepackError(f"{name}: read-back mismatch")
            mm.flush()
            mm.close()
        if console_read_file(iso_path, name) != data:
            raise RepackError(f"{name}: moved to sector {new_lba}, but the console's own "
                              f"sector arithmetic does not find it there; do not use this image")
        if verbose:
            print(f"patched {name}: {f.size} -> {len(data)} bytes, relocated to sector {new_lba}")
        return new_lba
    finally:
        iso.close()


def _bump_volume(mm: mmap.mmap, iso: IsoImage, sectors: int) -> None:
    """Grow the volume-space count of the volume that ends the image."""
    pvd_sector = iso.layer2_pvd_sector if iso.layer2_pvd_sector is not None else 16
    base = pvd_sector * SECTOR
    old = struct.unpack_from("<I", mm, base + 80)[0]
    new = old + sectors
    mm[base + 80:base + 84] = struct.pack("<I", new)
    mm[base + 84:base + 88] = struct.pack(">I", new)


# -- the console's view ---------------------------------------------------------
#
# The same addresses worked out a second way: from the raw volume descriptors
# and directory records, with none of the readers above, following what the
# game and its CD/DVD driver do (names from SLUS_204.69 and from the strings
# of CDVDMAN in IOP\IOPRP24D.IMG):
#
#   xglCdArcInit      sceCdLayerSearchFile for XENOSAGA.00, .10 on layer 0
#                     and, on a dual-layer disc, XENOSAGA.20 on layer 1
#   CDVDMAN           a layer-1 record's sector + the first sector number of
#                     layer 1 ("Layer1_LSN": layer 0's volume-space count)
#   xglCdGetFilePos   that LBN + the TOC entry's sector, straight to sceCdRead
#   CDVDMAN           "sceCdLsnDualChg" (.text 0x2A28): 16 off a sector number
#                     at or past Layer1_LSN
#
# patch_iso and relocate_fs_file refuse an image whose moved object is not
# found this way, and the self-tests compare both views.

_L1_SKEW = 16


def _console_sector(l1: Optional[int], lsn: int) -> int:
    return lsn - _L1_SKEW if l1 is not None and lsn >= l1 else lsn


def _console_lookup(fh, path: str, layer: int) -> Tuple[Optional[int], int, int]:
    """(Layer1_LSN or None, sector number of the file, its size) as
    sceCdLayerSearchFile would return them."""
    def raw(sector: int, n: int = SECTOR) -> bytes:
        fh.seek(sector * SECTOR)
        return fh.read(n)

    pvd = raw(16)
    if pvd[1:6] != b"CD001":
        raise RepackError("no ISO9660 volume at sector 16")
    l1: Optional[int] = struct.unpack_from("<I", pvd, 80)[0]
    pvd1 = raw(l1)
    if len(pvd1) != SECTOR or pvd1[1:6] != b"CD001":
        l1, pvd1 = None, b""
    if layer and l1 is None:
        raise RepackError(f"{path}: this image has no second layer")
    vol = pvd1 if layer else pvd
    add = l1 if layer else 0
    lsn = struct.unpack_from("<I", vol, 158)[0] + add
    size = struct.unpack_from("<I", vol, 166)[0] or SECTOR
    for part in path.upper().split("\\"):
        d = raw(_console_sector(l1, lsn), size)
        i, found = 0, None
        while i < len(d):
            rl = d[i]
            if rl == 0:
                i = (i // SECTOR + 1) * SECTOR
                continue
            nl = d[i + 32]
            name = d[i + 33:i + 33 + nl]
            if name not in (b"\0", b"\1") and \
                    name.decode("ascii", "replace").split(";")[0].upper() == part:
                found = (struct.unpack_from("<I", d, i + 2)[0] + add,
                         struct.unpack_from("<I", d, i + 10)[0])
                break
            i += rl
        if found is None:
            raise RepackError(f"{path}: not in the layer-{layer} volume")
        lsn, size = found
    return l1, lsn, size


def console_read_file(iso_path: str | Path, name: str, layer: int = 0) -> bytes:
    """A plain file's bytes from where the console would read them."""
    with open(iso_path, "rb") as fh:
        l1, lsn, size = _console_lookup(fh, name, layer)
        fh.seek(_console_sector(l1, lsn) * SECTOR)
        return fh.read(size)


def console_read(iso_path: str | Path, chain: int, path: str) -> bytes:
    """One TOC object's stored bytes (still ARX-packed when the TOC says so)
    from where the console would read them."""
    toc_name = CHAINS[chain][0]
    with open(iso_path, "rb") as fh:
        l1, toc_lsn, toc_size = _console_lookup(fh, toc_name, 1 if chain == 2 else 0)
        fh.seek(_console_sector(l1, toc_lsn) * SECTOR)
        entry = _find(parse_toc(fh.read(toc_size), toc_name), path)
        fh.seek(_console_sector(l1, toc_lsn + entry.sector) * SECTOR)
        return fh.read(entry.size)


# -- selftest ---------------------------------------------------------------------

def _dir_record(name: bytes, lba: int, size: int, is_dir: bool = False) -> bytes:
    rl = 33 + len(name) + (1 - len(name) % 2)
    rec = bytearray(rl)
    rec[0] = rl
    struct.pack_into("<I", rec, 2, lba)
    struct.pack_into(">I", rec, 6, lba)
    struct.pack_into("<I", rec, 10, size)
    struct.pack_into(">I", rec, 14, size)
    rec[25] = 2 if is_dir else 0
    rec[32] = len(name)
    rec[33:33 + len(name)] = name
    return bytes(rec)


def _test_image(path: Path, dual: bool = True) -> Dict[Tuple[int, str], bytes]:
    """Write a hand-made image with the layout of the disc in small: a
    layer-0 volume with OV01.OVL and chains 0 and 1, and (``dual``) a layer-1
    volume with chain 2 whose PVD sits at layer 0's volume-space count and
    whose records count from 16 sectors before it. Every chain is packed to
    the sector. -> {(chain, object): bytes}."""
    from toc import FILLER
    l1 = 48                                   # first sector number of layer 1
    img = bytearray((60 if dual else 32) * SECTOR)
    objects: Dict[Tuple[int, str], bytes] = {}

    def put(sector: int, data: bytes) -> None:
        img[sector * SECTOR:sector * SECTOR + len(data)] = data

    def volume(pvd_sector: int, base: int, count: int, files: List[Tuple[str, int, int]]) -> None:
        pvd = bytearray(SECTOR)
        pvd[0:7] = b"\x01CD001\x01"
        struct.pack_into("<I", pvd, 80, count)
        struct.pack_into(">I", pvd, 84, count)
        pvd[156:190] = _dir_record(b"\0", 18, SECTOR, True)
        put(pvd_sector, pvd)
        root = _dir_record(b"\0", 18, SECTOR, True) + _dir_record(b"\1", 18, SECTOR, True)
        for name, lba, size in files:
            root += _dir_record(name.encode("ascii") + b";1", lba, size)
        put(base + 18, root)

    def chain(c: int, base: int, first: int, parts: List[int]) -> List[Tuple[str, int, int]]:
        """bigfiles of chain ``c`` from record sector ``first`` (image sector
        ``base + first``); one object per data sector."""
        toc = bytearray([1])
        n_obj = sum(parts) - 1
        for k in range(n_obj):
            name = f"{'abcdefgh'[k]}.evt"
            data = bytes([0x41 + c * 16 + k]) * (1900 + 37 * k)
            objects[(c, name)] = data
            put(base + first + 1 + k, data)
            toc += bytes([len(name) + 1]) + name.encode("ascii") \
                + struct.pack("<I", 1 + k)[:3] + struct.pack("<I", len(data))
        while len(toc) < SECTOR:
            toc.append(FILLER[len(toc) % len(FILLER)])
        put(base + first, toc)
        files, at = [], first
        for name, n in zip(CHAINS[c], parts):
            files.append((name, at, n * SECTOR))
            at += n
        return files

    ovl = bytes(range(256)) * 5
    put(19, ovl)
    files0 = [("OV01.OVL", 19, len(ovl))] + chain(0, 0, 20, [1, 2, 1]) + chain(1, 0, 24, [1, 2, 1, 1])
    volume(16, 0, l1 if dual else len(img) // SECTOR, files0)
    if dual:
        volume(l1, l1 - _L1_SKEW, 28, chain(2, l1 - _L1_SKEW, 20, [1, 2, 1, 1, 1]))
    path.write_bytes(img)
    return objects


def selftest() -> int:
    """No disc needed: grown objects and a grown file on hand-made images,
    read back by the kit and by the console's arithmetic."""
    import tempfile
    bad: List[str] = []

    def expect(cond, what: str) -> None:
        print(("ok    " if cond else "FAIL  ") + what)
        if not cond:
            bad.append(what)

    def field(img: Path, c: int, name: str) -> int:
        iso = IsoImage(img)
        try:
            _, entries, _ = _load_chain(iso.mm, iso, c)
            return _find(entries, name).sector
        finally:
            iso.close()

    with tempfile.TemporaryDirectory() as tmp:
        img = Path(tmp) / "dual.iso"
        objects = _test_image(img)
        iso = IsoImage(img)
        toc = {c: iso.files[CHAINS[c][0]].lba for c in CHAINS}
        expect(iso.layer1_lsn == 48 and iso.files["XENOSAGA.20"].layer == 1
               and (iso.lsn_of(47), iso.lsn_of(48), iso.sector_of(47), iso.sector_of(64)) == (47, 64, 47, 48),
               "two volumes found; from layer 1 on the console's sector count is the image's plus 16")
        iso.close()
        expect(all(read_entry(img, c, n) == d == console_read(img, c, n) for (c, n), d in objects.items()),
               f"untouched image: the kit and the console's arithmetic read the same {len(objects)} objects")

        new = {(0, "a.evt"): b"\xA0" * 3000, (1, "b.evt"): b"\xB1" * 5000, (2, "c.evt"): b"\xC2" * 4100}
        try:
            patch_iso(img, {(1, "b.evt"): new[(1, "b.evt")]}, verbose=False)
            expect(False, "without grow an object over its room is refused")
        except RepackError:
            expect(img.stat().st_size == 60 * SECTOR, "without grow an object over its room is refused")
        reports = {(r.chain, r.path): r for r in patch_iso(img, new, verbose=False, grow=True)}
        moved = {k: r.relocated_lba for k, r in reports.items()}
        expect(sorted(moved.values()) == [60, 62, 65] and img.stat().st_size == 68 * SECTOR,
               f"three grown objects appended after the last sector: {moved}")
        got = {k: field(img, k[0], k[1]) for k in new}
        expect(got[(0, "a.evt")] == moved[(0, "a.evt")] + 16 - toc[0]
               and got[(1, "b.evt")] == moved[(1, "b.evt")] + 16 - toc[1],
               "chains 0 and 1 (TOC on layer 0): TOC sector = image sector + 16 - TOC file's sector")
        expect(got[(2, "c.evt")] == moved[(2, "c.evt")] - toc[2],
               "chain 2 (TOC on layer 1): TOC sector = image sector - TOC file's sector")
        objects.update(new)
        expect(all(read_entry(img, c, n) == d == console_read(img, c, n) for (c, n), d in objects.items()),
               "moved and untouched objects read back, by the kit and by the console's arithmetic")
        iso = IsoImage(img)
        expect(iso.volume_sectors == 48 and iso.layer2_volume_sectors == 28 + 8,
               "layer 0's volume count is untouched, layer 1's covers the new sectors")
        iso.close()

        # the rule before 2026-11-30: the image's own sector in the TOC
        old = Path(tmp) / "old-rule.iso"
        old.write_bytes(img.read_bytes())
        iso = IsoImage(old)
        _, entries, toc_base = _load_chain(iso.mm, iso, 1)
        e = _find(entries, "b.evt")
        iso.close()
        with open(old, "r+b") as fh:
            fh.seek(toc_base + e.fields_off)
            fh.write(struct.pack("<I", moved[(1, "b.evt")] - toc[1])[:3])
            fh.seek((moved[(1, "b.evt")] - 16) * SECTOR)
            early = fh.read(5000)
        expect(console_read(old, 1, "b.evt") == early != new[(1, "b.evt")],
               "a TOC sector without the 16 makes the console read 16 sectors early (the old rule)")

        # an object that already lives past its chain: shrink in place, grow again
        patch_iso(img, {(1, "b.evt"): b"\xB2" * 4000}, verbose=False, grow=True)
        expect(field(img, 1, "b.evt") == got[(1, "b.evt")]
               and console_read(img, 1, "b.evt") == b"\xB2" * 4000 == read_entry(img, 1, "b.evt"),
               "a moved object that shrinks stays where it was moved")
        r = patch_iso(img, {(1, "b.evt"): b"\xB3" * 9000}, verbose=False, grow=True)[0]
        expect(r.relocated_lba == 68 and console_read(img, 1, "b.evt") == b"\xB3" * 9000,
               "a moved object that grows again is appended again")

        # a plain file of the layer-0 volume moved to the end
        data = bytes(reversed(range(256))) * 12
        lba = relocate_fs_file(img, "OV01.OVL", data, verbose=False)
        iso = IsoImage(img)
        f = iso.files["OV01.OVL"]
        rec = struct.unpack_from("<I", iso.mm, f.record_off + 2)[0]
        expect(f.lba == lba and rec == lba + 16 and bytes(iso.read_file("OV01.OVL")) == data
               and console_read_file(img, "OV01.OVL") == data,
               "a grown layer-0 file: its record holds the image sector + 16, both views read it")
        expect(bytes(iso.read_file("XENOSAGA.20")) == console_read_file(img, "XENOSAGA.20", 1),
               "a layer-1 file reads the same in both views")
        iso.close()

        single = Path(tmp) / "single.iso"
        objects = _test_image(single, dual=False)
        r = patch_iso(single, {(1, "c.evt"): b"\xD3" * 2500}, verbose=False, grow=True)[0]
        iso = IsoImage(single)
        expect(iso.layer1_lsn is None and iso.lsn_of(r.relocated_lba) == r.relocated_lba, "single layer: one count")
        iso.close()
        expect(field(single, 1, "c.evt") == r.relocated_lba - 24
               and console_read(single, 1, "c.evt") == b"\xD3" * 2500 == read_entry(single, 1, "c.evt"),
               "single layer: TOC sector = image sector - TOC file's sector, both views read it")
    if bad:
        print(f"self-test FAILED ({len(bad)})")
        return 1
    print("self-test passed")
    return 0


if __name__ == "__main__":
    import sys
    if sys.argv[1:] in (["selftest"], ["--self-test"]):
        raise SystemExit(selftest())
    raise SystemExit("usage: python3 repack.py selftest")
