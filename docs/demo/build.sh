#!/usr/bin/env bash
# Rebuilds docs/demo.gif (English) and docs/demo.pt-BR.gif (Portuguese).
# Requires: node/npm, python3 + playwright, Google Chrome, ffmpeg.
# Usage: docs/demo/build.sh            # both languages
#        docs/demo/build.sh en         # just one
set -euo pipefail
cd "$(dirname "$0")"
LANGS=("${@:-en pt-BR}")
read -r -a LANGS <<< "${LANGS[*]}"

[ -d node_modules ] || npm i --no-save @excalidraw/excalidraw@0.18 esbuild >/dev/null
echo 'import { exportToSvg } from "@excalidraw/excalidraw"; window.exportToSvg = exportToSvg;' > entry.js
npx esbuild entry.js --bundle --format=iife --outfile=exc.js --loader:.css=empty --loader:.woff2=file \
  --define:process.env.NODE_ENV='"production"' --minify --log-level=error
rm -rf fonts && cp -r node_modules/@excalidraw/excalidraw/dist/prod/fonts fonts

python3 -m http.server 8765 >/dev/null 2>&1 & SRV=$!; trap 'kill $SRV' EXIT; sleep 1

for L in "${LANGS[@]}"; do
  if [ "$L" = "en" ]; then SUF=""; else SUF=".$L"; fi
  python3 ../../system-design-diagram/scripts/diagram_gen.py \
    "../../system-design-diagram/assets/example-architecture$SUF.json" -o "arch$SUF" --only excalidraw
  DEMO_LANG="$L" python3 steps.py
  rm -rf "frames$SUF" && DEMO_LANG="$L" python3 capture.py
  ffmpeg -y -loglevel error -framerate 15 -i "frames$SUF/f%04d.jpg" \
    -vf "scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" \
    "../demo$SUF.gif"
  echo "OK: docs/demo$SUF.gif"
done
