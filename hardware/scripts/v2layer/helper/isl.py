import pcbnew,sys,json
Z=[];J=[]
b=pcbnew.LoadBoard(sys.argv[1]); b.BuildConnectivity(); cn=b.GetConnectivity(); bb=b.GetBoardEdgesBoundingBox()
for n in sys.argv[2:]:
    code=b.GetNetsByName()[n].GetNetCode(); seen={}
    items=[p for p in b.GetPads() if p.GetNetCode()==code and bb.Contains(p.GetPosition())]+[t for t in b.GetTracks() if t.GetNetCode()==code]
    g={}
    # union by zones outlines + direct connections
    par={};f=lambda x:x if par[x]==x else f(par[x])
    nodes=[("i",i) for i in range(len(items))]; zs=[]
    for z in b.Zones():
        if z.GetNetCode()==code:
            for L in(pcbnew.F_Cu,pcbnew.B_Cu):
                if z.IsOnLayer(L):
                    P=z.GetFilledPolysList(L)
                    for k in range(P.OutlineCount()): zs.append((L,pcbnew.SHAPE_POLY_SET(P.Outline(k)),P.Outline(k).Area()/1e12))
    for x in nodes+[("z",k) for k in range(len(zs))]: par[x]=x
    idx={it.m_Uuid.AsString():i for i,it in enumerate(items)}
    for i,it in enumerate(items):
        for o in cn.GetConnectedItems(it):
            j=idx.get(o.m_Uuid.AsString())
            if j is not None: par[f(("i",i))]=f(("i",j))
        for k,(L,P,a) in enumerate(zs):
            if it.IsOnLayer(L) and P.Outline(0).BBox().Intersects(it.GetBoundingBox()):
                s=pcbnew.SHAPE_POLY_SET(); it.TransformShapeToPolygon(s,L,0,5000,pcbnew.ERROR_INSIDE); s.BooleanIntersection(P)
                if s.Area()>1e8: par[f(("i",i))]=f(("z",k))
    for x in par: g.setdefault(f(x),[]).append(x)
    for c in sorted(g.values(),key=len)[:-1]:
        J.append((n,[items[i].GetParentFootprint().GetReference()+'.'+items[i].GetNumber() for k,i in c if k=='i' and items[i].GetClass()=='PAD'][:1])); Z+=[(n,int(zs[i][0]),[round(v/1e4) for v in zs[i][1].Outline(0).BBox().GetCenter()]) for k,i in c if k=='z']
        print(n,[ (items[i].GetClass(),items[i].GetParentFootprint().GetReference()+"."+items[i].GetNumber() if items[i].GetClass()=="PAD" else "",round(items[i].GetPosition().x/1e6,2),round(items[i].GetPosition().y/1e6,2)) if k=="i" else ("zone",zs[i][0],round(zs[i][2],1),[round(v/1e6,1) for v in zs[i][1].Outline(0).BBox().GetCenter()]) for k,i in c][:6])

json.dump([Z,J],open(sys.argv[1].split("/")[0]+".json","w"))
