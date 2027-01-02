#!/usr/bin/env python3
"""Score witnesses, choose a cascade on courts 3 and 4, test it on court 5. Catch rule, fixed here:
a witness CATCHES a fault when one of its checks fires more often on the fault than on its corrected twin.
It ALARMS on a legal file (twin or decoy) when it reports anything at error or warning level (info is not counted)."""
import json,math,itertools,collections,sys,os
from pathlib import Path
RAW,LOOM,SHOTS,OUT=sys.argv[1:5]
R=json.load(open(RAW)); C=collections.Counter
def keys(w,r,strict=False):
    x=r["w"][w]
    if w=="semantic": return C(k for k,l in zip(x["k"],x["lv"]) if not strict or l!="info")
    if w=="go_lint": return C((x["raw"] or {}).get("by_rule") or {})
    if w=="wgpu_load":
        o=x["raw"]; 
        if not o: return C(["load-failed"])
        return C(l.split("│")[0].strip()[:80] for l in o.splitlines()[1:] if any(s in l.lower() for s in("skipped","approximat","unsupported","ignored","warning")) and "nothing skipped" not in l)
    return C(x["k"])
FILE=["schema","semantic","loom_traps","go_lint","wgpu_load","x3dsure"]
faults=[k for k in R if "/fault-" in k]; legal=[k for k in R if "/fault-" not in k]; twin=lambda k:k.replace("fault-","twin-")
catch={w:{k for k in faults if keys(w,R[k])-keys(w,R[twin(k)])} for w in FILE}
alarm={w:{k for k in legal if keys(w,R[k],True)} for w in FILE}
cost={w:sum(r["w"][w]["s"] for r in R.values())/len(R) for w in FILE}
def moved(a,b):
    a,b=a["raw"],b["raw"]
    if bool(a.get("error"))!=bool(b.get("error")): return True
    if a.get("error"): return False
    for p,q in itertools.zip_longest(a["samples"],b["samples"]):
        if p is None or q is None: return True
        for d in set(p)|set(q):
            if d=="t": continue
            if (d in p)!=(d in q): return True
            for f in("translation","scale","quat"):
                u,v=p[d][f],q[d][f]
                if f=="quat" and sum(x*y for x,y in zip(u,v))<0: v=[-y for y in v]
                if any(abs(x-y)>1e-3 for x,y in zip(u,v)): return True
    return False
REF={"motion":{k for k in faults if moved(R[k]["w"]["wgpu_motion"],R[twin(k)]["w"]["wgpu_motion"])}}
cost["motion"]=sum(R[k]["w"]["wgpu_motion"]["s"] for k in faults)/len(faults)
if Path(SHOTS).exists():
    import numpy as np; from PIL import Image
    im=lambda k,t:np.asarray(Image.open(f"{SHOTS}/{k.replace('/','-')}-{t}.png").convert("RGB")).astype(float)
    got=set(); shaky=set(); n=0; ratios={}
    for k in faults:
        try: fa,fb,ta,tb=im(k,"a"),im(k,"b"),im(twin(k),"a"),im(twin(k),"b")
        except FileNotFoundError: continue
        n+=1; share=lambda x,y:float((np.abs(x-y).max(2)>24).mean())
        if share(ta,tb)>.002: shaky.add(k)                 # the corrected scene itself moves: a still cannot judge it
        elif max(share(fa,ta),share(fb,tb))>.002: got.add(k)
    REF["picture"]=got; cost["picture"]=2.3; pict={"pairs":n,"cannot_judge_moving":len(shaky)}
else: pict=None
res=json.load(open(f"{LOOM}/flywheel/intent-1/results/play-1.json"))["files"]; plays=[json.load(open(f"{LOOM}/flywheel/intent-1/results/play-{i}.json"))["files"] for i in(1,2,3)]
REF["intent"]={k for k in faults if k.startswith("c5/") and all(p[k[3:]+".x3d"]["result"] in("fails","did not load") and p[twin(k)[3:]+".x3d"]["result"]=="all hold" for p in plays)}
def wil(k,n,z=1.96):
    if not n: return None
    p=k/n; d=1+z*z/n; c=(p+z*z/2/n)/d; h=z*math.sqrt(p*(1-p)/n+z*z/4/n/n)/d; return [round(c-h,3),round(c+h,3)]
