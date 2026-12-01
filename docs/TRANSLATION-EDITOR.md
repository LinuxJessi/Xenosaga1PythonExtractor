# The translation editor

*New here? Start with the step-by-step guide,
[TRANSLATING.md](TRANSLATING.md). This page is the full reference.*

**What this page is.** The translation editor is the part of the kit
where you translate the game: a page in your web browser that lists the
game's text, lets you type your language next to the English, and makes a
playable copy of the disc with your words in it. This page describes
every button, check and option of that editor, and what happens
underneath when you build. It is long because it is complete: read it
when you want to know exactly why the editor does something. The
beginner's guide, [TRANSLATING.md](TRANSLATING.md), covers what you need
day to day.

**In short**

* You never need to type a command: the editor does everything from the
  browser page.
* Your original disc image (a copy of your game disc as one file) is only
  ever read. Every build writes a new copy.
* Languages the game's own font can write, such as French or Spanish,
  need no setup. Every other alphabet is drawn from a font on your
  computer when you build.
* The editor checks each line as you type: codes the game needs, space on
  the disc, and how wide the line is on screen. Only the game itself, in
  PCSX2 (the PS2 emulator), shows what really fits.

## What it does

One page in the app that lists every string of Xenosaga Episode I (USA)
a translator might want to change, sorted by what it is: field and
cutscene dialogue, speaker names, choices, U.M.N. mails, database and
chats, items, skills, enemies, menus, battle words, key items, the card
game, the casino and the enemies' battle quotes. You type or paste
translations, the page checks each one as you go, and **Build** writes a
patched copy of the disc. The retail image is only ever read.

