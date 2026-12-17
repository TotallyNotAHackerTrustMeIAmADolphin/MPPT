# Generates hardware/tools/sim/power_stage.asc: openMPPT v1.4 power path plug-to-plug incl. shunt current sensing and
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
    n1,n2=(gx-s*144,gy),(gx-s*320,gy)
    w((gx,gy),(gx-s*64,gy),n1,(gx-s*192,gy)); two("res",(gx-s*192,gy),(gx-s*272,gy),f"Rg{n}","{Ron}")
    w((gx-s*272,gy),n2)
    two("schottky",(gx-s*208,gy+96),(gx-s*272,gy+96),f"Doff{n}","SS210")
    w((gx-s*208,gy+96),(n1[0],gy+96),n1); w((gx-s*272,gy+96),(n2[0],gy+96),n2)
    flag(n1,f"G{n}"); return n2

def leg(X,s,L,qh,ql,vb,vs,hl,ll):
    """One half-bridge. X = FET column, s=+1 drivers left of FETs, s=-1 mirrored."""
    rot="R0" if s>0 else "M0"
    gx=X-s*48
    gy1,gy2=304,832
    S.append(f"SYMBOL nmos {gx} {gy1-80} {rot}"); attrs(f"Q{qh}","QSW",None,None)   # D (X,224) S (X,320)
    S.append(f"SYMBOL nmos {gx} {gy2-80} {rot}"); attrs(f"Q{ql}","QSW",None,None)   # D (X,752) S (X,848)
    w((X,0),(X,224)); w((X,320),(X,384),(X,448),(X,560),(X,752)); gnd((X,848),64)
    for q,g in ((qh,gy1),(ql,gy2)):   # board: 100k gate-source pull-down (R9/R10/R17/R18)
        xr=X-s*112; two("res",(xr,g),(xr,g+80),f"Rgs{q}","100k",None,["0 0 40 Right 2","3 0 72 Right 2"] if s>0 else ["0 32 40 Left 2","3 32 72 Left 2"]); w((xr,g+80),(X,g+80))
    flag((X,448),vs)
    xd=gx-s*416
    # high-side driver + bootstrap
    n2=gate_net(gx,gy1,s,qh); w((xd,gy1),n2); flag(n2,f"HO_{L}")
    top,bot=driver_half(xd,gy1,s,vb,vs,hl,f"H{L}")
    xc=xd-s*240
    w(top,(xd,96),(xc,96)); flag((xc,96),vb)
    two("cap",(xc,144),(xc,208),f"Cboot_{L}","1u","Rser=10m",None if s>0 else ["0 -24 8 Right 2","3 -24 56 Right 2"]); w((xc,96),(xc,144))
    w((xc,208),(xc,560),(xd,560),(X,560)); w(bot,(xd,560))
    xi=xc-s*112   # IRS21867 IQBS, 150 uA max
    S.append(f"SYMBOL current {xi} 160 R0"); attrs(f"Iqbs_{L}","150u",None,(["0 -24 16 Right 2","3 -24 64 Right 2"] if s>0 else ["0 24 64 Left 2","3 24 96 Left 2"]))
    w((xi,96),(xi,160)); w((xi,240),(xi,560),(xc,560))
    two("schottky",(xc-s*224,96),(xc-s*160,96),f"Dboot_{L}","SS210")
    w((xc-s*160,96),(xi,96),(xc,96)); w((xc-s*224,96),(xc-s*272,96)); flag((xc-s*272,96),"+10V")
    # low-side driver
    n2=gate_net(gx,gy2,s,ql); w((xd,gy2),n2); flag(n2,f"LO_{L}")
    top,bot=driver_half(xd,gy2,s,"+10V","0",ll,f"L{L}")
    w(top,(xd,gy2-208)); flag((xd,gy2-208),"+10V"); gnd(bot)

