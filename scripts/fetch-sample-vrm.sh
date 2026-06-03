#!/usr/bin/env bash
# Downloads a sample VRM model into app/public/models/. After this runs:
#   1. In Settings → Avatar mode, pick "VRM".
#   2. Set VRM model URL to /models/sample.vrm.
#
# The fetched file is the official @pixiv/three-vrm example model — useful
# for a "does VRM work?" check. For prettier avatars, browse hub.vroid.com.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/app/public/models/sample.vrm"

if [ -f "$DEST" ]; then
  echo "$DEST already present — nothing to do."
  exit 0
fi

mkdir -p "$(dirname "$DEST")"

URL="https://raw.githubusercontent.com/pixiv/three-vrm/dev/packages/three-vrm/examples/models/VRM1_Constraint_Twist_Sample.vrm"

echo "Downloading sample VRM → $DEST"
curl -fsSL --retry 2 "$URL" -o "$DEST"

ls -l "$DEST"
echo ""
echo "Done. In Settings:"
echo "  - Avatar mode → VRM"
echo "  - VRM model URL → /models/sample.vrm"
