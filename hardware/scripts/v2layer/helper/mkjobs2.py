# mkjobs.py g.txt jobs.txt : net groups with my width / layer / via choices
import sys,collections,re
pads=collections.defaultdict(list);name={};vias=collections.defaultdict(list);P=[]
for l in open(sys.argv[1]):
    a=l.split()
    if a[0]=="PAD":P.append((int(a[2]),a[3],float(a[4]),float(a[5]),int(a[6]),int(a[7])))
    if a[0]=="NET":name[int(a[1])]=a[2]
    if a[0]=="VIA":vias[int(a[1])].append((float(a[2]),float(a[3])))
for p in P:pads[name[p[0]]].append(p)
s=lambda n:n.split("/")[-1]
out=[]
def job(n,mode,w,wmin,cF,cB,via,bend,marg,refs=()): out.append(" ".join(map(str,["JOB",n,mode,w,wmin,cF,cB,via,bend,marg,*refs])))
full={}
for n in pads:full.setdefault(s(n),n)
used=set()
def grp(names,*a):
    for x in names:
        n=full[x]; used.add(n)
        if len(pads[n])>1: job(n,*a)
# mode,w,wmin,cF,cB,via,bend,marg
grp(["AUX_SW","3V3_SW"],"NET",.8,.3,1,6,60,2,0)
grp(["AUX_BST","3V3_BST","AUX_FB","3V3_FB","AUX_RIPPLE","AUX_EN"],"NET",.2,.2,1,4,40,2,0)
grp(["Net-(U502-RON)"],"NET",.2,.2,1,4,40,2,0)
grp(["Net-(U201-HO)","Net-(U201-LO)","Net-(U202-HO)","Net-(U202-LO)","BOOT_A","BOOT_B"],"NET",.6,.2,1,4,50,2,0)
grp(["HO_A","HO_B","LO_A","LO_B"],"NET",.6,.2,1,1.5,30,3,0)
grp(["ISNS_L_VSA","ISNS_L_VSL","ISNS_O_P","ISNS_O_N"],"NET",.2,.2,1,8,80,2,0)
grp(["OSC_IN","OSC_OUT"],"NET",.2,.2,1,20,200,2,0)
used|={full[x] for x in("USB_DP","USB_DM")} # hand-laid
0 and grp(["USB_DP","USB_DM"],"NET",.2,.2,1,2.5,40,3,.4)
S=(1,2.1,40,3)
grp(["I_L_SENSE","I_OUT_SENSE","V_IN_SENSE","V_OUT_SENSE","NTC_FET","NTC_TEMP","Net-(U203-OUT)","Net-(U204-OUT)"],"NET",.2,.2,*S,.5)
grp(["PWM_AH","PWM_AL","PWM_BH","PWM_BL"],"NET",.2,.2,*S,.2)
grp(["+12V"],"NET",.6,.3,1,2.2,38,3,0)
used.add("+3V3"); job("+3V3","NET",.5,.2,1,2.2,34,3,0,[p[1] for p in pads["+3V3"] if p[1] not in("C239.1","U204.6","U204.7")])
job("GND","NET",.4,.2,1,1.2,8,2,0,["U204.2","U204.3","U204.4","C239.2"]); job("GND","ZONE",.4,.2,1,1.2,8,2,0,["C239.2"])
grp(["+3V3A"],"NET",.4,.2,1,1.6,25,3,0)
grp(["VBUS"],"NET",.3,.2,1,1.6,25,3,0)
for n,w in(("VIN",.8),("OUT_CAP",.6),("VOUT",.6)): used.add(full[n]); job(full[n],"ZONE",w,.2,1,1.5,40,2,0,[])
used|={full[x] for x in("VS_A","VS_B","VS_L","VIN_PORT","VOUT_PORT","GND")}
job(full["VS_A"],"ZONE",.6,.2,1,1.5,20,2,0); job(full["VS_B"],"ZONE",.6,.2,1,1.5,20,2,0)
g=[p for p in pads["GND"] if p[4]!=3 and p[4]==1]
for n,r,x,y,l,t in g:
    if r.split(".")[0] in("Q202","Q204"):continue
    if min((abs(x-a)+abs(y-b) for a,b in vias[n]),default=9)<2.2: continue
    if r in("U201.11","U202.11","U502.9","U201.9","U202.9","U204.2","U204.3","U204.4","C239.2","C224.2","C226.2"):continue
    job("GND","DROP",.4,.2,1,1,0,1,0,[r])
# MCU ground as a real net, so decoupling never depends on leftover pour
G1="C236.2 C309.2 C307.2 C308.2 C310.2 U301.27 U301.31 C303.2".split(); G2="C306.2 U301.15 C302.2 C245.2 C312.2 Y301.2 C301.2 C304.2 Y301.4 C311.2 C311.1".split(); G3="J407.1 U301.63 C306.2 C304.2".split(); G4="U301.47 C305.2 R203.2 C201.2 C303.2".split()
gp={p[1] for p in pads["GND"]}
for q in(G1,G2,G3,G4): job("GND","NET",.3,.2,1,1.1,12,2,0,[r for r in q if r in gp])
for n in pads:
    if n not in used and len(pads[n])>1: job(n,"NET",.2,.2,1,2.1,38,3,0)
out.insert(0,"\n".join(open(sys.argv[3]).read().split("\n")) if len(sys.argv)>3 else "")
open(sys.argv[2],"w").write("\n".join(out)+"\n"); print(len(out),"jobs")
