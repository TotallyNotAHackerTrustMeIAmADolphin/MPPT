import pcbnew,math,itertools
b=pcbnew.LoadBoard("q/openMPPT_v1.3.kicad_pcb")
C=set("U301 C201 C206 C234 C236 C244 C245 C301 C302 C303 C304 C305 C306 C307 C308 C309 C310 C311 C312 Y301 R401 R402 R403 R201 R221 R222 C214 C402 C403 R203 R206 R213 R415 R405 R407 R408".split())
cx,cy=112,90
mcu={}; ext={}
for f in b.GetFootprints():
    r=f.GetReference()
    for p in f.Pads():
        n=p.GetNetname().split("/")[-1]; q=(p.GetPosition().x/1e6,p.GetPosition().y/1e6)
        if r=="U301": mcu.setdefault(n,[]).append(q)
        elif r not in C and not r.startswith("TP"): ext.setdefault(n,[]).append((r,q))
alias={"I_L_SENSE":"Net-(U203-OUT)","I_OUT_SENSE":"Net-(U204-OUT)"}
skip={"GND","+3V3","+3V3A","+12V"}
def seg(a,b,c,d):
    o=lambda p,q,r:(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    return o(a,b,c)*o(a,b,d)<0 and o(c,d,a)*o(c,d,b)<0
def rot(p,k):
    x,y=p[0]-cx,p[1]-cy
    for _ in range(k): x,y=y,-x      # 90 deg counter-clockwise on screen
    return cx+x,cy+y
J=[(x,q) for n in ext for x in [n] for r,q in ext[n] if r=="J407" and n not in skip]
def run(k,jp):
    L=[]
    for n,ps in mcu.items():
        if n in skip or n.startswith("unconn"): continue
        e=ext.get(alias.get(n,n),[]) 
        for r,q in e:
            if r=="J407": q=jp(q)
            if r in("J401",) or True:
                p=min((rot(p,k) for p in ps),key=lambda p:math.dist(p,q)); L.append((n,p,q))
    # path starts outward from the package: use the pad's outer escape point
    c=[(a[0],d[0]) for a,d in itertools.combinations(L,2) if a[0]!=d[0] and seg(a[1],a[2],d[1],d[2])]
    # crossings through the package body
    return len(c),sum(math.dist(a[1],a[2]) for a in L),sum(1 for n,p,q in L if any(seg(p,q,*e) for e in(((cx-3,cy-3),(cx+3,cy+3)),((cx-3,cy+3),(cx+3,cy-3)))))
jx={"J407 now":lambda q:q,"now, flipped":lambda q:(228-q[0],101),"y107":lambda q:(q[0],107),"y107 flipped":lambda q:(228-q[0],107),"right col":lambda q:(120,92+(q[0]-105.11)),}
for k in range(4):
    for n,j in jx.items(): print("MCU +%d ccw"%(90*k),n,"crossings %d length %.0f through body %d"%run(k,j))
print("---- with connector swaps")
def run2(k,mv):
    L=[]
    for n,ps in mcu.items():
        if n in skip or n.startswith("unconn"): continue
        for r,q in ext.get(alias.get(n,n),[]):
            q=mv(r,q); 
            if q is None: continue
            p=min((rot(p,k) for p in ps),key=lambda p:math.dist(p,q)); L.append((n,p,q,r))
    c=[(a[0],d[0]) for a,d in itertools.combinations(L,2) if a[0]!=d[0] and seg(a[1],a[2],d[1],d[2])]
    import collections
    return len(c),round(sum(math.dist(a[1],a[2]) for a in L)),collections.Counter(x for y in c for x in y).most_common(7)
dev={"J404"}|{"R%d"%i for i in range(409,415)}; lcd={"J406","R421"}
def base(r,q): return q
def y107(r,q): return (q[0]+2.5,105) if r=="J407" else q
def swap(r,q):
    q=y107(r,q)
    if r in dev: return (q[0]-44.5,q[1])
    if r in lcd: return (q[0]+49,q[1])
    return q
def fl(r,q):
    q=y107(r,q); return (233-q[0],105) if r=="J407" else q
def swapfl(r,q):
    q=swap(r,q); return (233-q[0],105) if r=="J407" else q
def nolcdrot(r,q): # LCD header reversed on its spot
    q=y107(r,q); return (174.8-q[0],q[1]) if r=="J406" else q
for k in range(4):
    for f in(base,y107,fl,swap,swapfl): print(k*90,f.__name__,*run2(k,f))
