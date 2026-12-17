import pcbnew,sys,os,shutil
proj=sys.argv[1]; os.chdir(proj)
p='openMPPT_v1.3.kicad_pcb'; shutil.copy('openMPPT_v1.3.kicad_pro','pro.bak')
b=pcbnew.LoadBoard(p)
OX,OY,W,H=50,40,150,105
MM,V=pcbnew.ToMM,pcbnew.VECTOR2I_MM
fps={f.GetReference():f for f in b.GetFootprints()}
A={ # ref: x, y, rotation (board mm)
'J402':(5,18,0),'F401':(16,18,90),'D401':(14,34,270),
'J403':(145,22,180),'F402':(134.5,22,270),'D402':(128,31,270),
'Q201':(52,20,0),'Q202':(52,28,0),'R209':(61,24,0),'L201':(87,38,0),'Q203':(110,20,0),'Q204':(110,28,0),'R216':(122,16.5,0),
'C241':(46.5,21,270),'C248':(46.5,27,270),'C249':(42.5,21,270),'C255':(42.5,27,270),
'C212':(38.5,17,180),'C215':(38.5,20.5,180),'C216':(38.5,24,180),'C220':(38.5,27.5,180),'C221':(38.5,31,180),
'C224':(34.5,17,180),'C226':(34.5,20.5,180),'C227':(34.5,24,180),'C230':(34.5,27.5,180),'C231':(34.5,31,180),
'C243':(115.5,23,90),'C252':(115.5,29,270),'C253':(119,23,90),'C257':(119,29,270),
'C202':(27,8,90),'C203':(40.5,8,90),'C207':(27,42,270),'C210':(40.5,42,270),
'C240':(53,12.5,90),'C246':(64,12.5,90),'C247':(22,52,270),'C254':(33,52,270),
'C204':(110.5,8,90),'C205':(123.3,8,90),'C208':(108,56,270),'C211':(121.5,56,270),
'C242':(84,8,90),'C250':(95,8,90),'C251':(134,39,270),'C256':(134,51,270),
'NT201':(58.7,27,0),'NT202':(63.3,27,0),'NT203':(119.7,18.6,90),'NT204':(124.3,18.6,90),'U204':(129.5,23.6,270),'U203':(61,33,270),
'U201':(54,43,180),'U202':(108,41,180),
'R207':(60,38,90),'D201':(64.5,38,90),'R208':(48,43,90),'D202':(51,49,0),'R205':(48.5,40.5,0),'R204':(48.5,46,0),
'D203':(114,36,90),'R217':(110.5,36,90),
'H1':(4,4,0),'H2':(146,4,0),'H3':(4,101,0),'H4':(146,101,0),
'TH201':(57,31.5,90),
'U502':(22,72,0),'C501':(15,69,90),'C502':(11,69,90),'C504':(17,77,0),'L502':(36,72,0),'U501':(50,70,0),'L501':(58,70,0),
'U301':(88,76,0),
'J406':(24,100,90),'SW402':(48,100,0),'SW401':(56,100,0),'J401':(68,99.5,0),
'J404':(80,93,0),'J407':(120,101,0),'J405':(138,88,90),'TH401':(138,74,90),
}
def box(f):
    f.BuildCourtyardCaches(); c=f.GetCourtyard(pcbnew.F_CrtYd)
    bb=c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    x0,y0,x1,y1=MM(bb.GetLeft())-OX,MM(bb.GetTop())-OY,MM(bb.GetRight())-OX,MM(bb.GetBottom())-OY
    # pads can stick out of the courtyard
    for pd in f.Pads():
        r=pd.GetBoundingBox(); x0=min(x0,MM(r.GetLeft())-OX); y0=min(y0,MM(r.GetTop())-OY); x1=max(x1,MM(r.GetRight())-OX); y1=max(y1,MM(r.GetBottom())-OY)
    return (x0,y0,x1,y1)
def put(f,x,y,rot):
    f.SetPosition(V(OX+x,OY+y)); f.SetOrientationDegrees(rot)
placed={}
KEEP=[(94,22,106.5,33.5),(60.5,20,70,30),(120.9,19,126.5,37),(121,11,134,21.5)]   # switch-node corridors: no small parts
def over(a,c,g=0.25): return a[0]<c[2]+g and c[0]<a[2]+g and a[1]<c[3]+g and c[1]<a[3]+g
for r,(x,y,rot) in A.items():
    put(fps[r],x,y,rot); bx=box(fps[r])
    for r2,b2 in placed.items():
        if over(bx,b2,0.0): print('ANCHOR OVERLAP',r,r2,[round(v,1) for v in bx],[round(v,1) for v in b2])
    if bx[0]<0 or bx[1]<0 or bx[2]>W or bx[3]>H:
        if r not in ('J402','J403'): print('OUTSIDE',r,[round(v,1) for v in bx])
    placed[r]=bx
