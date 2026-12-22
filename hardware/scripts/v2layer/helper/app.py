# app.py in_dir out_dir r.txt : lay the result on a project copy, refill, save
import sys,shutil,os,pcbnew
src,dst,r=sys.argv[1:4]
if os.path.abspath(src)!=os.path.abspath(dst):
    shutil.rmtree(dst,ignore_errors=True); shutil.copytree(src,dst)
P=dst+"/openMPPT_v1.3.kicad_pcb"; b=pcbnew.LoadBoard(P)
nets={n.replace(" ","_"):i for n,i in ((str(k),v) for k,v in b.GetNetsByName().items())}
V=lambda x,y:pcbnew.VECTOR2I(round(float(x)*1e6),round(float(y)*1e6))
have={(t.GetPosition().x,t.GetPosition().y) for t in b.GetTracks() if t.Type()==pcbnew.PCB_VIA_T}
# snap ends onto the pad centre when that is only a hair away and along/across the last piece
def smooth(L):
    out=[];chain=[]
    def flush():
        if chain:
            w=[float(a[7]) for a in chain];ln=[abs(float(a[5])-float(a[3]))+abs(float(a[6])-float(a[4])) for a in chain]
            p=max(range(len(w)),key=lambda i:(ln[i]*w[i],w[i]))
            for i in range(p+1,len(w)): w[i]=min(w[i],w[i-1])
            for i in range(p-1,-1,-1): w[i]=min(w[i],w[i+1])
            for a,x in zip(chain,w): a[7]="%g"%x; out.append(" ".join(a))
            chain.clear()
    for l in L:
        a=l.split()
        if a[0]=="S":
            if chain and not(chain[-1][1:3]==a[1:3] and chain[-1][5:7]==a[3:5]): flush()
            chain.append(a)
        else: flush(); out.append(l)
    flush(); return out
def merge(L):
    out=[]
    for l in L:
        a=l.split()
        if out and a[0]=="S" and out[-1][0]=="S" and out[-1][1:3]==a[1:3] and out[-1][5:7]==a[3:5] and out[-1][7]==a[7]:
            p=[float(v) for v in out[-1][3:7]];q=[float(v) for v in a[3:7]]
            if abs((p[2]-p[0])*(q[3]-q[1])-(p[3]-p[1])*(q[2]-q[0]))<1e-6: out[-1][5:7]=a[5:7]; continue
        out.append(a)
    return [" ".join(a) for a in out]
n=0
for l in merge(smooth(open(r))):
    a=l.split()
    if a[0]=="V":
        p=V(a[2],a[3])
        if (p.x,p.y) in have: continue
        have.add((p.x,p.y)); v=pcbnew.PCB_VIA(b); v.SetPosition(p); v.SetWidth(600000); v.SetDrill(300000); v.SetNet(nets[a[1]]); b.Add(v)
    else:
        t=pcbnew.PCB_TRACK(b); t.SetStart(V(a[3],a[4])); t.SetEnd(V(a[5],a[6])); t.SetWidth(round(float(a[7])*1e6)); t.SetLayer(pcbnew.F_Cu if a[2]=="0" else pcbnew.B_Cu); t.SetNet(nets[a[1]]); b.Add(t); n+=1
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(P,b); print(n,"tracks",len(have),"vias")