courts={"c3":"court 3","c4":"court 4","c5":"court 5"}
by=lambda s,c:sum(k.startswith(c) for k in s)
allw={**catch,**REF}; N={c:by(faults,c) for c in courts}
table={w:{**{c:f"{by(allw[w],c)}/{N[c]}" if not(w=="intent" and c!="c5") else "not_run" for c in courts},"only_this_one_c5":sum(k.startswith("c5") and not any(k in allw[v] for v in allw if v!=w) for k in allw[w]),"alarms_on_legal":(f"{len(alarm[w])}/{len(legal)}" if w in alarm else "n/a"),"seconds_per_scene":round(cost.get(w,10),5)} for w in allw}
def greedy(train,pool):
    left=set(train); order=[]
    while left:
        b=max((w for w in pool if w not in order),key=lambda w:(len(left&allw[w])/max(cost[w],1e-4),-cost[w]),default=None)
        if not b or not left&allw[b]: break
        order.append(b); left-=allw[b]
    return order
def run(order,test):
    left=set(test); t=0; rows=[]
    for w in order:
        t+=cost[w]*len(left); g=left&allw[w]; left-=g; rows.append({"step":w,"new":len(g),"caught_so_far":len(test)-len(left)})
    return {"caught":len(test)-len(left),"of":len(test),"ci95":wil(len(test)-len(left),len(test)),"seconds_per_fault":round(t/len(test),4),"steps":rows}
tr=[k for k in faults if not k.startswith("c5")]; te=[k for k in faults if k.startswith("c5")]
order=greedy(tr,FILE)
union_file=set().union(*(catch[w] for w in FILE)); union_all=set().union(*allw.values())
legal5=[k for k in legal]
alarm_union=set().union(*(alarm[w] for w in order))
casc={"chosen_on":"courts 3 and 4","order":order,"tested_on_court_5":run(order,te),"every_file_only_witness_on_court_5":run(FILE,te),"legal_files_alarmed_by_order":f"{len(alarm_union)}/{len(legal)}"}
# unique per-alarm trade-off at check level
ck=C(); ca=C(); cf=collections.defaultdict(set)
for w in FILE:
    for k in faults:
        for c in keys(w,R[k])-keys(w,R[twin(k)]): cf[(w,c)].add(k)
    for k in legal:
        for c in keys(w,R[k],True): ca[(w,c)]+=1
noisy=[{"witness":w,"check":c,"alarms":n,"catches":len(cf[(w,c)]),"catches_nobody_else":len(cf[(w,c)]-set().union(*(v for q,v in cf.items() if q!=(w,c))))} for (w,c),n in ca.most_common(12)]
# smoke set: fewest faults that still exercise every (witness, check) pair that ever caught something
pairs=set(cf); smoke=[]; 
while pairs:
    b=max(faults,key=lambda k:(sum(k in cf[p] for p in pairs),k)); g={p for p in pairs if b in cf[p]}
    if not g: break
    smoke.append(b); pairs-=g
# overlap: does a second file-only witness repeat the first?
jac={f"{a}+{b}":round(len(allw[a]&allw[b])/max(1,len(allw[a]|allw[b])),2) for a,b in itertools.combinations([w for w in allw if w!="intent"],2)}
left5=[k for k in te if k not in union_all]
combos={}
for name,s in {"file only":FILE,"file + motion":FILE+["motion"],"file + picture":FILE+["picture"],"file + motion + picture":FILE+["motion","picture"],"file + intent":FILE+["intent"],"everything":list(allw)}.items():
    if all(w in allw for w in s):
        u=set().union(*(allw[w] for w in s)); n=len(u&set(te)); combos[name]={"caught":n,"of":len(te),"ci95":wil(n,len(te))}
out={"scenes":len(R),"faults":len(faults),"legal":len(legal),"rule":__doc__,"witnesses":table,"picture_control":pict,"cascade":casc,"combinations_on_court_5":combos,"noisiest_checks":noisy,"smoke_set":{"size":len(smoke),"of":len(faults),"distinct_checks_exercised":len(cf),"scenes":smoke},"overlap_jaccard":jac,"still_missed_on_court_5":left5}
json.dump(out,open(OUT,"w"),indent=1)
json.dump({w:sorted(s) for w,s in allw.items()},open(OUT.replace(".json","-catches.json"),"w"),indent=1)
print(json.dumps({k:v for k,v in out.items() if k not in("rule",)},indent=0)[:6500])
