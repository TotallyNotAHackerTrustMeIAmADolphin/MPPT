# place5.py A|B out_dir : turn the MCU by 180 degrees with its small parts; B also swaps LCD and debug connector
import pcbnew,sys,shutil,os
v,out=sys.argv[1:3]; shutil.rmtree(out,ignore_errors=True); shutil.copytree("q" if v=="B" else "q2",out)
P=out+"/openMPPT_v1.3.kicad_pcb"; shutil.copy("w7/openMPPT_v1.3.kicad_pcb",P)
b=pcbnew.LoadBoard(P); q=pcbnew.LoadBoard("q/openMPPT_v1.3.kicad_pcb"); mm=1e6; V=lambda x,y:pcbnew.VECTOR2I(round(x*mm),round(y*mm)); N=b.GetNetsByName()
F=lambda r:b.FindFootprintByReference(r)
LCD={1:"/LCD_RST",2:"/LCD_CE_CAN_TX",3:"/LCD_DC",4:"/LCD_DIN_CAN_RX",5:"/LCD_CLK"}
for i in LCD: b.Delete(F("R%d"%(415+i)))
for p in F("J406").Pads():
    if int(p.GetNumber()) in LCD: p.SetNet(N[LCD[int(p.GetNumber())]])
PINS={14:"/UART_TX",17:"/UART_RX",52:"/LCD_CLK",53:"/LCD_RST",55:"/LCD_DC",60:"/LCD_BL",57:"/GPIO1",11:"/GPIO2",25:"/NTC_FET",19:"unconnected-(U301-PA5-Pad19)",20:"unconnected-(U301-PA6-Pad20)",9:"unconnected-(U301-PC1-Pad9)",36:"unconnected-(U301-PB14-Pad36)",37:"unconnected-(U301-PB15-Pad37)"}
for p in F("U301").Pads():
    k=int(p.GetNumber())
    if k in PINS and v!="B":
        if PINS[k] not in b.GetNetsByName(): b.Add(pcbnew.NETINFO_ITEM(b,PINS[k]))
        p.SetNet(b.FindNet(PINS[k]))
def tr(net,l,w,pts):
    for a,c in zip(pts,pts[1:]):
        t=pcbnew.PCB_TRACK(b);t.SetStart(V(*a));t.SetEnd(V(*c));t.SetWidth(round(w*mm));t.SetLayer(l);t.SetNet(N[net]);b.Add(t)
for t in list(b.GetTracks()):
    n=t.GetNetname(); s,e=t.GetStart(),t.GetEnd()
    if n in("/USB_DP","/USB_DM") and (t.Type()==pcbnew.PCB_VIA_T or min(s.y,e.y)<113.19e6 ): b.Delete(t)
tr("GND",0,.3,[(165.1,101.7),(165.1,103.0),(165.2,103.1),(165.2,104.0),(166.4,105.2),(166.4,111.2)])
R="U301 C301 C302 C303 C304 C305 C306 C307 C308 C309 C310 C311 C312 Y301 C201 R203 C236 C244 C245 R401 R402 R403 R221 R222 C214 C402 C403 R206".split()
for r in R:
    f=F(r); p=f.GetPosition(); f.SetPosition(V(224-p.x/mm,180-p.y/mm)); f.SetOrientationDegrees(f.GetOrientationDegrees()+180)
def put(r,x,y,a=None):
    f=F(r); 
    if a is not None: f.SetOrientationDegrees(a)
    f.SetPosition(V(x,y))
put("R201",103.4,85.2,180); put("C234",103.4,84.1,180); put("C206",103.4,83.0,180)
put("R206",107.5,78.2,180); put("C214",107.5,79.8,180); put("FB301",112.2,78.4); put("R221",103.4,81.7,180); put("C244",103.4,80.6,180); put("R213",116,78.5,90); put("J407",117.7,102.5); put("C401",108.8,112.2)
put("R405",120.5,99.0,90)
put("Y301",121.05,92.15); put("C312",120.2,89.6); put("C311",123.4,93.7); put("C301",120.3,94.8); put("C304",120.3,95.75); put("R402",120.3,96.7); put("R401",119.3,97.6); put("C402",122.8,96.0)
if v=="B":
    put("J406",126,112,90); put("R421",145.5,108.5,90)
    put("J404",79.5,116.7)
    for i in range(6): put("R%d"%(409+i),82+2.5*i,112.1,90)
for f in b.GetFootprints():
    if f.GetReference()=="TP314": f.SetPosition(q.FindFootprintByReference("TP314").GetPosition()); f.SetPosition(V(125.97,33.98))
tr("/USB_DM",0,.2,[(106.33,92.25),(102.78,92.25),(102.4,92.63),(102.4,97.0),(107.1,101.7),(107.1,107.3),(111.81,112.01),(111.81,112.4),(111.25,112.96),(111.25,113.2)])
tr("/USB_DP",0,.2,[(106.33,92.75),(102.94,92.75),(102.78,92.91),(102.78,96.843),(107.48,101.543),(107.48,107.143),(112.19,111.853),(112.19,112.4),(112.75,112.96),(112.75,113.2)])
# drop GND vias that now sit in pads
bad=0
pads=[p for f in b.GetFootprints() for p in f.Pads()]
for t in list(b.GetTracks()):
    if t.Type()!=pcbnew.PCB_VIA_T: continue
    for p in pads:
        if p.GetNetname()!=t.GetNetname() and any((p.IsOnLayer(l) or p.GetDrillSize().x) and p.GetEffectiveShape(l).Collide(t.GetEffectiveShape(l),190000) for l in(pcbnew.F_Cu,pcbnew.B_Cu)): b.Delete(t); bad+=1; break
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(P,b); print(v,"vias dropped",bad)
