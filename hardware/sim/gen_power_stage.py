# Generates hardware/sim/power_stage.asc: openMPPT v1.4 power path plug-to-plug incl. shunt current sensing and
# bootstrap gate drivers (UCC27282 modelled as 4 switches). Pin math from LTspice SCHEMATIC-REFERENCE.md.
import sys, textwrap
S,W,F,T,R=[],[],[],[],[]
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
    if not win and r in("R90","R270"):   # LTspice's own convention for lying parts: name above, value below, both upright
        m=56 if long_ else 32; win=[f"0 0 {m} VBottom 2",f"3 32 {m} VTop 2"] if r=="R90" else [f"0 32 {m} VTop 2",f"3 0 {m} VBottom 2"]
    S.append(f"SYMBOL {kind} {sx} {sy} {r}"); attrs(inst,val,line,win)
def vsrc(kind,top,inst,val,line=None,win=None):   # voltage/bv, + pin at top
    S.append(f"SYMBOL {kind} {top[0]} {top[1]-16} R0"); attrs(inst,val,line,win)
    return (top[0],top[1]+80)
def w(*p):
    for (a,b),(c,d) in zip(p,p[1:]):
        assert a==c or b==d, ("diagonal",p); W.append(f"WIRE {a} {b} {c} {d}")
def flag(p,n): F.append(f"FLAG {p[0]} {p[1]} {n}")
def gnd(p,down=48): w(p,(p[0],p[1]+down)); flag((p[0],p[1]+down),"0")

def box(x1,y1,x2,y2,title): R.append(f"RECTANGLE Normal {x2} {y2} {x1} {y1} 2"); T.append(f"TEXT {x1+16} {y1+32} Left 3 ;{title}")
def switch(sx,sy,inst,model):
    S.append(f"SYMBOL sw {sx} {sy} R0"); attrs(inst,model,None,None)
    return dict(A=(sx,sy+16),B=(sx,sy+96),NCp=(sx-48,sy+80),NCm=(sx-48,sy+32))

def driver(xd,gy,logic,tag,out,n,ret):
    """One driver output: source switch (on when the logic is high) above sink switch, then the turn-on resistor with the
    turn-off schottky across it, and the 100k gate-source pull-down of the board. Returns (top pin, bottom pin, foot of the 100k)."""
    hi=switch(xd,gy-176,f"S{tag}src","SWSRC"); lo=switch(xd,gy+64,f"S{tag}snk","SWSNK")
    w(hi["B"],(xd,gy),lo["A"]); xl,xg=xd-96,xd-144
    w(hi["NCp"],(xl,gy-96),(xl,gy),(xl,gy+96),lo["NCm"]); flag((xl,gy),logic)
    w(hi["NCm"],(xg,gy-144),(xg,gy+144),lo["NCp"]); gnd((xg,gy+144),32)
    a=xd+176; g=(a+112,gy); r=(a+224,gy)
    w((xd,gy),(xd+80,gy),(a,gy),(a+16,gy)); flag((xd+80,gy),out); two("res",(a+96,gy),(a+16,gy),f"Rg{n}","{Ron}"); w((a+96,gy),g,(a+160,gy),r); flag((a+160,gy),f"G{n}")
    w((a,gy),(a,gy+112),(a+16,gy+112)); two("schottky",(a+80,gy+112),(a+16,gy+112),f"Doff{n}","B5819W"); w((a+80,gy+112),(a+112,gy+112),g)
    two("res",r,(r[0],gy+80),f"Rgs{n}","100k"); w((r[0],gy+80),(r[0],ret))
    return hi["A"],lo["B"],(r[0],ret)

