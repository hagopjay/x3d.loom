#!/usr/bin/env python3
"""Run every file-only witness over every court scene and keep the raw findings. No scoring here.
   matrix.py <src> <out.json> ; src/cN/set-X/*.x3d.  One process, threads for the external tools."""
import sys, json, time, re, subprocess as sp, glob, os, hashlib
from concurrent.futures import ThreadPoolExecutor
src, out = sys.argv[1], sys.argv[2]
MCP=os.environ["X3D_MCP"]; GO=os.environ["X3DGO"]; WGPU=os.environ["X3DVIEW"]; LOOM=os.environ["LOOM"]
sys.path[:0]=[MCP+"/src", MCP+"/src/x3d_mcp"]
from x3d_mcp.validation.validate import validate_xml
from x3d_mcp.validation import semantic
sys.path.insert(0, LOOM+"/kit")
files=sorted(f for f in glob.glob(src+"/c*/set-*/*.x3d") if re.match(r"(fault|twin|decoy)-", os.path.basename(f)))
R={}
def key(f): p=f.split("/"); return f"{p[-3]}/{p[-2][4:]}/{p[-1][:-4]}"
INT=re.compile(r'\s*<meta\s+name=(["\'])intent[^>]*?/>')
def clean(f): return INT.sub("", open(f,encoding="utf-8").read())
tmp="/tmp/p/clean"; 
for f in files:
    d=os.path.join(tmp,os.path.relpath(os.path.dirname(f),src)); os.makedirs(d,exist_ok=True)
    for h in glob.glob(os.path.dirname(f)+"/*"):
        b=os.path.basename(h)
        if os.path.isfile(h) and not b.endswith((".x3d",".json",".py",".md",".mjs",".js")) and not os.path.exists(d+"/"+b): os.symlink(os.path.abspath(h),d+"/"+b)
    for h in glob.glob(os.path.dirname(f)+"/helper*.x3d")+glob.glob(os.path.dirname(f)+"/support*.x3d"):
        t=d+"/"+os.path.basename(h)
        if not os.path.exists(t): os.symlink(os.path.abspath(h),t)
    open(d+"/"+os.path.basename(f),"w",encoding="utf-8").write(clean(f))
def cf(f): return os.path.join(tmp,os.path.relpath(f,src))
validate_xml(open(cf(files[0])).read())  # warm the schema, so its load is not billed to one scene
for f in files:
    t=open(cf(f),encoding="utf-8").read(); r=R[key(f)]={"sha256":hashlib.sha256(open(f,"rb").read()).hexdigest(),"w":{}}
    a=time.perf_counter(); v=validate_xml(t); r["w"]["schema"]={"k":["xsd"]*(0 if v.get("valid") else 1+len(v.get("errors") or [])),"s":time.perf_counter()-a}
    a=time.perf_counter(); ds=semantic.semantic_diagnostics_with_files(t, os.path.dirname(cf(f)))
    r["w"]["semantic"]={"k":[d.check for d in ds],"lv":[d.level for d in ds],"s":time.perf_counter()-a}
def go(f):
    a=time.perf_counter(); p=sp.run([GO,"lint","-format","json","-fail-on","never",cf(f)],capture_output=True,text=True,timeout=30)
    s=time.perf_counter()-a
    try: j=json.loads(p.stdout or "null")
    except Exception: j=None
    return f,"go_lint",j,s,p.stderr[-200:]
def wg(f):
    a=time.perf_counter(); p=sp.run([WGPU,"info",cf(f)],capture_output=True,text=True,timeout=30)
    return f,"wgpu_load",p.stdout,time.perf_counter()-a,p.stderr[-200:]
with ThreadPoolExecutor(4) as ex:
    for f,w,j,s,e in list(ex.map(go,files))+list(ex.map(wg,files)): R[key(f)]["w"][w]={"raw":j,"s":s,"err":e}
json.dump(R,open(out,"w"))
print(len(R),"scenes")
