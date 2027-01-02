import random,json,re,os,glob
rnd=random.Random("flywheel-prototype-0"); L="/tmp/w/x3d.loom/flywheel"
M={}
for c in "34":
    for s in "ab":
        for k,v in json.load(open(f"{L}/court-{c}/set-{s}/MANIFEST.json")).items():
            if k.startswith("twin") and not(c+s=="3a" and "01" in k): M[f"c{c}/{s}/{k[5:7]}"]=v.get("intent")
ids=rnd.sample(sorted(M),16); key={}; 
out=open("/tmp/p/blind-packet.txt","w")
for n,i in enumerate(ids,1):
    role=rnd.choice(["fault","twin"]); c,s,num=i.split("/"); key[n]=[i,role]
    t=open(f"/tmp/p/clean/{c}/set-{s}/{role}-{num}.x3d").read(); t=re.sub(r"<!--.*?-->","",t,flags=re.S); t=re.sub(r"<head>.*?</head>","",t,flags=re.S); t=re.sub(r"\n\s*\n","\n",t)
    out.write(f"##### {n}\nWISH: {M[i]}\n{t[t.index('<Scene'):]}\n")
json.dump(key,open("/tmp/p/blind-key.json","w"))