def leg(y,L,qh,ql):   # UCC27282 of one leg: bootstrap and high side left, low side right
    gy,ret,top=y+304,y+544,y+96; vb,vs=f"VB_{L}",f"VS_{L}"; xi,xc,xd=240,400,784
    t,b,g=driver(xd,gy,f"h{L}",f"H{L}",f"HO_{L}",qh,ret)
    flag((48,top),"+12V"); w((48,top),(96,top)); two("schottky",(96,top),(160,top),f"Dboot_{L}","DBOOT")
    w((160,top),(xi,top),(xc,top),(592,top),(xd,top),t); flag((592,top),vb)
    S.append(f"SYMBOL current {xi} {gy-80} R0"); attrs(f"Iqbs_{L}","200u",None,["0 40 24 Left 2","3 40 72 Left 2"]); w((xi,top),(xi,gy-80)); w((xi,gy),(xi,ret))   # HB quiescent current, 200 uA typical (UCC27282)
    two("cap",(xc,gy-64),(xc,gy),f"Cboot_{L}","1u","Rser=10m"); w((xc,top),(xc,gy-64)); w((xc,gy),(xc,ret))
    w((xi,ret),(xc,ret),(592,ret),(xd,ret),g); w(b,(xd,ret)); flag((592,ret),vs)
    xd=1536; t,b,g=driver(xd,gy,f"l{L}",f"L{L}",f"LO_{L}",ql,ret-64); flag(g,"0")
    w(t,(xd,top+16)); flag((xd,top+16),"+12V"); w(b,(xd,ret-64)); flag((xd,ret-64),"0")
    box(-48,y,2064,y+608,f"Gate driver, leg {L} (UCC27282)")

def ina(x,y,inst,label,inp,inn):
    """INA241A4 as a VCVS: 100 V/V, output referred to REF = 1.66 V, 1.1 MHz bandwidth plus the 100R/1n at the ADC pin, as one pole of equal delay (245R/1n).
    No output clipping (+-33 A range, not reached here), no common-mode or PWM-step error. inp/inn: nets of IN+/IN-."""
    ox=x+176; S.append(f"SYMBOL e2 {ox} {y} R0"); attrs(f"Eina_{inst}","100",None,["0 16 104 Left 2","3 16 128 Left 2"])   # + (0,16) - (0,96) P (-48,80) N (-48,32)
    for n,yy in ((inn,y+32),(inp,y+80)): w((ox-80,yy),(ox-48,yy)); flag((ox-80,yy),n)
    w((ox,y+96),(ox,y+176)); gnd(vsrc("voltage",(ox,y+176),f"Vref_{inst}","1.66"),32)
    w((ox,y+16),(ox+48,y+16)); two("res",(ox+48,y+16),(ox+128,y+16),f"Rf_{inst}","245")
    w((ox+128,y+16),(ox+192,y+16),(ox+240,y+16)); flag((ox+240,y+16),label)
    w((ox+192,y+16),(ox+192,y+64)); two("cap",(ox+192,y+64),(ox+192,y+128),f"Cf_{inst}","1n"); gnd((ox+192,y+128))

def bank(x,inst,val,line):
    w((x,0),(x,112)); two("cap",(x,112),(x,176),inst,val,line); gnd((x,176))
def fet(X,y,n,s):   # drain (X,y), source (X,y+96), gate brought out to a label on the outer side
    S.append(f"SYMBOL nmos {X-s*48} {y} {'R0' if s>0 else 'M0'}"); attrs(f"Q{n}","QSW",None,None); w((X-s*48,y+80),(X-s*96,y+80)); flag((X-s*96,y+80),f"G{n}")

# ---- power path, plug to plug (v1.4: no input shunt)
XA,XB,YS=1248,1888,320
b=vsrc("voltage",(48,112),"Vin","{Vin}","Rser=10m"); gnd(b); w((48,112),(48,0),(96,0))
two("ind",(96,0),(176,0),"Lcable_in","1u","Rser=5m"); w((176,0),(272,0),(368,0)); flag((272,0),"VIN_PLUG")
two("res",(368,0),(448,0),"Rfuse_in","2m"); w((448,0),(528,0),(624,0),(720,0),(912,0),(1040,0)); flag((624,0),"IN_CAP")   # 30 A fuse in XF-509P holder, cold resistance assumed
bank(528,"C_in_bulk","1320u","Rser=11.75m Lser=3.75n"); bank(720,"C_in_poly","400u","Rser=8.75m Lser=2n"); bank(912,"C_in_cer","{Ccer}","Rser=0.75m Lser=0.125n")
two("ind",(1040,0),(1120,0),"Lloop_A","{Lhot}","Rser={Rloop}"); w((1120,0),(1200,0),(XA,0)); flag((1200,0),"DRN_A")
for X,s,h,l in ((XA,1,1,2),(XB,-1,4,3)):
    w((X,0),(X,112)); fet(X,112,h,s); w((X,208),(X,YS),(X,416)); fet(X,416,l,s); gnd((X,512))
