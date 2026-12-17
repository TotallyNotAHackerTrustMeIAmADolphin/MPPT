import pcbnew,sys,os,shutil
proj=sys.argv[1]; os.chdir(proj)
p='openMPPT_v1.3.kicad_pcb'; shutil.copy('openMPPT_v1.3.kicad_pro','pro.bak')
b=pcbnew.LoadBoard(p)
OX,OY,W,H=50,40,124,82
MM,V=pcbnew.ToMM,pcbnew.VECTOR2I_MM
fps={f.GetReference():f for f in b.GetFootprints()}
W2=124
A={}
def m(ref, x, y, rot): A[ref]=(W2-x, y, rot)
A.update({'Q201':(41.5,16,0),'Q202':(41.5,24,0),'R209':(47.85,28.8,0),'L201':(62,28,0),
 'NT201':(46.6,30.7,90),'NT202':(49.1,30.7,90),'U203':(47.85,33,180),'TH201':(42.4,28.75,90),
 'C202':(7.6,14,90),'C203':(20.6,14,90),'C207':(7.6,27,270),'C210':(20.6,27,270),
 'C240':(8,41.8,90),'C246':(20,41.8,90),'C247':(8,47.7,270),'C254':(20,47.7,270),
 'C241':(36.5,17,270),'C248':(36.5,23,270),'C249':(32.7,17,270),'C255':(32.7,23,270)})
for i,r in enumerate(['C212','C215','C216','C220','C221']): A[r]=(29.1,13+3*i,180)
for i,r in enumerate(['C224','C226','C227','C230','C231']): A[r]=(30+2.5*i,29.5,90)
m('Q203',41.5,16,0); m('Q204',41.5,24,0)
for r,x,y,rot in [('C204',20.6,14,90),('C205',7.6,14,90),('C208',20.6,27,270),('C211',7.6,27,270),
                  ('C242',20,41.8,90),('C250',8,41.8,90),('C251',20,47.7,270),('C256',8,47.7,270),
                  ('C243',36.5,17,270),('C252',36.5,23,270),('C253',32.7,17,270),('C257',32.7,23,270)]:
    m(r,x,y,rot)
for i,r in enumerate(['C225','C228','C229','C232','C233']): m(r,29.1,13+3*i,0)
for i,r in enumerate(['C213','C217','C218','C222','C223']): m(r,30+2.5*i,29.5,90)
A.update({'U201':(42.5,40,180),'R207':(44,36,90),'D201':(39.5,34,0),'R208':(36.5,40,90),'D202':(37.5,46,0),
          'R205':(37,37,0),'R204':(37,43,0),
          'U202':(81.5,40,180),'D203':(86.5,35,90),'R217':(83,35.5,90)})
A.update({'F401':(12,65,180),'D401': (17.94, 59.06, 0),'J402':(16,77,90),
          'R216':(116,57.8,180),'NT203':(117.25,59.8,90),'NT204':(114.75,59.8,90),'U204':(116,62,180),
          'F402':(106.6,67,180),'D402': (105.45, 59.69, 180),'J403':(103,77,90)})
A.update({'U502':(36,63,0),'C501':(31.8,56,90),'C502':(31.8,61,90),'C504':(32.2,68.6,90),'L502':(47,63,180),'C510':(55.3,63.5,0),'C511':(54.55,66.5,-90),
          'U501':(88,62,0),'L501':(95,56,0)})
A.update({'U301':(62,50,0),'J406':(28.5,77,0),'J407':(64,61,0),'J401':(62,77,0),'J404':(72,71,0),
          'SW402':(82,78.5,0),'SW401':(90,78.5,0),'J405':(91,49,0),'TH401':(91,43,0),
          'H1':(4,4,0),'H2':(120,4,0),'H3':(4,78,0),'H4':(120,78,0)})
for i,r in enumerate(['R416','R417','R418','R419','R420']): A[r]=(34+2.5*i,72.5,90)
A['R421']=(34+2.5*6,72.5,90)
for i,r in enumerate(['R409','R410','R411','R412','R413','R414']): A[r]=(72+2.5*(i+1),66,90)
A.update({'R404':(55.3,78,90),'R406':(68.7,78,90),'D301':(72,80,90),'D302':(75,80,90),'R301':(72,76.5,90),'R302':(75,76.5,90)})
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
KEEP=[(45,2,79,33),(45,20,56,32),(68,20,79,32),(0,7,27,55),(97,7,124,55)]
def over(a,c,g=0.25): return a[0]<c[2]+g and c[0]<a[2]+g and a[1]<c[3]+g and c[1]<a[3]+g
for r,(x,y,rot) in A.items():
    put(fps[r],x,y,rot); bx=box(fps[r])
    for r2,b2 in placed.items():
        if over(bx,b2,0.0): print('ANCHOR OVERLAP',r,r2,[round(v,1) for v in bx],[round(v,1) for v in b2])
    if bx[0]<0 or bx[1]<0 or bx[2]>W or bx[3]>H:
        if r not in ('J402','J403','J401'): print('OUTSIDE',r,[round(v,1) for v in bx])
    placed[r]=bx
rest=[r for r in fps if r not in A and not r.startswith('TP')]      # testpoints are placed by the router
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
    step=1.0
    cands=[]
    for rot in (0,90,180,270):
        put(f,0,0,rot); b0=box(f)
        # pad offsets for scoring
        off=[(n,MM(p.GetPosition().x)-OX,MM(p.GetPosition().y)-OY) for p in f.Pads() for n in [p.GetNetname()] if n]
        for i in range(-60,61):
            for j in range(-60,61):
                x,y=round(t[0]+i*step),round(t[1]+j*step)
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
import importlib.util
_s=importlib.util.spec_from_file_location('fix3d',os.path.join(os.path.dirname(os.path.abspath(__file__)),'fix3d.py')); _m=importlib.util.module_from_spec(_s); _s.loader.exec_module(_m); print('no model:',_m.fix(b))
pcbnew.SaveBoard(p,b); shutil.copy('pro.bak','openMPPT_v1.3.kicad_pro')
print('auto-placed',len(free),'far:',sorted([x for x in free if x[3]>8],key=lambda x:-x[3])[:25])
