# Run table for analysis 1 (main operating points) of power_stage.asc: the board as designed (200 kHz, 80 ns dead time, 12 V gate
# supply, 10 R gate resistors, the standing leg refreshed once every 16 periods).
from refresh_runs import buck, boost
RUNS = [  # (label, params)
 ("buck 80 -> 48 V, 20 A", buck(80e-9, 200e-9, "end")),
 ("boost 24 -> 48 V, 10 A", boost(80e-9, 100e-9, 2)),
 ("buck 80 -> 13 V, 20 A", buck(80e-9, 200e-9, "end", Vo=13)),
 ("boost 40 -> 80 V, 10 A", boost(80e-9, 100e-9, 2, Vin=40, Vo=80)),
]
KEYS = ["dt", "Vin", "Vo", "Io", "IL0", "Iin0", "tA", "wA", "RA", "tB", "wB", "RB"]
def tab(k): return f"{k}=table(run," + ",".join(f"{i+1},{p[k]:.6g}" for i, (_, p) in enumerate(RUNS)) + ")"
SETUP = [f";run {i+1}: {l}" for i, (l, _) in enumerate(RUNS)] + [
 "!.param fet=1 f=200k Vdrv=12 Ron=10 Rsrc=1.3 Rsnk=0.85 Lhot=5n Rloop=1m TtA=8.5n",
 f"!.step param run 1 {len(RUNS)} 1"] + [
 "!.param " + " ".join(tab(k) for k in KEYS[i:i + 4]) for i in range(0, len(KEYS), 4)] + [
 "!.tran 0 4m 3.84m 2n uic",   # last 32 periods = 2 refresh cycles
 "!.options plotwinsize=0",
 "!.save V(IN_CAP) V(OUT_CAP) V(DRN_A) V(DRN_B) V(VS_A) V(VS_B) V(G1) V(G2) V(G3) V(G4) V(VB_A) V(VB_B) V(+12V) V(VIN_PLUG) V(VOUT_PLUG) V(ISENSE_L) V(ISENSE_OUT) "
 "Id(Q1) Id(Q2) Id(Q3) Id(Q4) I(L4) I(V12) I(Lcable_in) I(Lcable_out) I(C_in_bulk) I(C_in_poly) I(C_in_cer) I(C_out_bulk) I(C_out_poly) I(C_out_cer)"]
MEAS = ["!.meas TRAN " + m for m in [
 "P_Q1 AVG V(DRN_A,VS_A)*Id(Q1)", "P_Q2 AVG V(VS_A)*Id(Q2)", "P_Q4 AVG V(DRN_B,VS_B)*Id(Q4)", "P_Q3 AVG V(VS_B)*Id(Q3)", "P_drv AVG -V(+12V)*I(V12)",
 "IL_avg AVG I(L4)", "IL_rms RMS I(L4)", "IL_pp PP I(L4)", "Iin_rms RMS I(Lcable_in)", "Iout_rms RMS I(Lcable_out)",
 "Icin_bulk_rms RMS I(C_in_bulk)", "Icin_poly_rms RMS I(C_in_poly)", "Icin_cer_rms RMS I(C_in_cer)",
 "Icout_bulk_rms RMS I(C_out_bulk)", "Icout_poly_rms RMS I(C_out_poly)", "Icout_cer_rms RMS I(C_out_cer)",
 "Vin_avg AVG V(VIN_PLUG)", "Vout_avg AVG V(VOUT_PLUG)", "Vin_pp PP V(IN_CAP)", "Vout_pp PP V(OUT_CAP)", "Pout AVG V(VOUT_PLUG)*I(Lcable_out)",
 "VdsQ1_max MAX V(DRN_A,VS_A)", "VdsQ2_max MAX V(VS_A)", "VdsQ4_max MAX V(DRN_B,VS_B)", "VdsQ3_max MAX V(VS_B)",
 "VBS_A_min MIN V(VB_A,VS_A)", "VBS_B_min MIN V(VB_B,VS_B)",
 "Isense_L_avg AVG V(ISENSE_L)", "Isense_L_pp PP V(ISENSE_L)", "Isense_out_avg AVG V(ISENSE_OUT)", "Isense_out_pp PP V(ISENSE_OUT)"]]
