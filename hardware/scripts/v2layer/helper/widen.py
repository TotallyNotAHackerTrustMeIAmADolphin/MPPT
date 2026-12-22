import pcbnew,sys
P=sys.argv[1]; b=pcbnew.LoadBoard(P); mm=1e6
# widen gate, boot and switch-node pieces where the neighbours allow it
W={}; 
def want(n):
    if any(k in n for k in("/HO_","/LO_","-HO","-LO","BOOT_A","BOOT_B")): return .6
    if n.endswith("_SW"): return .8
def obst(net,l):
    o=pcbnew.SHAPE_POLY_SET()
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname()!=net and(p.IsOnLayer(l) or p.GetDrillSize().x): p.TransformShapeToPolygon(o,l,183000,5000,pcbnew.ERROR_OUTSIDE)
    for t in b.GetTracks():
        if t.GetNetname()!=net and t.IsOnLayer(l): t.TransformShapeToPolygon(o,l,183000,5000,pcbnew.ERROR_OUTSIDE)
    o.Simplify(); return o
C={}; gain=0
for t in list(b.GetTracks()):
    n=t.GetNetname(); w=want(n)
    if not w or t.Type()==pcbnew.PCB_VIA_T or t.GetWidth()>=w*mm: continue
    k=(n,t.GetLayer()); C.setdefault(k,None)
    if C[k] is None: C[k]=obst(*k)
    w0=t.GetWidth()
    for q in(w,.7,.6,.5,.45,.4,.35,.3,.25):
        if q*mm<=w0 or q>w: continue
        t.SetWidth(round(q*mm)); s=pcbnew.SHAPE_POLY_SET(); t.TransformShapeToPolygon(s,t.GetLayer(),0,5000,pcbnew.ERROR_OUTSIDE); s.BooleanIntersection(C[k])
        if s.OutlineCount()==0: gain+=1; break
        t.SetWidth(w0)
print("widened",gain)
for t in b.GetTracks():
    n=t.GetNetname(); w=want(n)
    if w and t.Type()!=pcbnew.PCB_VIA_T and t.GetWidth()<.45*mm and t.GetLength()>.5*mm: print("still thin",n.split("/")[-1],t.GetLayerName()[:3],t.GetStart()/1000000,t.GetEnd()/1000000,t.GetWidth()/1e6,round(t.GetLength()/1e6,1))
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(P,b)