It works for any language: French, Spanish and the other languages the
game's own font can already write need no setup at all, and every other
alphabet is drawn from a font on your computer when you build (see
[Target languages](#target-languages)). The older command-line tools
(the three export/import text trees, `lang scan`, movie subtitles) still
work as before; see [Limitations](#limitations).

## Starting it

* **On its own:** double-click `translate.bat` (Windows),
  `translate.command` (macOS) or `translate.sh` (Linux), or run
  `python gui.py --editor`. The editor opens directly; nothing of the
  extractor has to be run first. In the app bundle the same thing is a
  second icon to double-click: `Xenosaga-I-Translation-Editor.exe` on
  Windows, `Xenosaga-I-Translation-Editor.app` on macOS (a small launcher
  that must stay in the same folder as `Xenosaga-I-Extractor.app`).
* **From the extractor app:** click **Translation editor** in the header,
  or open card 7.9 and click **Open the translation editor**. The page
  opens in a new tab at `/editor`.
* **Headless:** `PORT=8931 python3 gui.py --no-browser`, then open
  `http://127.0.0.1:8931/editor`.
* **Terminal only:** `python cli.py tx-catalog --iso GAME.iso --out catalog.json`
  writes the same list of strings as JSON;
  `python cli.py tx-build --project P.json --retail GAME.iso --out FR.iso`
  is what the Build button runs.

The first time a disc is opened, the editor reads all four string
families from it (about 10 seconds); after that the list comes from a
cache in `~/.cache/xs1-txeditor/`, which is thrown away by itself
whenever one of the reader modules changes.

## The workflow, for French or Spanish

The page always shows four numbered steps across the top; the one to do
next is lit, and the empty panes say in plain words what to do. The text
you translate from is the USA disc's English. (The Japanese strings left
on that disc are developer/debug text; they are hidden by default.)

1. **Disc.** *Choose disc…* and pick the untouched USA image. The
   picker lists the Xenosaga Episode I (USA) images it finds nearby, the
   untouched one first (marked ✓) and changed copies apart; other games
   are left out. You can also paste a path into its path box. Not a patched copy: every build
   starts again from retail, and row ids are retail addresses.
2. **Language setup & project.** **New** (or **Set up…** once a project
   is open) opens the Language setup: search the list of 382 languages
   (by English name, own name or code) or choose *My language isn't listed* and paste a sample
   sentence. Each language says what it needs: *ready* (the game font has
   every letter), *a few letters from a font*, or *new script · font*. When a
   font is needed, the installed fonts that draw every letter are listed
   (plain sans faces first, the right regional face for Chinese, Japanese
   and Korean) and the best one is picked for you; *Use a font file…* takes
   any .ttf/.otf/.ttc. *Try it* draws a sentence with the game's font as
   it will look after Build. With **Advanced** on, the setup also picks
   the source (English, or the Japanese of the Reloaded disc). Dialogue
   in a right-to-left language is left-aligned. Advanced has a box
   *right-align dialogue* with a caution beside it (see
   [Right-to-left alignment](#right-to-left-alignment)). *Next* then asks
   where the project file goes. The project is a
   small JSON file (by default `<disc name> (FR).json` next to the disc)
   holding only what you typed:
   `{"format": 1, "language": "fr", "retail_id": "...", "translations": {id: {"text", "state"}}}`.
   Keep it under version control; it is your source of truth. **Open…**
   loads one you already have. It saves itself 1.5 s after each edit
   (Ctrl/Cmd+S, or clicking the save status, saves at once). Lines typed
   before a project exists are kept in the tab (not on disk: a reload
   loses them) and go into the project when it is created.
   **One project, one language.** Once a project holds a translated line
   its language is locked: Set up… still changes the font and the
   options, but choosing another language is refused with a pointer to
   **New**. With **Advanced** on, the setup shows *Change this project's
   language anyway* for a project set up as the wrong variant; it makes
   a checkpoint backup first and does not convert the lines already
   translated.
3. **Translate.** Three columns:
   * **Where in the game** (left) has three views. *By type* sorts the
     categories into Story, Menus & system, Items/skills/enemies, U.M.N.
     network and Mini-games, with plain names (Cutscene dialogue, Field
     dialogue, Choices, E-mail…). *By speaker* lists every dialogue line
     under the name in its name box, most lines first, then scene by scene;
     the Japanese name boxes cutscenes pass (【シオン】) are shown under the
     English label the USA disc gives the same speaker (`txspeakers.json`,
     paired from the USA and Reloaded discs by `txspeakers.py`). *By file*
     is the readers' own layout. In each view: category → group (a map like
     `ST0210`, a cutscene method like `SCE01001 / playSCENE5`, a mail
     `umn/0003`, an overlay table like `OV01 itmNameTbl`), each with a
     few words of what it holds (a mail's subject, otherwise its first
     line) and translated/total counts. Clicking a group opens its first
     untranslated line with the cursor in the translation box.
   * **Original** (middle): the English lines of that group, one row
     each, with a status dot (untranslated, translated, draft, warning,
     error, locked), your translation under it and the speaker or owner
     on the right (search results lead with the group, e.g.
     `umn/0002 · sender`). Search (English, translation, id, context,
     every category; Enter opens the first match) and the filter
     (untranslated, translated, problems, errors, warnings) sit above it.
     ↑/↓ (PageUp/PageDown, Home/End) move, Enter goes to the translation
     box (or opens the first listed line when the open one is not in the
     list).
   * **Translation editor** (right), for the highlighted line: the
     original with its protected tokens drawn as chips (a long mail or
     database entry scrolls inside its card, with *Show all*, so the box
     stays on screen; Japanese debug lines are labelled Japanese), where
     it appears, speaker, font, limits and id; then the box labelled
     *Translation — Français*. Under it the checker: errors (block the
     build), warnings (do not), bytes against the limit when the string
     cannot grow, pixels against a width guide where there is one (item,
     skill and equipment lists use the widest English entry of their
     column). **Length.** Most rows have no hard limit, so the checker
     also compares each translation with what the original game itself
     shows: *N% of the original's length* (drawn width of all lines,
     100% = the same) is always shown; a line wider than the row's box
     gets a **Wrap to fit** button that breaks it at spaces (it never
     splits a `/[...]` tag and keeps ? ! : ; » with the word before);
     and a warning says when the text would take more lines on screen
     than any original text of its category (rows with a width guide),
     or is longer than the longest original text of its category (rows
     the engine wraps by itself, such as field dialogue). These are
     warnings: the box sizes are not decoded, so the emulator has the
     last word. The original and your translation are drawn with the game's
     own font automatically as you type, shrunk to fit the pane; click
     for real size. *‹ Prev* / *Next ›* (Ctrl/Cmd+Enter =
     next, Alt+↑/↓), *Use original*, *Clear*; Esc goes back to the list.
     Locked lines show why instead of a box.
   * **Translation memory:** when the same English appears elsewhere the
     editor says how many untranslated copies will get your text (as
     drafts) when you move on, and how many already use it. Drafts are
     built into the ISO like any translation; *Accept draft* (or any
     edit) marks one as checked.
   **Saving and backups.** The project saves by itself 1.5 s after each
   change; **Save** (top right, or Ctrl/Cmd+S) saves at once. **Backups**
   opens the backup window. Copies live in a `<project name> backups/`
   folder next to the project file:
   * *automatic*: just before a save replaces the file, the server copies
     the file as it was, at most once every 10 minutes and never twice the
     same. The newest 20 are kept, plus the last one of each of the past
     30 days.
   * *checkpoint*: a copy you name yourself, e.g. "End of disc 1 –
     Woglinde" (the box suggests the place open on the left and the line
     count). Never deleted by the editor.
   * *before restore*: **Restore…** on any backup first keeps the project
     as it is now, so a restore can be undone.
   *Save a copy elsewhere…* writes the project to another folder (a USB
   stick, a cloud-synced folder) as `<name> copy <date>.json`.
   Terminal: `python3 txbackup.py list|checkpoint|restore PROJECT.json …`.
4. **Build ISO.** Opens the build drawer: give an output name (by
   default `<disc name> (FR).iso`), click **Build** and watch the log.
   Build stays disabled until steps 1 and 2 are done. If the checker
   already marks errors, the editor says so first (*Show them* / *Build
   anyway*: the build refuses error rows and writes nothing); ids in the
   log are links to their lines. A finished build shows the output path
   with a *Copy path* button.

**Simple and Advanced.** The page opens in Simple mode: the list shows
who says a line (or which part of a mail it is), and the editor shows
where it is, the speaker and a byte limit only when the string has one.
The **Advanced** switch (top right) adds ids, the context symbol, the
font, every limit, TSV import/export, hidden lines and the setup's
extra options. It is remembered per browser.

**Bulk ▾** (above the list) holds the tools for whole groups:
*Copy group for translation* puts the group's untranslated lines on the
clipboard as numbered lines (`[1] text`, `⏎` for line breaks) to
translate elsewhere; *Paste translations into group* reads them back with
a per-row preview first. *Export TSV* / *Import TSV* (`id`, `source`,
`translation`, with `\n`, `\t`, `\\` escaped) do the same for
spreadsheets. *Show hidden lines* and *Translation memory* are toggles.

## What each category covers

| Category | Where it lives on the disc | Notes |
|---|---|---|
| Dialogue — field maps | `scene\ST*.evt`, the Java string pool | any length; containers grow, up to 184,320 bytes for one scene (see *Limitations*) |
| Dialogue — cutscenes | `scene\SCE*.evt` (chain 1) | any length, same limit for one scene; drawn with font0 (see below) |
| Speaker names | the `/[label(...)]` name boxes in the scripts | the 【…】 strings cutscenes pass are never drawn: locked |
| Choices & menus (scripts) | choice lists in the scripts | keep the number of lines |
| U.M.N. mail | `umn\00NN.uml` | subject, sender, body; the mail folder list (`header.lst`) is rebuilt to match |
| U.M.N. database | `umn\9NNN.uml` | title and body; `dbheader.lst` rebuilt to match; grouped by the letter sections of `db_fileno.txt` |
| U.M.N. chat | `umn\eventNN.txt` | `\NN` escapes are engine codes; a chat file holds at most 8,192 bytes |
| Items & equipment, Skills & ether, Enemies, Battle HUD, Field menu & system, Title / install / U.M.N. UI, Robot battles | C strings inside `SLUS_204.69` and `OV01`–`OV12` | long strings move to the end of the overlay and every reference is repointed |
| Card game, Casino | overlay strings plus `carddata\card.dat` and `tanaka\CASINO.res` | card text grows freely; casino fields are fixed slots |
| Key items | `karakama\evtitem.dat` | name and description share 128 bytes |
| Save-screen locations | `endou\savemap.bin` | 32 bytes per name |
| U.M.N. plug-ins | `endou\umn\umntxt.bin` | fixed slots |
| Junk parts & extras | `endou\mapex.bin` | three string blocks |
| Enemy battle quotes | `yamamoto\think\think*.bin` | fixed slots; a shorter text is padded with spaces |

Groups are labelled only with names found on the disc (file names,
symbol names, speaker labels).

## Hidden and locked rows

The catalog lists every string the readers find (about 56,000), not just
dialogue, so you can see the context. Two flags keep the noise away:

* **Hidden** rows are not shown unless you tick *show hidden*: debug
  prints (`System.println`), Japanese developer text, asset ids, file
  paths, printf formats, lines no script ever draws. They can still be
  translated if you find one that does appear in the game.
* **Locked** rows cannot be edited, and the row says why: identifiers the
  code looks up by name, story-flag and scene-jump names (`XEVE*`), class
  and member names, speaker arguments the scripts never draw, keyword
  tables, Java native names, pointer words and binary data. Changing
  those would break the game rather than translate it; they are
  reference only.

## Accents

You type normal Unicode. The codec (`txcodec.py`) writes the codes the
game's fonts actually draw:

* **Field font** (dialogue, menus, U.M.N., items): accented Latin,
  « » ¿ ¡ œ Œ … and friends come from the font's accent block; ASCII
  stays ASCII. ’ and ” are written as ASCII `'` and `"` (the font draws
  those curly). A `#` followed by two characters would be read as an
  escape by the engine, so a literal `#` is written as its own code. A
  typed `\` is drawn as ¥. Anything the engine cannot draw (including
  every character that would need a `0x8F` JIS X 0212 byte) is an error
  with its position.
* **Two faces.** `font1` draws the field, menus and the U.M.N.; `font0`
  only the "ev" cutscenes. The two disagree on the grave and acute
  accents of È É Ì Í Ò Ó Ù Ú and their lower case, so each row is
  encoded for its own face; you do not have to think about it. (Which
  cutscene containers use `font0` is inferred from retail's own spellings,
  not traced scene by scene.)
* **Capital accents.** Retail `font0` draws È É Ê Ë as a plain E. When a
  translation uses them, Build redraws those four capitals in `font0`
  with the accents of the same font's À Á Â Ä, same size, and patches the
  font. The preview already shows the fixed font.
* **Pasted spacing.** No-break and thin spaces (what DeepL, Word and
  French keyboards put before ? ! : ; » and after «) are written as plain
  spaces, soft hyphens and zero-width characters are dropped, and
  decomposed accents (e + combining acute) are joined; each with a
  warning, in every font. An error names any invisible character it
  cannot write (e.g. `U+2028 LINE SEPARATOR`).
* **Em dash.** Retail stores no metrics for the cells of — ‾ and `_`, and
  the engine then draws only a 5 px slice of them. When a translation
  uses one, Build gives those cells metrics that draw the whole glyph
  (both faces); retail's own `———` rules then draw in full too.
* **Battle font** (the 10-pixel HUD letters: enemy names, tech names,
  "End", "Menu"): accented letters are drawn through `#XX` cell escapes.
  The grid has no à or â; those fold to `a` with a warning. The HUD
  centres a label by its byte count, so each escape moves it 10 px left.
* **Ribbon font** (the ASCII-only title ribbons): everything folds to
  plain ASCII, with a warning.

## What Build does

1. checks the project was made for this disc (its retail id: a hash of
   the boot executable, the overlays and the three TOC files);
2. validates every translation of every family against retail; if any
   fails, it stops with a list of row ids and reasons, and nothing is
   written. It also adds up each scene: a scene whose script file would
   pass 184,320 bytes stops the build the same way, with the scene's name
   and the bytes over;
3. makes `OUT.iso.partial`: an APFS clone on macOS when the output is on
   the retail image's own volume (instant, costs no space), a reflink on
   Linux, otherwise a full copy after checking there is room for it plus
   1 GiB;
4. writes the U.M.N., script, overlay and fixed-table families, each
   from the retail bytes;
5. applies the capital-accent and em-dash font fixes if needed;
6. reads every translated row back out of the new image with the same
   readers and compares it with what you typed, checks that no two
   objects on the disc overlap, and checks that every object it moved to
   the end of the image is where the game's own sector arithmetic looks
   for it;
7. renames the file to `OUT.iso`. A build that fails at any point deletes
   the partial file, so a file under the final name is always a finished
   one. An existing output is replaced only with *replace if it exists*
   ticked (`--overwrite`).

A build of a few dozen strings takes about 11 seconds, most of it
validation.

## Play in PCSX2

**▶ In game** (on a line) and **▶ Play in PCSX2…** (in the Build drawer)
start PCSX2 on the patched disc at a *checkpoint* near the line, so you see
the translation in the game in a few seconds instead of playing up to it.
When the project changed since the last build, Build runs first and PCSX2
starts when it is done (`playtest.py`; `cli.py tx-play`). Ported from the
Episode III kit.

**A scene line needs no checkpoint at all.** A scene script belongs to the
scene list that names it: `scene\cf0210.txt` has `loadmap MC_VOK21` and
`script ST0210`, so `scene\ST0210.evt` plays in map 36 (`MC_VOK21`; a map's
number is its place in the game's `maptbl`). The game starts every scene the
same way: New Game's `Title` (0xA00E18 in OV02) runs `TitleGameInit`, puts
the opening's scene id (0x100003E8, `ev1000.txt`) in
`GameLoopState.current_event_id` and returns `Game` (0x01245C58: OV01,
0x245C58), which hands that id to `Java_xeno_util_Runtime_jump_sub`; it reads
the scene list, loads the map and the script (`GameResourceLoad`,
`command_loadmap`, `command_script` in the decomp's `main/res_get_path.c`).
Play boots the patched disc and, over PINE while the logos play, writes a
15-instruction "TitleGameInit, scene id = the line's, return Game" over
`Title`'s entry, so the title is skipped and the game starts at the line's
scene, in its map, from the beginning; the panel says how many lines of the
scene come before yours. Starting `Game` loads OV01 over the title overlay,
which drops the change by itself. Every line's facts say where Play lands for
it ("In game"), scene groups in the tree carry a ▶, and
[LOAD-POINTS](LOAD-POINTS.md) lists all 373 load points (map, scene file,
scene list, lines, speakers, first line) for planning. A line Play takes
there without a checkpoint is one whose scene list enters a map and that no
checkpoint shows from just before its scene.
Not yet seen in PCSX2: the addresses and the stub are checked against the
USA disc and a field state's memory (scene 210 in map 36), not on screen.

**Checkpoints** are PCSX2 save states taken on your own retail disc. They stay
on your computer, in `PCSX2 checkpoints/` next to the retail image, and are
never part of a patch (a state holds the game's code). Three ways to make them,
all in the **Play** panel:

* **Record while playing.** Turn on PINE in PCSX2 (*Settings → Advanced →
  Enable PINE*), start the game, press *Record*, and play. The kit saves a
  checkpoint each time a new map has settled. The map number is
  `GameLoopState.map_no`, a 16-bit value at `0x3386D0` (the symbol table puts
  `GameLoopState` at 0x338680; the decomp's `MapChange2` and `MapGetName`
  use +0x50); its name (`MC_VOK21`…) comes from the game's own `maptbl`. It
  saves through PCSX2's slot 10 and copies the file into the library.
* **Checkpoint now**: one checkpoint, wherever you are.
* **Import from PCSX2**: the states you saved with PCSX2's own slots (F1) for
  this game.

**Which checkpoint.** A state holds the game's memory as it was, with the
retail text that was loaded at that moment, so a state alone never shows a new
translation. For the line you test, the kit looks for its text in each
checkpoint's memory, in the order they were taken, and picks the newest
checkpoint *without* it that comes right before one *with* it: the place just
before the scene loads. From there you play on, and the game reads the scene
from the patched disc. When every checkpoint already has it, the newest is used
and the new text is swapped in where that is safe (below). You can also pick a
checkpoint yourself (*▶ here*) or boot the patched disc from the start.

**What is brought up to date** in a copy of the checkpoint (the checkpoint
itself is never changed):

| what | how |
|---|---|
| the three TOCs (XENOSAGA.00 / .10 / .20) | their entries sit in memory verbatim (at 0xA80000, 0xAA9140 and 0xAAAD80 in all ten USA states read; the filler after them is not kept) and the game finds every file through them; the patched disc's sectors and sizes are written over them, so a grown file is read whole and from its new place |
| the boot executable and the overlays (`ovl:` rows) | each changed run, where memory still holds the retail bytes; an overlay only while it is the one loaded (its first 4 KB are in memory at its address: OV01, OV02, OV10, OV11 and OV12 share 0x9FF000 onwards) |
| a text file already in memory | the whole file, when memory holds it verbatim with the rest of its last disc sector after it, or it sits in a buffer the symbols name (`EvtItemTbl` for `evtitem.dat`, `thinkBuf` for a battle-quote file, the card game's data buffer); else each changed run of the same length whose surroundings are found exactly once, all of a file's runs or none (a longer string also changes its length field, and that alone would leave the file disagreeing with itself) |

**Scene scripts** (`.evt`) are never verbatim in memory: the game reads a scene
into one of two 184,320-byte buffers (0xB37590 and 0xB64590) and turns every
offset in it into an address in place. Their strings stay byte for byte, so a
scene whose changed lines all keep their length is swapped; one with a longer
line also has new offsets, and is listed. A file already in
memory whose new text is longer is left as it was, and the panel says which:
leave the area and come back (the game then reads it from the patched disc),
or record a checkpoint before that scene.

**PCSX2 versions.** PCSX2 refuses a state whose format changed between
versions. The library keeps the version that made each checkpoint and skips the
others in the automatic choice (they are marked ⚠ in the panel).

Measured, 2026-11-30, PCSX2 v2.9.175 on macOS: the retail disc booted, a
checkpoint taken over PINE at the start (map 0), then Play for a scene line
of the French demo project: PCSX2 loaded the rewritten state on the patched
copy, kept running, and the game's memory held the patched XENOSAGA.00 and
XENOSAGA.10 entries (all six changed runs, read back over PINE). On ten older
states (PCSX2 v2.7, so only read, not loaded) the rewrite also put the grown
OV01 strings, their 313 moved references and `evtitem.dat` in place. Nothing
was looked at on screen; a checkpoint from before a translated scene was not
played through yet.

## Target languages

`txtarget.py` decides how each target language is drawn (`python3
txtarget.py list` prints the table). The Language setup offers **382
languages**: the 47 long-tested ones below first ("Most asked for"), then
every entry of the language registry `txlangs.py` A–Z, among them Cherokee
(syllabary), Inuktitut, Cree and Ojibwe (Canadian syllabics), Navajo,
Hawaiian, Māori, Yoruba, Welsh, Tamazight (Tifinagh), N'Ko, Fula (Adlam),
Vai, Santali (Ol Chiki), Tibetan, Khmer, Lao, Burmese, Sinhala, Dhivehi,
Yi, Cantonese and Ainu. Each registry line gives the language's letters;
the kind (below) is computed from them against the retail fonts, never
written by hand, and the letters of the language's own name count too.
The setup shows the registry's orthography notes (the ʻokina is U+02BB,
traditional Mongolian is vertical but this game prints rows, ...), and
searches by English name, own name, code, script or country code. Every
one of the 382 has been drawn through the Try-it path with an installed
macOS font (the best-ranked one); Cherokee, Inuktitut, Tamazight, N'Ko,
Yoruba and Hawaiian were also built into an ISO and read back. Adding a
language = one line in `txlangs.py`.

The same cutscene line in four scripts, as the editor shows it (the
translation box, then the preview drawn with the game's font and the
chosen TrueType font):

![The line "Morning, KOS-MOS. How do you feel?" translated into Traditional Chinese, Arabic (right to left), Cherokee and Georgian in the editor, each checked OK with a preview](images/editor-other-scripts.png)

Sample lines from the Language setup's *Try it* box for twelve scripts:

![Sample lines in Chinese, Cherokee, Arabic, Inuktitut syllabics, N'Ko, Tifinagh, Amharic, Georgian, Khmer, Vai, Armenian and Thai drawn in the game's font](images/editor-scripts.png)

These are the editor's previews, not in-game captures. Known weak spots:
brackets and numbers next to Latin words in a right-to-left line can land
on the wrong side (text is reordered word by word), and Tibetan stacks
do not form with the fonts tried so far.

| Kind | Languages (examples) | What Build does |
|---|---|---|
| builtin | French, Spanish, German, Italian, Portuguese, Dutch, Catalan, Swedish, Danish, Norwegian, Icelandic, Irish | nothing new: the retail accent block has every letter (the path above) |
| script-hybrid | Polish, Czech, Slovak, Hungarian, Romanian, Turkish, Croatian, Lithuanian, Latvian, Esperanto, Vietnamese, Finnish/Estonian (ž) | letters the block has stay retail; the others are drawn from a TrueType font into free cells, at the size of the game's own letters (see [Letters added to the game's Latin](#letters-added-to-the-games-latin)) |
| japanese | Japanese | kana, punctuation and level-1 kanji are drawn by the retail font; each level-2 kanji (EUC rows D0+, which are the accent block on this disc) is drawn from a Japanese font into a kanji cell the translation does not use |
| script | Russian, Ukrainian, Bulgarian, Serbian, Greek, Armenian, Georgian, Arabic, Persian, Hebrew, Hindi, Thai, Amharic, Korean, Chinese, or "other" with any script and font | every letter shaped with HarfBuzz and drawn from the font; right-to-left text is ordered and wrapped at build time, left-aligned unless the project asks for right alignment |

The kind is computed from the language's alphabet against the retail fonts.
The project stores only the choice:

    "target": {"code": "ru", "font": "/Library/Fonts/NotoSans-Regular.ttf"}

(optional: `kind`, `script`, `rtl`, `face` for a .ttc, `px`, `baseline`,
`xscale`, `align` (`left` by default, `right` only when you ask: see
[Right-to-left alignment](#right-to-left-alignment)), `wrap`, `tight` (see
[Joining letters](#joining-letters)), `battle_font`,
`battle_px`, ...; see `txtarget.normalise_target`). The glyphs are worked out
again from your text on every build, so a build is reproducible from the
project and the font.

What changes for a new-script build: every translated string of every
family goes into ONE glyph allocation (dialogue font cells; cells that
untranslated English or your own accented letters still use are never
taken), each changed string is then encoded on its own, and font0, font1,
the battle grid (`stat.xtx`) and its byte table in OV01 are patched in the
same build. Window title ribbons (the tag font) only have A-Z a-z 0-9:
a non-Latin letter there is refused with the row id. A build that needs new
glyphs uses `fonttools` and `uharfbuzz` (required kit packages; the
launchers install them; on a Python that refuses `pip install --user`
under PEP 668, such as Homebrew's or Debian/Ubuntu's, they create a `.venv`
folder in the kit and install there). Builtin projects build
byte-for-byte as before.

Right-to-left rows are reordered word by word, so a colour tag
(`/[color(...)]`), another `/[...]` tag, a chat `\NNN` code or a `⟦XX⟧`
control code in the **middle** of a right-to-left line would end up on
other words; Build refuses such a row with its id and the tag. At the start
or end of a line they are kept (put a coloured phrase on its own line).
`%d`/`%s` fields are allowed: they move with their word.

In the battle grid, new letters take the empty cells after the accented
Latin (125 and up) first; an accented letter that an edited or untranslated
battle label draws with a `#XX` escape keeps its cell. A combining mark or
dot goes into the same cell as its own letter (HarfBuzz cluster).

Limits seen in renders: the battle grid is 10 px a letter, so Arabic letters
there cannot join up and kanji/kana are cramped; the TrueType letters are
regular weight next to the retail font0 Latin, which is bold.

### Letters added to the game's Latin

**What the game has.** Two fonts draw the text. font1 draws the field
window, the menus and the U.M.N. Its letters are thin: the solid ink of x
is on rows 9 to 19 of the 20 × 24 cell and 7 columns wide. font0 draws the
cutscene subtitles. Its letters are bold: x is on rows 11 to 19 and 10
columns wide, with a faint row above and below.

**What the build does.** A *script-hybrid* language (Polish, Czech,
Turkish, Romanian…) keeps the game's letters and takes the few it lacks
from your font. The build reads the x of each game font from the disc and
the x of your font file (`txtarget.latin_fit`; the x-height comes from the
font's OS/2 table, or from the outline of its x). It draws each added
letter twice, once for font0 and once for font1, with that game font's
x-height, baseline row and x width. With Arial on the USA disc that is
17.25 px on row 20 at width 1.19 for font0, and 21.25 px on row 20 at
width 0.68 for font1. Both fonts use the same cells and codes. The bitmaps
and the letter widths are each font's own. The build log names the sizes.
The line preview and *Try it* use them too.

* The size stays between 10 and 22 px. Above 22 px the accent of a capital
  leaves the top of the cell. A font with a small x-height (Times New
  Roman, Baskerville) reaches 22 px in font1; its x is then one or two
  rows shorter than the game's.
* A letter wider than the 18 columns of a proportional slot (Ŵ at font0's
  width) is squeezed until it fits.
* A project that names `px` or `baseline` in its target is drawn at that
  size in both fonts. A project that names only `xscale` keeps that width
  and gets the measured size.
* The measurement is kept in memory per disc image and font file (path,
  size and time of each). A measurement that fails is made again at the
  next build.
* French, Spanish, German and the other *builtin* languages add no letter
  on this disc: its font already has œ Œ Ÿ.

Before 2026-11-30 added letters were drawn at 21 px on row 20, squeezed to
0.62, in both fonts. That suits font1. In font0 they stood 2 px taller
than their neighbours and about half as wide.

**Seen in the game** (PCSX2 2.9.175, 2026-11-30; a Polish project with
Arial, built by `cli.py tx-build`): the load screen's title bar and
message, the first cutscene's subtitles and the first field window. ą ć ę
ł ń ś ź ż and Ł stand on the baseline of the game's letters, at their
height. In the subtitles they are lighter than the bold letters beside
them: the font file's regular weight is kept.

Not seen in the game: other fonts than Arial, other languages than
Polish, a squeezed wide letter. The battle grid has its own size and is
not changed.

### Right-to-left alignment

Dialogue in a right-to-left language starts at the left edge of the
window, as the English lines do. That is the default for every
right-to-left target.

Right alignment is a choice of the project: `"align": "right"` in its
target, or the box *right-align dialogue* in Language setup with Advanced
on. The build then puts spaces before each line, up to the wrap width (the
row's guide, 370 px for dialogue, or the project's `wrap`). The spaces are
bytes in the script file.

**Caution.** Padding makes the script files bigger. That costs room on
the disc, and one scene's script file may not pass 184,320 bytes (see
*Limitations*). `SCE01001.evt`, the first cutscene, has 426 spare bytes
in its place. A container that outgrows its place is moved to the end of
the image by the build (the log says *relocated to sector …*). Seen in
the game (PCSX2 2.9.175):

* 2026-11-28, an Arabic project with right alignment: the padding grew
  `SCE01001.evt` by about 500 bytes, the build moved it, and after New
  Game the first scene did not start. The game stayed in the alley map
  with the radar.
* 2026-11-30, the same Arabic lines with the default, left alignment: the
  container grew by 116 bytes and stayed in place. The load screen, the
  first cutscene's subtitles and the first field window played.
* 2026-11-30, a Polish project with no padding and eleven long lines in
  that container: it grew by 504 bytes, the build moved it, and the first
  scene did not start either.
* 2026-11-30, the same Polish project built again after the fix below:
  the container is moved as before, the first scene starts, its
  subtitles play with the long lines, and the first field window
  follows. With long field lines added, the first field map's container
  is moved too, and its windows show the long text.

The cause was the build, not the length. The build wrote the moved
container's place into the disc's table of contents 16 sectors short, so
the game read the wrong sectors. This is fixed (2026-11-30;
[FORMATS.md](FORMATS.md), *Sector numbers from layer 1 on*). A moved
container plays. The right-aligned Arabic project was not built again
after the fix.

Language setup shows the caution beside the box, and the build log
repeats it for a project that asks for right alignment. A project made
before 2026-11-30 may hold `"align": "right"` from the old default: open
Set up…, turn Advanced on and untick the box.

### Joining letters

**What the game draws.** Cutscene subtitles (font0), the field window,
menus and the U.M.N. (font1) all go through one printer,
`xglFontFlushCore`. For a proportional letter it asks
`xglFontGetProportionalSize` for the metric pair. That function returns the
pair plus 0x00FF, which is (left - 1, right + 1). The printer draws the
letter's cell from column left - 1 to column right + 1 with
`xglFontFlushSub`, which moves the pen by the width it drew:
right - left + 3. The width functions (`xglFontGetStringWidth2`,
`MSG_queuePop`, `MSG_copyln`, `MSG_queueGetInfo`) add the same number.

A retail letter has its ink at left..right. That leaves one blank column on
each side: 2 px between any two letters. For Latin that is the letter
spacing. For Arabic or N'Ko it is a gap in every join. It was seen in
PCSX2 on 2026-11-28, in a disc built before this change.

**What the build does.** For a joining script the build asks the font which
sides of each glyph join. Two neighbours join when the left glyph's ink
reaches the pen line between them and the right glyph's ink starts there,
over half a pixel of height or more. On such a side the glyph's ink is put
on the drawn edge column and the advance is one column less. Every other
side keeps its blank column. So joined letters meet, and alef, dal, reh,
waw, the comma and the full stop stand 1 px or 2 px from their neighbours.

* The answer comes from the font alone. A font may draw two forms with one
  glyph: Arial draws final reh, dal and waw with the isolated glyph, and
  medial beh, meem and hah with the initial one. So each cluster is also
  shaped between two letters of its script that join on both sides, after
  one, and before one (`langpack.JOIN_PARTNER`). A glyph gets every side
  the font can join it on. The preview of one line then spaces it exactly
  as a build of the whole project does.
* A glyph the font uses for two forms joins on the sides of both. Arial's
  reh joins on its right even where it stands alone; the blank column of
  its neighbour still keeps the two 1 px apart.
* One row of contact is not enough. In Geeza Pro and Damascus the tails of
  reh and waw cross the pen line at one height; they do not join and are
  not taken as joined. A real joining stroke met on 5 to 9 sampled rows
  (four rows to a pixel) in the ten fonts measured.
* A proportional slot holds 18 columns of ink, 19 with one joining side
  and 20 with two.
* Hand-drawn cells (`langpack.py scan --cells --tight`): Arabic sides come
  from the presentation forms; cells of other scripts join on both sides.

**The setting.** It is the target's `"tight"`. It is on by default for
Arabic, Syriac, N'Ko, Adlam, Mandaic, Hanifi Rohingya, Mongolian,
Devanagari, Bengali and Gurmukhi (`txtarget.TIGHT_SCRIPTS`, the same list
as the Episode II and III kits). In Language setup, with Advanced on, the
checkbox *letters touch (joining scripts)* shows it and changes it; the
project file keeps `"tight": true` or `false` only when it differs from
the default. The preview and the build read the same value. On the command
line it is `langpack.py scan --tight`. The build log says how many glyphs
join on both sides, on one side and on neither. Every other language, and
a project with tight off, builds the same bytes as before.

**The preview.** *Try it* and the line preview draw each letter only
between the columns the printer draws. For the two test projects below,
all 18 rows of each previewed pixel for pixel as the built disc draws them
(row bytes and fonts read back from the disc).

**Where letters still cannot join.** The metric pair does not set the
spacing in these three places, so the fix does not reach them:

* **Kanji cells.** The font has 256 proportional slots, and about 150 are
  free. Glyphs beyond that go to kanji cells, the most used glyphs first.
  The printer draws a kanji cell whole, 20 px wide, and moves the pen
  20 px. A joining letter there stands apart. The build log counts them.
* **Mail bodies.** A mail body starts with `15 02 04 07`. With that mode
  `xglFontGetProportionalSize` gives every letter a 10 px box centred on
  it, whatever its pair.
* **The battle grid.** `menuFontPut` draws a whole 10 × 18 cell and moves
  the pen 10 px.

Joining there would mean drawing the joining stroke out to the edge of the
cell or box. The kit does not do that.

Checked on 2026-11-28 (PCSX2 2.9.175, each disc built by the editor's own
build): Arabic (Arial) and N'Ko (Noto Sans N'Ko) in the load screen (title
bar, slot list, help line, the "no save data" message, the centred *Is this
okay?* prompt with Yes and No), the first cutscene's subtitles and the
first field window. Every join is continuous. Alef, dal, reh, waw, hamza,
the comma and the full stop keep their gap. Nothing is cut at a cell edge.

![Arabic before and after, and N'Ko, in the cutscene, the field window and the load screen](images/ingame-xs1-arabic-nko-joined.png)

Not seen in the game: Syriac, Adlam, Mandaic, Hanifi Rohingya, Mongolian,
Devanagari, Bengali and Gurmukhi. Their joins were checked in a render of
the printer's columns only, each with one font of this Mac. A ligature
19 or 20 px wide, whose ink uses the first or last column of its cell, was
not in the test text.

## Japanese as the source (txsource.py)

The rows are keyed to the USA disc, but a translator can read the
Japanese original instead: `txsource.py` finds, for each USA row, the
same string on **Xenosaga Episode I Reloaded** (SLPS_290.05), the 2003
Japanese rebuild of the USA code. Nothing is written to either disc.
In the page: Language setup → Advanced → *Translate from: Japanese*; the API (`sources`, `identify_disc`,
`align`, `display_ja`) is documented at the top of the module.

* Field and cutscene dialogue are paired by **code position** (the n-th
  string load of the same method), not by constant-pool index, which
  differs between the discs; message arrays are paired as units. When
  the two scripts cut a message differently (different pages, or the
  same number of pages holding different parts of the text, which shows
  as page lengths that do not correspond), each USA piece shows the
  whole Japanese message (listed as `partial`). `texts` never holds a
  blank or whitespace-only value, and empty USA speaker labels get no
  Japanese name.
* Mail, chat, key items, plug-ins, junk parts, cards, casino and battle
  quotes are paired by file and record. Database pages are numbered in
  each language's alphabetical order; only the pages that can be paired
  by evidence (numbers, acronyms, last page of a header group) get
  Japanese.
* Menu, item, skill and enemy strings in the executables are paired by
  matching each USA function in the stripped Reloaded binary and by
  placing each string table at a displacement that keeps its layout.
* Rows that cannot be paired reliably are left without Japanese rather
  than guessed. Coverage on the retail pair (visible rows): dialogue
  99.6%, U.M.N. mail and chat 100%, database 28%, items 98%, skills
  99.5%, enemies 100%, field menu 34%, save-screen names 0% (the file is
  not on Reloaded). `python3 txsource.py selftest --usa USA.iso --source
  RELOADED.iso` prints the full table and sample pairs.
* The 2002 original Japanese disc (SLPS_250.xx) is recognised and
  refused with "not supported yet".

## Limitations

* **Movies** carry no subtitle track; use the subtitle cards
  ([SUBTITLES.md](SUBTITLES.md)).
* **Do not mix pipelines on one disc.** The editor builds from retail
  every time. A disc already patched by `text-import`, `evt-import` or
  `ovl-import` is refused as a base when its executables or TOC changed
  or any object sits past its chain's end (whatever the project's retail
  id), but a same-length in-place patch cannot be detected; always point
  the editor at the untouched image. Two builds to the same output are
  refused (`OUT.iso.lock`), and only Xenosaga Episode I (USA),
  `SLUS_204.69`, is accepted as a disc.
* **Strings drawn by two printers.** Enemy names also appear in the
  Analyze window and weapon names in item messages, both in the field
  font; an accented name can only be right in one of the two places. The
  row's context says so, the checker warns with what each printer will
  show, and Build logs the same warning.
* **Width guides are guides.** The 480 px cutscene guide is the scene
  window's width (``TWIN_SCENE_WIDTH``); about 6% of retail cutscene lines
  are wider too, because the engine wraps them.
* **U.M.N. pages:** blank lines at the very start or end of a mail or
  database text count as part of the page frame, not as the row's text.
* **Little of what the editor builds has been seen in PCSX2.** Seen on
  2026-11-28: an Arabic and a N'Ko project, in the load screen, the first
  cutscene and the first field window (see *Joining letters*). Seen on
  2026-11-30: a Polish and an Arabic project in the same three places
  (see *Letters added to the game's Latin* and *Right-to-left
  alignment*). Every build is verified by reading the image back, which
  proves the bytes, not the screen. Check a few translated screens in the
  emulator before you trust a whole project.
* **A container the build has to move plays.** Until 2026-11-30 a moved
  container stopped its scene: the build wrote its place 16 sectors
  short (see *Right-to-left alignment*). Seen after the fix: the first
  cutscene, from a moved `SCE01001.evt`, and the first field map, from a
  moved `ST0210.evt`. The build log still names every
  moved container with *relocated to sector …*. An image built before
  that date with such a line in its log has to be built again.
* **One scene's script file may not pass 184,320 bytes.** The game reads
  a scene's `.evt` container whole into a room of that size. The largest
  on the disc, `SCE03003D.evt`, has 171,810 bytes, so it can take about
  12,500 more. `SCE02038.evt` can take about 21,000, `ST2110.evt` about
  39,600, `SCE01001.evt` about 66,000. Build stops before it writes
  anything and names the scene and the bytes over: shorten lines of that
  scene. The check runs in Build, not in the row checker. The limit is
  read from the game's executable. A container over it was not tried in
  the game.
* **A subtitle that needs more lines than its window shows waits for a
  button.** Seen 2026-11-30 in the first cutscene: a three-line Polish
  line whose first line was wider than the window became four lines. The
  window showed three and a ▼, and stayed until ○ was pressed. The scene
  went on behind it. Keep to the width guide and to the number of lines
  of the original.
