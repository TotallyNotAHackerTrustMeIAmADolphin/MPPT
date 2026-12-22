# gnd.py board.. : area inside the outline with neither GND pour nor any other copper pour, per layer (mm2)
import pcbnew,sys
for P in sys.argv[1:]:
    b=pcbnew.LoadBoard(P); o=pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(o,True); r=[]
    for L in(pcbnew.F_Cu,pcbnew.B_Cu):
        q=pcbnew.SHAPE_POLY_SET(o); z0=pcbnew.SHAPE_POLY_SET()
        for z in b.Zones():
            if z.IsOnLayer(L): z0.Append(z.GetFilledPolysList(L))
        z0.Simplify(); q.BooleanSubtract(z0); big=sorted((q.Outline(i).Area()/1e12 for i in range(q.OutlineCount())),reverse=True)
        r.append((round(q.Area()/1e12),round(sum(z.GetFilledArea() for z in b.Zones() if z.IsOnLayer(L) and z.GetNetname()=="GND" and not z.GetFilledPolysList(L).IsEmpty())/1e12)))
    v=sum(t.Type()==pcbnew.PCB_VIA_T for t in b.GetTracks())
    print(P,"F void/GND",r[0],"B void/GND",r[1],"vias",v)
