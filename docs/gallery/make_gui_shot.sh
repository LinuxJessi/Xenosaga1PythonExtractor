#!/bin/sh
# Builds docs/images/front/gui-window.png: the window with a stand-in disc,
# so no real paths show. The stand-in is a sparse file of the retail disc's
# size with the usual Redump name (it holds no data); HOME points at an empty
# folder so the scan of Downloads/Desktop/Documents finds nothing else.
#   sh docs/gallery/make_gui_shot.sh
# Origin: copied from the Episode III kit (docs/gallery/make_gui_shot.sh);
# Episode I has one disc and takes its port from PORT.
set -e
KIT="$(cd "$(dirname "$0")/../.." && pwd)"
B=/Users/Shared/xs1-standin
PORT="${PORT:-8793}"
mkdir -p "$B/home"
rsync -a --exclude docs --exclude .git "$KIT/" "$B/Xenosaga1PythonExtractor/"
python3 -c "import sys; open(sys.argv[1],'wb').truncate(8468299776)" \
  "$B/Xenosaga Episode I - Der Wille zur Macht (USA).iso"
UB=$(python3 -m site --user-base)
(cd "$B/Xenosaga1PythonExtractor" && HOME="$B/home" PYTHONUSERBASE="$UB" PORT="$PORT" \
   python3 gui.py --no-browser >"$B/gui.log" 2>&1) &
sleep 3
python3 "$KIT/docs/gallery/shot_gui.py" "http://127.0.0.1:$PORT/" "$KIT/docs/images/front/gui-window.png"
kill $(lsof -tiTCP:"$PORT" -sTCP:LISTEN) 2>/dev/null || true
rm -rf "$B"