rest=[r for r in fps if r not in A]
BIG={'GND','+3V3','+12V','VIN','VOUT'}
def pads(r): return [(p.GetNetname(),MM(p.GetPosition().x)-OX,MM(p.GetPosition().y)-OY) for p in fps[r].Pads() if p.GetNetname()]
def target(r):
    mine={n for n,_,_ in pads(r)}
    for nets in (mine-BIG, mine-{'GND'}):
        pts=[(x,y,len([1 for r2 in placed for n2,_,_ in pads(r2) if n2==n])) for r2 in placed for n,x,y in pads(r2) if n in nets]
        if pts:
            w=[1/c**2 for _,_,c in pts]
            return (sum(x*k for (x,_,_),k in zip(pts,w))/sum(w), sum(y*k for (_,y,_),k in zip(pts,w))/sum(w)), min(c for _,_,c in pts)
    return None,999
PIN={'R215':('U202','7'),'R214':('U202','8'),'C209':('U201','1'),'C235':('U202','1'),'C219':('U201','3'),'C237':('U202','3'),'C238':('U203','6'),'C239':('U204','6'),
 'C507':('L501','2'),'C509':('L501','2'),'C510':('L502','2'),'C511':('L502','2')}
u1=fps['U301']
def u1pin(n): return [p for p in u1.Pads() if p.GetNumber()==n][0]
vdd=[p.GetNumber() for p in u1.Pads() if p.GetNetname()=='+3V3']
vda=[p.GetNumber() for p in u1.Pads() if p.GetNetname()=='+3V3A']
for r,n in zip(['C301','C302','C303','C305','C306','C304'],vdd+vdd): PIN[r]=('U301',n)
for i,r in enumerate(['C307','C308','C309','C310']): PIN[r]=('U301',vda[(i//2)%len(vda)] if vda else vdd[0])
free=[]
def pintarget(r):
    ref,n=PIN[r]; p=[p for p in fps[ref].Pads() if p.GetNumber()==n][0].GetPosition(); return (MM(p.x)-OX,MM(p.y)-OY)
while rest:
    scored=[(target(r)[1],r) for r in rest]
    pend=[r for r in rest if r in PIN and PIN[r][0] in placed]
    if pend: r=pend[0]; t=pintarget(r)
    else:
        _,r=min(scored); t,_=target(r); t=t or (70,60)
    f=fps[r]; best=None
    step=0.5
    cands=[]
    for rot in (0,90,180,270):
        put(f,0,0,rot); b0=box(f)
        # pad offsets for scoring
        off=[(n,MM(p.GetPosition().x)-OX,MM(p.GetPosition().y)-OY) for p in f.Pads() for n in [p.GetNetname()] if n]
        for i in range(-60,61):
            for j in range(-60,61):
                x,y=round((t[0]+i*step)*2)/2,round((t[1]+j*step)*2)/2
                d=(x-t[0])**2+(y-t[1])**2
                if best and d>best[0]+20: continue
                bx=(b0[0]+x,b0[1]+y,b0[2]+x,b0[3]+y)
                if bx[0]<0.6 or bx[1]<0.6 or bx[2]>W-0.6 or bx[3]>H-0.6 or any(over(bx,o,0.3) for o in list(placed.values())+KEEP): continue
                ns={n for n,_,_ in off}-{'GND'}
                wl=0
                for n,dx,dy in off:
                    if n=='GND' or n=='+3V3': continue
                    q=[abs(x+dx-px)+abs(y+dy-py) for r2 in placed for n2,px,py in pads(r2) if n2==n]
                    if q: wl+=min(q)
                sc=d*0.2+wl
                if not best or sc<best[0]: best=(sc,x,y,rot,bx)
    if not best: print('NO SPOT',r); rest.remove(r); continue
    put(f,best[1],best[2],best[3]); placed[r]=best[4]; rest.remove(r)
    free.append((r,best[1],best[2],round(((best[1]-t[0])**2+(best[2]-t[1])**2)**.5,1)))
# outline
for d in list(b.GetDrawings()):
    if d.GetLayer()==pcbnew.Edge_Cuts: b.Remove(d)
r=pcbnew.PCB_SHAPE(b); r.SetShape(pcbnew.SHAPE_T_RECT); r.SetStart(V(OX,OY)); r.SetEnd(V(OX+W,OY+H)); r.SetLayer(pcbnew.Edge_Cuts); r.SetWidth(pcbnew.FromMM(0.05)); b.Add(r)
pcbnew.SaveBoard(p,b); shutil.copy('pro.bak','openMPPT_v1.3.kicad_pro')
print('auto-placed',len(free),'far:',sorted([x for x in free if x[3]>8],key=lambda x:-x[3])[:25])
