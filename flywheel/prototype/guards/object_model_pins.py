#!/usr/bin/env python3
"""Guard: a node list generated from an X3D object model that x3d_mcp has since replaced.

    python3 guards/object_model_pins.py <repo> <x3d_mcp checkout> [--json]

Paid for by: x3d_mcp took in a new X3dUnifiedObjectModel-4.0.xml on 1 January 2027. x3d-blender-io's generated lists still came
from the old one, and the two tests that compare them had been skipping since x3d_mcp moved its folder.
Code: STALE_MODEL. Looks for a sha256 beside a name with "uom" in it, in .py and .json files. Records of past runs (runs/, results/,
receipts/, evidence/, flywheel/, *validation.json) and vendored copies are history, not inputs, so they are left alone.
Exit 0 clean, 1 findings, 2 the guard could not run. Reads files only.
"""
import hashlib, json, re, sys
from pathlib import Path
SKIP = {".git", "node_modules", "vendor", ".venv", "venv", "runs", "results", "receipts", "evidence", "flywheel"}
PIN = re.compile(r"""(\w*uom\w*|X3dUnifiedObjectModel[^"']{0,60})["']?[^{}]{0,80}?\b([0-9a-f]{64})\b""", re.I | re.S)

def main(argv):
    a = [x for x in argv if x != "--json"]
    if len(a) != 2: print(__doc__); return 2
    repo, mcp = map(Path, a); models = list(mcp.glob("src/**/X3dUnifiedObjectModel-4.*.xml"))
    if not repo.is_dir() or not models: print("error: no such repository, or no object model in the x3d_mcp checkout"); return 2
    now = {hashlib.sha256(m.read_bytes()).hexdigest(): m.name for m in models}; finds, read = [], 0
    for f in sorted(repo.rglob("*")):
        rel = f.relative_to(repo)
        if f.suffix not in {".py", ".json"} or SKIP & set(rel.parts) or f.name.endswith("validation.json") or not f.is_file() or f.stat().st_size > 5_000_000: continue
        t = f.read_text(encoding="utf-8", errors="replace"); read += 1
        for h in sorted({m.group(2).lower() for m in PIN.finditer(t)} - set(now)):
            finds.append(dict(code="STALE_MODEL", file=str(rel), text=f"made from object model {h[:12]}", way_out="regenerate it, and read what changed"))
    if not read: print("error: read no files"); return 2
    if "--json" in argv: print(json.dumps(dict(read=read, findings=finds), indent=1))
    else:
        for x in finds: print(f"{x['code']} {x['file']}  {x['text']}\n    way out: {x['way_out']}")
        print(f"read {read} files, {len(finds)} findings in {len({x['file'] for x in finds})} files")
    return 1 if finds else 0
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
