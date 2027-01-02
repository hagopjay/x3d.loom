import math,shutil,re
C='/tmp/p/clean/'
def rd(f): return open(C+f+'.x3d').read()
def look(p,t):  # axis-angle for a camera at p looking at t, y up
    d=[t[i]-p[i] for i in range(3)]; L=math.dist(p,t); d=[x/L for x in d]; yaw=math.atan2(-d[0],-d[2]); pit=math.asin(d[1])
    w1,y1=math.cos(yaw/2),math.sin(yaw/2); w2,x2=math.cos(pit/2),math.sin(pit/2); q=(w1*w2,w1*x2,y1*w2,-y1*x2); a=2*math.acos(q[0]); s=math.sqrt(1-q[0]**2); return ' '.join(f'{v:.5f}' for v in (q[1]/s,q[2]/s,q[3]/s,a))
def sub(t,a,b): assert t.count(a)==1,(a,t.count(a)); return t.replace(a,b)
new={}
t=rd('c5/set-c/twin-02'); new[1]=(t,sub(t,"position='0 3 14' orientation='1 0 0 -0.12'",f"position='3.5 6 13' orientation='{look((3.5,6,13),(0,1,-1))}'"))
t=rd('c5/set-c/twin-09'); new[2]=(t,sub(t,"transparency='0.7'","transparency='0.55'"))
t=rd('c5/set-c/twin-13'); new[3]=(t,sub(t,"position='0 1.6 0'","position='0 1.6 0' orientation='1 0 0 0.4' fieldOfView='1.3'"))
t=rd('c5/set-s/twin-16'); new[4]=(t,sub(t,"intensity='0.08'","intensity='0.3'"))
t=rd('c4/set-a/twin-09')
ks=[i/8 for i in range(9)]; kv='  '.join(f"{k:g} {0.5*k:g} {1-k:g}" for k in ks)
n=sub(t,"<ColorChaser DEF='PanelEase' duration='2' initialValue='0 0 1' initialDestination='1 0.5 0'/>",f"<ScalarChaser DEF='PanelEase' duration='2' initialValue='0' initialDestination='1'/>\n    <ColorInterpolator DEF='PanelBlend' key='{' '.join(f'{k:g}' for k in ks)}' keyValue='{kv}'/>")
n=sub(n,"<ROUTE fromNode='PanelEase' fromField='value_changed' toNode='PanelMaterial' toField='set_diffuseColor'/>","<ROUTE fromNode='PanelEase' fromField='value_changed' toNode='PanelBlend' toField='set_fraction'/>\n    <ROUTE fromNode='PanelBlend' fromField='value_changed' toNode='PanelMaterial' toField='set_diffuseColor'/>"); new[5]=(t,n)
for k,(a,b) in new.items():
    open(f'/tmp/p/r2/set-a/fault-{k:02d}.x3d','w').write(a); open(f'/tmp/p/r2/set-a/twin-{k:02d}.x3d','w').write(b)
I={1:["at load: pixel 0.546 0.42 == 0.75 0.66 0.48 tol 0.2"],2:["at load: pixel 0.5 0.5 == 0.6 0.58 0.45 tol 0.1"],3:["at load: pixel 0.3 0.02 == 0.2 0.22 0.5 tol 0.15"],4:["at load: pixel 0.25 0.5 == 0.18 0.18 0.18 tol 0.09"],5:["after 1.0s: PanelMaterial.diffuseColor[0] < 0.95","after 2.8s: PanelMaterial.diffuseColor == 1 0.5 0 tol 0.05"]}
for k,l in I.items(): open(f'/tmp/p/r2i/set-a/pair-{k:02d}.intent','w').write('\n'.join(l)+'\n')
