# Updates

Newest first: what changed, why, and what it means for you.

## 2026-12-01 — Play in PCSX2: see a line in the game

* **▶ In game** on a line (and **▶ Play in PCSX2…** in the Build drawer)
  starts PCSX2 on your patched disc at a checkpoint near that line; when
  the project changed since the last build, Build runs first. Checkpoints
  are PCSX2 save states from your own retail disc: record them while you
  play (PINE on; one per new map), take one on demand, or import PCSX2's
  own slots. The kit picks the newest checkpoint from just before the
  line's scene was in memory and brings a copy of it up to date with the
  patched disc. [TRANSLATION-EDITOR](TRANSLATION-EDITOR.md#play-in-pcsx2).
* Recording can be started together with PCSX2: it waits while the BIOS
  starts instead of stopping.
* **New requirement: `zstandard`** (PCSX2 compresses its states with it).
  The launchers install it on the next start; with your own Python, run
  `python -m pip install -r requirements.txt`.
* Checked so far against save states (memory read back), not yet by
  playing a line on screen; the same feature was seen working in the
  Episode II and III kits.

## 2026-11-30 — a moved cutscene container plays: the 16 sectors of layer 1

**What went wrong.** When a translation made a scene's script container
bigger than its place on the disc, the build moved the container to the
end of the image. The scene then never started. The first cutscene's
container, `SCE01001.evt`, has 426 spare bytes, so a few long lines were
enough.

**The cause.** The build wrote the container's new place into the table
of contents 16 sectors short. The disc has two layers, and from the
second layer on the console counts sectors 16 ahead of the image file.
The disc's own CD/DVD driver takes 16 off every sector number at or past
the first one of layer 1 (`CDVDMAN` in `IOP\IOPRP24D.IMG`, the routine
that logs `sceCdLsnDualChg`). The end of the image is layer 1.
`SCE01001.evt` belongs to a table of contents on layer 0. So the game
asked for the container and got the 16 sectors before it, then all of
the container but its last 16 sectors. That is no script, and the scene
did not start. Inside one layer the two counts agree, which is why
nothing else ever showed it.

**The fix.** A moved object's sector in the table of contents is now the
console's number: the image sector plus 16, for an object of chain 0 or 1
(`repack.patch_iso`). The kit's readers convert the same way
(`IsoImage.lsn_of` / `sector_of` in `iso9660.py`, used by `chains.py` and
`repack.py`). The same error was in `repack.relocate_fs_file`, which
moves a grown overlay such as `OV01.OVL`: its directory record now holds
the image sector plus 16. `repack.console_read` works every moved
object's address out a second way, from the raw volume descriptors, and
the build stops if the two disagree.

**Seen in the game** (PCSX2 2.9.175, New Game, the two opening movies
skipped, then the first cutscene):

* `SCE01001.evt` with its retail bytes, moved to the end of the image
  with the old sector: the scene does not start. This shows the move
  alone was the cause, not the longer text.
* The same image with 16 added to that one sector: the scene plays.
* The Polish project with eleven long lines (the container grows by 504
  bytes and is moved to sector 4,134,912), built by `cli.py tx-build`
  after the fix: the scene starts, the Polish subtitles play, two of the
  long lines were seen, and the first field window follows.
* The same project with five long field lines added, so that the first
  field map's container `ST0210.evt` (chain 0) is moved too: the first
  cutscene starts, and the first field windows show the long Polish
  text, page after page.
* `OV01.OVL` with its retail bytes, moved to the end of the image: with
  the old record the emulator stops after New Game (`TLB Miss,
  pc=0xa80010`), with the new record the first cutscene plays.

**Not seen in the game:** a moved container of chain 2, any scene after
the first cutscene and the first field map, the right-aligned Arabic
project of 2026-11-28 built again, and a console or a burned disc.

**Found on the way: a subtitle with too many lines waits for a button.**
Two of the long test lines were three lines whose first line was wider
than the window. The game wrapped them to four lines, showed three and a
▼, and waited for ○. The scene went on behind the window. The editor's
width guide and its *too many lines* warning are the tools for this.

**Found on the way: one scene's script file may not pass 184,320 bytes.**
The game reads a scene's container whole into a room of 0x2D000 bytes
(`SCRIPT_init`, `loadScriptCD2` in `SLUS_204.69`), and nothing in the game
checks the size. The largest container on the disc, `SCE03003D.evt`, has
171,810 bytes. Build now stops before it writes anything when a
translation takes a container past the room. The message names the scene
and the bytes over, and says to shorten lines of that scene
(`txfam_evt.container_problems`). This limit is read from the executable.
A container over it was not tried in the game. The check runs in Build;
the editor's row checker does not show it.

**What it means for you.** Build your project again. An image built
before this date whose log has a line with *relocated to sector* does
not play the scenes of those containers. The kit reads such an image the
way the game does, so the moved objects of an old image no longer read
back; build from the untouched disc, as Build always does.

Details: [FORMATS.md](FORMATS.md), *Sector numbers from layer 1 on*.
New self-tests: `python3 repack.py selftest` (no disc; hand-made one- and
two-layer images; part of `cli.py self-test`), and new checks in
`python3 txfam_evt.py selftest --iso RETAIL` and
`python3 txbuild.py selftest --iso RETAIL`.

## 2026-11-30 — translation editor: left-aligned right-to-left text, font choice, size of added letters

**Right-to-left dialogue is left-aligned by default.** Language setup used
to turn right alignment on for Arabic, Hebrew, N'Ko and every other
right-to-left language. Right alignment pads each line with spaces, so the
script files grow. Now a right-to-left project is left-aligned. Right
alignment is on only when the project says `"align": "right"`: the box
*right-align dialogue* in Language setup, with Advanced on. A caution
stands beside the box, and the build log repeats it. A project made
earlier may still hold `"align": "right"`: open Set up…, turn Advanced on
and untick the box.

**The font list starts with a plain face again.** For every Latin-script
language the list put Palatino, a serif face, first. The preference word
"Latin" matched inside "Palatino". A font now counts as named after a
language or a script only by whole words of its name
(`txserver._named_after`, the rule of the Episode II and III kits). On this
Mac the list for Polish now starts Helvetica Neue, Helvetica, Arial.

**Added Latin letters are the size of the game's own letters.** Polish,
Czech, Turkish and the other languages marked *a few letters from a font*
get those letters from your font. They were drawn at one size for both
game fonts: right beside the thin letters of the field window and menus,
2 px too tall and half as wide beside the bold letters of the cutscene
subtitles. The build now measures the letter x of each game font on the
disc and the x of your font file, and draws each added letter once per
game font at that font's height, baseline and width
(`txtarget.latin_fit`). A project that names `px` or `baseline` keeps its
own size. French, Spanish and German add no letter on this disc: its font
already has œ Œ Ÿ. Other scripts build the same bytes as before (ten
languages compared).

**Seen in the game** (PCSX2 2.9.175, discs built by `cli.py tx-build`):

* Polish with Arial: the load screen's title bar and message, the first
  cutscene's subtitles and the first field window. ą ć ę ł ń ś ź ż and Ł
  stand on the baseline of the game's letters at their height. In the
  subtitles they are lighter than the bold letters beside them.
* Arabic with the new default: the same three places. The first cutscene
  starts and its subtitles play.

**Found on the way: a moved cutscene container stops its scene.** The
first cutscene's container, `SCE01001.evt`, has 426 spare bytes on the
disc. A Polish project with eleven long lines grew it by 504 bytes, with
no padding at all. The build moved it to the end of the image, and after
New Game the scene did not start. The game stayed in the alley map with
the radar. That is what the right-aligned Arabic project showed on
2026-11-28. So the moved container is the cause, and padding is one way to
reach it. The cause was found and fixed the same day: see the entry above.

**Not seen in the game:** other fonts than Arial for the added letters,
other languages than Polish, a wide letter squeezed into its slot, and a
right-aligned project on this date.

Details: [TRANSLATION-EDITOR.md](TRANSLATION-EDITOR.md#letters-added-to-the-games-latin).
New self-tests are in `python3 txtarget.py selftest --iso RETAIL` and
`python3 txserver.py selftest`.

## 2026-11-28 — joining letters meet in the game

**The gap.** In a translated build, joined Arabic letters stood 2 px apart
in the game. The shaping was right. The spacing was not. The game's
printer (`xglFontFlushCore`) draws each proportional letter from one column
left of its ink to one column right of it, and moves the pen by that
width. So every letter carries a blank column on each side. The same was
found in Episodes II and III. Here it is read from this game's own code and
was seen in PCSX2 in a disc built before the change.

**The fix.** For a joining script the build now asks the font which sides
of each glyph join a neighbour. On those sides the ink goes onto the drawn
edge column and the advance shrinks by one. Sides that do not join keep
their blank column, so alef, dal, reh, waw, the comma and the full stop do
not touch the next letter. It is on by default for Arabic, Syriac, N'Ko,
Adlam, Mandaic, Hanifi Rohingya, Mongolian, Devanagari, Bengali and
Gurmukhi. A project can turn it off with `"tight": false` in its target,
or with the new box *letters touch (joining scripts)* in Language setup
(Advanced). Languages that do not join build the same bytes as before:
Russian, Cherokee and Hebrew test projects gave identical discs.

**The preview.** *Try it* and the line preview now draw only the columns
the printer draws, and the sides of a glyph no longer depend on which
other lines are in the project. A line previewed alone is drawn pixel for
pixel as the built disc draws it (18 of 18 rows, for Arabic and for N'Ko).

**Seen in the game** (PCSX2 2.9.175, discs built by the editor's build):
Arabic and N'Ko in the load screen, the first cutscene's subtitles and the
first field window. Joins are continuous and nothing is cut.

![Arabic before and after, and N'Ko, in the cutscene, the field window and the load screen](images/ingame-xs1-arabic-nko-joined.png)

**What it does not reach.** A glyph that overflows into a kanji cell, a
mail body (fixed 10 px boxes) and the battle grid (10 px cells) are not
spaced by the metrics, so letters there still stand apart. Details, and
what was only checked in a render: [TRANSLATION-EDITOR.md](TRANSLATION-EDITOR.md#joining-letters).

New self-tests: `python3 glyphs.py --self-test` and
`python3 langpack.py --self-test`.

## 2026-11-26 — hair and cloth move, legs follow the game more closely

**Hair and cloth are simulated.** The clips store nothing for them. The
game runs the chains from `JNT_hairID` to the end of the secondary
blocks through `EXM_CalcExMotion` while it plays, with the per-skeleton types
and collision tables `EXM_PresetHair` picks from the `.jnt` name. The
kit now has a port of that code (`fcv.simulate`, `fcv.exm_step`): two
ticks a frame, gravity, the pull back toward the stiff chain, link
length, the floor, sphere and capsule collision, and the turn of each
link toward the next. The chains settle for 120 ticks before the first
frame, and a looping clip is played through once first. The result is
baked into the actions like the legs. This is what brings back KOS-MOS's
back hair in the run: left at rest it was welded to her head, and when
she tipped her head back it sank into her back. Not followed: wind (off
by default in the game) and the hip sway. The simulation has not been
compared with the running game.

**Skirts and coats move too.** Chains the game treats as skirts were left
at rest at first, so legs walked through skirts, dresses and coats. They
now go through a port of `EXM_CheckSkirtCollision`, which keeps each joint
out of the cone the legs sweep. The port also brings every skirt type's
flags and each skeleton's skirt sizes over from `EXM_PresetHair`, plus
Jr.'s coat width (`AdjustJrCoatWidth`). Jr.'s coat now swings clear of his
legs: in field clip 2 its closest approach goes from 1.8 cm to 5.5 cm, and
the disc self-test checks it. Elly, Helmer, Kevin, Virgil, Shion's
alternate outfit, MOMO's second outfit and about a dozen NPCs have skirt
chains too. KOS-MOS and Shion's usual outfit have none. The front page
shows Jr. running with his coat (`docs/images/front/motion-jr-run.gif`),
and [BLENDER.md](BLENDER.md#a-moving-model-step-by-step) now has a
step-by-step guide from the disc to a character playing its clips in
Blender, checked against what Blender 5.4's importer does with the files.
The motion GIFs are re-rendered with Blender's Dithered transparency: with
the importer's default (Blended), Blender drew the inner layers of
KOS-MOS's hair over the outer ones, which looked like holes in her hair.
The mesh was whole; the guide now says how to switch.

**Legs and other pose fixes from the decomp.** Body blocks are now read
and built the way `JNT_getVal` and `JNT_constructMatrix` do it, not
`JNT_getVal2`, which in normal play the game uses only for the blocks
after hair and cloth. The visible change is the legs: in a two-link chain without a
pivot the chain root now takes the first link's X rotation and scale
before the bend, as `JNT_constructMatrix` does (0x310158 to 0x310168),
which turns the thighs and moves the knees; the feet stay on their
targets. The root block's flag is read when mask bit
7 is set, as the game reads it. Blocks after hair and cloth follow
`JNT_getVal2`'s own rules (a missing scale component is kept from the
block before; the record they read is the one after the body's). A block
that a clip scales unevenly, with a child turned against it, cannot be
written as a translation, rotation and scale under its parent in glTF;
the blocks under it are now hung off the skeleton node and keyed in
skeleton space (`boss_017`, `guno_013`; no party clip), and the `.glb`
read back matches the posed matrices.

**Robustness.** A clip's key stream ends where the game's does, at a
0xFFFF record or at any record that is not type 4, and bytes after it are
allowed (`motion --sweep` still requires every clip to end on its last
byte; all 4,147 do). A record that runs past its clip is an error, not a
crash. One clip that cannot be posed no longer costs the rest of the
pack its animations. A bad slot list (`#x`, `#`, `#1,`) or a slot the
pack does not have is an error with exit code 2, and `model` and
`motion` exit with 1 when a named clip or a pack could not be read.

**Pairing by the game's key.** A clip is attached to a skeleton when the
32-bit key the game makes from the 8-byte name field matches (u32 word
0 · 31 + u32 word 1), not when the names compare equal; on the USA disc
the two give the same pairs. Only the body records now have to line up
with their blocks: the records after the body's are not read at their
own index (see [MOTION.md](MOTION.md), "Hair and cloth"). That second
change adds 14 clips: 3,833 pair (3,819 before), in 6,876
clip-skeleton pairs, all posed by `motion --sweep`, and no clip lost
its pairing. In the default `motion\` packs the new ones are `boss_029`
#0 and `guno_012` #29 and #30; `browse --kinds models` now gives 171
models motion, 2,611 actions in all.

## 2026-11-21 — environments: all 248 maps, and five reader faults they showed

**What you get.** Every map on the disc now comes out as a `.glb` that looks
like the place: `browse --kinds models` writes all 248 under
`models/chain0/map/`, and `cli.py model --dump out/dump --path
'map\MC_KUK02.lex' --out MC_KUK02.glb` writes one. Six are pictured on the
front page and ten in [MODELS.md](MODELS.md#maps), each rendered in Blender
from the kit's own file by `docs/gallery/make_maps.sh`.

**What was wrong.** The maps converted before, 246 of 248, and nobody had
looked at them. Rendered, many were smeared or patchwork. The causes, all
in how `lex.py` read a material or a vertex batch:

* A material's rectangle is a GS `CLAMP` register value. Two of its fields
  were read short, so a rectangle starting below row 255 came out 256 rows
  too tall (184 maps), and the texture decoder painted its palette over
  the textures above. Rectangles that clamp on one axis and repeat on the
  other were unreadable.
* A paletted material whose palette sits in the last rows of the canvas
  was taken for true colour (22 maps). The pixel format in the material's
  `TEX0` value now decides.
* `MC_DYU04` and `MC_DYU04B` send a normal with each V coordinate; V was
  read from the wrong float, and every textured triangle was smeared.
* `MC_UMN01` and `MC_UMN02` send each batch as one upload and came out
  empty.
* Triangles of a repeating texture that run past its rectangle showed the
  neighbouring textures. Such a material now gets its rectangle as a small
  image of its own, set to repeat.

Vertex format 0x30 (six glass meshes in two maps) is read as well.

**This changes other models too.** The same rules read every model. Of the
1,317 `.glb` files, 775 differ from before: 215 maps, 218 characters, 173
objects, 71 weapons, 56 enemies, 22 mechs and 20 others. For characters
the difference is almost always the extra small images for repeating
materials; Ziggy and chaos were rendered before and after and look the
same. 143 non-map textures decode differently (59 object, 30 enemy, 27
weapon, 16 mech, 11 character): mostly 16-row strips, now read one strip
lower, where the wrap puts them, and on some enemies, mechs and weapons
the same cut-short rectangles as on maps. A texture you exported earlier
may differ in those places.

**How it was checked.** Every `.lex` on the USA disc was converted before
and after (1,315 files before, 1,317 after; 5,150,499 triangles before,
5,175,383 after; no file lost a triangle). On `MC_DYU04` all 19,560
textured triangles sit inside their rectangle. `self-test` has two new
checks without a disc and one with it (three maps convert whole; it passes
on the *Reloaded* disc as well). The pictures were judged by eye:
lettering reads the right way round (`DURANDAL`, `Unus Mundus Network`),
floors and roofs tile. **Nothing was compared with the running game.**

**Still open.** `MC_GUN08` has no texture file and comes out untextured;
4-bit textures in two maps; a sphere of noise beside two bridges. The list
is in [MODELS.md](MODELS.md#what-is-still-open-on-maps).

## 2026-11-21 — the models move

**Motion is decoded.** The `.fpk` packs in `motion\`, `mtnpack\` and
`nisimori\` hold the game's animation as `FCV` clips, and the kit now
reads them the way the executable does (it keeps its function names;
the reader follows `FCV2_getPackValue`, `JNT_getVal` and
`JNT_constructMatrix`). Every clip on
the disc reads to its last byte: 4,147 clips, 710,304 frames, on the USA
disc and on *Reloaded* alike.

**What you get.** `browse --kinds models` writes each model with the
clips made for its skeleton as Blender actions (`kosmos.glb` has 37;
since the 2026-11-26 changes above, 171 models get motion, 2,611 actions
in all).
`python cli.py model` writes one model with the packs and slots you
choose, and `python cli.py motion` lists a pack or reads them all. Two
new cards in the app do the same. The legs are solved toward their foot
targets every frame, as the game solves them, and baked at 30 keys a
second.

**Faces follow the head.** A merged face used to be bound to the
armature's root, which nobody noticed while nothing moved. It now hangs
on the head block the game attaches it to.

**Not done:** nothing has been compared with the running game; hair and
cloth, which the game simulates, were left at rest in this first version
(simulated since 2026-11-26, see above); faces do not animate; cutscene
packs are attached only when you name them.
[MOTION.md](MOTION.md) has the format, the checks and the commands that
made the pictures on the front page.

## 2026-11-21 — the translation editor, and a guide anyone can follow

**A translation editor in the app.** One page lists every string a
translator might want (about 14,500 visible lines: dialogue, names,
choices, U.M.N. mail, database and chat, items, skills, enemies, menus,
battle words, cards, casino, battle quotes), sorted by where it appears
in the game or by who says it. You type next to the English, each line
is checked as you go and drawn with the game's own font, and **Build**
writes a patched copy of the disc and reads every line back out of it.
The retail image is only ever read. 382 languages are in the Language
setup; letters the game's font lacks are drawn from a font on your
computer, right-to-left scripts included. Projects are small JSON files
with automatic backups and named checkpoints.

**Start here:** [TRANSLATING.md](TRANSLATING.md) is a new step-by-step
guide written for people who have never done this, with pictures, a
table for every message you can meet and a list of the words used.
[TRANSLATION-EDITOR.md](TRANSLATION-EDITOR.md) stays the full reference.

**Length guides.** Most text has no hard limit on the disc, so nothing
used to say when a translation was too long for its box. The checker
now shows each translation's drawn length against the original, offers
**Wrap to fit** when a line is wider than its box, and warns when a
text is longer than anything the original game shows in that kind of
box.

**One project, one language.** A project's language is locked once it
holds a translated line; another language is another project.

**From an outside review of the editor's code** (GPT-6.2 Astra, each
finding checked by hand before it was acted on): a finished build now
replaces an existing output in one step instead of deleting it first;
the build lock no longer probes the other process on Windows, where
that probe is not harmless; `lang encode` refuses to write into its own
input folder; Hanifi Rohingya is right-to-left; a language note with a
`|` in it is no longer cut short; two display glitches (a stray "null"
in the Language setup, a raw error list under the preview) are gone.
Not yet fixed, and listed in the guide's known gaps: Persian text with
the zero-width non-joiner is refused. Nothing built by the editor has
been played through in the emulator yet; every build is verified by
reading the disc back.

## 2026-11-21 — dialogue, text coverage, texture import, Unicode bidi

The four things the parity pass below left open. All of them are checked
by reading discs (the USA image and the Japanese *Reloaded* one) and
patched copies back; **none has been looked at in the game or an
emulator yet.**

**`python cli.py dialogue --iso GAME.iso --out lines/`** and a
**Dialogue** card: a transcript per scene container with only what a
script draws, in the order its code runs it, with speakers, choices,
the story flags it tests, its jumps to other scenes and the sound stream
each voiced line starts. 10,561 lines and 1,173 choices on the USA disc,
in about 15 seconds. The scenes are listed by a walk of the scripts' own
jump graph, which starts at the opening (`ev1000` → `ev1010` → the
tutorial map `cf0210` → ...). That is the order the data gives, not a
playthrough: branches are marked and not resolved, and a map's
conversations all sit where the walk first enters the map.
[DIALOGUE.md](DIALOGUE.md) says exactly what is and is not claimed. The
self-test checks that all 9,730 dialogue and choice rows the translation
editor offers are placed in a transcript.

**`python cli.py text-coverage --iso GAME.iso [--scan]`** and a **Text
coverage** card: every place the disc keeps text a player reads, counted
from the image with the tools' own code, and what writes each one back.
`--scan` measures the other side: it reads every object and the
executables for English prose and checks each run against the tools.
On the USA disc, of 13,583 runs, 12,419 are inside the export trees, 915
more are only in the translation editor's catalog (the fixed-size
tables), and **249 are in no tool**. 221 of those are strings in the
executables that `ovl-export` does not list, the save prompts among
them ("Would you like to save?", "Save clear data?"); they start with
control bytes and are a lead for `ovltext.py`, not fixed here.
[MODDING.md](MODDING.md) §10.

**`python cli.py texture-import --iso GAME.iso --tree PNGS --out
MODDED.iso`** and a **Textures: write edited PNGs back** card. Edit the
PNGs `browse` exported; each edited pixel takes the nearest colour of
the palette that colours its region (the sheet's own colours are exact,
palettes are never changed), byte-identical copies of the sheet in other
objects are updated, and every sheet is decoded again and compared with
the plan before anything is written. Edits where the exporter only
guessed the palette are refused unless `--guessed`. Copies inside the
compressed members of scene archives are listed and not written.
`--verify-roundtrip` is the proof on real sheets: on a sample of 40,
all 40 write back byte-identical and import their own decode as no
change, 99.98% of pixels are explained, and 23 of 27 test edits landed
(4 refused, with reasons). One real edit of `char\pc\kosmos.xtx` was
written into a copy of the image and read back as planned, the battle
bundle `yamamoto\pc\kosmos.bin` updated with it; three copies in scene
archives were reported as not written. [MODDING.md](MODDING.md) §9.

**Right-to-left ordering is the Unicode algorithm now.** `lang encode`
and the translation editor's builds order mixed lines with the same
UAX #9 code as the Episode III kit (`bidi_levels`, `reorder`), resolved
per character over the whole paragraph before wrapping. 20,000 random
mixed strings give the same levels as that kit's function. Against the
old rule, on a 21-line corpus (two shapers, right-to-left and automatic
direction, three wrap settings: 252 encodings), 222 are identical: the
guide's Arabic example line, the Hebrew and Persian samples, control
codes, wrapping and the left-to-right scripts. Three lines change, each
toward what the standard says: `KOS-MOS (3).` inside an Arabic sentence
(was `.(KOS-MOS (3`, an unbalanced bracket; now `.KOS-MOS (3)`), `HP 50%`
(the percent sign stays with its number), and `«…»` under the built-in
shaper (now mirrored, as HarfBuzz already did). A project forced
left-to-right that holds Arabic words (`--ltr`) changes more: there the
old rule left numbers and punctuation between Arabic words where they
were typed, the standard reverses them with the Arabic run. The source
text of the Arabic line seen running on the LANGTEST disc is not in this
workspace, so that exact line could not be re-encoded for a byte
comparison; the documented example of the same shape is unchanged.

**Self-test:** 19 checks without a disc (was 14), 36 with the USA image
(was 28; two to three minutes instead of half a minute), 31 on
*Reloaded*.

**Not done, and why.** The transcripts are not compared against a
recorded playthrough. The texture importer does not rebuild scene
archives. Which texture sheets carry words is not inventoried. Nothing
here is verified in the game.

## 2026-11-21 — `self-test`, `region`, required packages (the three-kit parity pass)

The Episode II and III kits had three things this one lacked. They are
here now, checked on the USA disc and on the Japanese *Reloaded* disc.

**`python cli.py self-test [--iso GAME.iso] [--full]`**, and a **Check the
kit** card in the app. Without a disc it checks that every module and the
three required packages import, round-trips the codecs, and drives every
route of the translation editor's server on a real socket (14 checks, a
second or two). With a disc it re-proves, read-only, what the write path
rests on: the tables of contents parse, the ARX compressor reproduces the
disc's own compressed objects, both fonts and all dialogue containers
rebuild to their retail bytes, and the editor's catalog loads (28 checks,
about half a minute on the USA disc). `--full` recompresses every ARX
object and builds the editor's patched clones in a scratch folder (32
checks). `build.py` now runs the self-test from inside the bundle it just
built.

**`python cli.py region --iso GAME.iso`**, and a **Which disc is this?**
card: the build, the executable's hash, whether its function names are
intact, each chain's object count, and what the kit has been checked with
on that build.

**Packages are required, not optional.** `music-export` used to fall back
to MIDI and SoundFont only when numpy was missing; an app user would have
got the smaller result without being told. numpy now sits beside fontTools
and uharfbuzz as a requirement everywhere: `requirements.txt`, the
launchers, the PyInstaller spec, `build.py` (refuses to build without
them) and the self-test (fails, does not skip).

**Found on the way**

* **The ARX count in the docs was out of date.** `--full` recompressed all
  2,168 compressed objects of the USA disc: 2,165 come out byte-identical
  and three small motion archives differ only in the order of equally
  common words in the header table, at the same size, and decompress to
  the same bytes (`chain1/mtnpack/SCE02004D.arc`, already documented, plus
  `chain2/mtnpack/SCE03031B.arc` and `SCE03050C1.arc`). The "2,094 of
  2,095" in FORMATS.md and MODDING.md was counted before chain 2 was
  found; both pages now give the full figure.
* **The Japanese *Reloaded* disc reads.** `list`, `extract`, `text-export`
  (604 `.txt` + 326 `.uml`), `evt-export` (52,706 strings in 568
  containers), `ovl-export` (6,001 strings) and `font-extract` all run on
  SLPS_290.05, and the read-only self-test passes on it (23 checks; the
  translation editor's disc checks are skipped there, since its rows are
  keyed to the USA disc). The README no longer says other discs are
  untested. Nothing written from that disc has been booted.
* **The release workflow installed only numpy.** With fontTools and
  uharfbuzz required by the spec, the next tagged build would have stopped
  at "not installed in the build environment". It now installs
  `requirements.txt`.
* `cli.py` prints UTF-8 on any console code page (the Episode II kit's
  first Windows build crashed on a cp1252 console).
* New page: [MODELS.md](MODELS.md), the counterpart of the other kits'.

**Checked how.** `self-test` from source with and without the USA image and
with `--full`; on the *Reloaded* image; and from a bundle built with
PyInstaller on macOS into a scratch folder (`xeno-cli self-test`: 14 of 14).
The Windows bundle has not been built with these changes.

**Still behind the other kits** when this entry was written: dialogue in
play order, a text-coverage report, a general texture importer, the
right-to-left ordering of mixed lines (all four are in the entry
"dialogue, text coverage, texture import, Unicode bidi" above), and
motion (the FCV clips are located, their keys not decoded), which is
still open.

## 2026-10-15, later — the movie band is a black bar; the encoder spends the whole slot

Two things the first captures showed. The re-encoded movie was blocky:
the encoder ran with a rate buffer 0.3 × the bitrate, which starved
scene changes, and at 85 % of the slot. It now runs at 95 % of the
video slots' capacity with a Main Level buffer, rate-distortion
macroblock decisions and trellis quantisation (33.9 dB luma above the
band against retail, from 31.1). And the blurred band under the cue
left a soft smear where the English had been; `subs-burn` now covers
the band with a solid black bar to the bottom of the frame (`--mask
0,330,512,118`, `--band black`), which hides the English outright and
costs the encoder nothing, and opens a quarter second early and closes
a quarter second late (`--band-pad`) so the English fade never peeks
out. `--band blur` keeps the old look. The Hindi
tree on the LANGTEST disc now holds all fourteen lines of the tutorial
scene, so "Battle program has been set." and its neighbours are Hindi
too. Captures of both are in SCRIPTS.md.

## 2026-10-15 — menu and battle words, movie subtitles, more scripts on screen

Two gaps the script pipeline still had, both closed and both seen
running on PCSX2 from the LANGTEST disc; the mock-up pictures in
SCRIPTS.md are replaced by captures.

**The executables' strings.** Tech names, `End`, `Menu`, item and skill
descriptions and the field menu's labels are C literals in the five
code overlays (`OV01.OVL`…) and the boot ELF. `ovl-export` writes them
as a third text tree (9,335 referenced strings on the USA disc, found
through pointer words and `lui`/`addiu` pairs with the overlays' own
symbol tables), `ovl-import` writes them back: in place when they fit,
otherwise appended to the overlay's load segment with every reference
repointed, the overlay going to the end of the image if its slot is
full (`--grow`). The memory past the largest overlay is unused on this
disc, which is what makes the append safe; the boot ELF has a bss after
its data and stays in-place only. Georgian (Mkhedruli) tech names,
seven of them relocated past the overlay's old end, are drawn by the
battle bars. The approach follows poketony's XS1KOR, which moved
overlay strings for the Korean disc.

**Movies in any script without libass.** `subs-burn --font` renders each
SRT cue itself — HarfBuzz shaping through the same code as the font
step, white with a black outline — and composites it with ffmpeg's
plain `overlay` filter, covering the band that holds the burned-in
English with a black bar while a cue is up (`--band blur` for the
earlier blur); `--cues DIR` takes hand-drawn PNGs instead.
`subs-template --detect` times a skeleton from the original subtitle
(white pixels with a dark outline next to them, sampled four times a
second). The first Woglinde movie with ten Hindi cues plays in the game.
This too is XS1KOR's plan (fixed rows, outline/shadow/dark spread,
size-guarded re-encode over the untouched audio), re-done with filters
every ffmpeg build has.

**The battle screen's own font.** The command bars and HUD labels are
not drawn with font0/font1 at all: OV01 keeps a 25-column grid of 10×18
cells in the status sheet `yamamoto\stat\stat.xtx` and a 230-byte
lookup table (digits, A–Z, a–z, four punctuation marks). Two-byte codes
draw nothing there, which the first Georgian attempt showed as empty
bars. `statfont scan` paints a translation's letters into the grid's
110 free cells and gives each a byte the table lacks; `statfont encode`
writes the battle strings with those bytes and the rewritten table (an
overlay string like the others) into the tree `ovl-import` takes. KOS-
MOS's tech bars read in Mkhedruli on PCSX2.

**Movie timing, the hard way.** Two more things the first boot taught:
the console's movie player needs a PTS/DTS on nearly every picture (the
retail muxer stamps 1,455 of 1,495), and it reads the container by the
sector, so packs must stay 16,384 bytes with 4,096-byte packets, with
video delivered no more than about 0.3 s ahead of its decode time.
`subs.splice` is now a small muxer that reproduces that shape and
pacing from the original's own stamps; the earlier "omit the stamps"
version hung the game on a black screen. The encoder also runs at the
container's full rate with a proper VBV and trellis (33.9 dB above the
band against retail, up from 31.1 on the first build, which was
visibly blocky).

**Hindi on screen.** The cold open's title, KOS-MOS's program menu,
Allen's question and the Yes/No box, drawn by the game from Kohinoor
Devanagari cells with conjuncts intact. One lesson: the dialogue box
wraps a little under 400 px, so `--width 370` for the kit's own breaks.

New: `ovl-export`, `ovl-import [--grow] [--retail]`, `statfont
extract|scan|encode`, `subs-template --detect`,
`subs-burn --font/--face/--px/--script/--language/--rtl/--cues/--mask/--bottom/--keep-cues`;
GUI cards for the executable strings and the battle font;
`repack.patch_fs_file` / `relocate_fs_file`; FORMATS.md § Code overlays
and § The battle screen's font.

## 2026-10-15 — v1.2.0: the script pipeline, tested on the console

Everything in the October notes below ships as **v1.2.0**: models and
armatures in Blender, the texture fixes, dialogue of any length, the
third chain, the fonts and the new-script pipeline. This entry records
what changed in the script pipeline after the first in-game run.

**Seen running, not just previewed.** A LANGTEST disc built from the
pink-hair example carries an Arabic dialogue line in the Encephalon
cold open and an Amharic U.M.N. mail. PCSX2 draws both from the rebuilt
`font0.tex`: the Arabic joined and right-to-left in the dialogue box,
the Amharic body wrapped at the mail viewer's 400 px, proportional,
with its Latin run and Ethiopic punctuation in place. The pictures are
`docs/images/ingame-*.png`; the full command sequence is
[SCRIPTS.md](SCRIPTS.md) § Worked example. The earlier `preview-*.png`
mock-ups stay in the guide labelled as such.

**Two scripts in one font.** `lang scan --extend glyphset.json` adds a
second script (another TrueType font, another HarfBuzz tag) to the
slots an earlier scan allocated, so Arabic and Ethiopic share one pair
of fonts on the LANGTEST disc: 81 proportional slots used, 80 free.

**Encoder fixes from the first real texts.**

* A token that mixes scripts (an Amharic word glued to a Latin model
  name, a bracket on an Arabic word) is split into runs by class and
  each run encoded by its own rule; before, the whole token went to the
  target script and lost its Latin half.
* Raw C0 controls and `⟦XX⟧` escapes pass through untouched, and the
  leading control sequence of a line is hoisted ahead of any
  right-to-left reordering so mail bodies keep their mode byte.
* The disc's own Japanese-range symbols (■ bullets, box drawing,
  fullwidth forms) are left as they are instead of being re-shaped.
* Leading and trailing spaces survive; lines wrap only at spaces, never
  inside a word; a paragraph with no right-to-left run stays
  left-to-right.

**Still to verify.** Relocation past the image end (`--grow` onto new
sectors) has been read back through the TOC on a scratch copy but not
booted; both LANGTEST objects fit their slots. The mail list's subject
and sender in a new script have not been seen either: a loaded save
keeps the inbox list in RAM and only re-reads the body.

**Driving PCSX2 from a script, for anyone repeating this.** Pad presses
posted to the emulator by process id need a hold of about 300 ms;
shorter taps are dropped at the title screen even though hotkeys land.
The field menu will not open while the character stands on a ladder.

## 2026-10-14 — translation without length limits, and fonts for new scripts

The three walls a translation project hit are gone, and credit for the
first look over each of them goes to poketony's
[XS1KOR](https://github.com/poketony/XS1KOR), the Korean localisation of
the Japanese disc, whose tools showed the shape of the answer; the
implementations here are the kit's own, against the USA disc.

**Dialogue of any length.** `evt-export` / `evt-import` (`evttext.py`)
write every string literal in every scene and cutscene script as a text
line and rebuild the Java classes and their FL00 container around the
translations. An identity rebuild of all 567 containers is byte-exact.
Mails (`.uml`) may grow too: the attached images move and their pointers
follow. And when an object no longer fits its sector allocation,
`--grow` relocates it to the end of the image and repoints its TOC entry
— the engine reads by raw sector, so the place does not matter. Tested
on a scratch copy of the disc: relocated, read back through the TOC,
neighbours untouched, relocated again, shrunk back in place.

**The third chain.** The disc's second layer carries its own ISO9660
volume with `XENOSAGA.20`–`.24`: 266 objects the kit had been reading
only as raw movie sectors, including 89 cutscene scripts and 44 voice
streams. `list`, `extract`, `classes`, text and dialogue export all see
chain 2 now; the raw layer-1 carve is skipped when the chain is there.

**Fonts, exactly.** `font.py` decodes `font0.tex`/`font1.tex` to four
sheets of 20x24 cells and back byte-for-byte, and knows how the
executable addresses them: JIS order with two folds, a 256-cell
proportional block for Latin text with a permuted metrics table, and
`right - left + 3` pixels per glyph. The metrics match the inked columns
of every ASCII glyph, which is how the block was confirmed. The game's
text turns out to be EUC-JP, not Shift-JIS; `textpack` now decodes it as
such (byte-identical for ASCII, correct symbols for the mails' bullets).

**New scripts.** `lang scan` shapes a translated tree with HarfBuzz,
gives each glyph the translation uses a proportional slot (161 free, or
213 if the translation needs no Latin letters) or a kanji cell, and
draws it from a TrueType font into both faces. `lang encode` shapes,
measures, wraps, orders right-to-left lines with embedded Latin runs
kept forward and brackets mirrored, and writes the codes. Previews of
Arabic, Hebrew and Devanagari lines render correctly from the rebuilt
cells, and the screen agrees: on PCSX2 the Encephalon cold open reads
"درس افتراضي" joined and right-to-left, and a U.M.N. mail body in
Amharic wraps and mixes with Latin, both drawn by the game from the
rebuilt fonts (SCRIPTS.md § Worked example has the pictures and the
disc recipe).

New CLI: `evt-export`, `evt-import [--grow]`, `text-import --grow`,
`font-extract`, `font-rebuild`, `lang scan|encode|preview`; GUI cards for
the dialogue and script steps. Optional packages for the TrueType path:
`pip install fonttools uharfbuzz`.

## 2026-10-14 — skeletons: the `.jnt` files decoded, armatures in the game's pose

Models now import into Blender with a real armature instead of a flat
list of joints. The `.jnt` file is a tree of 64-byte nodes: a type
(offset, rotation joint, translate, bone end, name), a parent index, a
local position and three rotation angles. The skin's weight groups are
the rotation joints in order, which checks out on every model tried,
and the face file's own small skeleton comes along for eyes and mouth.

Every bone lands on the mesh, hands and hair included, from the files
alone. The one trap: the three angles are rotations about Z, Y and X in
that order, not X, Y, Z. Read the usual way they give a convincing
T-pose with the hair raised while legs and spine still line up, and
for a while that looked like a missing bind pose. It was settled by
running the game: PCSX2 with PINE enabled, a save state with KOS-MOS on
screen, and a RAM dump that contains the engine's own per-bone matrix
table. Brute-forcing the rotation reading against that table gave an
exact match for Z, Y, X and nothing close for any other reading. The
capture tool (`docs/research/pine_pose.py`) stays in the kit as the way
that was verified; nobody needs to run it. Byte layout and the evidence:
[FORMATS.md](FORMATS.md) § JNT skeletons.

**Eyelashes: solved.** Every character's lash mesh (UV type `0x7F`,
flagged true-colour) draws a small true-colour strip of the atlas that
the decoder had been rendering through a palette: a dark navy gradient
fading to transparent, which the lash polygons stretch into strokes.
The decoder now draws those rects as raw true colour unconditionally
(the coherence guard that protects hair sheets would reject a mostly
transparent strip), and KOS-MOS has her lashes back
(`docs/images/kosmos-face.png`). The long detour through "4-bit sheets"
was wrong: the regions on her atlas that split into two clean 4-bit
images are 8-bit-swizzled data with two images packed per byte by the
artists; read with PCSX2's verified GS 4-bit layout they are noise, so
the game never treats them as 4-bit textures.

## 2026-10-14 — models in Blender, and the texture fixes that came with them

**Models.** `browse` has a new kind, **Models**: every `.lex` on the disc
becomes a `.glb` under `browse/models/` with its texture inside, ready
for Blender (File ▸ Import ▸ glTF 2.0). You get the mesh, normals, UVs,
vertex colours and skin-weight groups; face files are merged into their
bodies and also written alone. The parser (`lex.py`) follows Lakuwu's
xenotool and was checked against it: KOS-MOS comes out at 3,290
triangles and 46 weight groups in both. On the retail disc the run
writes 1,315 `.glb` files (1,145 of them textured) holding 5.15 million
triangles, 663 MB in all, with 104 face files merged into their bodies,
nothing unparsed and six files carrying a warning; 760 of them carry a
posed skeleton. The how-to is [BLENDER.md](BLENDER.md).

**Texture fixes.** Looking at models in Blender showed up four bugs in
the texture decoder, some there since the first release. All fixed:

* *Two-part atlases overwrote themselves.* 42 character textures
  (Cherenkov, Jr., MOMO, Shion and Virgil variants, Van, Joachim and
  more) came out as beige noise because the second half of the image
  was placed on top of the first. The placement rule is now fitted on
  every multi-part texture on the disc. Seventeen menu sheets improve
  with it too: the card-game tutorial pages, the slot frame, the battle
  font.
* *Materials hidden in the vertex stream were ignored.* A mesh can
  switch palette mid-stream (Cherenkov's sleeves). The decoder now sees
  those materials, which was an open item in the format notes since
  v1.0.0.
* *Hair sheets were a guess.* Albedo's white hair came out half beige.
  The model says exactly which regions are true colour, so the decoder
  now uses that instead of a noise test.
* *Narrower atlases were scaled wrong in the model export.* UVs now use
  the texture size the model declares, not the width of the decoded
  image. KOS-MOS happened to be the full width, which is why she looked
  right from the start and Cherenkov did not.

Checked by re-rendering all 1,019 model textures on the disc with the
old and new code: 756 change. Textures decoded with their own model
palette rise from 790 to 940, and the fallback guesswork drops from 155
to 14. Every file whose transparency grew was looked at by eye, and all
were improvements; the only wash is seven tiny card-game banners that
were unreadable before and after.

**Casino.** The card faces, the slot machine and the concept-art
gallery in the casino were the last textures that came out wrong. These
menu sheets use several palettes at once, and the game's menu code
(`OV11.OVL`) says which palette colours which part of the sheet. The
kit now reads those descriptors, with a check that keeps a sheet from
borrowing another sheet's palette. This closes GitHub issue #1.

**Still open.** The skeleton pose and hierarchy (`.jnt`), the eyelash
textures (4 bits per pixel, undecoded, flagged in the `.glb` as
`…_lash-4bpp-undecoded`), two map meshes in vertex formats the parser
skips, and the slot machine's reel strips, which no descriptor covers.

For the byte-level details of each change see [FORMATS.md](FORMATS.md);
the regression harness lives in `docs/research/lexless_render.py`.

## 2026-09-24 — scene-archive textures: the "undecodable variant" was ARX

The ~500 embedded XTX hits the sweep reported as *undecodable* (all in
`scene/cf*.a`) were never a texture variant. Scene archives, `.fpk`
packs and `.arc` bundles keep their members **ARX-compressed in place**,
and the ARX coder passes literal words through verbatim — so a packed
texture's *header* still reads as `XTX\0` plus sane sizes inside the
compressed stream, while its pixels do not exist until decompression.

* `browse --kinds textures` now decompresses every in-file ARX container
  first (`browse.py: iter_arx_containers`; 1,864 inside the 112 retail
  scene archives: 603 XTX, 778 `lex` models, 483 FPK packs), decodes
  the XTX members, and palettes them with the `lex` models packed beside
  them (nearest member first). Raw hits inside a container's span are
  skipped, so the bogus rows are gone — and so are two "textures" the
  old sweep had decoded out of the middle of a compressed stream
  (`cf3021.a_208e4c`, `cf3070.a_61690c`: garbage).
* Retail result: **1,363 embedded PNGs, 1,696 duplicates skipped, 0
  undecodable** (was 1,365 / 1,095 / 528). Nothing new to *look at*:
  all 603 packed textures are byte-identical copies of standalone
  `.xtx` you already have — the NPC skins (`char/`, 266), enemies
  (`enemy/`, 197), objects (`obj/`, 66), map atlases (`map/`, 65) and
  mechs (`robo/`, 9) each field scene packs for itself. What is new is
  the **provenance map**: `browse/embedded_textures.csv` now lists, per
  scene archive, every texture it carries and which standalone PNG it
  equals (`packed` = `arx`). That is the query the recolor tooling
  needed by hand ("which `cf*.a` carry KOS-MOS's palette?"), answered
  for every texture on the disc.
* `docs/FORMATS.md` gets the `.a` archive layout (TOC + 0x100-byte
  record header + ARX member) and corrects the repack note: the
  "re-framed canvas with 4-byte inserts" that `pinkhair.py` works around
  is the ARX bit stream (the entry-level sweep works because the hair
  words are stream literals).

## 2026-09-25 — v1.1.0 verification pass: casino palettes and rescues

Proving issue #1 against the July build (v1.0.0 renders decoded from
the tagged `browse.py`) turned up three things the interim decoders
had got wrong on the lex-less UI sheets. All folded into v1.1.0.

### UI sheets keep their conventional-spot palette

The candidate ranking penalises transparency (right for character
atlases, where a wrong palette hides garbage behind alpha 0). UI frames
legitimately have transparent cut-outs — slot-reel windows, the window
frame — so on those sheets the ranking preferred washed-out grey
palettes parked for other sub-images over the sheet's own CLUT at a
conventional corner spot, which v1.0.0's first-hit rule had picked
correctly. For textures without a `.lex`, the first conventional-spot
palette is now kept when it renders 50–95 % opaque and is, penalty
aside, about as coherent as the ranked winner (or the winner renders
the sheet nearly flat). Changes exactly six sheets, all for the
better: `tanaka/slot_2` (slot frame), `poker_2` (pay table), `w1`
(neon reel labels), `window`, `carddata/card_Rare` (rarity labels),
`texture/fm8009` (the Elsa deck map).

### Block-rescue pass gated

The interim build still repainted one tile of the casino slot machine
(`tanaka/slot_1`, an orange square) that v1.0.0 rendered black. Cause:
the 64-px **block-rescue** pass (a wrong palette "explains" a near-black
noise block better than the base palette). Checked across every
lex-less texture where that pass fired (32 files, 54 blocks): every one
of those rescues was wrong — grey blobs over the card-tutorial text, a
noise strip on the casino menu, the orange tile. The pass now runs only
for model-bound textures (a `.lex` exists), the same gate as the
raw-CT32 pass below. Verified through the real pipeline: all 114
`char/pc` + `char/npc` atlases byte-identical; the casino sheets now
differ from v1.0.0 only by the blanked palette squares (issue #1) and by
the sheets v1.0.0 got wrong (data viewer, slot frame).

Still open on the KOS-MOS atlas: the two plane-packed 4bpp visor-HUD
sheets. New lead recorded in FORMATS.md: they are drawn by *effect*
libraries (`simajiri/esd/eve017.esd`, `eve107.esd`, `boss0185.esd`,
`scene/cf0680.a`) as PSMT4 from the character VRAM slot with CLUT
pointers 14400/14401 — palettes those effects bring themselves.

### Raw-CT32 pass gated

Verifying issue #1 against the July build turned up a regression from
the 2026-08-21 decoder: the raw-CT32 pass (which draws true-colour
hair sheets straight from the canvas) also fired on lex-less UI sheets,
where dithered 8bpp art — two indices alternating — reads as a
"coherent" checker when taken as CT32. The casino slot reels
(`tanaka/slot_1`) came out blue/yellow checkered and the poker felt
(`tanaka/poker_1`) half garbled. The pass now runs only for model-bound
textures (a `.lex` exists); verified byte-identical output on all 114
`char/pc` + `char/npc` atlases, clean reels and felt. Still imperfect in
the casino: `base.png` (slot symbol sheet) is tinted by a wrong overlay
palette, as it was in every build.

To pick this up: re-run `browse --kinds textures` on an existing dump
(no re-extract). Pure-Python ARX adds ~2 minutes to the sweep.

## 2026-08-21 — texture decode overhaul, embedded content sweep, BGM tempo fix

Full retest of the extractor against the retail USA ISO (two complete
extract→classes→verify→browse passes; `verify` clean on all 8,980 objects
both times). Everything below is on the **extract/browse (viewing) side**
— nothing changes what `patch`/`pinkhair`/`text-import` write to an ISO.

### New content recovered

* **Embedded texture sweep** — ~3,000 validated XTX blobs live *inside*
  other files (`.esd`/`.esp` effect libraries, `.a` scene archives,
  battle `.bin`, and the NLNK/NBGL/NBXX UI containers `.npr`/`.rbg`/
  `.bxx`: title screens, help pages, room backdrops). `browse --kinds
  textures` now sweeps every dump file and writes **1,365 new PNGs** to
  `browse/textures_png/_embedded/` (1,095 byte-identical duplicates are
  recorded, not re-written) with a per-find manifest in
  `browse/embedded_textures.csv`. The ~500 undecodable hits are all one
  in-`.a` XTX variant whose sub-image pointers are GS addresses (pixel
  data streamed separately) — open thread.
* **PS2ICON3D resources** — `hdd.res` (the HDD-install bundle) is now
  unpacked by the `images` kind into its boot CNF, `icon.sys`, and the
  memory-card `.ico` 3D icon model.
* **Hidden string tables** — the `text` kind sniffs text out of
  binary-extension files: `evtitem.dat` (event-item descriptions),
  `CASINO.res` (casino dialogue), dev `.info`/`.uml` configs — exported
  as readable `*.strings.txt`. The `.info` files turned out to be
  EUC-JP, not Shift-JIS; the decoder now auto-picks the reading without
  mojibake.

### Texture decode fixes (the KOS-MOS hunt)

* **Raw CT32 regions render as art, not noise.** Character atlases mix
  8bpp paletted art with true-colour CT32 regions (KOS-MOS's and NPCs'
  hair-strand sheets). Per 64px block, when the palette render measures
  as dither noise but the canvas read directly as CT32 is coherent, the
  block is drawn straight from the canvas. Confirmed by the file format
  itself: lex materials with `pal=0xFF` are true-colour bindings whose
  rects (in canvas coords) mark exactly these regions.
* **Companion-model materials merged.** A `.lex` with no `.xtx` of its
  own (`kosmos_face.lex`, `kosmos_h_face.lex`, …105 textures have such
  companions) binds its materials onto the sibling atlas whose stem is
  the longest prefix of the lex stem. This is ground truth the
  heuristics can't reach — it's what finally rendered **KOS-MOS's red
  eye** correctly (palette tile (448,112), bound by kosmos_face.lex).
* **Map atlas rescue.** Overworld atlases (`map/MC_*.xtx`) bind their
  parked CLUTs through VIF-stream materials the static parser never
  sees; the per-block rescue pool now includes every CLUT-looking tile
  in the canvas (recovered e.g. MC_DYU01's second DURANDAL sign and
  starfield).
* **Fine-grained trusted-palette rescue.** 32px blocks outside every
  parsed material rect repaint when one of the *same file's* material
  palettes renders them near-perfectly (thresholds fitted so all true
  fixes pass and all false repaints are blocked; zero opacity
  regressions across samples).
* **All-16×16 sprite files decode.** `carddata/game/1p2p.xtx` (the 1P/2P
  indicators) was the one undecodable texture on the disc — every
  sub-image was being classified as a palette tile. Now 1,269/1,269
  standalone textures decode.
* **Known residual:** two regions of the KOS-MOS atlas are plane-packed
  4bpp visor-HUD sheets (symbol sheet, keypad, HUD text — each index
  byte's two nibbles are two separate images) whose 16-colour palettes
  are not stored on disc. Rendering them faithfully needs a live-RAM
  palette capture (PCSX2 + PINE). Details in FORMATS.md.

### Sequenced BGM tempo fix

* **The driver's timebase is fixed at 96 PPQN.** The SMD header byte @
  0x20 (retail 100/120/123/127) is *not* ticks-per-quarter — reversed
  from SSD.IRX: a 2 ms timer ISR advances one sequence tick per
  underflow of a 16.16 accumulator, rate = `((tempo*53687)>>8 *
  master)>>8`, so ticks/sec = 1.6×tempo = tempo×96/60 exactly.
  First-pass tooling read 0x20 as PPQN and played the battle themes
  ~25% fast (U.M.N. Mode at 100 was only 4% off, which masked the bug).
  `music-export` output is now at correct speed: BATTLE1/2 162.7 s,
  LastBattle 305.5 s, jingles 34.9 s.

### To pick these up

Re-run `browse` (and `music-export`) on an existing dump — no
re-extract needed; the disc data was never wrong, only its conversion.
The packaged Windows build must be rebuilt (GitHub Actions release
workflow) or run from source; older exes predate all of the above.

## Earlier (uncommitted work now landed alongside this update)

* Sequenced-BGM engine: `ssd.py` (SMD→MIDI, SWD→SoundFont2) +
  `ssd_render.py` (numpy SPU2 sampler → WAV/FLAC), `cli.py
  music-export`, reversed from the unstripped SSD.IRX driver.
* Battle voice/SE banks (`yamamoto/snd/sed/*.bin`) → `battle_audio`
  browse kind (1,502 sample WAVs, stereo pairs stitched).
* XTX palette pipeline v2: overlay CBP descriptors, coherence-ratio
  candidate ranking, CLUT-tile blanking (GitHub issue #1).
* Arabic-translation groundwork spec (`docs/ARABIC-TRANSLATION-SPEC.md`).