def ina(xa,label,inst,inp=None,inn=None):
    """INA241A3 as a VCVS: 50 V/V, output referred to REF = 1.65 V, 1.1 MHz bandwidth as a 145R/1n pole.
    No output clipping (+-33 A range, not reached here), no common-mode or PWM-step error.
    Inputs wired up to a shunt at (xa,0)-(xa+80,0), or, with inp/inn, brought in by net labels."""
    ox,Y=xa+144,256
    S.append(f"SYMBOL e2 {ox} {Y} R0"); attrs(f"Eina_{inst}","50",None,["0 16 120 Left 2","3 16 144 Left 2"])   # + (0,16) - (0,96) P (-48,80) N (-48,32)
    if inp: w((xa,Y+80),(ox-48,Y+80)); flag((xa,Y+80),inp); w((xa+80,Y+32),(ox-48,Y+32)); flag((xa+80,Y+32),inn)
    else: w((xa,0),(xa,Y+80),(ox-48,Y+80)); w((xa+80,0),(xa+80,Y+32),(ox-48,Y+32))   # IN+ / IN- across the shunt
    w((ox,Y+96),(ox,Y+208)); gnd(vsrc("voltage",(ox,Y+208),f"Vref_{inst}","1.65"))
    w((ox,Y+16),(ox+96,Y+16)); two("res",(ox+96,Y+16),(ox+176,Y+16),f"Rf_{inst}","145")
    w((ox+176,Y+16),(ox+240,Y+16),(ox+384,Y+16)); flag((ox+384,Y+16),label)
    two("cap",(ox+240,Y+16),(ox+240,Y+80),f"Cf_{inst}","1n",win=["0 24 32 Left 2","3 24 56 Left 2"]); gnd((ox+240,Y+80))
def shunt(xa,label,inst):   # 1 mOhm high-side shunt (WSLP2512) + INA241A3 across it
    two("res",(xa,0),(xa+80,0),f"Rsh_{inst}","1m"); ina(xa,label,inst)

