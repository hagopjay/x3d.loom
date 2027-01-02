#!/usr/bin/env bash
# Carries an x3d.loom change into x3d.threejs and x3d.babylonjs: extract, test, build the embed. Stops at the first failure; it never commits or pushes.
# Usage: viewer-sync/sync-viewers.sh [folder holding the two viewer checkouts, default: next to x3d.loom]
#   VIEWERS="x3d.threejs" checks one viewer only. E2E=1 also builds the app and runs its browser tests (needs Playwright's Chromium).
#   PW_SHARD=1/4 runs the first quarter of those browser tests.
set -euo pipefail
LOOM="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="${1:-$LOOM/..}"
for v in ${VIEWERS:-x3d.threejs x3d.babylonjs}; do
  [ -d "$ROOT/$v" ] || { echo "missing checkout: $ROOT/$v"; exit 1; }
  echo "== $v"
  ( cd "$ROOT/$v"
    [ -d node_modules ] || npm ci
    X3D_LOOM="$LOOM" npm run sync-loom
    npm test
    npm run build:embed
    if [ "${E2E:-}" = 1 ]; then npm run build && npx playwright test ${PW_SHARD:+--shard="$PW_SHARD"}; fi
    git status --short )
done
echo "Extracted, tested and built. Review the diffs, then open a PR in each. Merging to main republishes their Pages embeds."
