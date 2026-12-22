import pcbnew,sys
P=sys.argv[1]+"/openMPPT_v1.3.kicad_pcb"; b=pcbnew.LoadBoard(P); V=lambda x,y:pcbnew.VECTOR2I(round(x*1e6),round(y*1e6)); N=b.GetNetsByName(); fp=b.FindFootprintByReference
S="/Buck-Boost Stuff/"; r=lambda p:(round(p.x/1e6,1),round(p.y/1e6,1))
def tr(net,w,pts,l=pcbnew.F_Cu):
    for a,c in zip(pts,pts[1:]):
        t=pcbnew.PCB_TRACK(b);t.SetStart(V(*a));t.SetEnd(V(*c));t.SetWidth(round(w*1e6));t.SetLayer(l);t.SetNet(N[net]);b.Add(t)
def kill(net,segs):
    n=0
    for t in list(b.GetTracks()):
        if t.GetNetname()==net and t.Type()!=pcbnew.PCB_VIA_T and t.GetLayer()==0 and any({r(t.GetStart()),r(t.GetEnd())}=={a,c} for a,c in segs): b.Delete(t); n+=1
    assert n==len(segs),(net,n,len(segs))
print({n for n in N.keys() if str(n).endswith(("ISNS_L_VSA","V_OUT_SENSE","PWM_BH","DRV_EN"))} if hasattr(N,"keys") else "")
# Kelvin taps back onto the shunt pads
for ref,net,x in(("NT201","ISNS_L_VSA",96.6),("NT202","ISNS_L_VSL",99.1)):
    fp(ref).Move(V(0,-1.5)); tr(S+net,.2,[(x,69.7),(x,71.2),(x-.1,71.3)])
# fan PWM away from the sense lines
U="Net-(U204-OUT)"
kill(U,[((125.8,87.0),(139.4,87.0)),((139.4,87.0),(140.9,88.5)),((123.4,84.6),(125.8,87.0))])
E=[t for t in b.GetTracks()]
tr(U,.2,[(123.4,84.6),(126.4,87.6),(140.0,87.6),(140.9,88.5)])
kill("/FAN_PWM",[((126.1,86.6),(123.6,84.1)),((141.7,86.6),(126.1,86.6)),((144.1,89.0),(141.7,86.6))]); tr("/FAN_PWM",.2,[(123.6,84.1),(126.3,86.8),(141.9,86.8),(144.1,89.0)])
kill("/PWM_BH",[((125.8,78.6),(122.4,82.0)),((122.4,82.0),(118.3,82.0)),((118.3,82.0),(117.2,83.1))]); tr("/PWM_BH",.2,[(125.8,78.6),(122.1,82.3),(118.0,82.3),(117.2,83.1)])
kill("/V_IN_SENSE",[((99.2,87.4),(101.7,87.4))]); tr("/V_IN_SENSE",.2,[(99.2,87.4),(99.4,87.2),(101.7,87.2)])
# DRV_EN filters at the drivers
kill("/DRV_EN",[((103.8,84.3),(103.8,85.0)),((103.8,83.2),(103.8,83.9))])
f=fp("C206"); f.SetOrientationDegrees(0); f.SetPosition(V(92.32,77.36)); tr("/DRV_EN",.2,[(91.15,77.4),(91.82,77.4)]); tr("/DRV_EN",.2,[(91.15,77.4),(91.5,77.4)],pcbnew.B_Cu)
for t in b.GetTracks():
    if t.Type()==pcbnew.PCB_VIA_T and t.GetNetname()=="/DRV_EN" and r(t.GetPosition())==(91.5,77.4): t.SetPosition(V(91.15,77.4))
for t in b.GetTracks():
    if t.GetNetname()=="Net-(U201-HO)" and t.Type()!=pcbnew.PCB_VIA_T and {r(t.GetStart()),r(t.GetEnd())}=={(90.5,76.6),(93.7,76.6)}: t.SetWidth(500000); print("narrowed")
f=fp("C234"); f.SetOrientationDegrees(90); f.SetPosition(V(131.25,76.7)); p=[q for q in f.Pads() if q.GetNumber()=="1"][0].GetPosition(); tr("/DRV_EN",.2,[(130.6,p.y/1e6),(p.x/1e6,p.y/1e6)])
if len(sys.argv)>2:
    for z in list(b.Zones()):
        if z.GetNetname().endswith("OUT_CAP") and z.IsOnLayer(pcbnew.B_Cu): b.Delete(z)
    for t in list(b.GetTracks()):
        if t.GetNetname().endswith("OUT_CAP") and t.Type()==pcbnew.PCB_VIA_T and t.GetPosition().y>93e6 and t.GetPosition().y<95e6: b.Delete(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(P,b)
