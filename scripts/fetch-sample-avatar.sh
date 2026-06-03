#!/usr/bin/env bash
# Downloads Live2D's official free Hiyori sample model into
# app/public/models/Hiyori/. After this runs, point Settings →
# "Live2D model URL" at /models/Hiyori/Hiyori.model3.json and select
# Avatar mode "Live2D".
#
# The Hiyori model is distributed under the Free Material License
# (free for personal & non-commercial use). See:
#   https://www.live2d.com/eula/live2d-free-material-license-agreement_en.html

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/app/public/models/Hiyori"
TMPDIR=$(mktemp -d)
trap 'rm -rf "$TMPDIR"' EXIT

if [ -f "$DEST/Hiyori.model3.json" ]; then
  echo "Hiyori already at $DEST — nothing to do."
  exit 0
fi

mkdir -p "$DEST"

# Live2D's official sample lives in the CubismWebSamples repo.
BASE="https://raw.githubusercontent.com/Live2D/CubismWebSamples/develop/Samples/Resources/Hiyori"

# Files referenced by Hiyori.model3.json. Paths come from `FileReferences` in
# that JSON; texture paths are .2048/, not .4096/.
FILES=(
  "Hiyori.model3.json"
  "Hiyori.physics3.json"
  "Hiyori.pose3.json"
  "Hiyori.cdi3.json"
  "Hiyori.userdata3.json"
  "Hiyori.moc3"
  "Hiyori.2048/texture_00.png"
  "Hiyori.2048/texture_01.png"
  "expressions/F01.exp3.json"
  "expressions/F02.exp3.json"
  "expressions/F03.exp3.json"
  "expressions/F04.exp3.json"
  "motions/Hiyori_m01.motion3.json"
  "motions/Hiyori_m02.motion3.json"
  "motions/Hiyori_m03.motion3.json"
  "motions/Hiyori_m04.motion3.json"
  "motions/Hiyori_m05.motion3.json"
  "motions/Hiyori_m06.motion3.json"
  "motions/Hiyori_m07.motion3.json"
  "motions/Hiyori_m08.motion3.json"
  "motions/Hiyori_m09.motion3.json"
  "motions/Hiyori_m10.motion3.json"
)

echo "Downloading Hiyori sample → $DEST"
for path in "${FILES[@]}"; do
  out="$DEST/$path"
  mkdir -p "$(dirname "$out")"
  url="$BASE/$path"
  echo "  $url"
  if ! curl -fsSL --retry 2 "$url" -o "$out"; then
    echo "  failed to fetch $path — continuing"
  fi
done

echo ""
echo "Done. In Settings:"
echo "  - Avatar mode → Live2D (Cubism 4)"
echo "  - Live2D model URL → /models/Hiyori/Hiyori.model3.json"
