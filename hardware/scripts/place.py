import pcbnew,sys,os,shutil
proj=sys.argv[1]; os.chdir(proj)
p='openMPPT_v1.3.kicad_pcb'; shutil.copy('openMPPT_v1.3.kicad_pro','pro.bak')
b=pcbnew.LoadBoard(p)
OX,OY,W,H=50,40,150,105
MM,V=pcbnew.ToMM,pcbnew.VECTOR2I_MM
fps={f.GetReference():f for f in b.GetFootprints()}
A={ # ref: x, y, rotation (board mm)
'VIN1':(5,18,0),'F1':(16,18,90),'D10':(14,34,270),
'VOUT1':(145,22,180),'F2':(134.5,22,270),'D11':(128,31,270),
'Q1':(52,20,0),'Q2':(52,28,0),'R42':(61,24,0),'L4':(87,38,0),'Q4':(110,20,0),'Q3':(110,28,0),'R43':(122,16.5,0),
'C59':(46.5,21,270),'C60':(46.5,27,270),'C61':(42.5,21,270),'C62':(42.5,27,270),
'C1':(38.5,17,180),'C2':(38.5,20.5,180),'C3':(38.5,24,180),'C4':(38.5,27.5,180),'C5':(38.5,31,180),
'C39':(34.5,17,180),'C40':(34.5,20.5,180),'C41':(34.5,24,180),'C42':(34.5,27.5,180),'C43':(34.5,31,180),
'C67':(115.5,23,90),'C68':(115.5,29,270),'C69':(119,23,90),'C70':(119,29,270),
'C15':(27,8,90),'C16':(40.5,8,90),'C17':(27,42,270),'C18':(40.5,42,270),
'C55':(53,12.5,90),'C56':(64,12.5,90),'C57':(22,52,270),'C58':(33,52,270),
'C20':(110.5,8,90),'C21':(123.3,8,90),'C22':(108,56,270),'C23':(121.5,56,270),
'C63':(84,8,90),'C64':(95,8,90),'C65':(134,39,270),'C66':(134,51,270),
'NT1':(58.7,27,0),'NT2':(63.3,27,0),'NT3':(119.7,18.6,90),'NT4':(124.3,18.6,90),'U3':(129.5,23.6,270),'U2':(61,33,270),
'UA1':(54,43,180),'UB1':(108,41,180),
'R36':(60,38,90),'D2':(64.5,38,90),'R38':(48,43,90),'D3':(51,49,0),'R3':(48.5,40.5,0),'R4':(48.5,46,0),
'D5':(114,36,90),'R37':(110.5,36,90),
'H1':(4,4,0),'H3':(146,4,0),'H4':(4,101,0),'H5':(146,101,0),
'RT1':(57,31.5,90),
'U4':(22,72,0),'C_IN1':(15,69,90),'C_IN2':(11,69,90),'C_IN_BYPASS1':(17,77,0),'L2':(36,72,0),'U5':(50,70,0),'L3':(58,70,0),
'U1':(88,76,0),
'J_LCD1':(24,100,90),'BOOT1':(48,100,0),'RESET1':(56,100,0),'USB1':(68,99.5,0),
'J_DEV1':(80,93,0),'J_IO1':(120,101,0),'H2':(138,88,90),'NTC1':(138,74,90),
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
        if r not in ('VIN1','VOUT1'): print('OUTSIDE',r,[round(v,1) for v in bx])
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
PIN={'R11':('UB1','7'),'R12':('UB1','8'),'C9':('UA1','1'),'C19':('UB1','1'),'C14':('UA1','3'),'C25':('UB1','3'),'C12':('U2','6'),'C28':('U3','6'),
 'C36':('L3','2'),'C49':('L3','2'),'C_OUT1':('L2','2'),'C_OUT2':('L2','2')}
u1=fps['U1']
def u1pin(n): return [p for p in u1.Pads() if p.GetNumber()==n][0]
vdd=[p.GetNumber() for p in u1.Pads() if p.GetNetname()=='+3V3']
vda=[p.GetNumber() for p in u1.Pads() if p.GetNetname()=='+3.3VA']
for r,n in zip(['C_VDD1','C_VDD2','C_VDD3','C_VDD5','C_VBAT1','C_VDD4'],vdd+vdd): PIN[r]=('U1',n)
for i,r in enumerate(['C_VDDA1','C_VDDA2','C_VREF1','C_VREF2']): PIN[r]=('U1',vda[(i//2)%len(vda)] if vda else vdd[0])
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
