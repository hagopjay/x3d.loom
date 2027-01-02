import json
def load(x): 
    P=[]
    for p in(1,2,3):
        F={}
        for s in range(4): F.update(json.load(open(f'/tmp/p/{x}{p}-{s}.json'))['files'])
        P.append(F)
    return P
K=json.load(open('/tmp/p/blind-key.json')); c=json.load(open('/tmp/p/score-catches.json')); FILE=["schema","semantic","loom_traps","go_lint","wgpu_load","x3dsure"]
out={}
for name,x in(("as first run","b"),("anchored clock","d")):
    P=load(x); rows=[]
    for n in range(1,17):
        f=[y[f'a/fault-{n:02d}.x3d'] for y in P]; t=[y[f'a/twin-{n:02d}.x3d'] for y in P]; i,role=K[str(n)]; a,s,m=i.split('/')
        rows.append(dict(n=n,pair=i,writer_saw=role,fault_fails=[r['result']!='all hold' for r in f],twin_fails=[r['result']!='all hold' for r in t],twin_why=sorted({l['line']+" | saw "+str(l.get('seen')) for r in t for l in r['assertions'] if not l['holds']}),file_only=[w for w in FILE if f'{a}/{s}/fault-{m}' in c[w]]))
    out[name]=dict(faults_failing_every_play=sum(all(r['fault_fails']) for r in rows),right_scenes_failing_any_play=sum(any(r['twin_fails']) for r in rows),clean_catches=sum(all(r['fault_fails']) and not any(r['twin_fails']) for r in rows),of=16,rows=rows)
json.dump(out,open('/tmp/p/intent-first.json','w'),indent=1)
for k,v in out.items(): print(k,{a:b for a,b in v.items() if a!='rows'}); [print('  ',r['n'],r['fault_fails'],r['twin_fails'],r['twin_why'][:3]) for r in v['rows'] if any(r['twin_fails']) or not all(r['fault_fails'])]
