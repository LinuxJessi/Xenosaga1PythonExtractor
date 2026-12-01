# A tour of the output

This page shows you what the kit puts on your computer after it has
unpacked your disc, and which folders are worth opening first.

## In short

* The kit makes one folder, `out/`. Inside it are two folders that matter.
* **`out/browse/` is the one for you.** Everything in it opens on a normal
  computer: pictures as PNG, 3D models for Blender, voices and music as
  WAV, cutscenes as MP4, game text as plain text files.
* **`out/dump/` is the one for tools.** It holds the disc's files exactly
  as the game stores them. You only need it if you write your own tools
  or want to change the game.
* Good first stops: the party's models in `browse/models/chain0/char/pc/`,
  the game's places in `browse/models/chain0/map/`, the casino art in
  `browse/textures_png/chain0/tanaka/`, and the 58 full cutscenes in
  `browse/movies/layer1/`.

The counts on this page come from a full run on the USA disc. Yours will
be the same.

## Step by step

1. **Unpack the disc.** In the app, use the **Extract assets** card and
   press **Extract**. From a terminal:

   ```sh
   python cli.py extract --iso "Xenosaga Episode I (USA).iso" --out out/ --code
   ```

   This copies every file off your disc image (a copy of your game disc
   as one file) into `out/dump/`. `--code` also copies the game's
   program files.
2. **Pull out the cutscene scripts** (optional). In the app, use
   **Lift Java event scripts** and press **Lift classes**. From a
   terminal:

   ```sh
   python cli.py classes --iso "Xenosaga Episode I (USA).iso" --out out/
   ```

   This writes the game's cutscene scripts, which are real Java programs,
   to `out/browse/classes/`. [JAVA.md](JAVA.md) explains them.
3. **Convert everything into files you can open.** In the app, use
   **Convert for browsing** and press **Convert**. You can untick the kinds
   you don't want. From a terminal:

   ```sh
   python cli.py browse --out out/
   ```

   This fills `out/browse/` with PNGs, models, WAVs, MP4s and text.
   Movies need ffmpeg (a free video tool) installed; without it they are
   skipped.
4. **Open `out/browse/`** and look around. The table below says what each
   folder holds.

## `browse/` — the folder you actually open

```
out/
  dump/       the disc, unpacked: 8,980 files as the game addresses them
  browse/     the same assets converted to formats your desktop opens
  manifest.csv        one row per extracted object (9,000 rows)
  browse/classes_manifest.csv   one row per lifted Java class
```

Rule of thumb: **`dump/` is for tools, `browse/` is for people.** Everything
in `browse/` is made from `dump/` by the decoders described in
[FORMATS.md](FORMATS.md).

Each kind of conversion writes its own folder inside `browse/`, and keeps
the same sub-folders as `dump/`, so a file is easy to find in both:

| Directory | Count | From | Open with |
|---|---|---|---|
| `textures_png/` | 1,269 PNGs | `.xtx` (+ sibling `.lex` palettes) | anything |
| `models/` | 1,317 `.glb` | `.lex` + its atlas (embedded) | Blender (File ▸ Import ▸ glTF 2.0), any glTF viewer |
| `textures_png/_embedded/` | 1,363 PNGs (+ CSV manifest) | XTX blobs inside `.esd`/`.esp`/`.a`/`.bin`/`.npr`/`.rbg`/`.bxx` (ARX-packed members decompressed) | anything |
| `audio/` | 104 WAVs | `.vds`/`.vdm`/`.vda` streams | anything |
| `soundbanks/` | per-bank WAVs + `smd_catalog.csv` | `.swd`/`.smd` | anything |
| `text/` | 588 UTF-8 files + 6 sniffed string tables | Shift-JIS `.txt`, text-bearing `.dat`/`.info`/`.res`/… | your editor |
| `movies/` | 247 MP4s | `.pss`/`.ipu` (needs ffmpeg) | anything |
| `images/` | 13 JPEGs + PS2ICON3D sections | `.jpg`, `hdd.res` | anything |
| `classes/` | ~2,200 `.class` | `.evt` FL00 containers | `javap -c -p`, CFR, Krakatau |
| `code/` | 19 binaries | ISO filesystem (`--code`) | Ghidra / readelf |

A `.glb` file is a 3D model file that Blender and most 3D apps open. A
texture is the painted picture wrapped around a model.

### Worth opening first

* **`models/chain0/char/pc/`** — the party as `.glb` files, ready for
  Blender. See [BLENDER.md](BLENDER.md).
