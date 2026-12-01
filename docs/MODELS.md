# Models: `.lex` meshes and `.jnt` skeletons

This page explains how the game's 3D models and maps come out of the disc,
what you can expect from them, and what is still missing. If you only want
to open the models, [BLENDER.md](BLENDER.md) is the page for you.

## In short

* Every 3D model on the disc comes out: characters, enemies, weapons,
  mechs (the A.G.W.S.), props, and the game's 248 maps (its rooms and
  areas). That is 1,317 models.
* Each one becomes a `.glb` file, a 3D model file that Blender and most 3D
  apps open. The texture (the painted picture wrapped around the model)
  is inside the file.
* 760 of them have a skeleton, the set of bones that makes a model
  posable. It is built from the game's own skeleton files and was checked
  against the running game.
* 1,147 models have their texture. The rest have no texture file the kit
  can pair them with (mostly the card game's pieces).
* You cannot yet put an edited model back into the game. You can change
  the colours of its textures ([MODDING.md](MODDING.md)).

<img src="images/gallery/MC_DYU04.jpg" width="420" alt="MC_DYU04, the Durandal bridge map, rendered in Blender from the kit's .glb">

The Episode II and III kits have a page of the same name for their own
formats (`.pxy` / `.xhr`). Episode I's are different files with the same
job. The byte layouts are in [FORMATS.md](FORMATS.md) under "LEX models"
and "JNT skeletons". Code: `lex.py` (reader, skeleton, glTF writer) and
the `models` kind in `browse.py`.

## Getting them

1. **Unpack the disc.** In the app, use **Extract assets**. From a terminal:

   ```sh
   python cli.py extract --iso GAME.iso --out out/
   ```

   This copies the disc's files to `out/dump/`.
2. **Convert the models.** In the app, use **Convert for browsing** with
   **Models** ticked. From a terminal:

   ```sh
   python cli.py browse  --out out/ --kinds models
   ```

   This writes one `.glb` per model under `out/browse/models/`, in the
   game's own folders (`chain0/char/pc/kosmos.glb`).
3. **Or make just one model or one map.** In the app, use **One model with
   its motion**. From a terminal:

   ```sh
   python cli.py model --dump out/dump --path 'map\MC_KUK02.lex' --out MC_KUK02.glb
   ```

   This writes the one file you name.

## How a model is put together, in plain words

A model on the disc is a few files that work together:

* **The mesh** (`.lex`) is the shape: the corners and triangles that make
  up the body. It also says which part of the texture each triangle uses.
* **The texture** (`.xtx`) is the painted picture. The game stores the
  colours of many textures as a short list of colours each part may use
  (a palette). Which palette goes with which part is written only in the
  models, so the kit reads the models to colour the textures right.
* **The skeleton** (`.jnt`) is the set of joints. Each corner of the mesh
  says which joints move it and by how much (the skin weights).
* **A companion** is a small extra model that shares a body's texture,
  such as `kosmos_face.lex` beside `kosmos.lex`. The kit merges it into
  the body.

The kit reads all of these and writes one `.glb` with the mesh, the
texture, the skeleton and the weights inside. The details of each piece,
and how each was proven, are under [The pieces](#the-pieces) further down.

## Maps

The maps are the game's places: one model for each room or area. They
open in Blender like the characters. Below are ten of them, and after that
what was fixed and what is still missing.

The environments are the 248 `map\MC_*.lex` files: one model per room or
area, 37,999 meshes and 3,475,471 triangles in all, each with an `.xtx`
texture of the same name except `MC_GUN08`. All 248 convert, 247 textured.
The file names group them by area (`MC_DYU` 17 files, `MC_ELS` 24, `MC_KUK`
24, `MC_VOK` 36, `MC_KAS` 30, `MC_EVE` 25 and so on); the kit carries no
place names, and none are given here beyond what a texture says in letters.

| | |
|---|---|
| <img src="images/gallery/MC_KUK02.jpg" width="420" alt="MC_KUK02"><br>`map\MC_KUK02.lex` | <img src="images/gallery/MC_DYU04.jpg" width="420" alt="MC_DYU04"><br>`map\MC_DYU04.lex`: `DURANDAL` is on its signs |
| <img src="images/gallery/MC_KUK07.jpg" width="420" alt="MC_KUK07"><br>`map\MC_KUK07.lex` | <img src="images/gallery/MC_MIL01.jpg" width="420" alt="MC_MIL01"><br>`map\MC_MIL01.lex` |
| <img src="images/gallery/MC_UMN02.jpg" width="420" alt="MC_UMN02"><br>`map\MC_UMN02.lex`: `Unus Mundus Network` is on its wall | <img src="images/gallery/MC_SYU01.jpg" width="420" alt="MC_SYU01"><br>`map\MC_SYU01.lex` |
| <img src="images/gallery/MC_DYU01.jpg" width="420" alt="MC_DYU01"><br>`map\MC_DYU01.lex` | <img src="images/gallery/MC_KUK12.jpg" width="420" alt="MC_KUK12"><br>`map\MC_KUK12.lex` |
| <img src="images/gallery/MC_UTA13.jpg" width="420" alt="MC_UTA13"><br>`map\MC_UTA13.lex` | <img src="images/gallery/MC_PRO08.jpg" width="420" alt="MC_PRO08"><br>`map\MC_PRO08.lex` |

Each picture is the `.glb` that `cli.py model` writes for that file,
rendered in Blender from a raised three-quarter view with the sky shells
hidden and back faces culled. `sh docs/gallery/make_maps.sh out/dump` makes
all ten again (`docs/gallery/render_gallery.py` is the Blender script, taken
from the Episode III kit).

### What the first map renders showed

Rendering the maps turned up five faults in the reader, all fixed on
2026-11-21. Each was a rule that held for the characters and not for maps.

* **Rectangles were cut short.** The rectangle's fields were read with
  two of them truncated: the top two bits of the first row and the low
  four bits of the first column. Any rectangle starting below row 255 came
  out 256 rows too tall, and the texture decoder then painted a palette
  over the textures above it. 184 of the 248 maps had such a rectangle;
  183 map textures decode differently now, and so do 30 enemy, 59 object,
  27 weapon, 16 mech and 11 character textures. Rectangles that clamp on
  one axis and repeat on the other (242 materials) were read as nonsense.
* **Paletted materials taken for true colour.** The test was one byte of
  the palette address being 0xFF, which is also true of a palette parked in
  the last rows of the canvas. 22 maps had such materials (148 of them);
  `MC_DYU04` draws most of its bridge from one.
* **V read from the wrong place.** `MC_DYU04` and `MC_DYU04B` send a normal
  with each V coordinate; the reader took the first float of each group for
  V. Every textured triangle of those two maps was smeared.
* **Two maps came out empty.** `MC_UMN01` and `MC_UMN02` send each batch as
  one upload; the reader expected three. They are 259 and 277 meshes.
* **Tiled textures ran into their neighbours.** 453,072 of the 3,439,158
  textured map triangles run past their rectangle, nearly all of them on
  an axis that repeats. They now repeat (see "A repeating material gets a texture of its own").

Format 0x30 is read too (`MC_BTL01` went from 3,136 to 3,676 triangles,
`MC_KUK12` from 11,726 to 11,738).

### What is still open on maps

* **`MC_GUN08` has no texture.** There is no `MC_GUN08.xtx`, and its
  materials name small textures (8 to 256 pixels a side) at addresses of
  their own. Where those textures are stored was not found. One object,
  `obj\aobj000\acc_064.lex`, is the same case.
* **4-bit textures.** Eleven materials in `MC_EVE36` and `MC_EVE41` are
  PSMT4; the decoder reads the canvas as 8-bit only, so those regions are
  wrong. (The card game's models have 57 more.)
* **A sphere of noise** stands beside the bridge in `MC_VOK11` (and its
  copy `MC_TST01`) and `MC_DYU01`. Whether that region of the texture
  holds a picture the decoder misses, or is filled by the game while it
  runs, was not looked into. `MC_DYU04` has one such 256 x 256 region.
* **A few rectangles the UVs do not fit.** About 0.3 % of the triangles of
  clamping materials sit outside their rectangle, nearly all in `MC_GUN08`
  (above), `MC_ELS07B`, `MC_GNK01` and `MC_UMN02`.
* **No placement.** A map file is one room. How rooms join, and where the
  objects of `obj\` stand in them, is in other files that are not read.
* **Sky shells and far backdrops** are part of the same file as the room;
  the render script hides the largest ones, the `.glb` keeps everything.
* **Not compared with the running game.** The pictures were looked at, by
  eye, for textures in place and readable lettering. Nothing was checked
  against a frame of the game.

## What is not done

What the kit does not do yet, or has not checked:

* **Motion is decoded** and is no longer on this list: see
  [MOTION.md](MOTION.md). What stays open there is the comparison with the
  running game, skirts and wind in the hair and cloth simulation, and face
  animation.
* **Blend shapes** (weight format 1024) are ignored.
* **Two vertex formats (0xA0, 0xC0) and two weight formats** are skipped
  (see [The pieces](#the-pieces)); whatever is skipped is listed in the `.glb`'s `extras`.
* **No importer.** An edited mesh cannot be written back; texture recolours
  are the route ([MODDING.md](MODDING.md)).
* **Not compared with the running game** beyond the skeleton check (see
  [Skeleton](#skeleton-jnt)):
  the colour scale of the vertex colours, the alpha modes and the mirror
  sense of the models are as the files give them.

## Technical details

The rest of this page is for people who want the exact facts: the counts,
the file structure and how each part was proven.

### What is on the disc

Counted on the USA disc (SLUS_204.69) on 2026-11-21:

| | Count |
|---|---|
| `.lex` model files | 1,317 |
| `.jnt` skeleton files | 760 |
| `.xtx` texture files | 1,269 |
| companion models merged into their body | 104 |
| models written as `.glb` | 1,317 (every file) |
| of those, textured | 1,147 |
| with a skeleton from a `.jnt` | 760 |
| meshes with triangles, all models | 49,557 |
| triangles, all models | 5,175,383 |
| files written with parser warnings | 4 |
| of the `.lex` files, maps (`map\MC_*.lex`) | 248, with 3,475,471 of the triangles |

Counted by running every `.lex` of the extracted disc through the builder
`browse` uses (about twenty minutes of pure Python on an Apple-silicon
laptop that was busy with other work). The 170 untextured models have no
`.xtx` they can be paired with by name (the card game's pieces, mostly).
The four files with warnings are objects (`obj\mobj000\mobj_009`, `_016`,
`_026`, `_084`) with meshes in vertex formats 0xA0 and 0xC0, which are not
read. `kosmos.glb` has 43 meshes, 4,568 triangles and one armature;
`shion.glb` 39 meshes and 5,012 triangles; `ziggy.glb` 37 and 5,064.

A **companion** is a model with no texture file of its own that shares a
body's texture: `kosmos_face.lex` beside `kosmos.lex`. `browse` merges it
into the body's `.glb` and also writes it on its own.

### The pieces

#### Mesh (`.lex`)

A header (name, artist, bounding box, a table of matrix pairs), then one
block per mesh. A mesh's vertex data is a PS2 VU1 display list: VIF
commands that unpack vertex batches and run the micro-program once per
triangle strip.

* **Positions are already in model space**, in metres, Y up. KOS-MOS is
  1.73 units tall. The matrix table is not needed to assemble the mesh.
* **Three vertex formats** are decoded: floats with normals (0x80), floats
  without normals with byte colours (0x10), and 0x30, which is 0x10 with
  one more upload of three floats per vertex (six glass meshes in two
  maps; the extra upload is not interpreted). Formats 0xA0 and 0xC0 are
  not read (nine meshes in four object files). The uploads say what they
  hold by their size: two maps send format 0x10's second upload as four
  floats (normal and V) where the rest send V alone, and two more send
  every batch as format 0x80's single upload.
* **A strip** of `count` vertices is `count - 2` triangles, the winding
  flipped on every odd one.
* **Materials can change in mid-stream.** A batch whose header carries tag
  0x40 is not vertices but a material block for every later strip of that
  mesh. Cherenkov's jacket draws its sleeves from a second palette that only
  such a block names, so a reader that takes materials from the mesh headers
  alone colours them wrong.
* **Batches that do not start at VU address 0** are constant uploads, not
  vertices, and are skipped.

**Proof.** Triangle and weight-group counts were checked byte for byte
against Lakuwu's xenotool on the retail disc, which is where the structure
was learned.

#### Texture coordinates and the texture

UVs are GS texture coordinates: a texel is `(s * 2^TW, t * 2^TH)`, with the
texture size taken from the `TEX0` register writes inside the model's own
display list (1024 x 256 for a character sheet), **not** from the size of
the decoded picture, which can be narrower. Each *triangle* is then wrapped
by whole periods into its material's rectangle; doing it per vertex tears
the triangles that straddle a seam.

A material carries two GS register values. One is a `TEX0`: the pixel
format, the texture size, and the address of its palette, which is a
16 x 16 tile on the texture's canvas. The other is a `CLAMP`: the rectangle
of the texture the material draws from, and whether the texture stops at
the rectangle's edge or repeats inside it, per axis. A true-colour material
(hair sheets, screens and signs on maps) has pixel format 0 and no palette,
and its rectangle is in canvas coordinates. Which palette each region of a
texture uses is therefore known only from the models that draw it, and that
is why the texture decoder takes the `.lex` files as input
([FORMATS.md](FORMATS.md), "XTX textures").

**A repeating material gets a texture of its own.** When a triangle of a
repeating material runs past the rectangle (a tiled floor, a roof, a strand
of hair), the game wraps it back inside. On one shared picture it would run
into the neighbouring textures instead, so the `.glb` carries the rectangle
again as a small separate image for that material, set to repeat. A model
therefore has one large image and, usually, a handful of small ones.

**Proof.** All 36,708 materials on the disc decode as these two registers
with no field left over. On the Durandal bridge map (`MC_DYU04`) every one
of the 19,560 textured triangles sits inside its material's rectangle; the
self-test checks that. The raw V coordinates of repeating materials sit one
period below their rectangle at every rectangle height (16, 32 and 64 rows),
which is what settled how the 16-row rectangles are read.

#### Skin

Three weight formats are decoded: four bone references with four float
weights, four references at weight 1.0, and two references with two
weights. A reference is the VU address of a bone-matrix slot, which the
mesh's bone table turns into a weight-group id. The ids are shared with the
skeleton. Formats 515 and 517 are not decoded; format 1024 is shape-key
data and is ignored.

#### Skeleton (`.jnt`)

64-byte blocks in a table: offset nodes, **rotation joints**, translate
nodes, bone ends and name records, each with a parent index, a local
position in metres and a local rotation. The *k*-th weight-group id of a
model is the *k*-th rotation joint; that pairing was checked on eight
models (46 of 46 joints on KOS-MOS).

The rotation is stored as three Euler angles in the order **Z, Y, X**:
`R = Rz(a) · Ry(b) · Rx(c)`. Read as X, Y, Z it gives a pose that looks
almost right, with the legs and spine in place and the hair raised. The
order was settled against the running game: the engine's own per-node
matrix table was read out of PCSX2's memory and every reading of the three
angles compared with it. Z, Y, X is exact (0.0000 m over 120 nodes); every
other reading is off by 2 cm to 1.5 m. With it the joints sit on the
vertices they move on every model tried, from the files alone; no capture
is needed to convert a model.

The `.glb` gets an armature with the real hierarchy in the game's rest
pose, the skin weights as vertex groups, and the face file's own small
skeleton for eyes and mouth.