w((XA,YS),(XA+64,YS),(XA+128,YS)); flag((XA+64,YS),"VS_A"); two("res",(XA+128,YS),(XA+208,YS),"Rsh_L","0.5m")   # inductor shunt, VS_A side
w((XA+208,YS),(XA+288,YS),(XA+368,YS)); flag((XA+288,YS),"L_SENSE")
two("ind",(XA+368,YS),(XA+448,YS),"L4","Flux=15u*50*tanh(x/50)","Rser=2.2m"); w((XA+448,YS),(XB-80,YS),(XB,YS)); flag((XB-80,YS),"VS_B")
w((XB,0),(XB+48,0),(XB+128,0)); flag((XB+48,0),"DRN_B"); two("ind",(XB+128,0),(XB+208,0),"Lloop_B","{Lhot}","Rser={Rloop}")
w((XB+208,0),(2224,0),(2320,0),(2416,0),(2608,0),(2736,0)); flag((2320,0),"OUT_CAP")
bank(2224,"C_out_cer","{Ccer}","Rser=0.75m Lser=0.125n"); bank(2416,"C_out_poly","400u","Rser=8.75m Lser=2n"); bank(2608,"C_out_bulk","1320u","Rser=11.75m Lser=3.75n")
two("res",(2736,0),(2816,0),"Rsh_out","0.5m"); w((2816,0),(2928,0),(3040,0)); flag((2928,0),"VOUT_PLUG")
two("ind",(3040,0),(3120,0),"Lcable_out","1u","Rser=5m"); w((3120,0),(3200,0),(3200,112)); two("res",(3200,112),(3200,192),"Rload","{Rl}"); gnd((3200,192))
box(-48,-144,3344,608,"Power path, plug to plug")
leg(640,"A",1,2); leg(1280,"B",4,3)
# ---- current sensing and PWM (TIM1 CH1/CH1N leg A, CH2/CH2N leg B)
ina(2144,784,"L","ISENSE_L","L_SENSE","VS_A")   # IN+ of both amplifiers on the far side of the shunt, as on the board: forward current reads low
ina(2768,784,"out","ISENSE_OUT","VOUT_PLUG","OUT_CAP"); box(2096,640,3344,1248,"Current sensing (2x INA241A4)")
for x,y0,n in ((2176,1424,"hA"),(2688,1424,"hB"),(2176,1680,"lA"),(2688,1680,"lB")):
    L=n[1]
    val=f"PULSE(3.3 0 {{t{L}}} {{tr}} {{tr}} {{h{L}}} {{P{L}}})" if n[0]=="h" else f"PULSE(0 {{a{L}}} {{t{L}+dt}} {{tr}} {{tr}} {{l{L}}} {{P{L}}})"
    b=vsrc("voltage",(x,y0),f"V{n}",val,None,["3 24 96 Left 1"]); w((x,y0),(x,y0-32)); flag((x,y0-32),n); gnd(b,32)
b=vsrc("voltage",(3216,1424),"V12","{Vdrv}"); w((3216,1424),(3216,1392)); flag((3216,1392),"+12V"); gnd(b,32)
box(2096,1280,3344,1888,"PWM signals and gate supply")
# ---- analysis 4 bench, isolated from the converter: Infineon's Qrr/trr test. IF (50 A BSC040, 25 A ISC030) freewheels in
# QT's body diode to a 50 V rail; a switch (current ramp 100 A/us, clamped at 0 V by DCL once the diode blocks) takes it over.
# Only in the diode file: before its ramp starts at 1 us it holds the time step at 0.6 ps and stalls every other analysis.
mode=sys.argv[2] if len(sys.argv)>2 else "main"   # which analysis block is active
if mode=="switching":   # RC snubber on the pads R223, C258, empty on the board
    w((XA,224),(XA+160,224)); two("res",(XA+160,224),(XA+240,224),"Rsn","1"); w((XA+240,224),(XA+288,224)); flag((XA+288,224),"SN"); flag((XA+400,112),"SN"); two("cap",(XA+400,112),(XA+400,176),"Csn","{Csn}"); gnd((XA+400,176),32)
