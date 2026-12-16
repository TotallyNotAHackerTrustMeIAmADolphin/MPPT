# Generates hardware/sim/power_stage.asc: openMPPT v1.3 power path plug-to-plug incl. CC6937 hall sensors and
# bootstrap gate drivers (IRS21867 modelled as 4 switches). Pin math from LTspice SCHEMATIC-REFERENCE.md.
import sys
S,W,F,T=[],[],[],[]
def attrs(inst,val,line,win):
    for x in (win or []): S.append("WINDOW "+x)
    S.append(f"SYMATTR InstName {inst}"); S.append(f"SYMATTR Value {val}")
    if line: S.append(f"SYMATTR SpiceLine {line}")
def two(kind,a,b,inst,val,line=None,win=None):
    """place a 2-pin part so pin A/+ lands on a and pin B/- on b."""
    (ax,ay),(bx,by)=a,b
    long_ = kind in("res","ind")   # offsets (16,16)/(16,96); else cap/diode (16,0)/(16,64)
    span = 80 if long_ else 64
    assert abs(bx-ax)+abs(by-ay)==span and (ax==bx or ay==by), (inst,a,b)
    o=16 if long_ else 0
    if ax==bx and by>ay: r,sx,sy="R0",ax-16,ay-o
    elif ax==bx:          r,sx,sy="R180",ax+16,ay+o
    elif bx<ax:           r,sx,sy="R90",ax+o,ay-16
    else:                 r,sx,sy="R270",ax-o,ay+16
    S.append(f"SYMBOL {kind} {sx} {sy} {r}"); attrs(inst,val,line,win)
def vsrc(kind,top,inst,val,line=None,win=None):   # voltage/bv, + pin at top
    S.append(f"SYMBOL {kind} {top[0]} {top[1]-16} R0"); attrs(inst,val,line,win)
    return (top[0],top[1]+80)
def w(*p):
    for (a,b),(c,d) in zip(p,p[1:]):
        assert a==c or b==d, ("diagonal",p); W.append(f"WIRE {a} {b} {c} {d}")
def flag(p,n): F.append(f"FLAG {p[0]} {p[1]} {n}")
def gnd(p,down=48): w(p,(p[0],p[1]+down)); flag((p[0],p[1]+down),"0")

def switch(sx,sy,s,inst,model):
    S.append(f"SYMBOL sw {sx} {sy} {'R0' if s>0 else 'M0'}"); attrs(inst,model,None,None)
    c=sx-s*48
    return dict(A=(sx,sy+16),B=(sx,sy+96),NCp=(c,sy+80),NCm=(c,sy+32))

def driver_half(xd,gy,s,top_net,bot,logic,tag):
    """Two switches stacked on column xd: top (source) on when logic high, bottom (sink) on when logic low.
    Output node at (xd,gy). Returns (top pin, bottom pin)."""
    hi=switch(xd,gy-176,s,f"S{tag}src","SWSRC")
    lo=switch(xd,gy+64,s,f"S{tag}snk","SWSNK")
    w(hi["B"],(xd,gy),lo["A"])
    xl,xg=xd-s*96,xd-s*144
    w(hi["NCp"],(xl,gy-96),(xl,gy),(xl,gy+96),lo["NCm"]); flag((xl,gy),logic)
    w(hi["NCm"],(xg,gy-144),(xg,gy+144),lo["NCp"]); gnd((xg,gy+144))
    return hi["A"],lo["B"]

def gate_net(gx,gy,s,n):
    """Rg 2.2R with antiparallel turn-off schottky between driver output N2 and gate G."""
    n1,n2=(gx-s*48,gy),(gx-s*224,gy)
    w((gx,gy),n1,(gx-s*96,gy)); two("res",(gx-s*96,gy),(gx-s*176,gy),f"Rg{n}","2.2")
    w((gx-s*176,gy),n2)
    two("schottky",(gx-s*112,gy+96),(gx-s*176,gy+96),f"Doff{n}","SS210")
    w((gx-s*112,gy+96),(n1[0],gy+96),n1); w((gx-s*176,gy+96),(n2[0],gy+96),n2)
    flag(n1,f"G{n}"); return n2

