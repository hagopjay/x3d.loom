#!/usr/bin/env bash
# Keep up with the sibling project x3d-cpp (https://github.com/delta9000/x3d-cpp).
# usage: sync_x3dcpp.sh [--accept]      CHECKOUT=dir to reuse a clone (it must have no local changes)
# Builds the commit in ../siblings/x3d-cpp.pin and upstream's newest, draws the 272 scenes kept here with both on this
# machine, and lists every scene that changed. A changed scene is a question, not a fault: run oracle.py on it to see who
# moved closer to whom. --accept writes the new commit to the pin; do that after reading the list.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"; pin="$here/siblings/x3d-cpp.pin"
src="${CHECKOUT:-${XDG_CACHE_HOME:-$HOME/.cache}/x3d-cpp}"; out="$(mktemp -d)"
old="$(cut -d' ' -f1 "$pin")"
[ -d "$src/.git" ] || git clone -q https://github.com/delta9000/x3d-cpp "$src"
[ -z "$(git -C "$src" status --porcelain -uno)" ] || { echo "$src has local changes"; exit 2; }
git -C "$src" fetch -q origin; new="$(git -C "$src" rev-parse origin/HEAD)"
if [ "$old" = "$new" ]; then echo "up to date: $old"; exit 0; fi
echo "$(git -C "$src" rev-list --count "$old..$new") new commits"; git -C "$src" log --format='  %h %s' "$old..$new"
scenes=("$here"/scenes/*.x3d "$here"/scenes-260/*.x3d)
for c in "$old" "$new"; do
  git -C "$src" checkout -q --detach "$c"
  cmake -S "$src" -B "$src/build-cpuraster" -G Ninja -DCMAKE_BUILD_TYPE=Release -DX3D_CPP_BUILD_CPURASTER=ON -DX3D_CPP_BUILD_TESTS=OFF >"$out/$c.log" 2>&1
  cmake --build "$src/build-cpuraster" --target x3d_cpu_raster >>"$out/$c.log" 2>&1 || { tail -20 "$out/$c.log"; exit 1; }
  X3D_CPP_COMMIT="$c" X3D_CPU_RASTER="$(find "$src/build-cpuraster" -name x3d_cpu_raster -type f | head -1)" "$here/tools/render_x3dcpp.sh" "$out/$c" "${scenes[@]}"
done
changed=0
for p in "$out/$new"/x3dcpp/*.png; do n="$(basename "$p")"; cmp -s "$p" "$out/$old/x3dcpp/$n" || { echo "changed: ${n%.png}"; changed=$((changed + 1)); }; done
echo "$changed of ${#scenes[@]} scenes changed. Pictures: $out"
if [ "${1:-}" = --accept ]; then echo "$new $(date -u +%F)" > "$pin"; echo "pin is now $new"; fi
