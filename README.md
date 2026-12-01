# Xenosaga Episode I Python Extractor

Open up **Xenosaga Episode I: Der Wille zur Macht** (PS2) on your computer.
Look at the characters in Blender and watch them move, listen to the
soundtrack, read every line of the script, recolour KOS-MOS's hair, or
translate the whole game into your own language, even one written in an
alphabet the game never had.

<table>
<tr>
<td align="center"><img src="docs/images/front/motion-kosmos-shion-walk.gif" height="240" alt="KOS-MOS and Shion walking: the kit's .glb files, each playing clip 1 of the character's field motion pack, rendered in Blender"></td>
<td align="center"><img src="docs/images/ingame-arabic-cold-open.png" height="240" alt="Arabic: the cold-open line, joined and right-to-left, drawn by the game in PCSX2"></td>
<td align="center"><img src="docs/images/ingame-hindi-movie.png" height="240" alt="Hindi: a subtitle the kit burned into the first movie, on a black bar over the English"></td>
</tr>
<tr>
<td align="center"><sub>KOS-MOS and Shion, taken out of the game<br>with their own animation, shown in Blender</sub></td>
<td align="center"><sub>The game speaking Arabic, right to left<br>(PS2 emulator, a disc the kit made)</sub></td>
<td align="center"><sub>Hindi subtitles on a movie<br>(burned in by the kit, PS2 emulator)</sub></td>
</tr>
</table>

## What is this?

A free toolkit that reads your own copy of the game and turns what is inside
into ordinary files: pictures you can open in any image viewer, 3D models for
Blender, music and voices you can play, movies, and the game's text as plain
text you can edit. When you change something, the kit writes a new copy of
the disc with your change in it, and everything you did not touch stays
exactly as it was on the original.

**Bring your own disc.** The kit contains no game data. It is made for the
USA disc (SLUS-20469), and it also reads the Japanese *Reloaded* disc. Every
picture and sound on this page was made by the kit, or captured from the game
running in PCSX2 (the PS2 emulator) from a disc the kit changed. Nothing is
retouched.

> **An AI project, made for people.** This kit was built with the help of
> AI, and its whole purpose is to make human work possible: your own
> translations, mods, art, videos and research. The goal is for more people to
> do more things with Xenosaga, and to carry it to every corner of the world in
> their own languages. It is not here to replace translators with machine
> translation. AI projects don't have to be anti-human; this one is for the
> people who love the game.

