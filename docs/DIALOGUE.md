# Dialogue: every line a script draws, in script order

This page shows you how to read the whole game's dialogue as plain text,
scene by scene, in the order the scripts play it, with who says what.

## In short

* The kit writes one text file per scene with every line of dialogue,
  the speaker's name, the choices you can pick and the places the story
  branches.
* The scenes are listed in a reading order that starts at the opening of
  the game and follows the scripts from one scene to the next.
* It is for reading. To change a line, use the translation editor
  ([TRANSLATING.md](TRANSLATING.md)); every line carries a short key that
  finds it there.
* It only reads your disc image. It changes nothing, and takes about 15
  seconds.
* On the USA disc: 10,561 lines and 1,173 choices.

## Step by step

1. In the app, open **Dialogue: read it in script order**.
2. Pick your disc image and an output folder. To get only some scenes,
   type their names under **Only these scenes** (for example `ST0210`).
3. Press **Write transcripts**.
4. Open `order.txt` in the output folder to see the scenes in reading
   order, and the files in `scripts/` to read each scene.

From a terminal, the same thing:

```sh
python cli.py dialogue --iso GAME.iso --out lines/                 # the whole disc, about 15 s
python cli.py dialogue --iso GAME.iso --out lines/ --only ST0210   # one container
python cli.py dialogue --iso GAME.iso --out lines/ --all           # keep debug text
```

The first line writes every scene. The second writes one scene. The third
also keeps the developers' debug text.

## Reading tool and editing tool

`evt-export` is the tool for *editing* scene dialogue: it dumps all 44,603
string literals of the 567 scene containers, in constant-pool order (which
is alphabetical), debug prints and identifiers included. `dialogue` is the
tool for *reading*: only what a script puts on the screen, in the order its
code runs it, with speakers, choices, the flags it tests, the scenes it
jumps to and the sound stream each voiced line starts.

It only reads the image. Every line keeps its `evt-export` key
(`[@3.316]` = class row 3, pool entry 316 of that container), so a line
maps straight to the `@3.316` row of the export tree, or to the same row in
the translation editor, when you want to change it.

## What comes out

| Path | What |
|---|---|
| `scripts/<container>.txt` | a transcript per scene container (409 of the 567 on the USA disc have lines) |
| `order.txt` | every container in reading order, with the planner file that runs it and the scenes it jumps to |
| `dialogue.csv` | a spreadsheet file with every row: `order, scene, container, class, method, pc, kind, speaker, text, stream, key, hidden` |

On the USA disc: 10,561 lines (685 of them with a sound stream) and 1,173
choices; 10,318 more rows are debug prints and developer menus, kept out
of the transcripts and present in the CSV with the reason in `hidden`.

A field map reads like this (`ST0210`, the Encephalon tutorial):

```
# ST0210  (chain 0, scene\ST0210.evt)
# run by cf0210; map MC_VOK21

== ST0210.EOB ==
  (tests flag 1019/1)
  (sets flag 1019/1 = 1)
  Allen: Oh yeah, Chief, almost forgot to mention about the body flashing phenomenon.  [@3.316]
  Allen: After a battle, you'll flash for a few seconds. [...]  [@3.285]

== ST0210.NewBatlleMenu ==
    > Normal Attacks  [@3.315]
    > Tech Attacks  [@3.315]
    > Sub-Menus  [@3.315]
    > Switch to Real Combat  [@3.315]
  --- case 0
  KOS-MOS: The battle program has been set. Entering battle mode. Please approach the target.  [@3.328]
  ...
  --- case 3
  KOS-MOS: Battle program has been set.  [@3.286]
  Allen: You want to move on to real combat? [...] Are you ready?  [@3.331]
    > Yes  [@3.330]
    > No  [@3.330]
  (sets flag 1019/1 = 1)
  -> ev1900 (SCE010B00)
```

and a voiced cutscene like this (`SCE01003B1`):

```
# SCE01003B1  (chain 1, scene\SCE01003B1.evt)
# run by ev1031; map MC_VOK01, MC_VOK26; movies 0001, 0004, 0020, 0050, 1003

== SCE01003B1.play ==
  (stream 1191003)
  allen: Here we go...  <stream 103011>  [@14.407]
  allen: What's going on?!  <stream 103021>  [@14.464]
  op_a: A brand-new network is  <stream 103022>  [@14.381]
  op_a: being created within / the KOS-MOS mainframe.  [@14.491]
```

`/` is a line break inside one text. `== Class.method ==` is the method
the lines are in; `---` marks a place a branch lands (`--- case N` for a
`switch`); `?` is a menu's question and `>` one of its options; `->` is a
jump to another scene.

## Good to know

* The transcripts show the order the scripts give, not a recording of
  someone playing. A map is listed where the reading order first reaches
  it, with all its conversations, whatever chapter each belongs to.
* Branches are marked, not followed: the transcript shows both sides of
  a choice and the story flags tested, but not which side your save takes.
* Voiced lines show the number of their sound stream. The kit does not
  match those numbers to audio files.
* Nothing here has been compared against a recorded playthrough.