XA,XB=0,528
# ---- input: PV source, cable, plug, caps (v1.4: no input shunt; the inductor shunt's INA241 sits here, fed by labels)
b=vsrc("voltage",(-2160,64),"Vin","{Vin}","Rser=10m"); gnd(b); w((-2160,64),(-2160,0),(-2112,0))
two("ind",(-2112,0),(-2032,0),"Lcable_in","1u","Rser=5m"); w((-2032,0),(-1920,0),(-1760,0)); flag((-1920,0),"VIN_PLUG")
ina(-1760,"ISENSE_L","L","VS_A","L_SENSE")
two("res",(-1760,0),(-1680,0),"Rfuse_in","2m")   # 30 A fuse in XF-509P holder, cold resistance assumed
w((-1680,0),(-1344,0),(-1152,0),(-144,0)); flag((-1344,0),"IN_CAP")
two("cap",(-1344,64),(-1344,128),"C_in_bulk","1320u","Rser=11.75m Lser=3.75n"); w((-1344,0),(-1344,64)); gnd((-1344,128))
two("cap",(-1248,64),(-1248,128),"C_in_poly","400u","Rser=8.75m Lser=2n"); w((-1248,0),(-1248,64)); gnd((-1248,128))
two("cap",(-1152,64),(-1152,128),"C_in_cer","12u","Rser=0.3m Lser=0.05n"); w((-1152,0),(-1152,64)); gnd((-1152,128))
two("ind",(-144,0),(-64,0),"Lloop_A","{Lhot}"); w((-64,0),(XA,0)); flag((XA,0),"DRN_A")
# ---- legs and inductor
leg(XA,+1,"A",1,2,"VB_A","VS_A","hA","lA")
leg(XB,-1,"B",4,3,"VB_B","VS_B","hB","lB")
w((XA,448),(XA+96,448)); two("res",(XA+96,448),(XA+176,448),"Rsh_L","1m"); flag((XA+176,448),"L_SENSE")   # v1.4 inductor shunt, VS_A side
two("ind",(XA+176,448),(XA+256,448),"L4","Flux=15u*50*tanh(x/50)","Rser=2.2m"); w((XA+256,448),(XB,448))
flag((XB,0),"DRN_B")
# ---- output: caps, shunt, plug, cable, load
OX=1728
two("ind",(XB+64,0),(XB+144,0),"Lloop_B","{Lhot}"); w((XB,0),(XB+64,0))
w((XB+144,0),(OX,0),(OX+192,0),(OX+272,0)); flag((OX,0),"OUT_CAP")
two("cap",(OX,64),(OX,128),"C_out_cer","12u","Rser=0.3m Lser=0.05n"); w((OX,0),(OX,64)); gnd((OX,128))
two("cap",(OX+96,64),(OX+96,128),"C_out_poly","400u","Rser=8.75m Lser=2n"); w((OX+96,0),(OX+96,64)); gnd((OX+96,128))
two("cap",(OX+192,64),(OX+192,128),"C_out_bulk","1320u","Rser=11.75m Lser=3.75n"); w((OX+192,0),(OX+192,64)); gnd((OX+192,128))
shunt(OX+272,"ISENSE_OUT","out")
w((OX+352,0),(OX+576,0),(OX+656,0)); flag((OX+576,0),"VOUT_PLUG")
two("ind",(OX+656,0),(OX+736,0),"Lcable_out","1u","Rser=5m"); w((OX+736,0),(OX+816,0),(OX+816,64))
two("res",(OX+816,64),(OX+816,144),"Rload","{Rl}"); gnd((OX+816,144))
# ---- logic PWM (TIM1 CH1/CH1N leg A, CH2/CH2N leg B) and 10 V gate supply, one row under the legs
y0=1120
b=vsrc("voltage",(-1216,y0),"V10","{Vdrv}"); w((-1216,y0),(-1216,y0-48)); flag((-1216,y0-48),"+10V"); gnd(b)
for x,n in ((-896,"hA"),(-128,"lA"),(640,"hB"),(1408,"lB")):
    L=n[1]
    val=f"PULSE(3.3 0 {{t{L}}} {{tr}} {{tr}} {{h{L}}} {{P{L}}})" if n[0]=="h" else f"PULSE(0 {{a{L}}} {{t{L}+dt}} {{tr}} {{tr}} {{l{L}}} {{P{L}}})"
    b=vsrc("voltage",(x,y0),f"V{n}",val,None,["3 24 -40 Left 2"]); w((x,y0),(x,y0-48)); flag((x,y0-48),n); gnd(b)
