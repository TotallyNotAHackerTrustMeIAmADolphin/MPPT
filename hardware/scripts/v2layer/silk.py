# silk.py in out : move reference texts to the nearest free spot around their part (0.8 mm text)
import pcbnew,sys,math
b=pcbnew.LoadBoard(sys.argv[1]); mm=1e6; V=lambda x,y:pcbnew.VECTOR2I(round(x),round(y)); A=pcbnew.ERROR_OUTSIDE
cl=round(.16*mm); bb=b.GetBoardEdgesBoundingBox(); bb.Inflate(-round(.6*mm))
side={}
for cu,sk,mk in((pcbnew.F_Cu,pcbnew.F_SilkS,pcbnew.F_Mask),(pcbnew.B_Cu,pcbnew.B_SilkS,pcbnew.B_Mask)):
    o=pcbnew.SHAPE_POLY_SET()
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.IsOnLayer(mk) or p.GetDrillSize().x: p.TransformShapeToPolygon(o,cu if p.IsOnLayer(cu) else p.GetPrincipalLayer(),cl,5000,A)
        for g in f.GraphicalItems():
            if g.GetLayer()==sk and g is not None and not(isinstance(g,pcbnew.PCB_TEXT) and not g.IsVisible()): g.TransformShapeToPolygon(o,sk,cl,5000,A)
    for g in b.GetDrawings():
        if g.GetLayer()==sk: g.TransformShapeToPolygon(o,sk,cl,5000,A)
    for t in b.GetTracks():
        if t.Type()==pcbnew.PCB_VIA_T and not t.IsTented(mk): t.TransformShapeToPolygon(o,cu,cl,5000,A)
    o.Simplify(); side[sk]=o
def box(t):
    r=t.GetBoundingBox(); s=pcbnew.SHAPE_POLY_SET(); s.NewOutline()
    for x,y in((r.GetLeft(),r.GetTop()),(r.GetRight(),r.GetTop()),(r.GetRight(),r.GetBottom()),(r.GetLeft(),r.GetBottom())): s.Append(int(x),int(y))
    return s,r
def free(t,o):
    s,r=box(t)
    if not bb.Contains(r): return None
    c=pcbnew.SHAPE_POLY_SET(s); c.BooleanIntersection(o); return s if c.OutlineCount()==0 else None
bad=[]
for f in sorted(b.GetFootprints(),key=lambda f:f.GetCourtyard(f.GetLayer()).Area()):
    t=f.Reference(); 
    if not t.IsVisible() or t.GetLayer() not in side: continue
    o=side[t.GetLayer()]; h=f.GetBoundingBox(False); cx,cy=h.GetCenter().x,h.GetCenter().y; w0,h0=h.GetWidth()/2,h.GetHeight()/2
    ok=None
    for size in(1.0,):
        t.SetTextSize(pcbnew.VECTOR2I(round(size*mm),round(size*mm))); t.SetTextThickness(round(.15*mm))
        for ang in(0,90):
            t.SetTextAngleDegrees(ang); r=t.GetBoundingBox(); tw,th=r.GetWidth()/2,r.GetHeight()/2; C=[]
            for g in(.05,.3,.6,1.0,1.5,2.0,2.6,3.5,4.5,6):
                for a in range(0,360,15):
                    ux,uy=math.cos(math.radians(a)),math.sin(math.radians(a)); hx,hy=w0+tw+g*mm,h0+th+g*mm; k=min(hx/abs(ux) if abs(ux)>1e-6 else 9e18,hy/abs(uy) if abs(uy)>1e-6 else 9e18)
                    C.append((g+(.3 if a%90 else 0),cx+ux*k,cy+uy*k))
            for _,x,y in sorted(C):
                t.SetPosition(V(x,y)); d=t.GetBoundingBox().GetCenter(); t.Move(V(x-d.x,y-d.y)); ok=free(t,o)
                if ok: break
            if ok: break
        if ok: break
    if ok:
        q=pcbnew.SHAPE_POLY_SET(ok); q.Inflate(cl,pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,5000); o.Append(q); o.Simplify()
    else: bad.append(f.GetReference()); t.SetVisible(False)
pcbnew.SaveBoard(sys.argv[2],b); print("no room, hidden:",bad)
