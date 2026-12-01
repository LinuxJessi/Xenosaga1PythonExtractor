"""iso9660.py — Minimal pure-Python ISO9660 reader.

Episode I's disc is plain ISO9660 (no UDF complications), so unlike the
Episode III kit there is **no 7-Zip dependency** — the standard library is
enough. Only what the extractor needs is implemented: the primary volume
descriptor, a recursive directory walk, and extent reads via mmap.

The image is a dual-layer DVD-9 (8.47 GB). Layer 0's ISO9660 volume
describes the first ~4.25 GB; layer 1 carries a **second** volume (its own
PVD at the sector where layer 0's volume-space count ends) holding
``XENOSAGA.20``-``.24``, the third bigfile chain (chain 2 in ``chains.py``:
the second half of the cutscenes, voices and movies). Both volumes are
walked here; layer-1 files get absolute LBAs so reads need no special
casing. ``carve.py`` predates this and still scans layer 1 raw; both views
agree on the bytes.

Sector numbers on a dual-layer disc. An ``IsoFile.lba`` is a sector of the
image file. The console counts differently from layer 1 on: its CD/DVD
driver (``CDVDMAN`` in ``IOP\IOPRP24D.IMG``, the routine that logs
``sceCdLsnDualChg``, module .text 0x2A28) takes 16 off every sector number
at or past the first one of layer 1 before it asks the drive, and its
file system counts a layer-1 record from that first number (the layer-0
volume-space count, where layer 1's PVD sits). So a layer-1 volume keeps
its own sector 16 for its PVD while its first 16 sectors fall on the end
of layer 0. ``lsn_of`` / ``sector_of`` convert between the two counts;
anything that writes a sector number the game will read (a TOC entry, a
directory record) must use the console's count. Inside one layer the two
agree, which is why only an object moved from a layer-0 chain into layer 1
ever showed the difference (docs/FORMATS.md, "TOC: three chains").
"""
from __future__ import annotations

import mmap
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, Optional

SECTOR = 2048
LAYER1_SKEW = 16    # what CDVDMAN takes off a sector number at or past layer 1's first

# PS2 boot executables are named <region>_<num>.<num>: SLUS_204.69 (USA),
# SLPS_251.60 (JP), SLES_*, SCPS_*, etc.
BOOT_RE = re.compile(r"^S[A-Z]{3}_\d{3}\.\d{2}$")


@dataclass(frozen=True)
class IsoFile:
    path: str       # backslash-joined, e.g. "IOP\\PADMAN.IRX"
    lba: int
    size: int
    is_dir: bool
    layer: int = 0  # 0 = first volume, 1 = second (dual-layer) volume
    record_off: int = 0  # byte offset of the directory record in the image


