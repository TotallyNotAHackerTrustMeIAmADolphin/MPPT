# exp.py board out.txt : geometry for the path helper
import pcbnew,sys,math,json
IS=json.load(open(sys.argv[3]))[0] if len(sys.argv)>3 else []
b=pcbnew.LoadBoard(sys.argv[1]); o=open(sys.argv[2],"w"); w=lambda *a:print(*a,file=o)
CU=((0,pcbnew.F_Cu),(1,pcbnew.B_Cu)); mm=lambda v:v/1e6
nets={}; 
def nid(n):
    if n=="" : n="~%d"%len(nets)
    return nets.setdefault(n,len(nets))
def outl(ps):
    for i in range(ps.OutlineCount()):
        c=ps.Outline(i); yield [(mm(c.CPoint(k).x),mm(c.CPoint(k).y)) for k in range(c.PointCount())]
bb=b.GetBoardEdgesBoundingBox()
pi=0
for f in b.GetFootprints():
    if not bb.Contains(f.GetPosition()): continue
    for p in f.Pads():
        n=nid(p.GetNetname()); c=p.GetPosition(); th=p.GetDrillSize().x>0
        lay=[l for l,L in CU if p.IsOnLayer(L)]
        w("PAD",pi,n,f.GetReference()+"."+(p.GetNumber() or "-"),mm(c.x),mm(c.y),sum(1<<l for l in lay),int(th and p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH))
        for l in lay:
            ps=pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(ps,CU[l][1],0,5000,pcbnew.ERROR_OUTSIDE)
            for q in outl(ps): w("POLY",pi,n,l,len(q),*["%.4f %.4f"%a for a in q])
        if th:
            r=mm(max(p.GetDrillSize().x,p.GetDrillSize().y))/2
            if p.GetDrillSize().x!=p.GetDrillSize().y:   # slot as polygon-free capsule
                sx,sy=mm(p.GetDrillSize().x)/2,mm(p.GetDrillSize().y)/2; rr=min(sx,sy); L=max(sx,sy)-rr; a=p.GetOrientation().AsRadians()
                dx,dy=((L,0) if sx>sy else (0,L)); X=dx*math.cos(a)+dy*math.sin(a); Y=-dx*math.sin(a)+dy*math.cos(a)
                w("HOLE",n,mm(c.x)-X,mm(c.y)-Y,mm(c.x)+X,mm(c.y)+Y,rr,int(p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH))
            else: w("HOLE",n,mm(c.x),mm(c.y),mm(c.x),mm(c.y),r,int(p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH))
        pi+=1
for t in b.GetTracks():
    n=nid(t.GetNetname()); a=t.GetStart(); c=t.GetEnd()
    if t.Type()==pcbnew.PCB_VIA_T:
        w("VIA",n,mm(a.x),mm(a.y),mm(t.GetWidth(pcbnew.F_Cu))/2,mm(t.GetDrill())/2)
    else: w("SEG",n,0 if t.GetLayer()==pcbnew.F_Cu else 1,mm(a.x),mm(a.y),mm(c.x),mm(c.y),mm(t.GetWidth())/2)
for z in b.Zones():
    for l,L in CU:
        if z.IsOnLayer(L):
            for q in outl(z.GetFilledPolysList(L)):
              if abs(sum(q[i-1][0]*q[i][1]-q[i][0]*q[i-1][1] for i in range(len(q))))/2>(4 if not IS else 0) and not any(k[0]==z.GetNetname() and k[1]==int(L) and abs(k[2][0]/100-(min(a[0] for a in q)+max(a[0] for a in q))/2)<.02 and abs(k[2][1]/100-(min(a[1] for a in q)+max(a[1] for a in q))/2)<.02 for k in IS): w("ZONE",nid(z.GetNetname()),l,len(q),*["%.4f %.4f"%a for a in q])
for n,i in nets.items(): w("NET",i,n.replace(" ","_"))
o.close()