# ---- analysis 4 bench, isolated from the converter: Infineon's Qrr/trr test. IF (50 A BSC040, 25 A ISC030) freewheels in
# QT's body diode to a 50 V rail; a switch (current ramp 100 A/us, clamped at 0 V by DCL once the diode blocks) takes it over.
vb_=vsrc("voltage",(2800,-640),"VRT","50"); gnd(vb_)
S.append("SYMBOL nmos 3000 -640 R0"); attrs("QT","QSW",None,None)   # D (3048,-640) S (3048,-544) G (3000,-560)
w((2800,-640),(3048,-640)); flag((2800,-640),"BT")
w((3000,-560),(3000,-544),(3048,-544)); flag((3048,-544),"SWT")
w((3200,-624),(3200,-640),(3048,-640)); b_=vsrc("bv",(3200,-624),"BIF","I=table(fet,1,50,2,25)"); w(b_,(3048,-544))
w((3048,-544),(2900,-544)); b_=vsrc("bv",(2900,-544),"BSW","I=min(max(100Meg*(time-1u),0),200)"); gnd(b_)
two("diode",(2752,-480),(2752,-544),"DCL","DCLMP"); w((2752,-544),(2900,-544)); gnd((2752,-480),32)
# ---- text: notes and setup left, measurements right
# Q1-Q4: VDMOS fitted to Infineon's own _L0 models (fet=1 BSC040N10NS5, fet=2 ISC030N10NM6): Rds(on) 20 A, transfer at
# Vds 40 V, Miller plateau and gate charge 50 V/20 A within ~10 %; diode, Coss (both junction caps summed), R, Rg copied over.
# Infineon's subckts themselves stall LTspice 26.1.1 once a second FET hard-commutates (their switched Cgd network).
QSW={"Vto":(3.8,3.67),"Kp":(171,77),"Bex":(-0.9,-0.9),"vtotc":("-1m","-1m"),"mtriode":(2,1.65),"Rg":(1.3,1.2),"Rd":("2.66m","1.2m"),"Trd1":("7m","10m"),
 "Rs":("373u","304u"),"Trs1":("3m","3m"),"Rb":("0.64m","0.56m"),"Trb1":("1m","1m"),"Cgs":("4.04n","3.99n"),"Cgdmax":("1.04n","0.9n"),"Cgdmin":("80p","70p"),
 "A":(0.3,0.3),"Cjo":("5.73n","7.47n"),"M":(0.75,0.77),"Vj":(2.5,2.5),"Is":("40.6p","196p"),"N":(1.12,1.12),"Tt":("12n","2n"),"Eg":(1.12,1.12),"BV":(107,105)}
COMMON=[
 "!.model SWSRC SW(Ron={Rsrc} Roff=100Meg Vt=1.65 Vh=0)",
 "!.model SWSNK SW(Ron={Rsnk} Roff=100Meg Vt=-1.65 Vh=0)",
 "!.model DCLMP D(Is=1n Rs=1m Cjo=10p)",
 "!.model SS210 D(Is=20u Rs=40m N=1.05 Cjo=120p M=0.5 Bv=100 Ibv=1m Iave=2 Vpk=100 type=Schottky)",
 "!.model QSW VDMOS("+" ".join(f"{k}={{table(fet,1,{a},2,{b})}}" if a!=b else f"{k}={a}" for k,(a,b) in QSW.items())+")",
 "!.param Tp={1/f} tr=10n",
 # leg L: high side off from tL for wL (TIM1 notch) + dt, low side on from tL+dt for wL-dt; TIM1 drops a low pulse shorter than dt; repeats every RL periods
 "!.param hA={wA+dt-tr} lA={max(wA-dt-tr,1n)} aA={if(wA>dt+tr+20n,3.3,0)} PA={RA*Tp}",
 "!.param hB={wB+dt-tr} lB={max(wB-dt-tr,1n)} aB={if(wB>dt+tr+20n,3.3,0)} PB={RB*Tp}",
 "!.param Rl={Vo/Io}",
 "!.ic V(IN_CAP)={Vin} V(VIN_PLUG)={Vin} V(OUT_CAP)={Vo} V(VOUT_PLUG)={Vo} I(L4)={IL0} I(Lcable_in)={Iin0} I(Lcable_out)={Io} V(VB_A)={Vdrv-0.5} V(VB_B)={Vdrv-0.5}"]
