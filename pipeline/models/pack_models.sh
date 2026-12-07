#!/usr/bin/env bash
# Compress the Blender exports with meshopt and pack them into web/birds.json.
# Usage: pipeline/models/pack_models.sh <folder with roller.glb, flamingo.glb, ...>
set -euo pipefail
IN="${1:-pipeline/blender/models}"
TMP="$(mktemp -d)"
for k in roller flamingo sparrow kite koel peafowl; do
  npx --yes @gltf-transform/cli@4 optimize "$IN/$k.glb" "$TMP/$k.glb" --compress meshopt --texture-compress false --simplify false
done
python3 - "$TMP" <<'PY'
import base64, json, sys
d = sys.argv[1]
keys = ['roller', 'flamingo', 'sparrow', 'kite', 'koel', 'peafowl']
json.dump({k: base64.b64encode(open(f'{d}/{k}.glb', 'rb').read()).decode() for k in keys}, open('web/birds.json', 'w'))
print('wrote web/birds.json')
PY
