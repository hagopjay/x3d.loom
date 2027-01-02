import sys,json,os,glob,subprocess as sp,re,time
from concurrent.futures import ThreadPoolExecutor
LOOM=os.environ["LOOM"]; WG=os.environ["X3DVIEW"]; C="/tmp/p/clean"
sys.path.insert(0,LOOM+"/kit/loomkit"); import traps
R=json.load(open("/tmp/p/raw.json"))
P=lambda k:f"{C}/{k.split('/')[0]}/set-{k.split('/')[1]}/{k.split('/')[2]}.x3d"
prof=json.load(open(LOOM+"/kit/profiles/x3d-static-v3.json"))
for k,r in R.items():
    b=open(P(k),"rb").read(); a=time.perf_counter()
    try: h=[x.rule if hasattr(x,"rule") else x[0] for x in traps.check(b)]
    except Exception as e: h=["exception:"+repr(e)[:80]]
    r["w"]["loom_traps"]={"k":h,"s":time.perf_counter()-a}
def beh(k):
    t=open(P(k)).read(); d=re.findall(r'<(?:Transform|HAnimJoint|Group)\b[^>]*?DEF=["\']([\w-]+)',t)
    tw=k.replace("fault-","twin-"); d2=re.findall(r'<Transform\b[^>]*?DEF=["\']([\w-]+)',open(P(tw)).read())
    a=time.perf_counter(); p=sp.run([WG,"behaviour","--targets",",".join(d2) or "x","--dt-ms","100","--dur-ms","5000",P(k)],capture_output=True,text=True,timeout=30)
    try: j=json.loads(p.stdout)
    except Exception: j={"error":p.stderr[-200:]}
    return k,{kk:j.get(kk) for kk in("samples","missing","error","report")},time.perf_counter()-a
with ThreadPoolExecutor(2) as ex:
    for k,j,s in ex.map(beh,[k for k in R if "decoy" not in k]): R[k]["w"]["wgpu_motion"]={"raw":j,"s":s}
json.dump(R,open("/tmp/p/raw2.json","w"))
import collections
print(collections.Counter(h for r in R.values() for h in r["w"]["loom_traps"]["k"]).most_common(8)); print(json.dumps(R["c5/a/twin-01"]["w"]["wgpu_motion"])[:400])