NOTES=[
 ";openMPPT v1.4 power path, plug to plug, PV -> cable -> VIN plug -> C_in -> Q1/Q2 -> inductor shunt -> L4 -> Q4/Q3 -> C_out -> output shunt -> VOUT plug -> cable -> load",
 ";SIMULATION, not measurement. Open loop (fixed duty). Each leg: high side off from t for the TIM1 notch w plus dead time dt; low side on from t+dt for w-dt (dropped if w < dt, as TIM1 does); repeats every R periods.",
 ";Per side: 4x 330u LKML (47m) + 4x 100u polymer 217EC0028 (35m max) + 12u effective 1210 ceramics. L4 HCZH-3218-150-M: 15u, DCR 2.2m typ; L = 15u*sech^2(I/50 A), through the datasheet's Isat 30 A = -30 % (no L(I) curve or core-loss data given, core loss not modelled). Q1-Q4 = QSW, a VDMOS fitted to Infineon's model of the part chosen by fet (1 BSC040N10NS5, 2 ISC030N10NM6), incl. 105-107 V avalanche; package inductance not in it (part of Lloop).",
 ";Gate drive = 4 switches per driver: source Rsrc, sink Rsnk (analyses 1-2: v1.3 IRS21867 1.7R/1.8R; analysis 3: v1.4 UCC27282 1.3R/0.85R); gate supply Vdrv, turn-on resistor Ron, matched 170 ns delays left out; IQBS 150 uA max. 100k gate-source pull-downs as on the board. Lloop = 4 nH hot loop per leg (assumed).",
 ";Current sensing v1.4: 1 mOhm shunt in series with L4 (switch-node side, I_L) and 1 mOhm output shunt, each + INA241A3 (ideal VCVS), 50 mV/A around REF 1.65 V, +-33 A, 1.1 MHz -> 145R/1n pole. The ideal VCVS has no PWM-step error: the real INA241 recovers from a 0-80 V switch-node edge within ~1 us (datasheet: check)."]
MAIN=[
 ";run 1: buck 80 -> 48 V 20 A | run 2: boost 24 -> 48 V 10 A | run 3: deep buck 80 -> 13 V 20 A   (firmware today: dead time 333 ns, fixed leg at 94 %)",
 ";run 4: run 1 with the proposed fix: dead time 120 ns, fixed-leg notch 12 % (CEILING 88 %)",
 "!.param fet=1 f=125k Vdrv=10 Ron=2.2 Rsrc=1.7 Rsnk=1.8 Lhot=4n",
 "!.step param run list 1 2 3 4",
 "!.param dt=table(run,1,333n,2,333n,3,333n,4,120n) Vin=table(run,1,80,2,24,3,80,4,80) Vo=table(run,1,48,2,48,3,13,4,48) Io=table(run,1,20,2,10,3,20,4,20)",
 "!.param dA=table(run,1,0.581,2,0.94,3,0.1574,4,0.544) dB=table(run,1,0.94,2,0.4563,3,0.94,4,0.88)",
 "!.param tA={dA*Tp} wA={(1-dA)*Tp} RA=1 tB={dB*Tp} wB={(1-dB)*Tp} RB=1",
 "!.param IL0=table(run,1,20,2,20.6,3,20,4,20) Iin0=table(run,1,12.4,2,20.6,3,3.35,4,12.4)",
 "!.tran 0 4m 3.904m 2n uic"]   # last 12 periods at 125 kHz
MEAS_MAIN=["VdsQ1_max MAX V(DRN_A,VS_A)","VdsQ2_max MAX V(VS_A)","VdsQ4_max MAX V(DRN_B,VS_B)","VgsQ4_max MAX V(G4,VS_B)","VdsQ3_max MAX V(VS_B)",
 "IL_avg AVG I(L4)","IL_pp PP I(L4)","Icin_bulk_rms RMS I(C_in_bulk)","Icin_poly_rms RMS I(C_in_poly)","Icin_cer_rms RMS I(C_in_cer)","Icout_bulk_rms RMS I(C_out_bulk)","Icout_poly_rms RMS I(C_out_poly)","Icout_cer_rms RMS I(C_out_cer)",
 "Vout_avg AVG V(VOUT_PLUG)","Vout_pp PP V(OUT_CAP)","VBS_A_min MIN V(VB_A,VS_A)","VBS_B_min MIN V(VB_B,VS_B)",
 "Isense_L_avg AVG V(ISENSE_L)","Isense_L_max MAX V(ISENSE_L)","Isense_L_pp PP V(ISENSE_L)","Isense_out_avg AVG V(ISENSE_OUT)","Isense_out_pp PP V(ISENSE_OUT)","Iin_avg AVG I(Lcable_in)",
 "Pin AVG V(VIN_PLUG)*I(Lcable_in)","Pout AVG V(VOUT_PLUG)*I(Lcable_out)","eff PARAM Pout/Pin","Ploss PARAM Pin-Pout"]