def leg(X,s,L,qh,ql,vb,vs,hl,ll):
    """One half-bridge. X = FET column, s=+1 drivers left of FETs, s=-1 mirrored."""
    rot="R0" if s>0 else "M0"
    gx=X-s*48
    gy1,gy2=304,832
    S.append(f"SYMBOL nmos {gx} {gy1-80} {rot}"); attrs(f"Q{qh}","BSC026N08NS5",None,None)   # D (X,224) S (X,320)
    S.append(f"SYMBOL nmos {gx} {gy2-80} {rot}"); attrs(f"Q{ql}","BSC026N08NS5",None,None)   # D (X,752) S (X,848)
    w((X,0),(X,224)); w((X,320),(X,448),(X,560),(X,752)); gnd((X,848),64)
    flag((X,448),vs)
    xd=gx-s*320
    # high-side driver + bootstrap
    n2=gate_net(gx,gy1,s,qh); w((xd,gy1),n2); flag(n2,f"HO_{L}")
    top,bot=driver_half(xd,gy1,s,vb,vs,hl,f"H{L}")
    xc=xd-s*240
    w(top,(xd,96),(xc,96),(xc-s*48,96)); flag((xc,96),vb)
    two("cap",(xc,144),(xc,208),f"Cboot_{L}","1u","Rser=10m"); w((xc,96),(xc,144))
    w((xc,208),(xc,560),(xd,560),(X,560)); w(bot,(xd,560))
    two("schottky",(xc-s*112,96),(xc-s*48,96),f"Dboot_{L}","SS210")
    w((xc-s*112,96),(xc-s*160,96)); flag((xc-s*160,96),"+10V")
    # low-side driver
    n2=gate_net(gx,gy2,s,ql); w((xd,gy2),n2); flag(n2,f"LO_{L}")
    top,bot=driver_half(xd,gy2,s,"+10V","0",ll,f"L{L}")
    w(top,(xd,gy2-208)); flag((xd,gy2-208),"+10V"); gnd(bot)

def hall(xa,label,inst):
    """CC6937S8-3FB020: 0.5 mOhm primary in the rail, 66 mV/A around VCC/2, ~230 kHz (RC) + board 1n."""
    two("res",(xa,0),(xa+80,0),f"R_{inst}","0.5m")
    xb=xa+32
    bot=vsrc("bv",(xb,160),f"B_{inst}",f"V=limit(1.65+0.066*I(R_{inst}),0.15,3.15)")
    w((xb,160),(xb,112),(xb+48,112)); two("res",(xb+48,112),(xb+128,112),f"Rbw_{inst}","690")
    w((xb+128,112),(xb+176,112)); flag((xb+176,112),label)
    two("cap",(xb+176,160),(xb+176,224),f"Cf_{inst}","1n"); w((xb+176,112),(xb+176,160))
    gnd((xb+176,224)); gnd(bot)

