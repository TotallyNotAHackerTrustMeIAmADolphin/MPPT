import pcbnew
P="h3/openMPPT_v1.3.kicad_pcb"; b=pcbnew.LoadBoard(P); V=lambda x,y:pcbnew.VECTOR2I(round(x*1e6),round(y*1e6))
for z in b.Zones():
    if z.GetNetname().endswith("OUT_CAP") and z.IsOnLayer(pcbnew.B_Cu):
        o=pcbnew.SHAPE_POLY_SET(); o.NewOutline(); [o.Append(V(*p)) for p in[(160.5,90.2),(171.8,90.2),(171.8,95.1),(160.5,95.1)]]; z.SetOutline(o)
M={(169.0,94.5):(168.6,94.5),(169.9,94.5):(169.5,94.5),(170.8,94.5):(170.4,94.5),(171.7,94.5):(171.3,94.5),(169.45,93.6):(168.6,93.6),(170.35,93.6):(169.5,93.6),(171.25,93.6):(170.4,93.6),(172.1,93.6):(171.3,93.6)}; n=0
for t in b.GetTracks():
    if t.Type()==pcbnew.PCB_VIA_T and t.GetNetname().endswith("OUT_CAP"):
        k=(round(t.GetPosition().x/1e6,2),round(t.GetPosition().y/1e6,2))
        if k in M: t.SetPosition(V(*M[k])); n+=1
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(P,b); print(n)