import refresh_runs, switching_runs
DIODE=[";BSC040 datasheet: Qrr 90 typ / 180 max nC, trr 54 / 108 ns, VSD 0.86 V (50 A). ISC030: Qrr 56 / 84 nC, trr 46.5 / 70 ns at 25 A; VSD 0.82 V at 50 A. All 50 V, 100 A/us",
 "!.step param fet list 1 2",
 "!.param f=200k Vdrv=12 dt=80n Ron=1 Lhot=4n Rsrc=1.3 Rsnk=0.85 Vin=80 Vo=48 Io=20 IL0=20 Iin0=12.6 RA=1 RB=1 tB=1 wB=480n",
 "!.param dA=0.6 tA={dA*Tp} wA={(1-dA)*Tp}",   # converter only has to run, it is not measured here
 "!.tran 0 2.2u 0 0.2n uic",
 "!.save Id(QT) V(SWT) V(BT)"]
M_DIODE=["!.meas TRAN "+m for m in ["VSD AVG V(SWT,BT) FROM 0.8u TO 0.98u","t0 WHEN Id(QT)=0 TD=1u RISE=1","Irrm MAX Id(QT) FROM 1.2u TO 2.2u",
 "t25 WHEN Id(QT)=0.25*Irrm TD=1u FALL=1","trr PARAM t25-t0","Qrr INTEG Id(QT) FROM t0 TO t25"]]
HEAD_D=[";=== ANALYSIS 4: body-diode recovery against the datasheet (inactive; batch: python gen_power_stage.py build/diode.asc diode) ==="]
mode=sys.argv[2] if len(sys.argv)>2 else "main"   # one .asc; mode only picks which analysis block is active
off=lambda L,on: L if on else [";"+x[1:] if x.startswith("!") else x for x in L]
M_MAIN=["!.meas TRAN "+m for m in MEAS_MAIN]
HEAD_MAIN=[";=== ANALYSIS 1: main operating points (active). To run analysis 2 instead, right-click each '!' line of this block -> Comment, and each line of analysis 2 -> SPICE directive. ==="]
HEAD_SW=[";=== ANALYSIS 3: switching-loss sweep, leg A buck (inactive; batch: python gen_power_stage.py build/switching.asc switching, then python switching_runs.py) ==="]
HEAD_REF=[";=== ANALYSIS 2: bootstrap refresh timing sweep (inactive; batch: python gen_power_stage.py build/refresh.asc refresh, then python analyse_refresh.py) ==="]
y=1312
for s_ in NOTES+COMMON+[""]+HEAD_MAIN+off(MAIN,mode=="main")+[""]+HEAD_REF+off(refresh_runs.SETUP,mode=="refresh")+[""]+HEAD_SW+off(switching_runs.SETUP,mode=="switching")+[""]+HEAD_D+off(DIODE,mode=="diode"):
    if s_: T.append(f"TEXT -2160 {y} Left 2 {s_}")
    y+=32
y2=1312+32*(len(NOTES)+len(COMMON)+2)
for s_ in [";measurements, analysis 1"]+off(M_MAIN,mode=="main")+["",";measurements, analysis 2"]+off(refresh_runs.MEAS,mode=="refresh")+["",";measurements, analysis 3"]+off(switching_runs.MEAS,mode=="switching")+["",";measurements, analysis 4"]+off(M_DIODE,mode=="diode"):
    if s_: T.append(f"TEXT 1408 {y2} Left 2 {s_}")
    y2+=32
with open(sys.argv[1],"w",encoding="ascii",newline="\r\n") as f:
    f.write(f"Version 4.1\nSHEET 1 4800 {max(y,y2)+64}\n"+"\n".join(W+F+S+T)+"\n")
