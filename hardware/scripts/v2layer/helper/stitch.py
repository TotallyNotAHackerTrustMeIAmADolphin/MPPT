# stitch.py board [pitch] : GND vias so that every copper gap big enough for pour gets pour, plus a loose regular field
import pcbnew,sys,math
P=sys.argv[1]; pitch=float(sys.argv[2]) if len(sys.argv)>2 else 5
b=pcbnew.LoadBoard(P); mm=1e6; g=b.GetNetsByName()["GND"]; Ls=(pcbnew.F_Cu,pcbnew.B_Cu)
R=.3; OBS=[]
def poly(it,L,c):
    s=pcbnew.SHAPE_POLY_SET(); it.TransformShapeToPolygon(s,L,round(c*mm),5000,pcbnew.ERROR_OUTSIDE); return s
bb=b.GetBoardEdgesBoundingBox()
occ=pcbnew.SHAPE_POLY_SET(); own=pcbnew.SHAPE_POLY_SET()
for f in b.GetFootprints():
    if not bb.Contains(f.GetPosition()): continue
    for p in f.Pads():
        for L in Ls:
            if p.IsOnLayer(L): occ.Append(poly(p,L,R+(.2 if p.GetNetname()!="GND" else .1)))
        if p.GetDrillSize().x: occ.Append(poly(p,pcbnew.F_Cu,.72))
for t in b.GetTracks():
    if t.Type()==pcbnew.PCB_VIA_T: occ.Append(poly(t,pcbnew.F_Cu,.51 if t.GetNetname()!="GND" else .6))
    elif t.GetNetname()!="GND": occ.Append(poly(t,t.GetLayer(),R+.2))
for z in b.Zones():
    if z.GetNetname()!="GND" and not z.GetIsRuleArea():
        for L in Ls:
            if z.IsOnLayer(L):
                s=pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(L)); s.Inflate(round((R+.42)*mm),pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,5000); occ.Append(s)
    if z.GetIsRuleArea() and z.GetDoNotAllowVias(): occ.Append(z.Outline())
occ.Simplify()
edge=pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(edge,True); edge.Inflate(-round(.9*mm),pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,5000)
fill={L:pcbnew.SHAPE_POLY_SET() for L in Ls}
for z in b.Zones():
    if z.GetNetname()=="GND":
        for L in Ls:
            if z.IsOnLayer(L): fill[L].Append(z.GetFilledPolysList(L))
new=[];have=[(t.GetPosition().x/mm,t.GetPosition().y/mm) for t in b.GetTracks() if t.Type()==pcbnew.PCB_VIA_T and t.GetNetname()=="GND"]
V=lambda x,y:pcbnew.VECTOR2I(round(x*mm),round(y*mm))
cand=[(50+i*.25,40+j*.25) for i in range(497) for j in range(329)]
ok=[c for c in cand if edge.Contains(V(*c)) and not occ.Contains(V(*c))]
miss=[(c,sum(not fill[L].Contains(V(*c)) for L in Ls)) for c in ok]
def far(c,d): return all((c[0]-x)**2+(c[1]-y)**2>=d*d for x,y in have)
# one via per missing gap (connected group of candidates), another only every 5 mm along a long one
M={c for c,m in miss if m}; near=lambda c,d:not far(c,d)
grp=[]
while M:
    q=[M.pop()];G=[]
    while q:
        c=q.pop();G.append(c)
        for dx in(-.25,0,.25):
            for dy in(-.25,0,.25):
                n=(c[0]+dx,c[1]+dy)
                if n in M: M.discard(n);q.append(n)
    grp.append(G)
def depth(c): return sum((c[0]+i*.25,c[1]+j*.25) in okset for i in range(-3,4) for j in range(-3,4))
okset=set(ok)
for G in grp:
    first=True
    for c in sorted(G,key=depth,reverse=True):
        if (first and far(c,.9)) or far(c,5): new.append(c);have.append(c);first=False
for c in sorted(ok,key=lambda c:abs((c[0]-50)/pitch%1-.5)+abs((c[1]-40)/pitch%1-.5),reverse=True):
    if far(c,pitch*.9): new.append(c); have.append(c)
for c in new:
    v=pcbnew.PCB_VIA(b); v.SetPosition(V(*c)); v.SetWidth(600000); v.SetDrill(300000); v.SetNet(g); b.Add(v)
F=pcbnew.ZONE_FILLER(b); F.Fill(b.Zones())
# drop those that ended up touching pour on one layer only
rm=0
for t in list(b.GetTracks()):
    if t.Type()==pcbnew.PCB_VIA_T and t.GetNetname()=="GND":
        c=(t.GetPosition().x/mm,t.GetPosition().y/mm)
        if any(abs(c[0]-x)<1e-3 and abs(c[1]-y)<1e-3 for x,y in new):
            n=0
            for z in b.Zones():
                if z.GetNetname()=="GND":
                    for L in Ls:
                        if z.IsOnLayer(L) and z.GetFilledPolysList(L).Contains(t.GetPosition()): n+=1
            if n<2: b.Delete(t); rm+=1
F.Fill(b.Zones()); pcbnew.SaveBoard(P,b); print("added",len(new)-rm)
