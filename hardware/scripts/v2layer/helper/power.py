# power.py dir : open the bottlenecks found by currentmap.py
import pcbnew,sys,math
P=sys.argv[1]+"/openMPPT_v1.3.kicad_pcb"; b=pcbnew.LoadBoard(P); mm=1e6; V=lambda x,y:pcbnew.VECTOR2I(round(x*mm),round(y*mm)); N=b.GetNetsByName(); F,B=pcbnew.F_Cu,pcbnew.B_Cu
S="/Buck-Boost Stuff/"; pt=lambda p:(p.x/mm,p.y/mm)
def tr(net,l,w,pts):
    for a,c in zip(pts,pts[1:]):
        t=pcbnew.PCB_TRACK(b);t.SetStart(V(*a));t.SetEnd(V(*c));t.SetWidth(round(w*mm));t.SetLayer(l);t.SetNet(N[net]);b.Add(t)
def via(net,x,y):
    t=pcbnew.PCB_VIA(b);t.SetPosition(V(x,y));t.SetWidth(600000);t.SetDrill(300000);t.SetNet(N[net]);b.Add(t)
def rm(net,x0,y0,x1,y1,l=None,v=None):
    for t in list(b.GetTracks()):
        isv=t.Type()==pcbnew.PCB_VIA_T
        if t.GetNetname()==net and all(x0<=q[0]<=x1 and y0<=q[1]<=y1 for q in(pt(t.GetStart()),pt(t.GetEnd()))) and(l is None or(not isv and t.GetLayer()==l)) and(v is None or isv==v): b.Delete(t)
fp=lambda r:b.FindFootprintByReference(r)
# shunt R209 up, HO_A column 0.3 right
fp("R209").SetPosition(V(98.1,67.3))
for t in b.GetTracks():
    if t.GetNetname()==S+"HO_A":
        def m(p):
            x,y=pt(p)
            if x>96.5 and 58<y<73: return V(x+.3,y-(.3 if y>71 else 0))
            return p
        if t.Type()==pcbnew.PCB_VIA_T: t.SetPosition(m(t.GetPosition()))
        else: t.SetStart(m(t.GetStart())); t.SetEnd(m(t.GetEnd()))
# R218 away from the source pads of Q204
rm(S+"VS_B",130.0,67.0,132.0,68.2,F,False); rm(S+"HO_B",132.0,70.0,132.2,72.55,F,False)
f=fp("R218"); f.SetOrientationDegrees(180); f.SetPosition(V(131.15,71.6))
tr(S+"HO_B",F,.5,[(131.97,71.6),(132.1,71.8),(132.1,73.0)]); tr(S+"VS_B",F,.3,[(130.33,71.6),(130.33,71.9),(129.7,72.55)])
rm("GND",129.7,70.9,132.6,72.3,None,True)
rm("GND",98.6,63.8,98.9,64.2,None,True); rm(S+"HO_B",132.0,72.4,132.2,72.65,F,False)
# C256 turned round: its plus pad sits at the shunt, its ground pad no longer blocks the way
f=fp("C256"); c0=[p.GetPosition() for p in f.Pads() if p.GetNumber() in "12"]; f.Rotate(pcbnew.VECTOR2I((c0[0].x+c0[1].x)//2,(c0[0].y+c0[1].y)//2),pcbnew.EDA_ANGLE(180,pcbnew.DEGREES_T))
# bottom copper beside it
z=next(z for z in b.Zones() if z.GetNetname().endswith("OUT_CAP")).Duplicate(False); z=z.Cast() if hasattr(z,"Cast") else z
L=pcbnew.LSET(); L.addLayer(B); z.SetLayerSet(L); o=pcbnew.SHAPE_POLY_SET(); o.NewOutline()
for x,y in[(160.5,90.2),(173,90.2),(173,95.1),(160.5,95.1)]: o.Append(V(x,y))
z.SetOutline(o); b.Add(z)
for t in list(b.GetTracks()):
    if t.Type()==pcbnew.PCB_VIA_T and t.GetNetname()=="GND" and z.Outline().Collide(t.GetPosition(),550000): b.Delete(t)
for x,y in[(169.0,94.5),(169.9,94.5),(170.8,94.5),(171.7,94.5),(169.45,93.6),(170.35,93.6),(171.25,93.6),(172.1,93.6)]: via(S+"OUT_CAP",x,y)
# +3V3A testpoint on the route
f=fp("FB301"); f.Move(V(0,-1.0)); fp("TP305").SetPosition(V(110.8,79.5)); rm("+3V3",110.3,77.3,111.2,78.2,F,False); tr("+3V3",F,.5,[(110.4,77.4),(111.4,77.4)]); tr("+3V3A",F,.3,[(112.8,77.4),(112.8,78.7)])
for t in list(b.GetTracks()):
    if t.GetNetname()=="+3V3A" and t.Type()!=pcbnew.PCB_VIA_T and min(t.GetStart().y,t.GetEnd().y)<75e6 : b.Delete(t)
    elif t.GetNetname()=="GND" and t.Type()==pcbnew.PCB_VIA_T and math.dist(pt(t.GetPosition()),(110.8,79.5))<1.35: b.Delete(t)
# more ground vias right below the sources of Q204
obs=[]
def free(x,y):
    v=pcbnew.SHAPE_CIRCLE(V(x,y),300000)
    for t in b.GetTracks():
        if t.Type()==pcbnew.PCB_VIA_T and math.dist(pt(t.GetPosition()),(x,y))<.78: return False
        if t.GetNetname()!="GND" and t.GetEffectiveShape().Collide(v,210000): return False
    for g in b.GetFootprints():
        for p in g.Pads():
            for l in(F,B):
                if p.IsOnLayer(l) and p.GetEffectiveShape(l).Collide(v,210000 if p.GetNetname()!="GND" else 60000): return False
    for q in b.Zones():
        if q.GetNetname() not in("GND",) and any(q.IsOnLayer(l) for l in(F,B)) and q.Outline().Collide(V(x,y),560000): return False
    return True
n=0
for j in range(8):
    for i in range(9):
        x,y=128.6+.8*i,67.4+.75*j
        if free(x,y): via("GND",x,y); n+=1
print("ground vias",n)
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(P,b)
