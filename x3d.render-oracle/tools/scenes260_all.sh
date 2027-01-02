#!/usr/bin/env bash
# The whole scenes-260 run with one command: draw the visible nodes in X_ITE, three.js, Babylon and x3d.wgpu, then grade them.
# usage: BABYLON_JS=/path/babylon.js X3D_VIEW=/path/x3d-view tools/scenes260_all.sh RUN     (an engine without its variable is left out)
# RUN/{xite,three,babylon,wgpu}/NODE.png, RUN/wgpu-coverage.json, RUN/table-nodes.md, RUN/grades.json
# ONLY='Box Text' draws just those nodes. A picture that is already in RUN is kept, so a run that stopped can go on.
# JOBS (4) browsers or programs at once. Every scene gets LIMIT (60) seconds in Babylon and x3d.wgpu, each in a part of its own,
# so that one scene that hangs costs that scene and not the rest. About 2 minutes for the browsers, 2 for x3d.wgpu on 4 cores and llvmpipe.
set -uo pipefail
RUN=$(mkdir -p "$1" && cd "$1" && pwd); cd "$(dirname "$0")/.."; export RUN JOBS=${JOBS:-4} LIMIT=${LIMIT:-60}
visible(){ python3 -c "import json, os
only = os.environ.get('ONLY', '').split()
for n, v in sorted(json.load(open('scenes-260/index.json')).items()):
  if (v['kind'] == 'visible' or '$1') and (not only or n in only): print(n)"; }
part(){ # TOOL NAME: split the scenes over JOBS processes, then put the pictures together
 local tool=$1 i; for i in $(seq 0 $((JOBS-1))); do node "tools/$tool" "$RUN/part-$tool-$i" $(visible "" | awk -v n="$JOBS" -v i="$i" 'NR%n==i{print "scenes-260/"$0".x3d"}') >"$RUN/$tool-$i.log" 2>&1 & done; wait; }
collect(){ mkdir -p "$RUN/$1"; cp "$RUN"/part-"$2"-*/"$1"/*.png "$RUN/$1/"; cp "$(ls "$RUN"/part-"$2"-*/"$3" | head -1)" "$RUN/"; echo "$1 $(ls "$RUN/$1" | wc -l)"; }
[ -d "$RUN/xite" ] || part render_web.js; collect xite render_web.js web-env.json; collect three render_web.js web-env.json
if [ -n "${BABYLON_JS:-}" ]; then
 bab(){ n=$1; [ -f "$RUN/babylon/$n.png" ] || timeout "$LIMIT" node tools/render_babylon.js "$RUN/part-render_babylon.js-$n" "scenes-260/$n.x3d" >"$RUN/babylon-$n.log" 2>&1; }; export -f bab
 visible "" | xargs -P "$JOBS" -I{} bash -c 'bab {}'; mkdir -p "$RUN/babylon"; cp "$RUN"/part-render_babylon.js-*/babylon/*.png "$RUN/babylon/"; cp "$(ls "$RUN"/part-render_babylon.js-*/babylon-env.json | head -1)" "$RUN/"; echo "babylon $(ls "$RUN/babylon" | wc -l)"
fi
if [ -n "${X3D_VIEW:-}" ]; then
 # Mesa's llvmpipe (apt install mesa-vulkan-drivers) if there is one: it needs a second for a volume style that keeps SwiftShader busy for minutes
 for i in /opt/pw-browsers/chromium-*/chrome-linux64/vk_swiftshader_icd.json /usr/share/vulkan/icd.d/lvp_icd*.json; do [ -f "$i" ] && icd=$i; done; export VK_ICD_FILENAMES="${VK_ICD_FILENAMES:-${icd:-}}"; mkdir -p "$RUN"/wgpu-all "$RUN"/wgpu "$RUN"/cov
 one(){ n=$1; [ -f "$RUN/cov/$n.json" ] && return; python3 -c "import json,sys; json.dump({sys.argv[1]: {'comp': json.load(open('scenes-260/index.json'))[sys.argv[1]]['component']}}, open(sys.argv[2], 'w'))" "$n" "$RUN/cov/$n.in"
  timeout "$LIMIT" "$X3D_VIEW" coverage "$RUN/cov/$n.in" --scenes scenes-260 --size 128x128 --png-dir "$RUN/wgpu-all" --json "$RUN/cov/$n.json" >"$RUN/cov/$n.log" 2>&1 || echo "x3d.wgpu: no picture of $n in $LIMIT s"; }; export -f one
 visible all | xargs -P "$JOBS" -I{} bash -c 'one {}'; for n in $(visible ""); do cp "$RUN/wgpu-all/$n.png" "$RUN/wgpu/" 2>/dev/null; done
 python3 tools/wgpu_coverage.py "$RUN/cov" > "$RUN/wgpu-coverage.json"; "$X3D_VIEW" --version > "$RUN/wgpu-version.txt"; echo "wgpu $(ls "$RUN/wgpu" | wc -l)"
fi
python3 tools/scenes260_table.py "$RUN" scenes-260/index.json "$RUN/table-nodes.md" "$RUN/grades.json"