This kit has two siblings, built the same way:
[Episode II](https://github.com/LinuxJessi/Xenosaga2PythonExtractor) and
[Episode III](https://github.com/LinuxJessi/Xenosaga3PythonExtractor).
New here? **[docs/BROWSING.md](docs/BROWSING.md)** shows what comes out and
which folders to open first.

**Contents:** [Getting started](#getting-started) ·
[What you can do](#what-you-can-do) · [Models](#models) ·
[Animation](#animation) · [Changing textures](#changing-textures) ·
[Translating the game](#translating-the-game) ·
[Another alphabet](#translating-into-another-alphabet) ·
[Audio samples](#audio-samples) ·
[Movies, fonts and menus](#movies-fonts-and-menus) · [The window](#the-window) ·
[Other discs](#other-discs) · [Good to know](#good-to-know) ·
[All the guides](#docs)

## Getting started

**The easy way: download the app.** From the Releases page, download the
bundle for your system and double-click it. Everything it needs is inside;
there is nothing else to install.

| | |
|---|---|
| Windows | `Xenosaga-I-Extractor-windows/Xenosaga-I-Extractor.exe` |
| Mac | `Xenosaga-I-Extractor.app` (the first time, right-click it and choose *Open*, because the app is not notarized by Apple) |

The app opens as a page in your web browser. It finds your disc image by
itself and shows one card for each job, with a live log (more
[below](#the-window)). A good first run: *Extract assets*, then *Convert for
browsing*, then open the `browse` folder it made.

**Just want to translate?** Since v1.3.0 the download also holds **Xenosaga I
Translation Editor** (`Xenosaga-I-Translation-Editor.exe` on Windows, a
second app on the Mac, kept in the same folder). Double-click it and the
translation editor opens straight away. More in
[Translating the game](#translating-the-game).

<details>
<summary><b>Running from the source code, or from a terminal</b></summary>

From a copy of this repository (Python 3.9 or newer), double-click
`launch.bat` (Windows), `launch.command` (Mac) or `launch.sh` (Linux), or run
`python gui.py`. The first time, the launcher installs the three packages in
`requirements.txt`. To translate only, `translate.bat` / `translate.command`
/ `translate.sh` (or `python gui.py --editor`) open the translation editor by
itself.

From a terminal:

```sh
python cli.py extract --iso "Xenosaga Episode I (USA).iso" --out out/ --code
python cli.py classes --iso "Xenosaga Episode I (USA).iso" --out out/
python cli.py browse  --out out/
```

`extract` unpacks the disc into `out/dump/`. `classes` takes out the
cutscene scripts. `browse` turns it all into `out/browse/`, the folder you
actually open: PNGs, models, WAVs, MP4s and text.

`python cli.py self-test` runs every check the kit has; with
`--iso GAME.iso` it also proves, without writing anything, that the kit
rebuilds your disc's own bytes. `python build.py` (needs
`pip install pyinstaller`) builds the app yourself and then runs the app's
own checks.

</details>

## What you can do

| | What you get | Read more |
|---|---|---|
| **Look at the textures** | every picture painted onto the characters, enemies, mechs, maps and menus, as PNG, plus about 1,400 more from inside effect, scene and menu files; the card game's 117 card faces and the casino's concept sketches too | [BROWSING](docs/BROWSING.md) |
| **Open the models in Blender** | every character, enemy, weapon, mech, prop and all 248 maps as 3D files with their textures, and a posable skeleton built from the game's own skeleton files | [BLENDER](docs/BLENDER.md), [MODELS](docs/MODELS.md) |
| **Watch them move** | the game's animations attached to the models: all 4,147 clips on the disc read, with hair, skirts and coats moved by a copy of the game's own simulation | [MOTION](docs/MOTION.md) |
| **Recolour KOS-MOS's hair** | one click; the kit finds all twelve places the texture is stored | [MODDING](docs/MODDING.md) |
| **Repaint a texture** | paint over any PNG and give it back; every copy of the picture on the disc is updated | [MODDING](docs/MODDING.md) |
| **Translate the game** | every line in one page, checked as you type, built into a playable disc with one button; 382 languages to choose from | [TRANSLATING](docs/TRANSLATING.md) |
| **See a line in the game** | press ▶ In game on a line: PCSX2 starts on your patched disc at a checkpoint just before that scene (checkpoints are recorded while you play) | [TRANSLATION-EDITOR](docs/TRANSLATION-EDITOR.md#play-in-pcsx2) |
| **Use a new alphabet** | Arabic, Hindi, Georgian, Amharic… drawn into the game's own fonts, including the battle screen's; all four seen in the running game | [SCRIPTS](docs/SCRIPTS.md) |
| **Subtitle the movies** | write subtitles in any language and any script, and burn them into the cutscene movies | [SUBTITLES](docs/SUBTITLES.md) |
| **Read the script in order** | 10,561 lines and 1,173 choices, scene by scene, with speakers, story flags and the sound file each spoken line plays | [DIALOGUE](docs/DIALOGUE.md) |
| **Read the cutscene scripts** | the cutscenes are little Java programs; the kit takes them out so you can read them | [JAVA](docs/JAVA.md) |
| **Hear the soundtrack** | the music rendered from the notes and instruments on the disc, as WAV and FLAC, with MIDI and SoundFont files to remix | [MUSIC](docs/MUSIC.md) |
| **Voices, sounds and movies** | every voice line and cutscene mix, about 1,500 battle shouts and attack sounds, and the 58 cutscene movies hidden on the disc's second layer, as MP4 | [BROWSING](docs/BROWSING.md) |
| **Replace any file** | swap any file on the disc for your own; a file that grows is moved to the end of the disc | [MODDING](docs/MODDING.md) |

## Models

Every picture below is a model the kit wrote, opened in Blender and rendered,
with the textures exactly as the game stores them. The figures stand in their
resting pose here; the [next section](#animation) shows them moving.

### Playable characters

| <img src="docs/images/gallery/kosmos00.jpg" width="140" alt="KOS-MOS"> | <img src="docs/images/gallery/shion00.jpg" width="140" alt="Shion"> | <img src="docs/images/gallery/jr00.jpg" width="140" alt="Jr."> | <img src="docs/images/gallery/momo00.jpg" width="140" alt="MOMO"> | <img src="docs/images/gallery/chaos00.jpg" width="140" alt="chaos"> | <img src="docs/images/gallery/ziggy00.jpg" width="140" alt="Ziggy"> |
| :---: | :---: | :---: | :---: | :---: | :---: |
| KOS-MOS<br>`kosmos` | Shion<br>`shion` | Jr.<br>`jr` | MOMO<br>`momo` | chaos<br>`chaos` | Ziggy<br>`ziggy` |

### Notable NPCs

These are captioned with the disc's own file names (`char\npc\<name>.lex`),
spelling included.

| <img src="docs/images/gallery/albelt00.jpg" width="140" alt="albelt"> | <img src="docs/images/gallery/andrew00.jpg" width="140" alt="andrew"> | <img src="docs/images/gallery/marglis00.jpg" width="140" alt="marglis"> | <img src="docs/images/gallery/allen00.jpg" width="140" alt="allen"> | <img src="docs/images/gallery/matehws00.jpg" width="140" alt="matehws"> |
| :---: | :---: | :---: | :---: | :---: |
| `albelt` | `andrew` | `marglis` | `allen` | `matehws` |

| <img src="docs/images/gallery/hammer00.jpg" width="140" alt="hammer"> | <img src="docs/images/gallery/tonny00.jpg" width="140" alt="tonny"> | <img src="docs/images/gallery/gaignun00.jpg" width="140" alt="gaignun"> | <img src="docs/images/gallery/helmer00.jpg" width="140" alt="helmer"> |
| :---: | :---: | :---: | :---: |
| `hammer` | `tonny` | `gaignun` | `helmer` |

### Faces up close

The eyes, mouths and eyelashes of every character come out complete.

![Face close-ups of KOS-MOS, Shion, Jr., MOMO, chaos, Ziggy, Albedo and Cherenkov rendered by Blender from the kit's files, eyelashes included](docs/images/faces.png)

### Environments

| | |
|---|---|
| <img src="docs/images/gallery/MC_KUK02.jpg" width="440" alt="MC_KUK02: a café with a red tiled roof and a wooden deck, a white dome, a monorail ring behind"><br>`MC_KUK02` | <img src="docs/images/gallery/MC_DYU04.jpg" width="440" alt="MC_DYU04: a ship's bridge, dark metal floor with a round platform, a curved green screen"><br>`MC_DYU04` |
| <img src="docs/images/gallery/MC_KUK07.jpg" width="440" alt="MC_KUK07: a block of stone buildings with shop fronts, a water tank on the roof, a parked car"><br>`MC_KUK07` | <img src="docs/images/gallery/MC_MIL01.jpg" width="440" alt="MC_MIL01: a street between tall grey buildings, blue and white paving, a small station"><br>`MC_MIL01` |
| <img src="docs/images/gallery/MC_UMN02.jpg" width="440" alt="MC_UMN02: a white room with a blue U.M.N. floor emblem and a dish antenna on a mast"><br>`MC_UMN02` | <img src="docs/images/gallery/MC_SYU01.jpg" width="440" alt="MC_SYU01: a tall pale green room with consoles, pillars and a bed"><br>`MC_SYU01` |

The maps are seen from above at an angle, with the sky and the outside of the
walls hidden so you can see into the rooms. All 248 maps convert; the kit
carries no place names, so they are captioned with their file names.

**Try it:** in the app, *Convert for browsing* writes every model, and *One
model with its motion (.glb)* writes just one.

```sh
python cli.py browse --out out/ --kinds models                                    # every model and map
python cli.py model  --dump out/dump --path 'char\pc\kosmos.lex' --out kosmos.glb  # just one
```

In Blender, choose *File ▸ Import ▸ glTF 2.0*, pick the `.glb` file, and switch
the view to *Material Preview* to see the textures. Then select the skeleton,
go to *Pose Mode*, grab a bone and turn it.
**[A step-by-step guide, bones and motion included](docs/BLENDER.md#a-moving-model-step-by-step)**.

![KOS-MOS as exported, then posed in Blender through the armature the kit builds from the game's skeleton files](docs/images/kosmos-posed.png)

## Animation

<img src="docs/images/front/kosmos-turntable.gif" height="320" align="right" alt="KOS-MOS playing clip 0 of motion/kosmos_cf.fpk, a standing loop, while the camera circles her once">

The game's animations come out too. Each one becomes an action in Blender,
attached to the character's skeleton, so you can press play. All 4,147
animations on the disc can be read, and `browse` attaches them: KOS-MOS
alone comes out with 37.

The game moves hair and cloth with its own simulation while it plays, and so
does the kit, using a copy of the game's own code. KOS-MOS's hair hangs
behind her, and Jr.'s coat swings clear of his legs. There is no wind yet.

On the right, the camera circles KOS-MOS while she stands. Below, KOS-MOS and
Jr. run. The game does not name its animations, so "walk", "run" and "stand"
are just what they look like. Nobody has compared them side by side with the
running game yet.

<br clear="right">

<table>
<tr>
<td align="center"><img src="docs/images/front/motion-kosmos-run.gif" height="300" alt="KOS-MOS running: kosmos.glb playing clip 3 of motion/kosmos_cf.fpk, rendered in Blender"></td>
<td align="center"><img src="docs/images/front/motion-jr-run.gif" height="300" alt="Jr. running, his long coat swinging out behind his legs: jr.glb playing clip 3 of motion/jr_cf.fpk, rendered in Blender"></td>
</tr>
<tr>
<td align="center"><sub>KOS-MOS running</sub></td>
<td align="center"><sub>Jr. running: the coat moves the way<br>the game's simulation moves it</sub></td>
</tr>
</table>

```sh
python cli.py model  --dump out/dump --path 'char\pc\kosmos.lex' --out kosmos.glb \
       --motion 'motion\kosmos_cf.fpk#1,3'
python cli.py motion --dump out/dump --sweep      # read every animation on the disc
```

How the animations were decoded, straight from the game's own code:
[docs/MOTION.md](docs/MOTION.md).

## Changing textures

The disc is friendly to changes. The kit writes them back in place, so
everything you did not touch stays byte for byte the same as the original.

**Recolour KOS-MOS's hair** with one click (*Recolor KOS-MOS's hair* in the
app). Her hair is stored in twelve places on the disc, and the kit finds
every one. This was played in the emulator:

| | |
|---|---|
| ![KOS-MOS model close-up, recolored hair](docs/images/pinkhair-model-closeup.png) | ![Battle screen, recolored KOS-MOS landing a HI-CRITICAL](docs/images/pinkhair-battle.png) |

**Repaint any texture.** Edit the PNGs the kit gave you in any paint program,
then give the folder back (*Textures: write edited PNGs back* in the app).
Each pixel takes the nearest colour the game allows in that part of the
picture, identical copies of the picture in other files are updated too, and
every picture is checked again before anything is written. This has been
checked by reading the new disc back, not yet in the game.

```sh
python cli.py texture-import --iso GAME.iso --tree out/browse/textures_png --out MODDED.iso
python cli.py patch --iso GAME.iso --out MODDED.iso --set 'chain0:char\pc\kosmos.xtx=my_kosmos.xtx'   # replace any file
```

How it all works, in enough detail to build on: [docs/MODDING.md](docs/MODDING.md).

## Translating the game

**The translation editor** is the easy way, for any language. It shows every
line on the disc in one page, sorted by type. You type your translation next
to the English; it fills in accents for you, checks each line as you type
and shows how it will look in the game's own font. When you are done, press
**Build** and you get a disc that plays in your language. No programming
needed.

* 382 languages to choose from, from French to Cherokee.
* Letters the game lacks are drawn from a font on your computer.
* Length guides, previews, automatic backups and one Build button.
* Arabic and N'Ko are drawn with their letters joined, the way they are
  written; this was seen in the emulator.

![The translation editor: places in the game, the English lines, and a translation with its preview in the game's font](docs/images/editor-translating.png)

*The editor: places in the game on the left, the English and your
translation in the middle, and on the right a warning that the French line
is too wide, with a* Wrap to fit *button and a preview in the game's font.*

<img src="docs/images/editor-language-setup.png" width="640" alt="Language setup for Polish: 16 extra letters drawn from a font on the computer, a list of fonts that have every letter, and a test sentence in the game's font">

*Starting a project: pick your language, choose the font the missing letters
come from, and see a test sentence in the game's font.*

These sample lines were drawn by the editor's Language setup in the game's
own font, with the letters it never had added from a font on the computer
(editor previews, not pictures from the running game):

![Twelve sample lines drawn in the game's font: Chinese, Cherokee, Arabic, Inuktitut syllabics, N'Ko, Tifinagh, Amharic, Georgian, Khmer, Vai, Armenian and Thai](docs/images/editor-scripts.png)

**Start here:** [docs/TRANSLATING.md](docs/TRANSLATING.md), a step-by-step
guide for beginners. Every detail of the editor is in
[docs/TRANSLATION-EDITOR.md](docs/TRANSLATION-EDITOR.md), and
[docs/FRENCH-TRANSLATION-GUIDE.md](docs/FRENCH-TRANSLATION-GUIDE.md) walks
through a French translation by hand.

**Prefer plain text files?** The kit can also write everything as UTF-8 files
you can edit in anything, and put them back:

* **Menus, text boxes and mails:** `text-export` / `text-import` (all 914
  text files; every one is checked to fit before anything is written).
* **Cutscene and field dialogue:** `evt-export` / `evt-import`, any length.
  The opening tutorial has been played through in French.
* **Menu and battle words** inside the game's program: `ovl-export` /
  `ovl-import`.
* **What is covered:** `text-coverage` lists every place the disc keeps text
  and the tool that writes each one back
  ([MODDING](docs/MODDING.md#10-what-is-covered--text-coverage-coveragepy)).

## Translating into another alphabet

The USA game only knows Latin letters. To show another script, the kit draws
the letters your translation needs into the game's own fonts, then writes
your text using them. It handles the hard parts for you: letters that change
shape when joined, right-to-left lines and line wrapping. The battle screen's
separate font gets new letters too. These are pictures of the game drawing
them in the emulator, from a disc the kit rebuilt:

| | |
|---|---|
| ![Hindi: KOS-MOS confirming the battle program, drawn by the game from a rebuilt font](docs/images/ingame-hindi-program-set.png) | ![Georgian (Mkhedruli): KOS-MOS's command bars in the battle screen's own font](docs/images/ingame-georgian-battle.png) |
| *Hindi in a dialogue box* | *Georgian on the battle screen* |
| ![Amharic: a U.M.N. mail](docs/images/ingame-amharic-mail.png) | ![Hindi: a subtitle the kit burned into the first movie, on a black bar over the English](docs/images/ingame-hindi-movie-2.png) |
| *Amharic in a mail* | *Hindi movie subtitles* |

**Joined letters.** Arabic and N'Ko letters are meant to touch. The game drew
a small gap on each side of every letter; the kit now closes it. Before on
the left, after on the right:

<img src="docs/images/ingame-xs1-arabic-nko-joined.png" width="640" alt="Arabic before and after: letters that join now touch, in a cutscene subtitle, the field window, the load screen and a prompt; N'Ko in the same places">

The whole procedure: [docs/SCRIPTS.md](docs/SCRIPTS.md). Several of the
formats behind it were first worked out by poketony for the Korean
translation [XS1KOR](https://github.com/poketony/XS1KOR).

## Audio samples

Press play. These all came out of the kit, from the USA disc. The disc
stores its music as notes and instruments, not as recordings, and the kit
plays them the way the game does (a recreation by the kit, not a recording
of the console). These are the five different pieces the disc holds, as
25-second excerpts; the titles are the ones written inside each music file.
The picture behind each song is a map from the game, not necessarily where
the song plays.

**Battle1** · `BATTLE1`

https://github.com/user-attachments/assets/daf24e96-e66e-4ed0-9ffc-f889a421fa53

**LastBattle** · `BATTLE3`

https://github.com/user-attachments/assets/fb6918e8-e9eb-416d-b71f-91f5ccc94cb1

**Escape!** · `ENV_KUK03B`

https://github.com/user-attachments/assets/d0a64d00-7cf6-4a08-9dd7-eeda37ff3588

**U.M.N.Mode** · `ENV_UMN`

https://github.com/user-attachments/assets/73bbb8a9-c214-4091-aac6-14b4e6ce7dbe

**Jingle2** · `JINGLE1`

https://github.com/user-attachments/assets/4e6e59cc-b33e-4b86-8afd-c4aa6deae057

**A voice line and battle shouts**: a line from the streamed cutscene audio
(`sound/vda/s191008.vds`), then Jr., KOS-MOS, MOMO and Ziggy's attack and
boost shouts (`yamamoto/snd/sed`)

https://github.com/user-attachments/assets/5d17f7f9-fed2-4d7d-ac78-c8d6c386f0e4

The same clips are in [docs/samples/](docs/samples/) as MP3 files, and
[docs/gallery/make_audio_videos.py](docs/gallery/make_audio_videos.py) makes
these videos from them. The full set (every song, all 103 voice streams,
every battle sound) comes out of your own disc. How the music was brought
back to the right tempo, and the composer's name hiding in the files:
[docs/MUSIC.md](docs/MUSIC.md).

## Movies, fonts and menus

| | |
|---|---|
| <img src="docs/images/tour/movie_1001_1.jpg" width="400" alt="A frame from movie 1001_1: Shion at a console, with the burned-in subtitle Hmm..."> | <img src="docs/images/tour/ui_sheets.png" width="400" alt="Menu pictures: the MAIL, DATABASE, EVS and PLUGIN icons, the casino exchange window, the battle commands and a casino portrait"> |
| A frame of the first Woglinde movie (`1001_1`) | Menu pictures: the U.M.N. icons, the casino exchange window, the battle commands, a casino portrait |
| <img src="docs/images/tour/font_sheet.png" width="300" alt="font0 glyph sheet 0: symbols, Latin, kana, Greek, Cyrillic and kanji"> | <img src="docs/images/tour/title.jpg" width="400" alt="The title screen"> |
| One page of the game's main font | The title screen, one of the full-screen pictures |
| <img src="docs/images/tour/textures_kosmos.png" width="400" alt="KOS-MOS's texture page from char/pc/kosmos.xtx, enlarged"> | <img src="docs/images/tour/recolor_preview.png" width="400" alt="KOS-MOS hair and face textures, blue before and pink after"> |
| KOS-MOS's textures, enlarged | The hair recolour preview: before and after |

## The window

![The kit's window: a card per job, the Extract assets card open, the environment panel on the right](docs/images/front/gui-window.png)

The app is a page in your browser that only your own computer can see. Each
job has a card, numbered in the order you would usually use them: browse the
disc, extract it, convert it, render the soundtrack, then the cards that
change the game (recolour, text, dialogue, new alphabets, subtitles,
textures). *Show command* prints the command line a card will run, for anyone
who wants to learn the terminal way. The **Translation editor** button at the
top opens the editor. (The disc in this picture is an empty stand-in.)

## Other discs

`python cli.py region --iso GAME.iso` says which version a disc image is, and
what the kit has been checked with on it.

* **USA disc** (SLUS-20469): everything on this page.
* **Japanese *Reloaded* disc** (SLPS_290.05): lists, extracts and exports its
  text, fonts and dialogue, and it is where the translation editor reads the
  Japanese original from.
* The kit's writing tools were proven on the USA disc. No disc written from
  another version has been played, and the 2002 Japanese original has not
  been tried at all. If something breaks, please open an issue with the
  exact error.

## Good to know

**How the disc is put together, in three sentences.** All the game data
sits in a few big files, read end to end as "chains" with a table of
contents at the front. The second layer of the DVD is not in the file system
at all: it holds 58 cutscene movies the game plays by position, and the kit
finds them by scanning. About 2,100 files are compressed with Monolith's own
scheme, and the kit's compressor rebuilds them exactly, which is what makes
clean changes possible. (The full story: [docs/FORMATS.md](docs/FORMATS.md).)

**Treats for the curious.** The game's programs still carry their function
names, the cutscenes are compiled Java 1.1, and the disc shipped eight
developers' personal working folders, test maps and all
([docs/FINDS.md](docs/FINDS.md), [docs/HISTORY.md](docs/HISTORY.md)).

**Still open:** comparing the animations and the maps with the running game,
wind in the hair and cloth, and the last map textures (one map's textures
are stored somewhere not yet found, and two maps have 4-bit textures). The
full history: [docs/UPDATES.md](docs/UPDATES.md).

## Docs

| Read this | When you want to |
|---|---|
| [BROWSING.md](docs/BROWSING.md) | know what the kit writes and where to look first |
| [BLENDER.md](docs/BLENDER.md), [MODELS.md](docs/MODELS.md) | bring the models into Blender; learn how the models and skeletons work |
| [MOTION.md](docs/MOTION.md) | learn how the animations work, and what was checked |
| [MODDING.md](docs/MODDING.md) | change the game: recolours, textures, any file, text coverage |
| [TRANSLATING.md](docs/TRANSLATING.md) | **translate the game into your language, step by step, no programming** |
| [TRANSLATION-EDITOR.md](docs/TRANSLATION-EDITOR.md) | look up every detail of the translation editor |
| [FRENCH-TRANSLATION-GUIDE.md](docs/FRENCH-TRANSLATION-GUIDE.md) | translate by hand with text files, step by step |
| [SCRIPTS.md](docs/SCRIPTS.md) | translate into a script the game never had |
| [SUBTITLES.md](docs/SUBTITLES.md) | add subtitles to the cutscene movies |
| [DIALOGUE.md](docs/DIALOGUE.md) | read the game's dialogue scene by scene |
| [JAVA.md](docs/JAVA.md) | read the cutscene scripts |
| [MUSIC.md](docs/MUSIC.md) | play and remix the soundtrack, and read how it was brought back |
| [FINDS.md](docs/FINDS.md), [HISTORY.md](docs/HISTORY.md) | enjoy the leftovers and the history the disc records |
| [MANUAL-PIPELINE.md](docs/MANUAL-PIPELINE.md) | see how you would make KOS-MOS's hair pink with no kit at all, using a hex editor |
| [ARABIC-TRANSLATION-SPEC.md](docs/ARABIC-TRANSLATION-SPEC.md) | read the original right-to-left design notes |
| [FORMATS.md](docs/FORMATS.md) | see how every file is laid out, byte by byte (for tool writers) |
| [CODEBASE.md](docs/CODEBASE.md) | find your way around the code (for programmers) |
| [UPDATES.md](docs/UPDATES.md) | see what changed, and when |

## Credits

The decompression, the texture layout and the model format were first
learned from [Lakuwu's xenotool](https://github.com/Lakuwu/xenotool) and
written again here, with credit where each piece is used in
[docs/FORMATS.md](docs/FORMATS.md). The font files' layout, the rules for
resized cutscene scripts, the mail files' pointer table and the idea of
moving grown files rather than rebuilding the disc were first worked out by
poketony for [XS1KOR](https://github.com/poketony/XS1KOR), the Korean
translation of the Japanese release, and written again here for the USA
disc; how the game addresses its font, orders its letter slots and spaces its
letters was read from the game's program for this kit. The compressor, the
table of contents, the hidden-layer movie finder, the Java script finder,
the audio and music decoders, the menu-colour and model-texture work, and
the whole writing layer were worked out for this kit.

Xenosaga Episode I was made by Monolith Soft and published by Namco. This
project is not affiliated with either and contains no game data.

**Sibling kits:** [Episode II](https://github.com/LinuxJessi/Xenosaga2PythonExtractor) ·
[Episode III](https://github.com/LinuxJessi/Xenosaga3PythonExtractor)