if mode=="diode":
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
 "A":(0.3,0.3),"Cjo":("5.73n","7.47n"),"M":(0.75,0.77),"Vj":(2.5,2.5),"Is":("40.6p","196p"),"N":(1.12,1.12),"Tt":("TtA","2n"),"Eg":(1.12,1.12),"BV":(107,105)}
COMMON=[
 "!.model SWSRC SW(Ron={Rsrc} Roff=100Meg Vt=1.65 Vh=0)",
 "!.model SWSNK SW(Ron={Rsnk} Roff=100Meg Vt=-1.65 Vh=0)",
 "!.model DCLMP D(Is=1n Rs=1m Cjo=10p)",
 "!.model DBOOT D(Is=2.5p N=1.216 Rs=1.5 Tt=20n Cjo=30p Bv=130)",   # UCC27282 internal diode: 0.55 V at 100 uA, 0.88 V at 80 mA; Tt, Cjo assumed
 "!.model B5819W D(Is=10u Rs=130m N=1.25 Cjo=180p M=0.55 Vj=0.7 Bv=40 Ibv=1m Iave=1 Vpk=40 type=Schottky)",   # fitted to the JCET curves: 0.31 V at 0.1 A, 0.8 V at 3 A, 63 pF at 4 V
 "!.model QSW VDMOS("+" ".join(f"{k}={{table(fet,1,{a},2,{b})}}" if a!=b else f"{k}={a}" for k,(a,b) in QSW.items())+")",
 "!.param Tp={1/f} tr=10n Ccer=5.3u",   # 4x 4.7u 1210 at about 1.2u each + 10x 100n at about 50n, under bias (assumed, no curve in the datasheets)
 # leg L: high side off from tL for wL (TIM1 notch) + dt, low side on from tL+dt for wL-dt; TIM1 drops a low pulse shorter than dt; repeats every RL periods
 "!.param hA={wA+dt-tr} lA={max(wA-dt-tr,1n)} aA={if(wA>dt+tr+20n,3.3,0)} PA={RA*Tp}",
 "!.param hB={wB+dt-tr} lB={max(wB-dt-tr,1n)} aB={if(wB>dt+tr+20n,3.3,0)} PB={RB*Tp}",
 "!.param Rl={Vo/Io}",
 "!.ic V(IN_CAP)={Vin} V(VIN_PLUG)={Vin} V(OUT_CAP)={Vo} V(VOUT_PLUG)={Vo} I(L4)={IL0} I(Lcable_in)={Iin0} I(Lcable_out)={Io} V(VB_A)={Vdrv-0.7} V(VB_B)={Vdrv-0.7}"]
NOTES=[
 ";openMPPT v1.4 power path, plug to plug, PV -> cable -> VIN plug -> C_in -> Q1/Q2 -> inductor shunt -> L4 -> Q4/Q3 -> C_out -> output shunt -> VOUT plug -> cable -> load",
 ";SIMULATION, not measurement. Open loop (fixed duty). Each leg: high side off from t for the TIM1 notch w plus dead time dt; low side on from t+dt for w-dt (dropped if w < dt, as TIM1 does); repeats every R periods.",
 ";Per side: 4x 330u LKML (47m) + 4x 100u polymer 217EC0028 (35m max) + 5.3u effective ceramics (4x 4.7u + 10x 100n under bias, assumed). L4 HCZH-3218-150-M: 15u, DCR 2.2m typ; L = 15u*sech^2(I/50 A), through the datasheet's Isat 30 A = -30 % (no L(I) curve or core-loss data given, core loss not modelled). Q1-Q4 = QSW, a VDMOS fitted to Infineon's model of the part chosen by fet (1 BSC040N10NS5, 2 ISC030N10NM6), incl. 105-107 V avalanche; package inductance not in it (part of Lloop).",
 ";Gate drive = 4 switches per driver: source Rsrc 1.3R, sink Rsnk 0.85R (UCC27282); gate supply Vdrv, turn-on resistor Ron, delays left out; HB drain 200 uA; bootstrap diode inside the driver (0.55 V at 100 uA, 1.5 R). 100k gate-source pull-downs as on the board. Lloop = hot loop per leg, 5 nH (estimate; analysis 3 uses 4 nH).",
 ";Current sensing v1.4: 0.5 mOhm shunt in series with L4 (switch-node side) and 0.5 mOhm output shunt, both signals inverted, each + INA241A4 (ideal VCVS), 50 mV/A around REF 1.66 V, +-33 A, 1.1 MHz and 100R/1n -> one 245R/1n pole. The ideal VCVS has no PWM-step error: the real INA241 recovers from a 0-80 V switch-node edge within ~1 us (datasheet: check)."]