## Technical details

### Where the lines come from

All of it is in the `.evt` containers: real Java class files
([JAVA.md](JAVA.md)). `dialogue.py` reads the bytecode of every method
(the walk is `txfam_evt.py`'s, the one the translation editor uses to tell
drawn text from debug text, plus a second pass of its own for fields,
integer arguments and branches).

* **Field maps** (`scene\ST####.evt`, 386 containers) keep each message as
  a `String[]` field built in the constructor:

  ```java
  String[] allen_2 = { "/[label(Allen)]", "Oh yeah, Chief, ...", "/[waitkey(64)]/[clear()]" };
  ```

  and show it with `win.print(this.allen_2, 0)`. The transcript puts the
  message where a method loads the field (`getfield`), so a method reads
  top to bottom the way its code does. The `/[label(X)]` element names
  the speaker. Messages no method loads (`ST0210.allen_0`, "Chief, which
  program shall I boot up?") are listed at the end of the transcript under
  *messages no method loads*.
* **Cutscenes** (`scene\SCE#####.evt`, 181 containers) pass the text to a
  script method (`MSG`, `sMSG`, `iMSG`, `msg_print`, `MSGW`, ...) that
  ends in `Window.print`. Which methods draw which argument is worked out
  from the bytecode to a fixpoint, per container. The speaker is the
  object whose face is passed (`this.allen.face` gives `allen`: the
  script's own field name) or, where the call passes a name string, that
  string; a Japanese name (`シオン`) is shown as the English name the USA
  disc uses for it in `/[label(...)]` tags (`Shion`), from
  `txspeakers.json`.
* **Choices** are `Menu.addQuery` (the question) and `Menu.addItem` (the
  options, one per line of the string).
* **Tags.** `/[waitkey()]`, `/[clear()]`, `/[close()]`, `/[color()]` and
  the like steer the window and are dropped. `/[font(X)]` draws X in the
  emphasis face and `/[ruby(base/reading)]` draws the base: X and the
  base stay in the line.
* **Sound streams.** A voiced line is preceded by
  `Sound.streamPlay(id)`, usually through the scene's `SoundstreamPlay`
  helper. The transcript shows the id on the line that follows. The ids
  are the scripts' numbers (`103011` in scene 1-03); the kit does not map
  them to audio files or cut the voice into clips.

### What "in order" means, exactly

True play order is a property of a playthrough: which flags are set, which
people you talk to. The disc holds the scripts, not a playthrough, so the
order here is the order the data itself gives:

1. **Inside a method** lines are in bytecode order. Branches are neither
   flattened nor evaluated. A `---` rule marks every place a conditional
   branch, a `goto` or a `switch` case lands, and the story flags a method
   tests or sets (`Runtime.getFlags(n, bits)` / `setFlags`) are printed
   where the code has them. The transcript does not say which branch a
   given save takes.
2. **Inside a container** methods come in class-file order (the
   compiler's: source order). Constructors are left out: they only build
   the message fields.
3. **Across the game** the containers are listed by a walk of the scripts'
   own jump graph. `Runtime.jumpEvent(n)` starts `scene\ev<n>.txt` and
   `Runtime.jumpCF(n, entry)` starts `scene\cf<n>.txt`; each of those
   planner files names the container it runs (`script SCE01001`) and the
   maps and movies it loads. The walk starts at the event planner nothing
   jumps to, lowest number first (on the USA disc that is `ev1000`, the
   opening), follows the jumps in code order, depth first, and lists each
   container the first time it is reached; containers no jump reaches come
   last, by planner number. `order.txt` is that list:

   ```
      1  ev1000  SCE010OP         0  -> ev1010
      2  ev1010  SCE01001        46  -> cf0210
      3  cf0210  ST0210          20  -> ev1900
      4  ev1900  SCE010B00        0  -> cf9001
      5  cf9001  ST9001           0  -> ev1020
      6  ev1020  SCE01002        41  -> cf0230
   ```

   That is a reading order the data supports; its first entries follow
   the opening of the game. It is not a recording of a playthrough: a map is
   listed where the walk first enters it, with all its conversations,
   whatever chapter each belongs to. Twelve jump targets have no planner
   file on the USA disc (`ev1090`, `cf0310`, ...): they are marked `?` in
   `order.txt` and "(no planner file on the disc)" in the transcripts.

### Other builds

On the Japanese *Reloaded* disc the same command writes the Japanese lines
(20,436 lines in 492 containers). Two things differ: the editor's rule
"Japanese text is developer text", right for the USA disc, is switched off
there, so the developers' debug menus are in the transcripts as choices;
and the self-test's disc checks are keyed to the USA disc and are skipped.

### Checked how

`python cli.py self-test --iso GAME.iso` runs the bytecode walk on a
hand-made method, then on the USA disc checks that the tutorial's lines
and its jump are where they should be, that the reading order starts
`ev1000`, `ev1010` and lists every container once, and that every one of
the 9,730 dialogue and choice rows the translation editor offers is placed
in a transcript. Nothing here has been compared against a recorded
playthrough.
