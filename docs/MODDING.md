# Modding Xenosaga Episode I — how the repack layer actually works

This page explains how the kit changes the game: recolouring a character,
repainting a texture, replacing a file, and writing the result to a copy
of your disc that still boots.

## In short

* The kit never changes your original disc image (a copy of your game
  disc as one file). It writes a new, changed copy.
* It changes files **in place**. Everything you did not touch stays byte
  for byte the same as the original disc, so the only difference between
  the two is your edit.
* The game often keeps the same picture in several files. The kit finds
  every copy and changes all of them, or tells you which ones it could
  not change.
* Ready-made jobs: recolour KOS-MOS's hair in one click, paint over
  texture pictures and write them back, replace any file, and translate
  the text ([TRANSLATING.md](TRANSLATING.md)).

| | |
|---|---|
| ![KOS-MOS model close-up, recolored hair](images/pinkhair-model-closeup.png) | ![Battle screen, recolored KOS-MOS landing a HI-CRITICAL](images/pinkhair-battle.png) |

## Step by step

**Recolour KOS-MOS's hair.**

1. In the app, open the **Recolor KOS-MOS's hair** card.
2. Pick your disc image under **Retail ISO**, a name for the new copy
   under **Output ISO**, and a colour under **Hair colour**.
3. Tick **Dry run** first if you only want to see what would change.
4. Press **Recolor**. The new copy is a full disc image (about 8.5 GB)
   and takes a few minutes.

From a terminal:

```sh
python cli.py pinkhair --iso GAME.iso --out PINK.iso [--hue 0.92] [--dry-run]
```

This writes a recoloured copy of the disc. `--hue` picks the colour (0
red, 0.13 gold, 0.33 green, 0.75 purple, 0.92 pink); `--dry-run` only
reports.

**Repaint a texture.**

1. Make the texture pictures: run **Convert for browsing** with
   **Textures** ticked. The PNGs land in `out/browse/textures_png/`.
2. Edit the PNGs you want in any paint program. A folder holding only the
   edited ones is enough.
3. In the app, open **Textures: write edited PNGs back**. Give it your
   disc image, the folder of edited PNGs and a name for the new copy.
   Tick **Dry run** first to see what would be written.
4. Press **Write back**.

From a terminal, the same thing:

```sh
python cli.py texture-import --iso GAME.iso --tree out/browse/textures_png --dry-run
python cli.py texture-import --iso GAME.iso --tree out/browse/textures_png --out MODDED.iso
```

The first line says what would change. The second writes the new disc.
Section 9 below explains what happens to each pixel.

**Replace any file.**

```sh
python cli.py patch --iso GAME.iso --out MODDED.iso --set 'chain0:char\pc\kosmos.xtx=my_kosmos.xtx'
```

This writes a copy of the disc with one game file swapped for yours. In
the app this is **Patch disc objects (advanced)**.

## Good to know

* The hair recolour and a French dialogue line have been seen in the
  running game. Repainted textures have been checked by reading the new
  disc back, **not yet in the game or an emulator**.
* A file that grows past its room on the disc is refused, unless you ask
  the kit to move it to the end of the image (`--grow`). A moved file
  loading in the game has not been tested yet.
* Some copies of a texture sit inside compressed scene archives. The kit
  lists them as NOT WRITTEN; in those scenes the old picture stays.
* Palettes are never changed by texture import. To change a colour
  everywhere, do what the hair recolour does.

## Technical details

The rest of this page is the mechanics document. If you want to change
the tools, or write your own, it tells you how the pieces fit and why
they are built the way they are, so you never have to re-derive
anything. The byte-level format reference is [FORMATS.md](FORMATS.md).
Everything here was worked out and verified on the USA disc in July
2026.

The worked example throughout is the KOS-MOS hair recolor (`pinkhair.py`),
because it hit every layer: palettes, true-colour pixels, compression,
multiple embedded copies, and a re-framed container.

### 1. Why patching in place works at all

In plain words: the game keeps its files in a few large files on the
disc, each file in one unbroken piece with a little spare room after it.
So the kit can write a changed file over the old one without moving
anything else.


Three properties of this disc make modding unusually clean:

1. **Plain ISO9660.** Every file the ISO filesystem knows about is one
   contiguous run of sectors. Byte N of `XENOSAGA.01` is always at
   `lba(XENOSAGA.01) * 2048 + N` in the image. No fragmentation, ever.
