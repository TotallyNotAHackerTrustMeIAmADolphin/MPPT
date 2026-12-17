# Run table for analysis 3 (switching-loss sweep) of power_stage.asc, and the table printer for its batch log.
# Buck 80 -> 48 V 20 A: leg A switches, leg B held on (no notch in the run, so leg B adds conduction loss only).
# Levers: FET (fet 1 BSC040N10NS5, 2 ISC030N10NM6), frequency (L4 = the 15 uH HCZH at every f),
# gate supply Vdrv, dead time dt, turn-on resistor Ron. Driver = UCC27282 (1.3 R source, 0.85 R sink).
# Pin-Pout is not usable here: the output caps (Rload*C ~ 8 ms) are still settling after 1 ms, so the FET losses are measured directly.
# Batch: python gen_power_stage.py build/switching.asc switching; LTspice.exe -b build/switching.asc; python switching_runs.py
import itertools, re
RUNS = [dict(fet=q, f=f, Vdrv=v, dt=d, Ron=2.2, Lhot=4e-9) for q, f, v, d in itertools.product((1, 2), (125e3, 150e3, 200e3), (10, 12), (333e-9, 80e-9))]
RUNS += [dict(fet=1, f=200e3, Vdrv=12, dt=80e-9, Ron=r, Lhot=4e-9) for r in (0.01, 4.7)]   # turn-on speed at the hardest point
RUNS += [dict(fet=q, f=f, Vdrv=12, dt=80e-9, Ron=1, Lhot=4e-9) for q in (1, 2) for f in (125e3, 150e3, 200e3)]   # proposed v1.4 setting
RUNS += [dict(fet=1, f=200e3, Vdrv=12, dt=80e-9, Ron=1, Lhot=l) for l in (0.5e-9, 1e-9, 2e-9)]   # hot-loop inductance (run 29 = 4 nH)
RUNS += [dict(fet=q, f=200e3, Vdrv=12, dt=80e-9, Ron=0.5, Lhot=4e-9) for q in (1, 2)]   # runs 36-37: Ron 0.5 R
KEYS = ["fet", "f", "Vdrv", "dt", "Ron", "Lhot"]
def tab(k): return f"{k}=table(run," + ",".join(f"{i+1},{p[k]:.6g}" for i, p in enumerate(RUNS)) + ")"
SETUP = [";runs: FET x 125/150/200 kHz x Vdrv 10/12 V x dead time 333/80 ns at Ron 2.2 R; then Ron 0 and 4.7 R at BSC040, 200 kHz, 12 V, 80 ns; then the proposed 12 V, 80 ns, Ron 1 R for both FETs and all frequencies; then hot loop 0.5/1/2 nH at BSC040, 200 kHz, 12 V, 80 ns, 1 R; then Ron 0.5 R for both FETs at 200 kHz",
 f"!.step param run 1 {len(RUNS)} 1",
 "!.param " + " ".join(tab(k) for k in KEYS),
 "!.param Rsrc=1.3 Rsnk=0.85 Vin=80 Vo=48 Io=20 IL0=20 Iin0=12.6 RA=1 RB=1 tB=1 wB=480n",
 # Q1 conducts dA*Tp-dt; Q2's body diode carries IL through both dead times (same duty formula as refresh_runs.buck)
 "!.param dA={(48.38+80*dt/Tp+0.7*(1+dt/Tp))/80.7} tA={dA*Tp} wA={(1-dA)*Tp}",
 "!.tran 0 1m {1m-10*Tp} 2n uic",   # last 10 periods saved and measured
 "!.save V(DRN_A) V(VS_A) Id(Q1) Id(Q2) V(VOUT_PLUG) I(L4) V(+10V) I(V10) V(VB_A)"]
MEAS = ["!.meas TRAN " + m for m in [
 "P_Q1 AVG V(DRN_A,VS_A)*Id(Q1)", "P_Q2 AVG V(VS_A)*Id(Q2)", "P_drv AVG -V(+10V)*I(V10)",
 "Vout_avg AVG V(VOUT_PLUG)", "IL_avg AVG I(L4)", "VdsQ1_max MAX V(DRN_A,VS_A)", "VdsQ2_max MAX V(VS_A)", "VBS_A_min MIN V(VB_A,VS_A)"]]

def meas(log):
    """{name: [value per step]} from an LTspice .log"""
    out = {}
    for name, body in re.findall(r"Measurement: (\w+)\n(.*?)(?=\n\s*\n|\Z)", log, re.S):
        out[name.lower()] = [float(l.split()[1].split("=")[-1]) for l in body.splitlines()[1:] if l.strip()[:1].isdigit()]
    return out

if __name__ == "__main__":
    m = meas(open("build/switching.log", encoding="latin-1").read())
    assert all(len(v) == len(RUNS) for v in m.values()), {k: len(v) for k, v in m.items()}   # every step finished
    print("run | FET | f kHz | Vdrv | dt ns | Ron | Lhot nH | P_Q1 W | P_Q2 W | leg A W | driver W | Vout | IL | Q1 VDS pk | Q2 VDS pk | VBS_A min")
    for i, p in enumerate(RUNS):
        g = {k: v[i] for k, v in m.items()}
        print(f"{i+1} | {('BSC040', 'ISC030')[p['fet']-1]} | {p['f']/1e3:.0f} | {p['Vdrv']} | {p['dt']*1e9:.0f} | {p['Ron']:g} | {p['Lhot']*1e9:g} | {g['p_q1']:.2f} | {g['p_q2']:.2f} | "
              f"{g['p_q1']+g['p_q2']:.2f} | {g['p_drv']:.2f} | {g['vout_avg']:.1f} | {g['il_avg']:.1f} | "
              f"{g['vdsq1_max']:.0f} | {g['vdsq2_max']:.0f} | {g['vbs_a_min']:.2f}")
