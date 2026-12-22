# sense tracks near switching tracks or switching pours (same layer), length with a gap under 0.5 mm
import pcbnew,sys,collections
b=pcbnew.LoadBoard(sys.argv[1]+"/openMPPT_v1.3.kicad_pcb"); s=lambda n:n.split("/")[-1]
SE={"I_L_SENSE","I_OUT_SENSE","V_IN_SENSE","V_OUT_SENSE","NTC_FET","NTC_TEMP","ISNS_L_VSA","ISNS_L_VSL","ISNS_O_P","ISNS_O_N","Net-(U203-OUT)","Net-(U204-OUT)","OSC_IN","OSC_OUT"}
SW=("HO_","LO_","-HO","-LO","BOOT_","VS_A","VS_B","AUX_SW","3V3_SW","PWM_","FAN_PWM")
R=collections.Counter()
ag=[]
for t in b.GetTracks():
    n=s(t.GetNetname())
    if t.Type()!=pcbnew.PCB_VIA_T and any(k in n for k in SW) and "SENSE" not in n and "ISNS" not in n and n!="BOOT0": ag.append((n,t.GetLayer(),t.GetEffectiveShape()))
zs=[(s(z.GetNetname()),l,z.GetFilledPolysList(l)) for z in b.Zones() for l in(0,2) if z.IsOnLayer(l) and "VS_" in z.GetNetname() and "VS_L" not in z.GetNetname()]
for t in b.GetTracks():
    n=s(t.GetNetname())
    if n not in SE or t.Type()==pcbnew.PCB_VIA_T: continue
    L=t.GetLength()/1e6; k=max(1,int(L/.25)); a,e=t.GetStart(),t.GetEnd()
    for i in range(k):
        p=pcbnew.VECTOR2I(int(a.x+(e.x-a.x)*(i+.5)/k),int(a.y+(e.y-a.y)*(i+.5)/k)); c=pcbnew.SHAPE_CIRCLE(p,t.GetWidth()//2); hit=set()
        for m,l,sh in ag:
            if l==t.GetLayer() and sh.Collide(c,500000): hit.add(m)
        for m,l,ps in zs:
            if l==t.GetLayer() and ps.Collide(c,500000): hit.add(m+" pour")
        for m in hit: R[n,m]+=L/k
for k,v in R.most_common(): 
    if v>1: print(*k,round(v,1),"mm")