2. **All game data lives in bigfile chains** (`chains.py`): chain 0 =
   `XENOSAGA.00 + .01 + .02`, chain 1 = `XENOSAGA.10 + .11 + .12 + .13`.
   A chain is addressed as one virtual byte space; a TOC at the head of
   each chain (`XENOSAGA.00` / `.10`) maps game paths to sector offsets
   **relative to the chain start**.
3. **Objects are sector-aligned with slack.** An object's *allocation* is
   the gap from its start sector to the next object's start sector. As
   long as a replacement fits its allocation, nothing else moves.

So a mod is: overwrite the object's bytes at the computed image offset,
update the TOC entry's size fields, done. `repack.py` implements exactly
this and nothing more:

- `read_entry(iso, chain, path)` — read + transparently ARX-decompress one
  object straight from an ISO.
- `patch_iso(iso, {(chain, path): payload})` — write payloads back **in
  place** (always run it on a copy). Compressed entries are re-ARX'd
  automatically; the TOC's u32 csize / u24 usize (at `entry.fields_off + 3
  / + 7` inside the TOC file) are patched; oversize replacements are
  refused; every write is verified by read-back.

The TOC grammar is in `toc.py`'s docstring (validated to the byte over all
8,922 entries). `TocEntry.fields_off` is the repack hook: the byte offset
of the entry's sector/size/usize fields within the TOC file.

### 2. ARX — the compressor is a byte-perfect clone

In plain words: many files on the disc are squeezed (compressed) with a
method the game calls ARX. The kit can squeeze a file again in exactly
the way the original tool did, so an untouched file comes out identical
to the original.


ARX (header `ARX\0`) is a word-oriented dictionary coder: a 30-entry LUT
of common u32 words in the header, then a stream where control bits pick
"literal word follows" (bit 0) or a prefix code selecting a LUT entry
(bit 1 + 2/4/6/8 code bits → slots 0-1 / 2-5 / 6-13 / 14-29, i.e. 3/5/7/9
control bits total per LUT hit vs 33 for a literal). Decoder and encoder
live in `arx.py`, ~80 lines each.

The encoder's LUT is the 30 most frequent u32 words of the payload, most
frequent first, **ties broken by first occurrence in the payload**. That
tie-break was found by comparing against retail: with it, 2,165 of the
2,168 compressed objects on the disc recompress **byte-identically**
(three small motion archives, `chain1/mtnpack/SCE02004D.arc`,
`chain2/mtnpack/SCE03031B.arc` and `chain2/mtnpack/SCE03050C1.arc`, differ
only within the LUT order of equal-frequency words, at the same size, and
round-trip exactly; `python cli.py self-test --iso GAME.iso --full` recounts
this on your disc). Monolith's 2002 packer
evidently used the same greedy scheme.

Why byte-identity matters practically: recompression of an *untouched*
region is a no-op, so any diff between a patched ISO and retail is your
edit and nothing else — verification becomes `cmp`.

Header fields: `u32 size_orig, u32 size_comp (whole blob incl. header),
u32 0`. The TOC's csize/usize mirror these.

### 3. Textures — two different kinds of "color" in one canvas

In plain words: a texture file can hold two kinds of picture side by
side. Some parts store a number per pixel that points into a palette
(the list of colours a picture is allowed to use). Other parts store the
colour of each pixel directly. Recolouring needs a different trick for
each kind.


An `.xtx` is a raw GS memory image (see FORMATS.md for the exact header).
Decoding composes sub-images onto a CT32 canvas; the canvas holds **both**:

- **PSMT8 indexed regions** — 8bpp pixels (swizzled) + 256-entry CLUT
  tiles stored as 16x16 CT32 tiles at canvas coordinates, CSM1 entry
  order. Which mesh uses which CLUT comes from the paired `.lex` mesh
  headers (palette byte → canvas coords formula in FORMATS.md), but NOT
  all materials are visible there — some hide in VIF vertex streams.
- **Raw CT32 true-colour regions** — 32-bit RGBA pixels used directly.
  KOS-MOS's long hair-strand sheets are this (canvas x256-383, y0-127 in
  `kosmos.xtx`). **Signature:** decodes to noise as PSMT8, and a 16x16
  tile there has ~250 distinct colours (a CLUT tile is capped at 256 for
  the whole tile and materials never point at it).

Recoloring therefore has two mechanisms:

- **CLUT edit** (hairline, face shading): rewrite palette entries. A
  palette entry is 4 bytes `R G B A` (PS2 alpha is 7-bit: 0x80 = opaque)
  stored raster inside the tile's sub-image — per-entry edits need no
  swizzle or CSM1 awareness at all.
- **Pixel edit** (strand sheets): hue-rotate any pixel matching the "hair
  blue" predicate. Because the edit is per-pixel and position-independent,
  GS swizzling is irrelevant — you can transform the bytes wherever they
  are stored.

The predicate + hue rotation used by `pinkhair.py` (`_is_hair_blue`,
`_recolor_rgb`): light strands `b>140 and b>r+40 and g>r`, CLUT/shadow
blues `b>90 and b>r+30 and b>=g`; rotate hue in HLS keeping luminance,
saturation nudged ×1.1. Changing the target colour is the `hue` parameter
(0..1: 0 red, 0.13 gold, 0.33 green, 0.75 purple, 0.92 pink). Recoloring a
*different* character = redo the curation: decode their textures, list
CLUT tiles via `lex_materials`, identify hair vs armor tiles by eye
(render previews), find any raw-CT32 regions with the noise+distinct-count
signature.

### 4. One texture, twelve carriers — the sweep

In plain words: the game stores copies of KOS-MOS's textures inside
other files too, twelve places in all. A mod that changes only one copy
looks done but is not: some scenes draw her from another copy. The kit
searches the whole disc and changes every copy.


The disc embeds copies of `char/pc/kosmos*.xtx` in other containers:

| carrier | form |
|---|---|
| `char/pc/kosmos{,1,2,_h,_h1,_h3,_h5}.xtx` | the standalone files |
| `yamamoto/pc/kosmos{,1}.bin` (battle bundles) | **byte-identical** embed (section table `u32 n, u32 total, u32 off[n]`; lex @0x20, XTX by magic) |
| `scene/cf{0210,0740,1800,3140}.a` (per-scene bundles) | **re-framed**: same canvas bytes but with sporadic 4-byte zero words inserted *and* elided (~2020-byte effective row stride vs the canvas's 2048); non-zero words stay in order |

Patching only the standalone files looks complete and isn't — the opening
Encephalon-sim tutorial (`ST0210`) renders KOS-MOS from `cf0210.a`. The
sweep in `pinkhair.py` handles all forms with three granularities:

1. **64-byte rows / 512-byte strand segments** — plain `bytes.replace`,
   catches standalone files and byte-identical embeds.
2. **16-byte quarter-rows** — carrier *detection* anchors (a file with ≥4
   anchors carries a copy) and span bounding.
3. **4-byte values + a zero-tolerant walker** — for re-framed carriers.
   CLUT entries are replaced by exact value within the anchored span
   (safe: verified the hair ramp shares no exact RGBA word with any other
   tile in the canvas — re-check this if you change tiles!). Pixel rows
   use `patch_reframed_row`: anchor a 16-byte window, then two-pointer
   walk both directions — match → replace old with new, cf-side zero word
   → skip it, canvas-side zero word → skip that, anything else → stop.
   Recovers ~99% of strand pixels; the remainder are rows whose anchor
   windows the framing split.

**Completeness rule:** after any change, re-sweep the whole disc at a
finer granularity than you patched with, and confirm the carrier list is
exactly what you patched. `manifest.csv` + `arx.decompress` + `bytes.find`
is all it takes (see the sweep scripts pattern in `pinkhair.py`).

### 5. Text — the translator pipeline (`textpack.py`)

In plain words: this is how the game's text is taken out for
translation and put back. For a friendly guide, start with
[TRANSLATING.md](TRANSLATING.md) instead; this section is the machinery
underneath.


Two text-object families, 914 objects, all uncompressed:

- **`*.txt` (588)** — whole-file Shift-JIS (cp932): scene scripts (with
  dev comments), U.M.N. event dialogue. May grow up to the object's
  allocation (the manifest records the budget; `patch_iso` updates the
  TOC size when it changes).
- **`*.uml` (326)** — U.M.N. mails: `0x60-byte header | Shift-JIS text
  region, space-padded, ending at the first NUL | binary tail` (a small
  record + the mail's attached JPEG with Photoshop 8BIM blocks; the u32
  at header +0x20 points into those resources). Only the text region is
  editable and its length is **fixed** — imports are space-padded back to
  exactly the original length, header and tail preserved verbatim.

Workflow: `text-export` → edit the `.utf8.txt` tree (any editor, any OS —
BOMs are tolerated, CRLF/LF preserved exactly) → `text-import` validates
every file against its byte budget (Shift-JIS bytes — kana/kanji cost 2)
and writes a patched ISO only when *all* files pass.

Encoding safety nets, in order:

1. A few mails embed raw JIS symbol bytes (the ★●○ family) that strict
   cp932 rejects — exported as `⟦XX⟧` hex markers. U+27E6/27E7 are not
   encodable in cp932, so markers can never collide with game text; leave
   them in place and import restores the original bytes.
2. Every exported file is round-trip self-checked (decode → re-encode ==
   disc bytes). Anything unstable (cp932 has duplicate NEC/IBM mappings)
   falls back to a verbatim `.raw` copy instead of silently corrupting.
3. Import reconstructs `.uml` objects around the fixed text region even
   for `.raw` exports, so headers/attachments can never be truncated.

**Where the rendered dialogue actually is** — two engines, two homes:

- **U.M.N. conversations** (the Connection Gear chats, `umn/event*.txt`,
  `<speech>/<char>/<msg>` markup with `\15\2`-style control codes) and
  the `.uml` mails are plain text objects — the pipeline above covers
  them. No copy of these lines exists in any Java class (verified by
  string-sweeping all ~2,200 carved classes), so the `.txt` really is
  what the U.M.N. viewer renders.
- **Scene/cutscene dialogue** is compiled into the `.evt` Java classes
  as constant-pool strings. The parallel `scene/cf*.txt` planner sources
  (loader scripts, dev comments — some with dialogue-looking copies) are
  **never read for rendering**: translating them changes nothing on
  screen. Any dialogue translation that "works" in the text tree but not
  in-game has fallen into exactly this trap.

A full dialogue translation goes through `evt-export`/`evt-import`
(`evttext.py`, see the end of this section). The same-length byte swap
below still works and is the quickest smoke test there is:

#### Worked example: one dialogue line to French

Target: the first line the game renders — `"Virtual Tutorial"` in the
Encephalon-sim tutorial, `scene/ST0210.evt`, chain 0 (the same scene as
the §4 texture story). `"Tutoriel virtuel"` happens to be the same 16
characters, so the swap is structurally free:

```python
from repack import read_entry, patch_iso