import main_runs, refresh_runs, switching_runs
MAIN,MEAS_MAIN=main_runs.SETUP,main_runs.MEAS
DIODE=[";BSC040 datasheet: Qrr 90 typ / 180 max nC, trr 54 / 108 ns, VSD 0.86 V (50 A). ISC030: Qrr 56 / 84 nC, trr 46.5 / 70 ns at 25 A; VSD 0.82 V at 50 A. All 50 V, 100 A/us",
 "!.step param fet list 1 2",
 "!.param f=200k Vdrv=12 dt=80n Ron=1 Lhot=4n Rloop=1m TtA=12n Rsrc=1.3 Rsnk=0.85 Vin=80 Vo=48 Io=20 IL0=20 Iin0=12.6 RA=1 RB=1 tB=1 wB=480n",
 "!.param dA=0.6 tA={dA*Tp} wA={(1-dA)*Tp}",   # converter only has to run, it is not measured here
 "!.tran 0 2.2u 0 0.2n uic",
 "!.save Id(QT) V(SWT) V(BT)"]
M_DIODE=["!.meas TRAN "+m for m in ["VSD AVG V(SWT,BT) FROM 0.8u TO 0.98u","t0 WHEN Id(QT)=0 TD=1u RISE=1","Irrm MAX Id(QT) FROM 1.2u TO 2.2u",
 "t25 WHEN Id(QT)=0.25*Irrm TD=1u FALL=1","trr PARAM t25-t0","Qrr INTEG Id(QT) FROM t0 TO t25"]]
HEAD_D=[";=== ANALYSIS 4: body-diode recovery against the datasheet (inactive; batch: python gen_power_stage.py build/diode.asc diode) ==="]
off=lambda L,on: L if on else [";"+x[1:] if x.startswith("!") else x for x in L]
M_MAIN=MEAS_MAIN
HEAD_MAIN=[";=== ANALYSIS 1: main operating points (active). To run analysis 2 instead, right-click each '!' line of this block -> Comment, and each line of analysis 2 -> SPICE directive. ==="]
HEAD_SW=[";=== ANALYSIS 3: switching-loss sweep, leg A buck (inactive; batch: python gen_power_stage.py build/switching.asc switching, then python switching_runs.py) ==="]
HEAD_REF=[";=== ANALYSIS 2: bootstrap refresh timing sweep (inactive; batch: python gen_power_stage.py build/refresh.asc refresh, then python analyse_refresh.py) ==="]
def text(x,y,lines,width=170):
    """One TEXT per line; long comments wrap into further lines, long directives with SPICE '+' continuations."""
    for l in lines:
        parts=textwrap.wrap(l,width,break_long_words=False,break_on_hyphens=False) if l else []
        if l.startswith("!"): T.append(f"TEXT {x} {y} Left 2 "+"\\n+ ".join(parts))
        else: T.extend(f"TEXT {x} {y+32*k} Left 2 {'' if k==0 else ';'}{p}" for k,p in enumerate(parts))
        y+=32*max(1,len(parts))
    return y
y=text(0,1984,NOTES+COMMON+[""]+HEAD_MAIN+off(MAIN,mode=="main")+[""]+HEAD_REF+off(refresh_runs.SETUP,mode=="refresh")+[""]+HEAD_SW+off(switching_runs.SETUP,mode=="switching")+[""]+HEAD_D+off(DIODE,mode=="diode"))
y2=text(2400,1984,[";measurements, analysis 1"]+off(M_MAIN,mode=="main")+["",";measurements, analysis 2"]+off(refresh_runs.MEAS,mode=="refresh")+["",";measurements, analysis 3"]+off(switching_runs.MEAS,mode=="switching")+["",";measurements, analysis 4"]+off(M_DIODE,mode=="diode"))
with open(sys.argv[1],"w",encoding="ascii",newline="\r\n") as f:
    f.write(f"Version 4.1\nSHEET 1 3344 {max(y,y2)+64}\n"+"\n".join(W+F+S+T+R)+"\n")