* **`models/chain0/map/`** — the 248 rooms and areas of the game, one
  `.glb` each. `MC_KUK02.glb` is a café under a monorail, and
  `MC_DYU04.glb` a ship's bridge with `DURANDAL` on its signs. Pictures of
  ten of them are in [MODELS.md](MODELS.md#maps).
* **`textures_png/chain0/tanaka/`** — 109 casino graphics: slot reels,
  poker tables, card faces. This whole folder shipped on the disc under a
  staff member's name (more on that below).
* **`textures_png/chain0/carddata/`** — all 117 card-game faces.
* **`textures_png/_embedded/`** — a second set of pictures, found hidden
  inside other files: battle-effect sheets, art from the scene archives,
  and the title, menu and help screens. More detail is in
  [the embedded-texture notes](#the-embedded-textures) below.
* **`text/chain0/karakama/evtitem.dat.strings.txt`** — every event-item
  description. **`text/chain0/tanaka/CASINO.res.strings.txt`** — the casino
  dialogue. The `nisimori/*.info.strings.txt` developer settings files
  keep their original Japanese comments (EUC-JP, detected automatically).
* **`audio/chain1/sound/vda/`** — every streamed voice line and cutscene
  sound mix as a 48 kHz stereo WAV.
* **`soundbanks/smd_catalog.csv`** — a list of every music track with the
  information stored inside it. The titled ones credit
  `Yasunori Mitsuda / PROCYON STUDIO` inside the retail files.
* **`text/chain0/scene/`** — event text with the developers' Japanese
  comments still in it (see [FINDS.md](FINDS.md) for the best ones).
* **`movies/layer1/`** — the 58 real cutscenes as MP4. Movies with sound
  also get a `name.video.mp4` and a `name.audio.wav` copy, so you can swap
  the voices (undub or redub).
* **`code/`** — the game's program files: `SLUS_204.69` (unstripped, so the
  function names are still inside), five `OV*.OVL` overlays (also
  unstripped), and 13 IOP modules, including the PS2 hard-disk and network
  drivers (`DEV9.IRX`, `HDD.IRX`, `PFS.IRX`, `SMAP.IRX`).

## The three areas of `dump/`

The game keeps its files in three groups, and the kit keeps that split.
"Chain" is the game's own word for one group of files with its own index.

### `dump/chain0/` — the game's `data\` tree (8,573 files)

This is the world: models, textures, scripts, menus, sound. The game's own
path names (`data\scene\ST0010.evt`) match this folder tree one for one.

| Directory | Files | What it is |
|---|---|---|
| `scene/` | 1,066 | field/event scripts — `ST####.evt` (Java! see [JAVA.md](JAVA.md)) plus decoded-text `.txt` companions with live dev comments |
| `char/` | 868 | playable/NPC character models (`.lex` mesh, `.xtx` texture, `.jnt` skeleton) |
| `obj/` | 799 | scene props (`aobj###/…`) |
| `map/` | 704 | field geometry, `MC_<zone><nn>` naming — zones VOK (Woglinde), DYU, ELS (Elsa), KUK (Kukai), UTA |
| `sound/` | 680 | `.SMD` sequences / `.SWD` wave banks / `.SED` SFX banks (Procyon Studio formats) |
| `carddata/` | 393 | the card-game database + 117 card face textures |
| `umn/` | 348 | U.M.N. email/database mode: `.uml` entries, `event##.txt` dialogue |
| `weapon/` | 261 | weapon models |
| `enemy/` | 279 | enemy models |
| `motion/` | 176 | animation packs (`.fpk`) |
| `movie/` | 131 | small in-engine `.ipu` clips (`movie/small/mvs####.ipu`) |
| `robo/` | 65 | A.G.W.S. mechs |
| `texture/` | 78 | shared textures |

Loose files at the top worth opening: `title.jpg` and `monologo.jpg`
(ordinary JPEGs), `namco.ipu` and `logo_msi.ipu` (the boot logos),
`base.evt` and `system.evt` (the Java runtime the game carries with it),
and `hdd.res` (resources for installing to the PS2 hard disk).

**The eight staff folders.** Episode I's build system copied each
developer's personal working folder straight onto the retail disc. See
[FINDS.md](FINDS.md) for the full story. The short version:

| Folder | Files | Owner's beat |
|---|---|---|
| `simajiri/` | 1,227 | particle effects — 1,051 `.esd` + 170 `.esp` scripts |
| `yamamoto/` | 1,211 | battle data (1,195 `.bin` stat tables, one per character) + battle BGM + a few movies |
| `tanaka/` | 110 | **the casino** — slots, poker, card art (`slot_1.xtx`, `poker_1.xtx`, `CASINO.res`) |
| `matumoto/` | 88 | per-zone map parameter `.dat` files (incl. `MC_TEST.dat` and `testes.dat`) |
| `nisimori/` | 42 | battle result/announce UI (`.bxx`, `.rbg` backgrounds) |
| `endou/` | 24 | menus, shop, skill tree, save screen (`savemap.bin`, `shopdata.bin`, `etree.bin`) |
| `yajima/` | 11 | title & game-over screens (`gameov.jpg`, `end.jpg`, `gameover.vds`) |
| `karakama/` | 2 | event items (`evtitem.dat`, `itembox.dat`) |

### `dump/chain1/` — streaming data (349 files)

These are the files the game reads while it plays a scene: voices,
cutscene scripts and their motion.

| Directory | Files | What it is |
|---|---|---|
| `sound/vda/` | 103 | streamed voice/cutscene audio (`s######.vda`) |
| `mtnpack/` | 109 | per-cutscene motion packs (`SCE#####.arc` + `.fpk` pairs) |
| `scene/` | 92 | cutscene Java scripts (`SCE#####.evt`, chapter-numbered) |
| `movie/mpeg2/` | 45 | video-only `.pss` movies |

### `dump/layer1/` — the hidden half of the disc (58 files, 3.9 GB)

The disc is a dual-layer DVD, but its file list only describes the first
layer. The whole second layer is movies, found by their position on the
disc and invisible to normal disc tools. `carve.py` finds them without any
index.

The file names record where each movie starts on the disc
(`layer1_047_lba3551180.pss`), so they can be matched to real titles later
from the game's playback code. Sizes run from 2.5 MB (`_045`) to 208 MB
(`_047`). These are the full-quality cutscenes **with sound**. VLC or
ffplay play the video as it is, and `browse --kinds movies` turns them into
proper MP4s.

## The embedded textures

`textures_png/_embedded/` is the second big set of pictures. It holds
battle-effect sheets from the `.esd`/`.esp` effect libraries, scene-archive
art from `.a` files, and the title/menu/help UI from the NLNK/NBGL/NBXX
containers (`title.npr`, `help.npr`, the `.rbg` room backdrops).

* Each PNG is named `<carrier>_<hex offset>.png`: the file it was found
  in, and where in that file.
* `browse/embedded_textures.csv` lists every find, including pictures
  skipped because they are byte-identical copies of a texture already
  decoded.
* `packed` = `arx` marks pictures that only appear after the kit unpacks
  a compressed (ARX) part in place, which happens in the `scene/cf*.a`
  archives. Those 603 are each scene's private copies of NPC, enemy,
  object and map textures. Every one is byte-identical to a standalone
  `.xtx`, so the CSV records them as duplicates. That makes the CSV a
  per-scene map of where each texture is used. (An older build reported
  these rows as "undecodable".)

## The manifests

The manifests are spreadsheets (CSV files) that list everything the kit
pulled out. You can open them in any spreadsheet app.

**`manifest.csv`** (9,000 rows) — columns
`area,path,sector,size,compressed,usize,bigfile,bigfile_offset`. `area` is
one of `chain0` (8,573) / `chain1` (349) / `layer1` (58) / `code` (19).
`compressed=1` marks the 2,095 ARX-compressed entries (`usize` = their
uncompressed size). `sector`/`bigfile`/`bigfile_offset` let you find any
object again in the raw disc image. `verify --out out/` (the **Verify
extraction** card in the app) re-checks every row.

**`browse/classes_manifest.csv`** — columns
`area,evt,class,offset,size,sha1,written`: which `.evt` container each Java
class came from, at what offset, with a content hash. A class that appears
in several containers is written once (matched by sha1). Two classes with
the same name but different bytecode get a `__<sha8>` suffix.

## Recipes

Small terminal commands for common questions:

```sh
# What's the biggest thing on the disc?
sort -t, -k4 -rn out/manifest.csv | head

# Find every file for one character
grep 'char\\\\kosmos' out/manifest.csv

# Read a cutscene script (after `classes` — the tree is flat, inner classes
# as Scene$Inner.class; engine classes under xeno/ and java/lang/)
javap -c -p "out/browse/classes/SCE01012.class"

# Which scenes reference a given voice file? (constant pools are searchable text)
grep -rl 's190024' out/browse/classes/

# Re-decode voice at a different rate for comparison
python cli.py browse --out out/ --kinds audio --rate 44100

# Just the casino art
python cli.py browse --out out/ --kinds textures   # then open browse/textures_png/chain0/tanaka/
```

## Where to go next

For byte-level format details behind all of this, see
[FORMATS.md](FORMATS.md). For the disc's oddities and leftovers, see
[FINDS.md](FINDS.md). For the Java event system, see [JAVA.md](JAVA.md).
