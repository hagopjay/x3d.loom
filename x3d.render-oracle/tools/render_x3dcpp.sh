#!/usr/bin/env bash
# usage: X3D_CPU_RASTER=/path/x3d_cpu_raster render_x3dcpp.sh OUTDIR SCENE.x3d...
# x3d-cpp's headless CPU rasterizer (MIT, (c) 2026 Ben Sandbrook, https://github.com/delta9000/x3d-cpp). No GPU, driver, browser or display.
# Build it in an x3d-cpp checkout (a C++20 compiler, CMake 3.21+, Ninja):
#   cmake -S . -B build-cpuraster -G Ninja -DCMAKE_BUILD_TYPE=Release -DX3D_CPP_BUILD_CPURASTER=ON -DX3D_CPP_BUILD_TESTS=OFF
#   cmake --build build-cpuraster --target x3d_cpu_raster
# Rig: 128x128, one sample, scene's own Viewpoint, time 0, every other option at its default.
set -uo pipefail
OUT="$1"; shift; mkdir -p "$OUT/x3dcpp"
R="${X3D_CPU_RASTER:?set X3D_CPU_RASTER to the x3d_cpu_raster binary}"
for s in "$@"; do n=$(basename "$s" .x3d); timeout 60 "$R" "$s" -o "$OUT/x3dcpp/$n.png" -w 128 -H 128 >"$OUT/x3dcpp/$n.log" 2>&1 || echo "FAIL $n"; done
sha256sum "$R" | cut -d' ' -f1 > "$OUT/x3dcpp-version.txt"
[ -z "${X3D_CPP_COMMIT:-}" ] || echo "x3d-cpp $X3D_CPP_COMMIT" >> "$OUT/x3dcpp-version.txt"