PATH = r"scene\ST0210.evt"
data = read_entry(iso, 0, PATH)              # uncompressed FL00 container
patched = data.replace(b'"Virtual Tutorial"', b'"Tutoriel virtuel"')
patch_iso(iso, {(0, PATH): patched})         # run on a copy, as always
```

Verified in-game (USA disc, PCSX2). The rules that make this safe:

1. **Byte length must not change.** The string lives in a length-prefixed
   constant-pool entry; everything after the pool is index-addressed, not
   offset-addressed, so an in-place same-length swap disturbs nothing.
   Shorter translations: pad with spaces inside the quotes/line rather
   than shortening the entry.
2. **The string carries its layout verbatim.** The ST0210 entry is
   6 leading spaces (manual centering) + the quoted title + `\n` + NUL
   (the length prefix *includes* that trailing NUL — disc-wide quirk).
   Keep all of it; replace only the words.
3. **Stick to ASCII for now.** The encoding the renderer expects for
   non-ASCII constant-pool bytes (Shift-JIS vs Java's modified UTF-8) is
   not yet established — accents are unverified territory.
4. **No sweep needed.** Unlike textures (§4), each scene `.evt` has
   exactly one TOC entry disc-wide (`grep manifest.csv`) — one patch is
   complete.

Finding a line: unpack the containers (`evt_unpack.py --dump ... --out
...`), then `grep -r` the extracted classes for the on-screen text; or
grep the dumped `.evt` directly — scene containers are uncompressed, so
dialogue is plain bytes.

Smoke-testing the result costs nothing: with PCSX2 fast boot, the USA
disc lands on this exact ST0210 line in about a minute with **zero
input** — the patched line is literally the first thing the game shows
(boot-flow files `base.evt` / `system.evt` / ELF verified bit-identical
to retail while this happens; it is the game's own cold open). Boot the
patched ISO, read the first dialog box, done.

#### Length changes, dialogue, and scripts the font never had

Three things that were on the list are now in the kit, each learned in
part from poketony's [XS1KOR](https://github.com/poketony/XS1KOR), the
Korean localisation of the Japanese disc (credits in FORMATS.md):

- **Dialogue of any length.** `evt-export` writes every string literal of
  every scene/cutscene script (all three chains, 44,605 strings in 568
  containers — flags and file names included, so translate what reads as
  dialogue and leave the rest) as `@class.index<TAB>text` lines;
  `evt-import` re-serialises the classes and rebuilds the FL00 container
  around them. Same validation style as text-import: all or nothing, with
  the overage listed per container.
- **Mails of any length.** `.uml` text may now grow; the images are
  shifted and their pointers fixed (FORMATS.md § UML).
- **Objects of any size.** `--grow` on `text-import`/`evt-import` (or
  `patch_iso(grow=True)`) relocates an object that no longer fits its
  sector allocation to the end of the image and repoints its TOC entry.
  Without the flag the old refusal stands. Budget: about 78 MB of growth
  keeps the image under the DVD-9 ceiling. The TOC sector of a moved
  object is the console's sector number, which is 16 more than the
  image's from layer 1 on (FORMATS.md § TOC: three chains). One size
  limit is the game's own: a scene's `.evt` container may not pass
  184,320 bytes, the room the game reads it into.
- **Other scripts.** `font.py` reads and writes the two font files
  exactly (FORMATS.md § Fonts) and `cli.py lang scan/encode` builds the
  glyphs a translation needs from a TrueType font and turns the
  translated tree into font codes — shaped, wrapped, right-to-left where
  the script is. Walkthrough: [SCRIPTS.md](SCRIPTS.md).

Verified: byte-exact identity rebuilds (567 containers, 326 mails, both
fonts); relocation read back through the TOC on a scratch copy of the
disc; and **in-game on PCSX2** (2026-10-14) an Arabic cold-open dialogue
line and an Amharic mail body drawn from the rebuilt fonts — screenshots
and the recipe in [SCRIPTS.md](SCRIPTS.md) § Worked example.

A relocated object past the original image end loads in the game since
2026-11-30. Until then its TOC sector was 16 short, and the game read
it 16 sectors early: a build that moved `SCE01001.evt` never started
the first cutscene. Seen on PCSX2 with the corrected sector: the first
cutscene plays from a moved `SCE01001.evt`, with its retail bytes and
with a Polish translation 504 bytes longer, and the first field map
shows its windows from a moved `ST0210.evt`. Images built with `--grow`
before that date have to be built again.

### 6. Debugging against the running game (PINE)

In plain words: PINE is a way to read and change the memory of the game
while it runs in PCSX2 (the PS2 emulator). It shows what the game really
loaded, which is how missed copies are found.


PCSX2's PINE socket (`flag-hunt/pine.py`, game-agnostic) is the ground
truth for "what did the game actually load":

- `read_block` dumps all 32 MB of EE RAM in under a second.
- Search the dump for old vs new byte signatures. A partially patched
  palette leaves an exact fingerprint (the hair fix was found because the
  in-RAM CLUT showed precisely the 30 row-patched entries pink and 91
  blue — the signature of the cf-bundle copy, not the standalone file).
- `write32/64` pokes prototype an edit live before you burn an ISO.
  GS-resident textures refresh on the next upload (scene change/dialog
  advance), so a poke may take a moment to show.
- Expect in-RAM CLUTs to be **tinted** copies (the engine bakes scene
  lighting into palettes at load: RGB shifted, alpha intact).

### 7. Adding a command to the kit (CLI + GUI + packaged builds)

In plain words: what a programmer has to touch to add a new job to
both the command line and the app.


A new feature has exactly four touch points; miss one and it works on
your machine but not in the release zips:

1. **Engine module** (`repack.py` / `textpack.py` / yours) — keep it
   stdlib-only and importable.
2. **`cli.py`** — a `cmd_<name>` function + entry in the subcommand table
   in `main()`. Lazy-import your module inside the function (keeps CLI
   startup instant).
3. **`gui.py`** — a `build_<name>(form)` builder returning
   `[*CLI_ARGV, "<subcommand>", ...]`, an entry in `BUILDERS`, and a
   `makeCard(...)` block in the boot script (field types: text with
   optional file/dir picker, select, checkbox). The GUI is one
   self-contained HTML string served by stdlib `http.server`; it shells
   out to the CLI, so the two can never drift. Test headless with
   `PORT=8931 python3 gui.py --no-browser` + `curl -X POST
   127.0.0.1:8931/preview/<name>`.
4. **`packaging/xenosaga1-extractor.spec`** — add lazily-imported modules
   to `HIDDEN` (PyInstaller's static analysis finds top-level imports on
   its own, but the entries are load-bearing for function-level imports).

Packaging (`build.py` → PyInstaller one-folder bundle) puts `gui` and
`xeno-cli` side by side; frozen `gui` finds the CLI as a sibling binary.
`.github/workflows/release.yml` builds Windows and macOS zips on tag push
(PyInstaller does not cross-compile — Linux users run from source or
`python build.py` locally; the launchers `launch.bat` / `launch.command` /
`launch.sh` cover all three OSes for source checkouts).

### 8. Verification checklist for any repack

In plain words: the checks to run before you trust a changed disc.


1. Patched objects: read back from the new ISO, confirm your edit and
   `len(new) <= allocation` (repack enforces, but look).
2. Untouched neighbours byte-identical (`read_entry` old vs new).
3. Compressed entries: `arx.decompress(new blob)` round-trips.
4. Whole-disc re-sweep at finer granularity than you patched with (§4).
5. Boot it. PINE-dump RAM in the target scene and search for your bytes
   if anything looks wrong (§6).

### 9. Texture import — edited PNGs back into the disc (`teximport.py`)

In plain words: paint over a texture picture the kit exported, and the
kit writes your changes back into a copy of the disc.


`pinkhair` changes palettes and nothing else. `texture-import` is the
general tool: paint on a PNG that `browse` exported, and the pixels go
back.

```sh
python cli.py extract --iso GAME.iso --out out
python cli.py browse --out out --kinds textures      # out/browse/textures_png/chainN/<path>.png
# ... edit PNGs in any paint program; a folder with only the edited ones is enough ...
python cli.py texture-import --iso GAME.iso --tree out/browse/textures_png --dry-run
python cli.py texture-import --iso GAME.iso --tree out/browse/textures_png --out MODDED.iso
```

A PNG is matched to the object `chainN:<path>.xtx` by its place in the
tree. A PNG identical to what the disc decodes to is ignored. The
pictures `browse` lifts out of other containers (`_embedded/`) are not
read as input.

**How a pixel goes back.** Nothing in an `.xtx` says which palette tile
colours which region (§3): the model that uses the sheet does, or the
overlay that draws it, and where neither is known `browse` picks a
palette by how the result looks. So the importer works from the export
itself:

1. It decodes the object exactly as `browse` does (same `.lex` files
   beside it; the overlay hints too when you pass `--code out/browse/code`
   and exported with `extract --code`).
2. It *explains* every pixel of that decode: the pixel is the colour its
   index has in one of the sheet's palette tiles (when several tiles
   fit, the one that explains most of the pixel's 16x16 block), or it is
   the true-colour pixel stored at that place, or it is part of a blanked
   palette tile.
3. An edited pixel explained by a palette gets the index of the nearest
   colour in that palette. A colour that is in the palette is exact, so
   repainting with the sheet's own colours loses nothing; a colour that
   is not becomes its nearest neighbour (the report gives the largest
   error). An edited true-colour pixel is stored as given; one stored
   pixel covers 2x2 picture pixels and the top-left one decides.
   **Palettes are never changed**: other regions and other sheets share
   them. To change a colour everywhere, edit the palette as `pinkhair`
   does.
4. It decodes the new object again. Every pixel that was not edited must
   come out as before and every edited one as planned. If not, the sheet
   is refused and nothing is written for it.

**Refused, with the reason printed:** a PNG of another size; edits on
pixels no palette explains, or on the bytes of a palette tile; a
grayscale export (no palette was found at all); and edits in a region
whose palette the exporter *guessed* instead of taking it from the
sheet's embedded tile, a model material or an overlay descriptor.
`--guessed` writes those too: the picture will match your PNG in this
kit's decode, which does not prove the game colours that region with
that palette.

**Copies (§4).** After the edit, every other object that contains the
old sheet byte for byte gets the new one (`--sweep files`, the default;
`--sweep none` writes only the named object). For `char\pc\kosmos.xtx`
that is the battle bundle `yamamoto\pc\kosmos.bin`. Copies inside the
*compressed members* of scene archives (`scene\cf0740.a`, `cf1800.a`,
`cf3140.a` for that sheet) are found and listed as NOT WRITTEN: writing
them means rebuilding the archive around a member of another compressed
size, which this kit does not do. In those scenes the model keeps its
old picture.

**Proof.** `python cli.py texture-import --iso GAME.iso
--verify-roundtrip` takes a sample of the disc's sheets (`--limit 0` for
all 1,269) and checks, per sheet: the canvas written back unchanged is
the object's own bytes; every pixel of the decode is explained; the
decode itself imports as "no change"; and a test edit (an 8x8 patch, half
in colours of the region's palette, half random) lands, that is, the new
object decodes to the planned picture and differs nowhere else. On a
sample of 40 sheets of the USA disc: 40 write back byte-identical,
99.98% of 9.1 million pixels explained, 40 no-ops, and of the 27 sheets
that have a region coloured by a named palette, 23 test edits landed and
4 were refused (two because the exporter's palette choice for that block
depends on the pixels, two because the patch fell on palette bytes).
A real edit of `kosmos.xtx` (575 pixels) written into a copy of the
image read back as planned from the copy, with the battle bundle
updated. **None of this has been looked at in the game or an emulator.**

### 10. What is covered — `text-coverage` (`coverage.py`)

In plain words: a report of every place on the disc that holds text a
player reads, and which kit tool can change it.


```sh
python cli.py text-coverage --iso GAME.iso            # the report, about a minute
python cli.py text-coverage --iso GAME.iso --scan     # + what no tool reaches, a few minutes
```

One row per place the disc keeps text a player reads, every count taken
from the image with the code the commands themselves run. On the USA
disc:

| Source | Count | Tool | Status |
|---|---|---|---|
| whole-file text (`*.txt`) | 588 files | `text-export` / `text-import` | editable |
| U.M.N. mail (`*.uml`) | 326 files | `text-export` / `text-import` | editable |
| scene scripts, every literal | 44,603 in 567 containers | `evt-export` / `evt-import` | editable, any length |
| scene scripts, lines and choices drawn | 10,627 in 409 containers | `dialogue` (read-only) | same literals |
| strings the code points at | 9,335 (boot executable 4,252, five overlays 5,083) | `ovl-export` / `ovl-import` | in place, moved with `--grow` |
| translation editor catalog | 14,549 offered, 12,690 locked, 29,054 hidden | `editor` / `tx-build` | by category in the report |
| fonts | `font0.tex`, `font1.tex`, `stat.xtx` | `font-*`, `lang scan`, `statfont` | editable |
| movies | 108 `.pss` in the tables of contents | `subs-*`, `layer1-*` | picture |
| texture sheets | 1,269 `.xtx` | `browse`, `texture-import` | picture |

Which texture sheets carry words has not been inventoried on this disc.

**`--scan`** is the measurement of what is *not* reached. It reads every
object in the tables of contents (ARX unpacked; movies, sound streams and
music banks left out), the boot executable and the overlays, and looks
for runs that read like English prose: a capitalised word followed by two
or more words, with a common English word or three words of four letters
among them. Each run is checked against the tools. USA disc, 13,583 runs:

* 12,419 are inside what the export tools write: all 187 in `.txt`, all
  3,700 in `.uml`, all 7,959 in `.evt` literals, 573 of 795 in the
  executables;
* 915 more are in the translation editor's catalog and nowhere in an
  export tree: the fixed-size tables in `*.bin`, `*.dat`, `*.lst` and
  `*.res` files (junk parts, key items, mail headers, the casino), which
  only the editor reads;
* **249 are in no tool.** 221 are strings in the boot executable and
  overlays that `ovl-export` does not list, among them the save prompts
  ("Would you like to save?", "Save clear data?", "Are you sure you want
  to exit without saving?") and "Button : Skip and proceed"; 12 are in
  enemy script files (`yamamoto\think\think084.bin`: "Requesting
  emergency relief goods!"); 11 are in scene archives (`scene\cf0320.a`:
  "We have to draw them to our world,"); 5 are runs of bytes in textures
  that only look like words.

The scan is a way of finding text, not a census: debug format strings
read like prose too, short names ("NEEDLE") do not, and words drawn as
pixels are invisible to it. Read the 249 as a list of places to look.
The Japanese *Reloaded* disc gets the same report without the editor's
rows (they are keyed to the USA disc); the prose pattern is English, so
`--scan` says little there.
