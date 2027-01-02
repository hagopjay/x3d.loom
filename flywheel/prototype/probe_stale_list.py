#!/usr/bin/env python3
"""The signal: does x3d-blender-io's committed behaviour catalogue still match x3d_mcp's current object model?
Runs that repository's own generator in --check mode, which changes nothing."""
import subprocess, sys
from pathlib import Path
repo, mcp = map(Path, sys.argv[1:3]); model = mcp / "src/x3d_mcp/validation/schemas/X3dUnifiedObjectModel-4.0.xml"
if not model.is_file(): print("error: no object model"); sys.exit(2)
p = subprocess.run([sys.executable, str(repo / "tools/behaviour_catalogue_gen.py"), str(model), "--check"], capture_output=True, text=True)
if p.returncode == 1 and "Traceback" not in p.stderr: print("SIGNAL_REPRODUCED: the committed catalogue differs from what the current model gives"); sys.exit(1)
print(p.stdout[-200:], p.stderr[-200:]); sys.exit(0 if p.returncode == 0 else 2)
