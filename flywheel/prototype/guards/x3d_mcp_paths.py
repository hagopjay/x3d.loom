#!/usr/bin/env python3
"""Guard: does a repository still reach x3d_mcp through a path that x3d_mcp no longer has?

    python3 guards/x3d_mcp_paths.py <consumer repo> <x3d_mcp checkout> [--json]

Paid for by: x3d_mcp moved its package from src/ to src/x3d_mcp/ on 15 Dec 2026, x3d.loom's grammar gate and
flywheel/turn.py broke, and both repositories' own tests stayed green.
Codes: STALE_IMPORT (an old top-level import that the checkout cannot satisfy), STALE_PATH (a path under x3d_mcp/src
that is not in the checkout). Exit 0 clean, 1 findings, 2 the guard itself could not run (never counted as a catch).
Reads text only. Nothing in the consumer is executed or changed. Files that also name the new path are accepted,
and so is a copy vendored inside another repository (vendor/x3d_mcp), which keeps its own layout.
"""
import json, re, sys
from pathlib import Path

EXT = {".py", ".sh", ".yml", ".yaml", ".toml"}
SKIP = {".git", "node_modules", "vendor", "__pycache__", ".venv", "venv"}
IMPORT = re.compile(r"^\s*(?:from|import)\s+((?:src\.)?(?:validation|x3d_utils|tools|usd|transfer))\b((?:\.\w+)*)")
J = r"""(?:/|["']\s*[/,]\s*["'])"""   # a/b, "a" / "b" and "a", "b" all name the same path
PATH = re.compile(rf"(?<!vendor/)(?:\bx3d_mcp|\{{mcp\}}){J}(src{J}(?:validation|x3d_utils|tools|usd|transfer)(?:{J}[\w.-]+)*)")

def main(argv):
    as_json = "--json" in argv; a = [x for x in argv if x != "--json"]
    if len(a) != 2: print(__doc__); return 2
    repo, mcp = map(Path, a)
    if not (mcp / "src").is_dir() or not repo.is_dir(): print("error: no such repository, or no src/ in the x3d_mcp checkout"); return 2
    finds, read = [], 0
    for f in sorted(repo.rglob("*")):
        rel = f.relative_to(repo)
        if f.suffix not in EXT or SKIP & set(rel.parts) or not f.is_file(): continue
        text = f.read_text(encoding="utf-8", errors="replace"); read += 1
        if "x3d_mcp" not in text and "{mcp}" not in text and "X3D_MCP" not in text and "validation" not in text: continue
        knows_new = re.search(r"x3d_mcp\.(validation|x3d_utils|tools|usd|transfer)|src/x3d_mcp", text)
        for n, line in enumerate(text.splitlines(), 1):
            m = IMPORT.match(line)
            if m and not knows_new:
                top, rest = m.group(1).removeprefix("src."), m.group(2).strip(".").split(".")[0]
                own = any((p / top).is_dir() for p in [f.parent, *f.parent.parents] if p == repo or repo in p.parents)
                here = mcp / "src" / top
                if (top == "validation" or "x3d_mcp" in text) and not own and not here.is_dir():
                    new = mcp / "src/x3d_mcp" / top
                    finds.append(dict(code="STALE_IMPORT", file=str(rel), line=n, text=line.strip()[:120], way_out=f"x3d_mcp.{top}{'.' + rest if rest else ''}" if new.is_dir() else "not found in this checkout"))
            m = PATH.search(line); named = re.sub(J, "/", m.group(1)) if m else ""
            if m and not (mcp / named).exists():
                new = mcp / named.replace("src/", "src/x3d_mcp/", 1)
                finds.append(dict(code="STALE_PATH", file=str(rel), line=n, text=line.strip()[:120], way_out=str(new.relative_to(mcp)) if new.exists() else "not found in this checkout"))
    if not read: print("error: read no files"); return 2
    if as_json: print(json.dumps(dict(read=read, findings=finds), indent=1))
    else:
        for x in finds: print(f"{x['code']} {x['file']}:{x['line']}  {x['text']}\n    way out: {x['way_out']}")
        print(f"read {read} files, {len(finds)} findings in {len({x['file'] for x in finds})} files")
    return 1 if finds else 0

if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
