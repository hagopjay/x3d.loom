import json,subprocess as sp
R=json.load(open("/tmp/p/raw2.json")); P=lambda k:f"/tmp/p/clean/{k.split('/')[0]}/set-{k.split('/')[1]}/{k.split('/')[2]}.x3d"
ks=list(R); dec=json.JSONDecoder()
for i in range(0,len(ks),60):
    b=ks[i:i+60]; p=sp.run(["/tmp/w/vs/bin/x3dsure","check","--json",*map(P,b)],capture_output=True,text=True); s=p.stdout.strip(); n=0; res=[]
    while s: o,e=dec.raw_decode(s); res+= o if isinstance(o,list) else [o]; s=s[e:].strip()
    assert len(res)==len(b),(len(res),len(b),p.stderr[-300:])
    for k,o in zip(b,res):
        v=[x for x in o["verdicts"] if x["check"] not in("schema","semantic")]
        R[k]["w"]["x3dsure"]={"k":[x["check"] for x in v if x["status"] in("fail","warn","doubt")],"st":{x["check"]:x["status"] for x in v},"s":sum(x["seconds"] for x in v)}
json.dump(R,open("/tmp/p/raw3.json","w"))
import collections; print(collections.Counter(s for r in R.values() for s in r["w"]["x3dsure"]["st"].values()), collections.Counter(c for r in R.values() for c in r["w"]["x3dsure"]["k"]))