class IsoImage:
    def __init__(self, iso_path: str | Path):
        self.path = Path(iso_path)
        self._fh = open(self.path, "rb")
        self.mm = mmap.mmap(self._fh.fileno(), 0, access=mmap.ACCESS_READ)
        pvd = self.mm[16 * SECTOR : 17 * SECTOR]
        if pvd[1:6] != b"CD001":
            raise ValueError(f"{iso_path}: no ISO9660 PVD at sector 16")
        self.volume_sectors = struct.unpack_from("<I", pvd, 80)[0]
        root_lba = struct.unpack_from("<I", pvd, 158)[0]
        root_len = struct.unpack_from("<I", pvd, 166)[0]
        self.files: Dict[str, IsoFile] = {}
        # second volume (DVD-9 layer 1): PVD sits at layer 0's volume end,
        # its LBAs are relative to 16 sectors before that PVD. Found before
        # the first walk: a layer-0 record may point into layer 1 (a file
        # moved to the end of the image), in the console's count
        self.layer2_base: Optional[int] = None
        self.layer2_pvd_sector: Optional[int] = None
        l2 = self.volume_sectors
        dual = (l2 + 1) * SECTOR <= len(self.mm) and self.mm[l2 * SECTOR + 1:l2 * SECTOR + 6] == b"CD001"
        if dual:
            self.layer2_base = l2 - LAYER1_SKEW
            self.layer2_pvd_sector = l2
        for f in self._walk(root_lba, root_len, ""):
            self.files[f.path] = f
        if dual:
            pvd2 = self.mm[l2 * SECTOR:(l2 + 1) * SECTOR]
            base = self.layer2_base
            self.layer2_volume_sectors = struct.unpack_from("<I", pvd2, 80)[0]
            r_lba = struct.unpack_from("<I", pvd2, 158)[0]
            r_len = struct.unpack_from("<I", pvd2, 166)[0]
            if r_len == 0:
                # Xenosaga I Reloaded (SLPS_290.05) masters its layer-1 root
                # record (and the root's own "." record) with data length 0;
                # the firmware's sceCdLayerSearchFile copes, and all records
                # (".", "..", XENOSAGA.20-.24) fit in one sector.
                r_len = SECTOR
            for f in self._walk(base + r_lba, r_len, "", base=base, layer=1):
                self.files.setdefault(f.path, f)

    # -- filesystem ---------------------------------------------------------

    def _walk(self, lba: int, length: int, prefix: str,
              base: int = 0, layer: int = 0) -> Iterator[IsoFile]:
        d = self.mm[lba * SECTOR : lba * SECTOR + length]
        i = 0
        while i < len(d):
            rl = d[i]
            if rl == 0:  # records never span sectors; skip to next
                i = (i // SECTOR + 1) * SECTOR
                continue
            nl = d[i + 32]
            if nl == 1 and d[i + 33] in (0, 1):  # "." / ".."
                i += rl
                continue
            elba = struct.unpack_from("<I", d, i + 2)[0]
            # image sector: a layer-1 record counts from its volume's start,
            # a layer-0 record is in the console's count
            elba = elba + base if layer else self.sector_of(elba)
            elen = struct.unpack_from("<I", d, i + 10)[0]
            is_dir = bool(d[i + 25] & 2)
            name = d[i + 33 : i + 33 + nl].decode("ascii", "replace").split(";")[0]
            f = IsoFile(prefix + name, elba, elen, is_dir, layer, lba * SECTOR + i)
            yield f
            if is_dir:
                yield from self._walk(elba, elen, prefix + name + "\\", base, layer)
            i += rl

    # -- sector numbers -------------------------------------------------------

    @property
    def layer1_lsn(self) -> Optional[int]:
        """First sector number of layer 1 as the console counts (None on a
        single-layer image): the layer-0 volume-space count."""
        return self.layer2_pvd_sector

    def sector_of(self, lsn: int) -> int:
        """Image sector the console reads when the game asks for ``lsn``."""
        l1 = self.layer2_pvd_sector
        return lsn - LAYER1_SKEW if l1 is not None and lsn >= l1 else lsn

    def lsn_of(self, sector: int) -> int:
        """Sector number the game must ask for to get image sector ``sector``."""
        l1 = self.layer2_pvd_sector
        return sector + LAYER1_SKEW if l1 is not None and sector >= l1 else sector

    # -- reads --------------------------------------------------------------

    def read_file(self, name: str, offset: int = 0, length: int | None = None) -> bytes:
        f = self.files[name]
        length = f.size - offset if length is None else min(length, f.size - offset)
        start = f.lba * SECTOR + offset
        return self.mm[start : start + length]

    def boot_elf_name(self) -> Optional[str]:
        """Name of the boot executable (e.g. "SLUS_204.69", "SLPS_251.60").

        Read from SYSTEM.CNF's BOOT2 line (``BOOT2 = cdrom0:\\SLUS_204.69;1``),
        falling back to the first root file matching the serial pattern.
        """
        if "SYSTEM.CNF" in self.files:
            cnf = self.read_file("SYSTEM.CNF").decode("ascii", "replace")
            m = re.search(r"BOOT2\s*=\s*cdrom0?:\\?([^;\r\n]+)", cnf)
            if m:
                name = m.group(1).strip().split("\\")[-1]
                if name in self.files:
                    return name
        for name, f in self.files.items():
            if not f.is_dir and BOOT_RE.match(name):
                return name
        return None

    @property
    def volume_end(self) -> int:
        """Byte offset where the ISO9660 volume claims to end (start of layer-1 data)."""
        return self.volume_sectors * SECTOR

    @property
    def image_size(self) -> int:
        return len(self.mm)

    def close(self) -> None:
        self.mm.close()
        self._fh.close()
