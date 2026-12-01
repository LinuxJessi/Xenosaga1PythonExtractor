#!/usr/bin/env python3
"""dialogue.py — Episode I's on-screen dialogue as transcripts, in script order.

``evt-export`` dumps every string literal of every scene container for
*editing*: 44,605 of them, in constant-pool order (alphabetical), most of
them debug prints and identifiers. This module is for *reading*: only what a
script draws, in the order the script's code runs it, with speakers, choices,
the flags it tests, the scenes it jumps to and the voice streams it starts.

Where the lines are (docs/JAVA.md, docs/DIALOGUE.md):

* **Field maps** (``scene\\ST####.evt``, 386 containers) keep each message as
  a ``String[]`` field built in the constructor::

      String[] allen_0 = { "/[label(Allen)]", "Chief, which program ...", "/[waitkey(64)]/[close()]" };

  and show it with ``win.print(this.allen_0, 0)``. The transcript puts the
  message where a method loads the field, so ``Talk_npc1`` reads top to
  bottom the way its code does.
* **Cutscenes** (``scene\\SCE#####.evt``, 181 containers) pass the text to a
  script method (``MSG``, ``msg_print``, ``MSGW`` ...) that ends in
  ``Window.print``; the speaker is the object whose face is passed
  (``this.allen.face``) or the name argument. Which methods draw which
  argument is worked out from the bytecode (``txfam_evt.drawn_params``).
* **Choices** are ``Menu.addQuery`` (the question) and ``Menu.addItem`` (one
  option per line).

What "in order" means here, exactly:

* *Inside a method* lines are in bytecode order. Branches are not flattened
  and not evaluated: a ``---`` rule marks every place a conditional branch or
  a ``switch`` case lands, and the flags a method tests or sets
  (``Runtime.getFlags`` / ``setFlags``) are printed where the code has them.
  The transcript does not say which branch a given save file takes.
* *Inside a container* methods come in class-file order (the compiler's:
  source order), constructors left out.
* *Across the game* scenes are listed by a walk of the scripts' own jump
  graph: ``Runtime.jumpEvent(n)`` starts ``scene\\ev<n>.txt`` and
  ``Runtime.jumpCF(n, entry)`` starts ``scene\\cf<n>.txt``; each planner file
  names the container it runs (``script SCE01001``). The walk starts at the
  lowest-numbered event planner that nothing jumps to and follows jumps in
  code order, depth first, listing each scene the first time it is reached;
  scenes no jump reaches come last, by planner number. That is a reading
  order the data supports, not a recording of a playthrough: optional
  conversations sit wherever the walk first meets their map.

Voiced cutscenes carry their lines as text too: the script starts a sound
stream (``Sound.streamPlay(id)``, usually through the scene's
``SoundstreamPlay`` helper) and then prints the line. The transcript shows
the id as ``<stream N>`` on the line that follows it. The ids are the
scripts' own numbers; this module does not map them to audio files.

Usage::

    python dialogue.py --iso GAME.iso --out DIR [--only ST0210]
    python dialogue.py --self-test [--iso GAME.iso]

Output (``DIR``)::

    scripts/<container>.txt   transcript per scene container
    order.txt                 the scene list in reading order, with its jumps
    dialogue.csv              every line: order, scene, container, class, method,
                              pc, kind, speaker, text, stream, key (evt-export's
                              @row.pool), hidden (why the editor hides it, if so)
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import struct
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import evttext as et                                               # noqa: E402
import txcodec as tc                                               # noqa: E402
import txfam_evt as fe                                             # noqa: E402
from iso9660 import IsoImage                                       # noqa: E402

_SARR = "[Ljava/lang/String;"
_TAG_RE = re.compile(r"/\[[^\]]*\]")
_PLANNER_RE = re.compile(r"(cf|ev)(\d{4})\.txt$")
_SCRIPT_LINE_RE = re.compile(rb"^[ \t]*script[ \t]+([A-Za-z0-9_]+)", re.M)
_LOAD_RE = re.compile(rb"^[ \t]*\d+[ \t]+(loadmap|loadmovie)[ \t]+([A-Za-z0-9_]+)", re.M)

# conditional branches (if*, ifnull/ifnonnull), goto, jsr
_BRANCH2 = set(range(0x99, 0xA9)) | {0xC6, 0xC7}
_BRANCH4 = {0xC8, 0xC9}


class DialogueError(ValueError):
    pass


# --- class files ---------------------------------------------------------------------

def class_methods(cls: bytes):
    """-> (pool entries, [(name, descriptor, static, code bytes)]) of one class
    file, in class-file order. Methods without code (native, abstract) carry b""."""
    entries, p = et.parse_pool(cls)

    def u16(o):
        return struct.unpack_from(">H", cls, o)[0]

    def u32(o):
        return struct.unpack_from(">I", cls, o)[0]

    def skip_attrs(q: int, want_code: bool = False):
        code = b""
        n = u16(q)
        q += 2
        for _ in range(n):
            alen = u32(q + 2)
            if want_code and fe._utf(entries, u16(q)) == "Code":
                clen = u32(q + 6 + 4)
                code = cls[q + 14:q + 14 + clen]
            q += 6 + alen
        return q, code

    p += 6
    p += 2 + 2 * u16(p)
    n = u16(p)
    p += 2
    for _ in range(n):
        p, _ = skip_attrs(p + 6)
    n = u16(p)
    p += 2
    out = []
    for _ in range(n):
        acc, ni, di = u16(p), u16(p + 2), u16(p + 4)
        p, code = skip_attrs(p + 6, True)
        out.append((fe._utf(entries, ni), fe._utf(entries, di), bool(acc & 8), code))
    return entries, out


@dataclass
class Ev:
    pc: int
    kind: str                  # ldc show local jump stream movie flag branch case call
    a: object = None
    b: object = None


def walk_code(entries, code: bytes, cname: str = "") -> Tuple[List[Ev], List[Tuple[Tuple[str, str], List[List[int]]]]]:
    """One method's bytecode -> (events in pc order, String[] fields it builds).

    Events: ``ldc`` (pool index of a string), ``show`` ((owner class, field) of
    a String[] field loaded), ``local`` (a String[] built and kept in a local:
    its pages), ``jump`` ("event"/"cf", ints), ``stream`` (ints), ``movie``
    (method, ints), ``flag`` ("get"/"set", ints), ``branch`` (a place a
    conditional branch or goto lands), ``case`` (a switch case lands; its
    values). A built field is ((class, field), pages) with each page the pool
    indexes of its strings."""
    evs: List[Ev] = []
    built = []
    targets: Dict[int, Optional[List[int]]] = {}
    ints: List[int] = []
    pend: List[int] = []
    pages: List[List[int]] = []
    pc, n = 0, len(code)

    def member(ref):
        return fe._member(entries, ref)

    while pc < n:
        op = code[pc]
        ln = fe._OPLEN[op]
        if op in (0x12, 0x13):
            idx = code[pc + 1] if op == 0x12 else struct.unpack_from(">H", code, pc + 1)[0]
            e = entries[idx] if idx < len(entries) else None
            if e and e[0] == 8:
                si = struct.unpack_from(">H", e[1])[0]
                pend.append(si)
                evs.append(Ev(pc, "ldc", si))
            elif e and e[0] == 3:
                ints.append(struct.unpack(">i", e[1])[0])
        elif 0x02 <= op <= 0x08:
            ints.append(op - 3)
        elif op == 0x10:
            ints.append(struct.unpack_from(">b", code, pc + 1)[0])
        elif op == 0x11:
            ints.append(struct.unpack_from(">h", code, pc + 1)[0])
        elif op == 0xBD:                                    # anewarray
            pages.append([])
            ints = []
        elif op == 0x53:                                    # aastore
            if pend:
                if not pages:
                    pages.append([])
                pages[-1] += pend
                pend = []
            ints = []
        elif op in (0xB3, 0xB5):                            # putstatic / putfield
            owner, fname, fdesc = member(struct.unpack_from(">H", code, pc + 1)[0])
            if fdesc.endswith(_SARR) and any(pages):
                built.append(((fe._short(owner), fname), [pg for pg in pages if pg]))
            pages, pend, ints = [], [], []
        elif op in fe._ASTORES:
            if any(pages):
                evs.append(Ev(pc, "local", [pg for pg in pages if pg]))
            pages, pend = [], []
        elif op in (0xB2, 0xB4):                            # getstatic / getfield
            owner, fname, fdesc = member(struct.unpack_from(">H", code, pc + 1)[0])
            if fdesc.endswith(_SARR):
                evs.append(Ev(pc, "show", (fe._short(owner), fname)))
        elif op in fe._INVOKES:
            owner, mn, desc = member(struct.unpack_from(">H", code, pc + 1)[0])
            c = fe._short(owner)
            nint = sum(1 for t in fe._params(desc) if t in ("I", "S", "B", "Z"))
            args = ints[-nint:] if nint and len(ints) >= nint else list(ints)
            if c == "Runtime" and mn == "jumpEvent":
                evs.append(Ev(pc, "jump", "event", args))
            elif c == "Runtime" and mn == "jumpCF":
                evs.append(Ev(pc, "jump", "cf", args))
            elif (c == "Sound" and mn == "streamPlay") or mn == "SoundstreamPlay":
                evs.append(Ev(pc, "stream", args))
            elif c == "Movie":
                evs.append(Ev(pc, "movie", mn, args))
            elif c == "Runtime" and mn in ("getFlags", "setFlags"):
                evs.append(Ev(pc, "flag", mn[:3], args))
            else:
                evs.append(Ev(pc, "call", (c, mn, desc)))
            if not (owner == "java/lang/StringBuffer" or (owner == "java/lang/String" and mn == "valueOf")):
                pend = []
            ints = []
        if op in _BRANCH2:
            targets.setdefault(pc + struct.unpack_from(">h", code, pc + 1)[0], None)
            ints = []
        elif op in _BRANCH4:
            targets.setdefault(pc + struct.unpack_from(">i", code, pc + 1)[0], None)
        if op == 0xAA:                                      # tableswitch
            q = (pc + 4) & ~3
            dflt, lo, hi = struct.unpack_from(">iii", code, q)
            targets.setdefault(pc + dflt, None)
            for k in range(hi - lo + 1):
                t = pc + struct.unpack_from(">i", code, q + 12 + 4 * k)[0]
                targets[t] = (targets.get(t) or []) + [lo + k]
            pc = q + 12 + 4 * (hi - lo + 1)
            ints = []
            continue
        if op == 0xAB:                                      # lookupswitch
            q = (pc + 4) & ~3
            dflt, npairs = struct.unpack_from(">ii", code, q)
            targets.setdefault(pc + dflt, None)
            for k in range(npairs):
                v, off = struct.unpack_from(">ii", code, q + 8 + 8 * k)
                targets[pc + off] = (targets.get(pc + off) or []) + [v]
            pc = q + 8 + 8 * npairs
            ints = []
            continue
        if op == 0xC4:
            pc += 6 if code[pc + 1] == 0x84 else 4
            continue
        pc += ln
    for t, vals in targets.items():
        evs.append(Ev(t, "case" if vals else "branch", vals))
    # a landing place sorts ahead of the instruction at the same pc
    evs.sort(key=lambda e: (e.pc, 0 if e.kind in ("branch", "case") else 1))
    return evs, built


# --- one container -------------------------------------------------------------------

@dataclass
class Line:
    kind: str                  # line choice query voice movie jump flag rule note
    speaker: str = ""
    text: str = ""
    key: str = ""              # evt-export key "@row.pool" ("" when the row is not a literal)
    pc: int = -1
    stream: str = ""           # the sound stream started just before this line
    hidden: str = ""           # debug print, developer menu ...: left out of the transcript


@dataclass
class Method:
    cls: str
    name: str
    lines: List[Line] = field(default_factory=list)

    @property
    def spoken(self) -> int:
        return sum(1 for ln in self.lines if ln.kind in ("line", "choice", "query") and not ln.hidden)


@dataclass
class Container:
    chain: int
    path: str
    stem: str
    kind: str                  # field / cut / other
    methods: List[Method] = field(default_factory=list)
    unused: List[Line] = field(default_factory=list)       # messages no method loads
    jumps: List[Tuple[str, int]] = field(default_factory=list)   # ("ev"/"cf", number), code order
    keys: Set[str] = field(default_factory=set)            # every literal placed in the transcript


_FONT_TAG_RE = re.compile(r"/\[font\(([^\]]*?)\)\]")
_RUBY_TAG_RE = re.compile(r"/\[ruby\(([^/\]]*)/[^\]]*\)\]")
_JP_ONLY = "Japanese developer text"


def _plain(disp: str) -> str:
    """Display text without its control tags. ``/[font(X)]`` (X drawn in the
    emphasis face) and ``/[ruby(base/reading)]`` draw text: X and the base
    stay."""
    disp = _RUBY_TAG_RE.sub(r"\1", _FONT_TAG_RE.sub(r"\1", disp))
    return _TAG_RE.sub("", disp).strip()


def _roles(infos, drawn) -> Dict[Tuple[int, int, int], Tuple[str, str]]:
    """(class row, method index, ldc pc) -> (role, speaker) for every literal
    load a call consumes: role ``text`` (drawn by the call), ``speaker`` (the
    name argument of a drawing call), ``choice`` / ``query`` (Menu), ``debug``
    (System.println), ``other``."""
    out: Dict[Tuple[int, int, int], Tuple[str, str]] = {}
    for ci in infos:
        for u in ci.uses:
            final = u.final.split("(")[0]
            role, who = "other", ""
            if final == "Menu.addItem":
                role = "choice"
            elif final == "Menu.addQuery":
                role = "query"
            elif final.endswith("println") or final.endswith(".print") and final.startswith("System"):
                role = "debug"
            c = u.call
            if c is not None and u.pos >= 0 and role == "other":
                target = set(range(len(fe._params(c.callee[2])))) if fe._is_drawing_api(c.callee) \
                    else drawn.get(c.callee, set())
                if u.pos in target:
                    role, who = "text", c.speaker
                elif target:
                    role = "speaker"
            out[(ci.row, u.mindex, u.pc)] = (role, who)
    return out


def analyse(chain: int, path: str, data: bytes, face: str, japanese: bool = False) -> Container:
    """Transcript of one FL00 container. ``japanese``: the disc's dialogue is
    Japanese, so the editor's "Japanese text is developer text" rule (right
    for the USA disc) is not applied."""
    stem = fe._stem(path)
    con = Container(chain, path, stem, fe._kind(path))
    infos = fe.walk_container(data)
    roles = _roles(infos, fe.drawn_params(infos))
    by_row = {ci.row: ci for ci in infos}
    # what the translation editor hides (debug prints, developer menus in
    # Japanese, identifiers) is hidden here for the same reasons
    hide: Dict[str, str] = {}
    for r in fe._container_rows(chain, path, data, face):
        _, _, ri_, si_ = fe.parse_id(r["id"])
        if r["hide"] and r["cat"] != fe.CAT_SPK and not (japanese and r["hide"] == _JP_ONLY):
            hide[f"@{ri_}.{si_}"] = r["hide"]

    # pass 1: every method's events, and the String[] fields the classes build
    parsed = []
    fields: Dict[Tuple[str, str], Tuple[int, List[List[int]]]] = {}
    for ri, (no, nl, do, ds) in enumerate(et.fl00_entries(data)):
        if ri not in by_row:
            continue
        ci = by_row[ri]
        entries, methods = class_methods(data[do:do + ds])
        short = fe._short(ci.name)
        for mi, (mname, mdesc, _static, code) in enumerate(methods):
            evs, built = walk_code(entries, code, short)
            for key, pages in built:
                fields.setdefault(key, (ri, pages))
            parsed.append((ri, short, mi, mname, evs))

    def disp(ri: int, si: int) -> str:
        raw = by_row[ri].entries[si][1]
        raw = raw[:-1] if raw.endswith(b"\0") else raw
        return tc.to_display(raw, "evt", tc.FIELD, face)

    def message(ri: int, pages: List[List[int]], pc: int, speaker: str = "") -> List[Line]:
        """A String[] message -> lines: the label names the speaker, text
        elements are the pages, control-only elements are dropped."""
        out = []
        for pg in pages:
            who = speaker
            for si in pg:
                lab = fe._label_parts(by_row[ri].entries[si][1])
                key = f"@{ri}.{si}"
                if lab is not None:
                    who = tc.to_display(lab[1], "evt", tc.FIELD, face)
                    con.keys.add(key)
                    continue
                text = _plain(disp(ri, si))
                if text:
                    out.append(Line("line", who, text, key, pc, hidden=hide.get(key, "")))
                    con.keys.add(key)
        return out

    shown: Set[Tuple[str, str]] = set()
    for ri, short, mi, mname, evs in parsed:
        if mname in ("<init>", "<clinit>"):
            # constructors build the message fields; what they call is set-up
            continue
        m = Method(short, mname)
        who = ""
        for ev in evs:
            if ev.kind == "ldc":
                role, face_who = roles.get((ri, mi, ev.pc), ("other", ""))
                key = f"@{ri}.{ev.a}"
                text = _plain(disp(ri, ev.a))
                if role == "speaker":
                    who = text
                    con.keys.add(key)
                elif role == "text" and text:
                    m.lines.append(Line("line", face_who or who, text, key, ev.pc, hidden=hide.get(key, "")))
                    con.keys.add(key)
                elif role in ("choice", "query") and text:
                    for part in text.split("\n"):
                        if part.strip():
                            m.lines.append(Line(role, "", part.strip(), key, ev.pc, hidden=hide.get(key, "")))
                    con.keys.add(key)
            elif ev.kind == "show":
                hit = fields.get(ev.a) or next((v for (c, f), v in fields.items() if f == ev.a[1]), None)
                if hit:
                    shown.add(ev.a)
                    shown.add((fe._short(by_row[hit[0]].name), ev.a[1]))
                    m.lines += message(hit[0], hit[1], ev.pc)
            elif ev.kind == "local":
                m.lines += message(ri, ev.a, ev.pc)
            elif ev.kind == "jump":
                args = ev.b or []
                if args:
                    kind = "ev" if ev.a == "event" else "cf"
                    num = args[0] & 0xFFFF                  # the planner number
                    con.jumps.append((kind, num))
                    extra = f", entry {args[1]}" if kind == "cf" and len(args) > 1 else ""
                    if args[0] != num:
                        extra += f", id 0x{args[0] & 0xFFFFFFFF:X}"
                    m.lines.append(Line("jump", "", f"{kind}{num:04d}{extra}", "", ev.pc))
            elif ev.kind == "stream" and ev.a:
                m.lines.append(Line("voice", "", " ".join(str(v) for v in ev.a), "", ev.pc))
            elif ev.kind == "movie" and ev.b:
                m.lines.append(Line("movie", "", f"{ev.a} {' '.join(str(v) for v in ev.b)}", "", ev.pc))
            elif ev.kind == "flag" and ev.b:
                m.lines.append(Line("flag", "", f"{ev.a} {' '.join(str(v) for v in ev.b)}", "", ev.pc))
            elif ev.kind in ("branch", "case"):
                m.lines.append(Line("rule", "", "case " + ", ".join(str(v) for v in ev.a) if ev.a else "", "", ev.pc))
        # a stream started just before a line belongs to that line
        last = ""
        for ln in m.lines:
            if ln.kind == "voice":
                last = ln.text.split()[0]
            elif ln.kind == "line":
                ln.stream, last = last, ""
            elif ln.kind != "rule":
                last = ""
        con.methods.append(m)
    for (cname, fname), (ri, pages) in fields.items():
        if (cname, fname) not in shown:
            lines = message(ri, pages, -1)
            if lines:
                con.unused.append(Line("note", "", f"{cname}.{fname}", "", -1))
                con.unused += lines
    return con


# --- the whole disc ------------------------------------------------------------------

@dataclass
class Planner:
    kind: str                  # ev / cf
    num: int
    chain: int
    script: str                # container stem, upper case
    maps: List[str]
    movies: List[str]

    @property
    def name(self) -> str:
        return f"{self.kind}{self.num:04d}"


def read_planners(iso: IsoImage) -> Dict[Tuple[str, int], Planner]:
    """``scene\\ev####.txt`` / ``scene\\cf####.txt`` -> the container each runs
    (its ``script`` line) and the maps and movies it loads."""
    from chains import CHAINS, ChainReader, available_chains
    from toc import parse_toc
    out: Dict[Tuple[str, int], Planner] = {}
    for chain in available_chains(iso):
        reader = ChainReader(iso, chain)
        for e in parse_toc(reader.toc_bytes(), CHAINS[chain][0]):
            p = e.path.replace("/", "\\").lower()
            m = _PLANNER_RE.search(p)
            if not m or not p.startswith("scene\\") or e.compressed:
                continue
            body = b"".join(reader.read_iter(e.byte_offset, e.size)).split(b"\n#end", 1)[0]
            scripts = _SCRIPT_LINE_RE.findall(body)
            if not scripts:
                continue
            loads = _LOAD_RE.findall(body)
            key = (m.group(1), int(m.group(2)))
            out.setdefault(key, Planner(key[0], key[1], chain, scripts[0].decode("ascii").upper(),
                                        [v.decode("ascii") for k, v in loads if k == b"loadmap"],
                                        [v.decode("ascii") for k, v in loads if k == b"loadmovie"]))
    return out


def read_containers(iso_path: str, only: Optional[Set[str]] = None) -> Dict[str, Container]:
    """Every scene container's transcript, by upper-case stem (were a stem to
    appear on two chains, the first copy met is kept)."""
    import region
    out: Dict[str, Container] = {}
    japanese = region.info(iso_path).build != "usa"
    iso = IsoImage(iso_path)
    try:
        for chain, path, data, _alloc in et.iter_containers(iso):
            stem = fe._stem(path).upper()
            if stem in out or (only and stem not in only):
                continue
            try:
                if not et.strings_of(data):
                    continue
                et.fl00_rebuild(data, {})              # refuses base/system-style containers
            except et.EvtTextError:
                continue
            out[stem] = analyse(chain, path, data, tc.evt_face(chain, path, iso_path), japanese)
    finally:
        iso.close()
    return out


def reading_order(cons: Dict[str, Container], planners: Dict[Tuple[str, int], Planner]):
    """-> [(planner or None, container stem)] by the jump-graph walk the module
    docstring describes, and the set of jump targets that have no planner file."""
    incoming: Set[Tuple[str, int]] = set()
    missing: Set[Tuple[str, int]] = set()
    for c in cons.values():
        for j in c.jumps:
            incoming.add(j)
            if j not in planners:
                missing.add(j)
    order: List[Tuple[Optional[Planner], str]] = []
    seen_pl: Set[Tuple[str, int]] = set()
    seen_con: Set[str] = set()

    def visit(start: Tuple[str, int]) -> None:
        stack = [start]
        while stack:
            key = stack.pop()
            if key in seen_pl or key not in planners:
                continue
            seen_pl.add(key)
            pl = planners[key]
            if pl.script in seen_con or pl.script not in cons:
                continue
            seen_con.add(pl.script)
            order.append((pl, pl.script))
            # depth first, first jump in the code first
            for j in reversed(cons[pl.script].jumps):
                if j not in seen_pl:
                    stack.append(j)

    roots = sorted((k for k in planners if k not in incoming), key=lambda k: (k[0] != "ev", k[1]))
    for k in roots:
        visit(k)
    for k in sorted(planners, key=lambda k: (k[0] != "ev", k[1])):     # cycles no root reaches
        visit(k)
    for stem in sorted(cons):                                          # containers no planner runs
        if stem not in seen_con:
            order.append((None, stem))
    return order, missing


def format_container(con: Container, planners: Iterable[Planner] = (), names: Optional[Dict[str, str]] = None,
                     show_hidden: bool = False, targets: Optional[Dict[str, str]] = None) -> str:
    """The transcript text of one container."""
    names = names or {}
    targets = targets or {}
    out = [f"# {con.stem}  (chain {con.chain}, {con.path})"]
    for pl in planners:
        bits = [f"run by {pl.name}"]
        if pl.maps:
            bits.append("map " + ", ".join(pl.maps))
        if pl.movies:
            bits.append("movies " + ", ".join(pl.movies))
        out.append("# " + "; ".join(bits))

    def one(ln: Line) -> Optional[str]:
        text = ln.text.replace("\n", " / ")
        tail = (f"  <stream {ln.stream}>" if ln.stream else "") + (f"  [{ln.key}]" if ln.key else "")
        if ln.kind == "line":
            who = names.get(ln.speaker, ln.speaker)
            return f"  {who}: {text}{tail}" if who else f"  {text}{tail}"
        if ln.kind == "query":
            return f"  ? {text}{tail}"
        if ln.kind == "choice":
            return f"    > {text}{tail}"
        if ln.kind == "jump":
            t = targets.get(ln.text.split(",")[0])
            return f"  -> {ln.text}" + (f" ({t})" if t else " (no planner file on the disc)")
        if ln.kind == "movie":
            return f"  (movie: {ln.text})"
        if ln.kind == "flag":
            op, *nums = ln.text.split()
            if op == "get":
                return f"  (tests flag {'/'.join(nums)})"
            return f"  (sets flag {'/'.join(nums[:-1])} = {nums[-1]})" if len(nums) > 1 else None
        if ln.kind == "note":
            return f"  -- {ln.text}"
        return None

    for m in con.methods:
        body: List[str] = []
        pending_rule: Optional[str] = None
        streams: List[str] = []
        content = False
        for ln in m.lines:
            if ln.hidden and not show_hidden:
                continue
            if ln.kind == "rule":
                if body:
                    pending_rule = "  ---" + (f" {ln.text}" if ln.text else (pending_rule or "  ---")[5:])
                continue
            if ln.kind == "voice":
                streams.append(ln.text.split()[0])
                continue
            s = one(ln)
            if s is None:
                continue
            if streams and not (ln.kind == "line" and ln.stream):
                body.append("  (stream " + ", ".join(streams) + ")")
            elif len(streams) > 1:
                body.append("  (stream " + ", ".join(streams[:-1]) + ")")
            streams = []
            if pending_rule:
                body.append(pending_rule)
                pending_rule = None
            body.append(s)
            content = content or ln.kind in ("line", "query", "choice", "jump", "movie")
        if streams:
            body.append("  (stream " + ", ".join(streams) + ")")
            content = True
        if content:
            out += ["", f"== {m.cls}.{m.name} =="] + body
    rest = [ln for ln in con.unused if show_hidden or not ln.hidden]
    if any(ln.kind == "line" for ln in rest):
        out += ["", "== messages no method loads =="]
        for i, ln in enumerate(rest):
            if ln.kind == "note" and not (i + 1 < len(rest) and rest[i + 1].kind == "line"):
                continue
            out.append(one(ln))
    return "\n".join(out) + "\n"


def speaker_names() -> Dict[str, str]:
    """Japanese name box -> the USA disc's English one (txspeakers.json, paired
    from the two discs by txspeakers.py)."""
    try:
        import json
        import unicodedata
        d = json.loads(Path(__file__).with_name("txspeakers.json").read_text("utf-8"))["ja_to_en"]
    except (OSError, ValueError, KeyError):
        return {}
    out = dict(d)
    for k, v in d.items():
        out.setdefault(unicodedata.normalize("NFKC", k), v)
    return out


def _lookup(names: Dict[str, str], who: str) -> str:
    import unicodedata
    bare = who.strip("【】 ")
    for k in (who, bare, unicodedata.normalize("NFKC", who).replace("−", "-"),
              unicodedata.normalize("NFKC", bare).replace("−", "-")):
        if k in names:
            return names[k]
    return who


def export(iso_path: str, out_dir: str, only: Optional[Iterable[str]] = None, show_hidden: bool = False,
           log=print) -> Dict[str, int]:
    """Write the transcripts, the reading order and the CSV. -> counts."""
    want = {s.upper() for s in only} if only else None
    cons = read_containers(iso_path, want)
    if want and not cons:
        raise DialogueError(f"no scene container named {', '.join(sorted(want))} on this disc")
    iso = IsoImage(iso_path)
    try:
        planners = read_planners(iso)
    finally:
        iso.close()
    order, missing = reading_order(cons, planners)
    by_script: Dict[str, List[Planner]] = defaultdict(list)
    for pl in sorted(planners.values(), key=lambda p: (p.kind != "ev", p.num)):
        by_script[pl.script].append(pl)
    targets = {pl.name: pl.script for pl in planners.values()}
    ja = speaker_names()
    names: Dict[str, str] = {}
    for c in cons.values():
        for m in c.methods:
            for ln in m.lines:
                if ln.speaker and ln.speaker not in names:
                    names[ln.speaker] = _lookup(ja, ln.speaker)
    out = Path(out_dir)
    (out / "scripts").mkdir(parents=True, exist_ok=True)
    counts = {"containers": 0, "with_lines": 0, "lines": 0, "choices": 0, "hidden": 0, "streams": 0}
    rows = []
    listing = ["# Reading order: a walk of the scripts' jump graph (see docs/DIALOGUE.md).",
               "# n  planner  container  lines  -> jumps (code order)", ""]
    n = 0
    for pl, stem in order:
        c = cons[stem]
        counts["containers"] += 1
        spoken = sum(m.spoken for m in c.methods)
        n += 1
        seen_j, jl = set(), []
        for j in c.jumps:
            if j not in seen_j:
                seen_j.add(j)
                jl.append(f"{j[0]}{j[1]:04d}" + ("" if j in planners else "?"))
        listing.append(f"{n:4d}  {pl.name if pl else '-':7s} {c.stem:12s} {spoken:5d}"
                       + ("  -> " + " ".join(jl) if jl else ""))
        if spoken or show_hidden:
            counts["with_lines"] += bool(spoken)
            (out / "scripts" / f"{c.stem}.txt").write_text(
                format_container(c, by_script.get(stem, ()), names, show_hidden, targets), encoding="utf-8")
        for m in c.methods + [Method("", "(no method loads it)", [ln for ln in c.unused if ln.kind == "line"])]:
            for ln in m.lines:
                if ln.kind not in ("line", "choice", "query"):
                    continue
                if ln.hidden:
                    counts["hidden"] += 1
                else:
                    counts["choices" if ln.kind != "line" else "lines"] += 1
                    counts["streams"] += bool(ln.stream)
                rows.append([len(rows) + 1, pl.name if pl else "", c.stem, m.cls, m.name, ln.pc, ln.kind,
                             names.get(ln.speaker, ln.speaker), ln.text, ln.stream, ln.key, ln.hidden])
    if missing:
        listing += ["", "# '?' marks a jump to a planner file this disc does not have: "
                    + " ".join(f"{k}{v:04d}" for k, v in sorted(missing))]
    (out / "order.txt").write_text("\n".join(listing) + "\n", encoding="utf-8")
    with open(out / "dialogue.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["order", "scene", "container", "class", "method", "pc", "kind", "speaker", "text",
                    "stream", "key", "hidden"])
        w.writerows(rows)
    log(f"{counts['containers']} scene containers, {counts['with_lines']} with lines: "
        f"{counts['lines']} lines ({counts['streams']} with a sound stream), {counts['choices']} choices; "
        f"{counts['hidden']} debug/developer rows kept out of the transcripts (in the CSV, column 'hidden')")
    log(f"wrote {out / 'scripts'}, {out / 'order.txt'}, {out / 'dialogue.csv'}")
    return counts


# --- self-test -----------------------------------------------------------------------

def _synthetic() -> List[str]:
    """The bytecode walk on a hand-made method (no disc)."""
    def utf(s):
        return (1, s.encode("ascii"))
    e = [None,
         utf("Hello"), (8, struct.pack(">H", 1)),                       # 1, 2: the string
         utf("xeno/util/Runtime"), (7, struct.pack(">H", 3)),           # 3, 4
         utf("jumpEvent"), utf("(I)V"), (12, struct.pack(">HH", 5, 6)),  # 5, 6, 7
         (10, struct.pack(">HH", 4, 7)),                                # 8: Runtime.jumpEvent(I)V
         utf("msg"), utf("[Ljava/lang/String;"), (12, struct.pack(">HH", 9, 10)),
         utf("ST0000"), (7, struct.pack(">H", 12)),
         (9, struct.pack(">HH", 13, 11)),                               # 14: ST0000.msg
         utf("java/lang/String"), (7, struct.pack(">H", 15))]           # 15, 16
    code = bytes([0x2A,                    # 0  aload_0
                  0x04, 0xBD, 0, 16,       # 1  iconst_1, anewarray String
                  0x59, 0x03, 0x12, 2,     # 5  dup, iconst_0, ldc "Hello"
                  0x53,                    # 9  aastore
                  0xB5, 0, 14,             # 10 putfield msg
                  0x2A, 0xB4, 0, 14,       # 13 aload_0, getfield msg
                  0x57,                    # 17 pop
                  0x03, 0x99, 0, 9,        # 18 iconst_0, ifeq -> 28
                  0x11, 0x03, 0xF2,        # 22 sipush 1010
                  0xB8, 0, 8,              # 25 invokestatic jumpEvent
                  0xB1])                   # 28 return
    evs, built = walk_code(e, code, "ST0000")
    got = [(v.pc, v.kind, v.a, v.b) for v in evs]
    want = [(7, "ldc", 1, None), (14, "show", ("ST0000", "msg"), None), (25, "jump", "event", [1010]),
            (28, "branch", None, None)]
    bad = []
    if got != want:
        bad.append(f"walk_code events {got}")
    if built != [(("ST0000", "msg"), [[1]])]:
        bad.append(f"walk_code fields {built}")
    return bad


def selftest(iso_path: Optional[str] = None) -> int:
    bad = _synthetic()
    print("dialogue: bytecode walk on a hand-made method " + ("WRONG" if bad else "ok"))
    if iso_path:
        import region
        if region.info(iso_path).build != "usa":
            print("dialogue: disc checks are keyed to the USA disc (SLUS_204.69); skipped on this build")
        else:
            cons = read_containers(iso_path)
            iso = IsoImage(iso_path)
            try:
                planners = read_planners(iso)
            finally:
                iso.close()
            order, _missing = reading_order(cons, planners)
            st = cons.get("ST0210")
            talk = [ln for m in (st.methods if st else []) for ln in m.lines]
            if not any(ln.kind == "line" and ln.speaker == "Allen" and ln.text.startswith("Oh yeah, Chief")
                       for ln in talk):
                bad.append("ST0210: Allen's line after the tutorial battle is missing")
            if not st or ("ev", 1900) not in st.jumps:
                bad.append("ST0210: the jump to ev1900 is missing")
            head = [(pl.name if pl else "-", stem) for pl, stem in order[:3]]
            if head[:2] != [("ev1000", "SCE010OP"), ("ev1010", "SCE01001")]:
                bad.append(f"reading order starts {head}")
            if len({stem for _pl, stem in order}) != len(cons):
                bad.append("reading order does not list every container once")
            # every dialogue row the translation editor offers must be placed in a transcript
            want = set()
            for r in fe.rows(iso_path):
                if r["hide"] or r["cat"] not in (fe.CAT_FIELD, fe.CAT_CUT, fe.CAT_MENU):
                    continue
                chain, path, ri, si = fe.parse_id(r["id"])
                c = cons.get(fe._stem(path).upper())
                if c is not None and c.chain == chain:
                    want.add((c.stem.upper(), f"@{ri}.{si}"))
            have = {(c.stem.upper(), k) for c in cons.values() for k in c.keys}
            lost = sorted(want - have)
            spoken = sum(m.spoken for c in cons.values() for m in c.methods)
            print(f"dialogue: {len(cons)} containers, {spoken} lines and choices in methods; "
                  f"{len(want) - len(lost)} of {len(want)} of the editor's visible dialogue rows are placed")
            if lost:
                bad.append(f"{len(lost)} visible dialogue rows are in no transcript, e.g. {lost[:5]}")
    for b in bad:
        print("FAIL", b)
    print("dialogue: self-test " + ("FAILED" if bad else "ok"))
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iso", help="disc image")
    ap.add_argument("--out", help="output folder")
    ap.add_argument("--only", action="append", help="one scene container (ST0210, SCE01001); repeatable")
    ap.add_argument("--all", action="store_true", help="keep debug prints and developer menus in the transcripts")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return selftest(a.iso)
    if not a.iso or not a.out:
        ap.error("--iso and --out are required")
    try:
        export(a.iso, a.out, a.only, a.all)
    except DialogueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
