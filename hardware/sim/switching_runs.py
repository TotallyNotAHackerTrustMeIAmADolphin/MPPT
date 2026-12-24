# Run table for analysis 3 (switching-loss sweep) of power_stage.asc, and the table printer for its logs.
# Buck 80 -> 48 V 20 A: leg A switches, leg B held on (no notch in the run, so leg B adds conduction loss only).
# Levers: FET (fet 1 BSC040N10NS5, 2 ISC030N10NM6), frequency (L4 = the 15 uH HCZH at every f), gate supply Vdrv, dead time dt,
# turn-on resistor Ron, snubber Csn; assumptions: hot loop Lhot and Rloop, charge storage time TtA of the BSC040 body diode. Driver = UCC27282 (1.3 R source, 0.85 R sink).
# Pin-Pout is not usable here: the output caps (Rload*C ~ 8 ms) are still settling after 1 ms, so the FET losses are measured directly.
# Batch: python run_all.py switching; python switching_runs.py
BASE = dict(fet=1, f=200e3, Vdrv=12, dt=80e-9, Ron=2.2, Lhot=4e-9, Rloop=1e-3, TtA=12e-9, Csn=1e-12)   # the board before 2026-12-22 (2.2 R); 1 mR = LTspice's own default, 1 pF = no snubber
RUNS = [{**BASE, **d} for d in [
 {}, dict(f=125e3), dict(f=150e3), dict(dt=333e-9), dict(f=125e3, dt=333e-9), dict(f=150e3, dt=333e-9), dict(Vdrv=10),
 dict(Ron=1), dict(Ron=4.7), dict(Ron=10), dict(Ron=22),                                  # turn-on speed
 dict(fet=2), dict(fet=2, Ron=10),                                                        # ISC030N10NM6
 dict(Lhot=2e-9), dict(Lhot=8e-9), dict(Rloop=10e-3), dict(Rloop=30e-3), dict(Rloop=.1),  # what is assumed about the hot loop
 dict(TtA=4.5e-9), dict(TtA=4.5e-9, Ron=10), dict(TtA=4.5e-9, Rloop=30e-3),               # stored charge 90 nC at 20 A instead of 240 nC
 dict(Csn=4.7e-9), dict(Csn=4.7e-9, Ron=10), dict(Ron=10, f=125e3)]]                      # RC snubber on the empty pads R223 (1 R) and C258
KEYS = list(BASE)
def tab(k): return f"{k}=table(run," + ",".join(f"{i+1},{p[k]:.6g}" for i, p in enumerate(RUNS)) + ")"
SETUP = [";runs: see RUNS in switching_runs.py; run 1 is the board before 2026-12-22, every other run changes one or two values",
 f"!.step param run 1 {len(RUNS)} 1",
 "!.param " + " ".join(tab(k) for k in KEYS),
 "!.param Rsrc=1.3 Rsnk=0.85 Vin=80 Vo=48 Io=20 IL0=20 Iin0=12.6 RA=1 RB=1 tB=1 wB=480n",
 # Q1 conducts dA*Tp-dt; Q2's body diode carries IL through both dead times (same duty formula as refresh_runs.buck)
 "!.param dA={(48.38+80*dt/Tp+0.7*(1+dt/Tp))/80.7} tA={dA*Tp} wA={(1-dA)*Tp}",
 "!.tran 0 1m {1m-10*Tp} 2n uic",   # last 10 periods saved and measured
 "!.save V(DRN_A) V(VS_A) Id(Q1) Id(Q2) V(VOUT_PLUG) I(L4) V(+12V) I(V12) V(VB_A) V(SN) I(Rsn)"]
MEAS = ["!.meas TRAN " + m for m in [
 "P_Q1 AVG V(DRN_A,VS_A)*Id(Q1)", "P_Q2 AVG V(VS_A)*Id(Q2)", "P_drv AVG -V(+12V)*I(V12)",
 "Vout_avg AVG V(VOUT_PLUG)", "IL_avg AVG I(L4)", "VdsQ1_max MAX V(DRN_A,VS_A)", "VdsQ2_max MAX V(VS_A)", "VBS_A_min MIN V(VB_A,VS_A)",
 "P_sn AVG V(VS_A,SN)*I(Rsn)", "Iq1_max MAX Id(Q1)", "above AVG if(V(VS_A)>100,1/f,0)"]]

if __name__ == "__main__":
    import run_all
    m = run_all.meas("switching")
    print("| run | change against run 1 | P_Q1 W | P_Q2 W | snubber W | leg A W | driver W | IL A | Q1 peak A | VS_A max V | ns above 100 V |\n" + "|---" * 11 + "|")
    for i, (p, g) in enumerate(zip(RUNS, m), 1):
        d = ", ".join(f"{k} {p[k]:.3g}" for k in KEYS if p[k] != BASE[k]) or "none"
        print(f"| {i} | {d} | {g['p_q1']:.2f} | {g['p_q2']:.2f} | {g['p_sn']:.2f} | {g['p_q1'] + g['p_q2'] + g['p_sn']:.2f} | {g['p_drv']:.2f} | {g['il_avg']:.1f} | {g['iq1_max']:.0f} | {g['vdsq2_max']:.0f} | {g['above'] * 1e9:.0f} |")
