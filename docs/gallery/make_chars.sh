#!/bin/sh
# Builds docs/images/gallery/<name>00.jpg, the character pictures in the
# README, from an extracted dump.
#   sh docs/gallery/make_chars.sh out/dump [work-dir]
# Each model: `cli.py model --no-motion` on char\pc\<name>.lex or
# char\npc\<name>.lex (the face file beside it is merged in) ->
# render_gallery.py `char` (three-quarter portrait, 1000x1400) -> 420x588 JPEG,
# the size of the Episode II kit's gallery. Use a dump extracted from the
# retail disc: a dump taken after a recolor holds the recolored textures.
# Needs Blender (run headless, no window) and ffmpeg.
set -e
DUMP="$1"; WORK="${2:-out/gallery}"
KIT="$(cd "$(dirname "$0")/../.." && pwd)"
BLENDER="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
OUT="$KIT/docs/images/gallery"
mkdir -p "$WORK" "$OUT"
WORK="$(cd "$WORK" && pwd)"
for c in ${CHARS:-pc/kosmos pc/shion pc/jr pc/momo pc/chaos pc/ziggy npc/albelt npc/andrew npc/marglis npc/allen npc/matehws npc/hammer npc/tonny npc/gaignun npc/helmer}; do
  dir="${c%%/*}"; n="${c##*/}"
  python3 "$KIT/cli.py" model --dump "$DUMP" --path "char\\$dir\\$n.lex" \
      --out "$WORK/$n.glb" --no-motion
  "$BLENDER" -b --factory-startup --python "$KIT/docs/gallery/render_gallery.py" -- \
      "$WORK/$n.glb" "$WORK/$n.png" char >/dev/null
  ffmpeg -loglevel error -y -i "$WORK/$n.png" -vf "scale=420:588" -q:v 3 "$OUT/${n}00.jpg"
done
