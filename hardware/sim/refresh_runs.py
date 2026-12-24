# Run table for analysis 2 (bootstrap refresh sweep) of power_stage.asc.
# The fixed leg refreshes its bootstrap only every R=16 periods (one 16-step DMA dither table), so the extra
# loss of one refresh shows against its 15 plain neighbours; analyse_refresh.py does that from the .raw.
Tp, R = 5e-6, 16   # v1.4: 200 kHz
def buck(dt, w, phase, Vo=48, Vin=80, Io=20):   # Vin -> Vo, 20 A, leg A switches, leg B fixed high with a notch every R periods
    bfrac = 1 - (w - dt) / (R * Tp)                       # share of time VS_B sits at Vout (Q3 off)
    vsa = (Vo + 0.1) * bfrac + Io * 0.0135                       # needed VS_A average: VS_B + I*R(L4, 2x Rds, shunts)
    dA = (vsa + Vin * dt / Tp + 0.7 * (1 + dt / Tp)) / (Vin + 0.7)  # Q1 conducts dA*Tp-dt, Q2 body diode during dt
    tB = (Tp - w) if phase == "end" else (dA * Tp - w - 200e-9)
    return dict(dt=dt, Vin=Vin, Vo=Vo, Io=Io, IL0=Io + 0.1, Iin0=Io * Vo / Vin * 1.03, tA=dA * Tp, wA=(1 - dA) * Tp, RA=1, tB=tB, wB=w, RB=R)
def boost(dt, w, bmode, Vin=24, Vo=48, Io=10, IL=20.7):  # 10 A out at Vo = 2 Vin, leg B switches, leg A fixed high with a notch every R periods
    vsa = (Vin - 0.32) * (1 - (w + dt) / (R * Tp)) - IL * 0.0135
    dB = vsa / (Vo + 0.06) - dt / Tp                            # VS_B high while Q3 off (Q4 or its diode)
    tB, wB = (dB * Tp, (1 - dB) * Tp) if bmode == 1 else (0.0, (1 - dB) * Tp)
    return dict(dt=dt, Vin=Vin, Vo=Vo, Io=Io, IL0=IL, Iin0=IL - 0.2, tA=Tp - w, wA=w, RA=R, tB=tB, wB=wB, RB=1)
RUNS = [  # (label, params)
 ("buck, notch 600 ns at period end (IL near minimum)", buck(80e-9, 600e-9, "end")),
 ("buck, notch 180 ns at period end", buck(80e-9, 180e-9, "end")),
 ("buck, notch 600 ns inside Q1 on-time (IL near maximum)", buck(80e-9, 600e-9, "mid")),
 ("buck, notch 600 ns at period end, dead time 333 ns", buck(333e-9, 600e-9, "end")),
 ("boost, notch 600 ns at period end, leg B PWM mode 1 (Q1 back on at IL maximum)", boost(80e-9, 600e-9, 1)),
 ("boost, notch 600 ns at period end, leg B PWM mode 2 (Q1 back on at IL minimum)", boost(80e-9, 600e-9, 2)),
 ("boost, notch 100 ns (low side dropped), leg B PWM mode 2", boost(80e-9, 100e-9, 2)),
]
KEYS = ["dt", "Vin", "Vo", "Io", "IL0", "Iin0", "tA", "wA", "RA", "tB", "wB", "RB"]
def tab(k): return f"{k}=table(run," + ",".join(f"{i+1},{p[k]:.6g}" for i, (_, p) in enumerate(RUNS)) + ")"
SETUP = [f";run {i+1}: {l}" for i, (l, _) in enumerate(RUNS)] + [
 ";fixed leg refreshes every 16th period only; loss per refresh = that period minus its plain neighbours (analyse_refresh.py)",
 "!.param fet=1 f=200k Vdrv=12 Ron=10 Rsrc=1.3 Rsnk=0.85 Lhot=5n Rloop=1m TtA=8.5n",
 f"!.step param run 1 {len(RUNS)} 1"] + [
 "!.param " + " ".join(tab(k) for k in KEYS[i:i + 4]) for i in range(0, len(KEYS), 4)] + [
 "!.tran 0 640u 0 2n uic",   # 128 periods
 "!.options plotwinsize=0",
 "!.save V(IN_CAP) I(Lloop_A) V(OUT_CAP) I(Lloop_B) I(V12) I(L4) V(VB_A) V(VS_A) V(VB_B) V(VS_B) V(DRN_A) V(DRN_B) V(VOUT_PLUG) Id(Q1) Id(Q2) Id(Q3) Id(Q4)"]
MEAS = ["!.meas TRAN " + m for m in [
 "Vout_avg AVG V(VOUT_PLUG) FROM 160u", "IL_avg AVG I(L4) FROM 160u",
 "VBS_A_min MIN V(VB_A,VS_A) FROM 160u", "VBS_B_min MIN V(VB_B,VS_B) FROM 160u",
 "VdsQ1_max MAX V(DRN_A,VS_A) FROM 160u", "VdsQ4_max MAX V(DRN_B,VS_B) FROM 160u"]]
