import pcbnew,sys
P=sys.argv[1]+"/openMPPT_v1.3.kicad_pcb"; b=pcbnew.LoadBoard(P); n=0
pt=lambda p:(round(p.x/1e6,1),round(p.y/1e6,1))
kill=[{(172.1,101.4),(172.1,111.4)},{(172.1,111.4),(171.4,112.1)},{(171.4,112.1),(167.3,112.1)},{(167.3,112.1),(167.2,112.0)}]
for t in list(b.GetTracks()):
    if t.GetNetname()=="GND" and t.GetLayer()==pcbnew.B_Cu and {pt(t.GetStart()),pt(t.GetEnd())} in kill: b.Delete(t); n+=1
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(P,b); print("removed",n)
