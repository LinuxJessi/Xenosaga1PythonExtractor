#!/bin/sh
# Builds docs/images/gallery/MC_<map>.jpg, the environment pictures in the
# README and docs/MODELS.md, from an extracted dump.
#   sh docs/gallery/make_maps.sh out/dump [work-dir]
# Each map: `cli.py model` on map\MC_<map>.lex -> render_gallery.py `map`
# (raised three-quarter view, sky shells hidden, back faces culled, 1600x1000)
# -> 960x600 JPEG. Ported from the Episode III kit's make_maps.sh; Episode I's
# `model` command reads an extracted dump (cli.py extract), not the image.
# Needs Blender (run headless, no window) and ffmpeg.
set -e
DUMP="$1"; WORK="${2:-out/gallery}"
KIT="$(cd "$(dirname "$0")/../.." && pwd)"
BLENDER="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
OUT="$KIT/docs/images/gallery"
mkdir -p "$WORK" "$OUT"
for m in ${MAPS:-KUK02 DYU04 KUK07 MIL01 UMN02 SYU01 DYU01 KUK12 UTA13 PRO08}; do
  python3 "$KIT/cli.py" model --dump "$DUMP" --path "map\\MC_$m.lex" \
      --out "$WORK/MC_$m.glb" --no-motion
  "$BLENDER" -b --factory-startup --python "$KIT/docs/gallery/render_gallery.py" -- \
      "$WORK/MC_$m.glb" "$WORK/MC_$m.png" map >/dev/null
  ffmpeg -loglevel error -y -i "$WORK/MC_$m.png" -vf "scale=960:600" -q:v 3 "$OUT/MC_$m.jpg"
done