XA,XB=0,528
# ---- input: PV source, cable, plug, hall, caps
b=vsrc("voltage",(-2032,64),"Vin","{Vin}","Rser=10m"); gnd(b); w((-2032,64),(-2032,0),(-1984,0))
two("ind",(-1984,0),(-1904,0),"Lcable_in","1u","Rser=5m"); w((-1904,0),(-1792,0),(-1632,0)); flag((-1792,0),"VIN_PLUG")
hall(-1632,"ISENSE_IN","hall_in")
w((-1552,0),(-1312,0),(-1184,0),(-144,0)); flag((-1312,0),"IN_CAP")
two("cap",(-1312,64),(-1312,128),"C_in_bulk","1320u","Rser=25m"); w((-1312,0),(-1312,64)); gnd((-1312,128))
two("cap",(-1184,64),(-1184,128),"C_in_cer","0.8u","Rser=5m Lser=0.5n"); w((-1184,0),(-1184,64)); gnd((-1184,128))
two("ind",(-144,0),(-64,0),"Lloop_A","4n"); w((-64,0),(XA,0)); flag((XA,0),"DRN_A")
# ---- legs and inductor
leg(XA,+1,"A",1,2,"VB_A","VS_A","hA","lA")
leg(XB,-1,"B",4,3,"VB_B","VS_B","hB","lB")
w((XA,448),(XA+96,448)); two("ind",(XA+96,448),(XA+176,448),"L4","15u","Rser=8m"); w((XA+176,448),(XB,448))
flag((XB,0),"DRN_B")
# ---- output: caps, hall, plug, cable, load
two("ind",(XB+64,0),(XB+144,0),"Lloop_B","4n"); w((XB,0),(XB+64,0))
w((XB+144,0),(1408,0),(1536,0),(1616,0)); flag((1408,0),"OUT_CAP")
two("cap",(1408,64),(1408,128),"C_out_cer","0.8u","Rser=5m Lser=0.5n"); w((1408,0),(1408,64)); gnd((1408,128))
two("cap",(1536,64),(1536,128),"C_out_bulk","1320u","Rser=25m"); w((1536,0),(1536,64)); gnd((1536,128))
hall(1616,"ISENSE_OUT","hall_out")
w((1696,0),(1888,0),(1968,0)); flag((1888,0),"VOUT_PLUG")
two("ind",(1968,0),(2048,0),"Lcable_out","1u","Rser=5m"); w((2048,0),(2128,0),(2128,64))
two("res",(2128,64),(2128,144),"Rload","{Vo/Io}"); gnd((2128,144))
# ---- logic PWM (MCU TIM1, complementary with dead time) and 10 V gate supply
y0=1344
b=vsrc("voltage",(-2032,y0),"V10","10"); w((-2032,y0),(-2032,y0-48)); flag((-2032,y0-48),"+10V"); gnd(b)
for i,n in enumerate(["hA","lA","hB","lB"]):
    x=-1520+i*768; L=n[1]
    val=f"PULSE(0 {{Amp{L}}} {{Dly{L}}} {{tr}} {{tr}} {{Toff{L}}} {{Tp}})" if n[0]=="l" else f"PULSE(0 3.3 {{dt}} {{tr}} {{tr}} {{Ton{L}}} {{Tp}})"
    b=vsrc("voltage",(x,y0),f"V{n}",val,None,["3 24 -40 Left 2"]); w((x,y0),(x,y0-48)); flag((x,y0-48),n); gnd(b)
