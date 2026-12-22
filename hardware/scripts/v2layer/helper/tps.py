# tps.py in out : parked testpoints go beside their finished route, short stub, nothing else moves
import pcbnew,sys,math
b=pcbnew.LoadBoard(sys.argv[1]); mm=1e6; F=pcbnew.F_Cu; V=lambda x,y:pcbnew.VECTOR2I(round(x*mm),round(y*mm))
bb=b.GetBoardEdgesBoundingBox()
on=lambda f:bb.Contains(f.GetPosition())
edge=pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(edge,True); edge.Inflate(-round(1.5*mm),pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,5000)
def obst(net,c,F):
    o=pcbnew.SHAPE_POLY_SET()
    for f in b.GetFootprints():
        for p in f.Pads():
            if on(f) and p.GetNetname()!=net and(p.IsOnLayer(F) or p.GetDrillSize().x):
                p.TransformShapeToPolygon(o,F,round(c*mm),5000,pcbnew.ERROR_OUTSIDE)
    for t in b.GetTracks():
        if t.GetNetname()!=net and t.IsOnLayer(F): t.TransformShapeToPolygon(o,F,round(c*mm),5000,pcbnew.ERROR_OUTSIDE)
    for z in b.Zones():
        if z.GetNetname() not in(net,"GND") and z.IsOnLayer(F) and not z.GetIsRuleArea():
            s=pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(F)); s.Inflate(round((c+.25)*mm),pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,5000); o.Append(s)
    o.Simplify(); return o
cr=round(1.27*mm)
cy={L:pcbnew.SHAPE_POLY_SET() for L in(pcbnew.F_Cu,pcbnew.B_Cu)}
for f in b.GetFootprints():
    if on(f):
        for L in cy:
            s=pcbnew.SHAPE_POLY_SET(f.GetCourtyard(L)); s.Inflate(cr,pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,5000); cy[L].Append(s)
for L in cy: cy[L].Simplify()
for f in sorted(b.GetFootprints(),key=lambda f:f.GetReference()):
    if on(f) or not f.GetReference().startswith("TP"): continue
    pad=list(f.Pads())[0]; net=pad.GetNetname(); r=pad.GetSize().x/2/mm
    best=None
    for L in(pcbnew.F_Cu,pcbnew.B_Cu):
        if best: break
        big,small=obst(net,r+.2,L),obst(net,.1+.2,L); pts=[]
        for t in b.GetTracks():
            if t.GetNetname()==net and t.GetLayer()==L and t.Type()!=pcbnew.PCB_VIA_T:
                a,c=t.GetStart(),t.GetEnd(); n=max(1,int(t.GetLength()/mm/.5))
                for i in range(n+1): pts.append((a.x+(c.x-a.x)*i/n,a.y+(c.y-a.y)*i/n))
        for px,py in pts:
            x0,y0=px/mm,py/mm
            for k in range(8):
                u=(math.cos(k*math.pi/4),math.sin(k*math.pi/4))
                for q in range(0,25):
                    d=q*.2; x,y=x0+u[0]*d,y0+u[1]*d
                    if small.Contains(V(x,y)): break
                    if best and d>=best[0]: break
                    p=V(x,y)
                    if big.Contains(p) or cy[L].Contains(p) or not edge.Contains(p): continue
                    best=(d,x,y,x0,y0,L); break
    if not best: print("NO SPOT",f.GetReference(),net); continue
    d,x,y,x0,y0,L=best; f.SetPosition(V(x,y))
    if L!=pcbnew.F_Cu: f.Flip(V(x,y),pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    if d>0:
        t=pcbnew.PCB_TRACK(b);t.SetStart(V(x0,y0));t.SetEnd(V(x,y));t.SetWidth(200000);t.SetLayer(L);t.SetNet(pad.GetNet());b.Add(t)
    s=pcbnew.SHAPE_POLY_SET(f.GetCourtyard(L)); s.Inflate(cr,pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,5000); cy[L].Append(s); cy[L].Simplify()
    print(f.GetReference(),net,round(x,2),round(y,2),"stub",round(d,1),b.GetLayerName(L))
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(sys.argv[2],b)