# ---- text
y=1600
for s_ in [
 ";openMPPT v1.3 power path, plug to plug: PV -> cable -> VIN plug -> U2 hall (CC6937) -> C_in -> Q1/Q2 -> L4 -> Q4/Q3 -> C_out -> U3 hall -> VOUT plug -> cable -> load",
 ";SIMULATION, not measurement. Open loop (fixed duty), firmware map: the fixed leg sits at CEILING = 94 % high-side (6 % bootstrap notch), both legs always switch.",
 ";Bulk = 4x 330u (ESR assumed 100m each), ceramics = 8x 100n, L4 15u (DCR assumed). BSC026N08NS5 = LTspice model closest to fitted BSC030N08NS5 (80 V OptiMOS 5); the model has no BV, so Vds peaks above 80 V are unclamped ringing (a real part avalanches).",
 ";IRS21867 = 4 switches (source ~1.7R, sink ~1.8R from 6 A / 5.5 A at 10 V), no prop delay. SS210 model generic. Lloop = 4 nH hot loop. Dead time 333 ns (TIM1 DeadTime 16).",
 ";CC6937S8-3FB020: 66 mV/A at 1.65 V, linear range +-20 A only, 230 kHz -> 690R/1n pole. Output assumed to clip at 0.15 / 3.15 V.",
 ";TIM1 drops a complementary pulse shorter than the dead time: lA/lB amplitude goes to 0 when the 6 % notch (300 ns) < 333 ns dead time -> fixed leg never refreshes its bootstrap.",
 ";run 1: buck 80 V -> 48 V 20 A | run 2: boost 24 V -> 48 V 10 A (20.6 A in) | run 3: deep buck 80 V -> 13 V 20 A | run 4 = run 1 with proposed fix: dead time 120 ns, notch 12 % (CEILING 88 %)",
 "!.param Tp=5u tr=10n dt=table(run,1,333n,2,333n,3,333n,4,120n)",
 "!.step param run list 1 2 3 4",
 "!.param TonA={max(dA*Tp-dt-tr,1n)} TonB={max(dB*Tp-dt-tr,1n)} DlyA={dA*Tp+dt} DlyB={dB*Tp+dt}",
 "!.param ToffA={max((1-dA)*Tp-dt-tr,1n)} ToffB={max((1-dB)*Tp-dt-tr,1n)} AmpA={if((1-dA)*Tp>dt+tr+20n,3.3,0)} AmpB={if((1-dB)*Tp>dt+tr+20n,3.3,0)}",
 "!.param Vin=table(run,1,80,2,24,3,80,4,80) Vo=table(run,1,48,2,48,3,13,4,48) Io=table(run,1,20,2,10,3,20,4,20)",
 "!.param dA=table(run,1,0.581,2,0.94,3,0.1574,4,0.544) dB=table(run,1,0.94,2,0.4563,3,0.94,4,0.88)",
 "!.param IL0=table(run,1,20,2,20.6,3,20,4,20) Iin0=table(run,1,12.4,2,20.6,3,3.35,4,12.4)",
 "!.ic V(IN_CAP)={Vin} V(VIN_PLUG)={Vin} V(OUT_CAP)={Vo} V(VOUT_PLUG)={Vo} I(L4)={IL0} I(Lcable_in)={Iin0} I(Lcable_out)={Io} V(VB_A)=9.5 V(VB_B)=9.5",
 "!.model SWSRC SW(Ron=1.7 Roff=100Meg Vt=1.65 Vh=0)",
 "!.model SWSNK SW(Ron=1.8 Roff=100Meg Vt=-1.65 Vh=0)",
 "!.model SS210 D(Is=20u Rs=40m N=1.05 Cjo=120p M=0.5 Bv=100 Ibv=1m Iave=2 Vpk=100 type=Schottky)",
 "!.tran 0 4m 3.9m 2n uic",
 "!.meas TRAN VdsQ1_max MAX V(DRN_A,VS_A)",
 "!.meas TRAN VdsQ2_max MAX V(VS_A)",
 "!.meas TRAN VdsQ4_max MAX V(DRN_B,VS_B)",
 "!.meas TRAN VgsQ4_max MAX V(G4,VS_B)",
 "!.meas TRAN VdsQ3_max MAX V(VS_B)",
 "!.meas TRAN IL_avg AVG I(L4)",
 "!.meas TRAN IL_pp PP I(L4)",
 "!.meas TRAN Icin_bulk_rms RMS I(C_in_bulk)",
 "!.meas TRAN Icin_cer_rms RMS I(C_in_cer)",
 "!.meas TRAN Icout_bulk_rms RMS I(C_out_bulk)",
 "!.meas TRAN Icout_cer_rms RMS I(C_out_cer)",
 "!.meas TRAN Vout_avg AVG V(VOUT_PLUG)",
 "!.meas TRAN Vout_pp PP V(OUT_CAP)",
 "!.meas TRAN VBS_A_min MIN V(VB_A,VS_A)",
 "!.meas TRAN VBS_B_min MIN V(VB_B,VS_B)",
 "!.meas TRAN Isense_in_avg AVG V(ISENSE_IN)",
 "!.meas TRAN Isense_in_max MAX V(ISENSE_IN)",
 "!.meas TRAN Isense_out_avg AVG V(ISENSE_OUT)",
 "!.meas TRAN Pin AVG V(VIN_PLUG)*I(Lcable_in)",
 "!.meas TRAN Pout AVG V(VOUT_PLUG)*I(Lcable_out)",
 "!.meas TRAN eff PARAM Pout/Pin",
 "!.meas TRAN Ploss PARAM Pin-Pout"]:
    T.append(f"TEXT -2032 {y} Left 2 {s_}"); y+=32
with open(sys.argv[1],"w",encoding="ascii",newline="\r\n") as f:
    f.write(f"Version 4.1\nSHEET 1 3800 {y+64}\n"+"\n".join(W+F+S+T)+"\n")
