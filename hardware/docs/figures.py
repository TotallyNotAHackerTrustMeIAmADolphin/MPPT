"""Numbers and figures of HARDWARE_v1.4.typ: formulas (calc) and LTspice results (sim). Prints every number, writes img/*.svg.
First run ../sim/run_all.py, then from hardware/docs: python figures.py"""
import logging, os, sys
import numpy as np, matplotlib
matplotlib.use("svg"); import matplotlib.pyplot as plt
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(os.path.join(HERE, "..", "sim")); sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
IMG = os.path.join(HERE, "img"); os.makedirs(IMG, exist_ok=True)
C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]; INK, GREY = "#191919", "#666666"
plt.rcParams.update({"font.family": "Libertinus Serif", "font.size": 10, "axes.edgecolor": GREY, "axes.labelcolor": INK, "xtick.color": GREY, "ytick.color": GREY,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#e5e5e5", "grid.linewidth": .6, "axes.axisbelow": True,
    "lines.linewidth": 1.8, "legend.frameon": False, "svg.hashsalt": "openMPPT", "svg.fonttype": "none"})   # text stays text: Typst sets it in the font of the document
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
def save(fig, name, top=1): fig.tight_layout(rect=(0, 0, 1, top)); fig.savefig(f"{IMG}/{name}.svg", metadata={"Date": None}); plt.close(fig)
def say(k, v): print(f"  {k:46s} {v}")

# ---------------------------------------------------------------- board values (netlist, datasheets)
F, L, VDRV, DT = 200e3, 15e-6, 12, 80e-9
CE, RE, LE, CP, RP, LP, CC, RC, LC = 330e-6, 47e-3, 15e-9, 100e-6, 35e-3, 8e-9, 5.3e-6, .75e-3, .125e-9   # ESL and effective ceramics are assumed
RON, QG, QSW, QOSS, QRR, VPL, VSD = 4.0e-3, 58e-9, 19e-9, 75e-9, 90e-9, 4.6, .86     # BSC040N10NS5
RG, RGI, RSRC, RSNK, VF = 10, 1.3, 1.3, .85, .4                                     # gate path
RSH, DCR = .5e-3, 2.55e-3

def ripple(vin, vo): return np.where(vo < vin, vo * (1 - vo / vin), vin * (1 - vin / np.maximum(vo, vin))) / (L * F)
def par(*z): return 1 / sum(1 / x for x in z)
def bank(f):
    w = 2j * np.pi * f
    return (RE + w * LE + 1 / (w * CE)) / 4, (RP + w * LP + 1 / (w * CP)) / 4, RC + w * LC + 1 / (w * CC)

print("== inductor")
for a, b in ((80, 48), (80, 40), (80, 13), (24, 48), (40, 80)): say(f"ripple {a} -> {b} V", f"{float(ripple(a, b)):.2f} A")
say("L at 20 / 23.2 / 27 / 30 A", [round(15 / np.cosh(i / 50) ** 2, 1) for i in (20, 23.2, 27, 30)])
say("energy at 27 A", f"{.5 * L * 27**2 * 1e3:.2f} mJ")

print("== MOSFET hand calculation, buck 80 -> 48 V, 20 A, leg A")
D, I, V = .6, 20, 80; dI = float(ripple(80, 48)); irms2 = I * I + dI * dI / 12
ton = QSW / ((VDRV - VPL) / (RSRC + RG + RGI)); tof = QSW / ((VPL - VF) / (RSNK + RGI))
P = {"cond hi": D * irms2 * RON, "cond lo": (1 - D) * irms2 * RON, "turn-on": .5 * V * (I - dI / 2) * ton * F, "turn-off": .5 * V * (I + dI / 2) * tof * F,
     "Qoss": QOSS * V * F, "Qrr": QRR * V * F, "dead time": 2 * VSD * I * DT * F}
say("t_on, t_off", f"{ton*1e9:.1f} ns, {tof*1e9:.1f} ns; gate {(VDRV-VPL)/(RSRC+RG+RGI):.2f} A, {(VPL-VF)/(RSNK+RGI):.2f} A")
for k, v in P.items(): say(k, f"{v:.2f} W")
say("sum leg A", f"{sum(P.values()):.2f} W;  of that in Q201 {sum(P[k] for k in ('cond hi','turn-on','turn-off','Qoss','Qrr')):.2f} W"); HAND = P
t22 = QSW / ((VDRV - VPL) / (RSRC + 2.2 + RGI)); say("turn-on with 2.2 Ohm", f"{t22*1e9:.0f} ns, {.5*V*(I-dI/2)*t22*F:.2f} W")
say("gate power per leg, 2 Qg Vdrv f", f"{2*QG*VDRV*F:.2f} W")

print("== capacitors")
for n, il, d, di in (("buck input 80->48, 20 A", 20, .6, dI), ("boost output 24->48, 10 A", 20, .5, float(ripple(24, 48))), ("boost output 40->80, 10 A", 20, .5, float(ripple(40, 80)))):
    say(n, f"I_rms = {np.sqrt(d*((1-d)*il**2 + di**2/12)):.2f} A")
ze, zp, zc = bank(F); z = par(ze, zp, zc)
say("|Z| at 200 kHz: electrolytic/polymer/ceramic/all", f"{abs(ze)*1e3:.1f} / {abs(zp)*1e3:.1f} / {abs(zc)*1e3:.1f} / {abs(z)*1e3:.1f} mOhm")
say("share of 200 kHz current", [round(abs(z / x), 2) for x in (ze, zp, zc)])
say("bank energy at 80 V", f"{.5*1.72e-3*80**2:.1f} J"); lc = 1e-6; r = 10e-3 + par(RE / 4, RP / 4); z0 = np.sqrt(lc / 1.72e-3); a = r / 2 / lc; w = np.sqrt(1 / lc / 1.72e-3 - a * a)
tt = np.linspace(0, 3e-4, 20000); say("hot plug 48 V through 1 uH, 10 mOhm + ESR", f"R {r*1e3:.1f} mOhm, Z0 {z0*1e3:.1f} mOhm, peak {np.max(48/(w*lc)*np.exp(-a*tt)*np.sin(w*tt)):.0f} A")

print("== bootstrap");  say("droop per 16 periods at 0.4 mA + 12 V/100k", f"{(.4e-3+12/100e3)*80e-6/1e-6*1e3:.0f} mV"); say("dip per turn-on Qg/C", f"{QG/1e-6*1e3:.0f} mV")

print("== control and protection")
CB = 1.72e-3; esr = par(RE / 4, RP / 4)
say("f0 buck / boost D=.5", f"{1/(2*np.pi*np.sqrt(L*CB)):.0f} / {.5/(2*np.pi*np.sqrt(L*CB)):.0f} Hz"); say("ESR zero", f"{1/(2*np.pi*esr*CB)/1e3:.1f} kHz, ESR {esr*1e3:.2f} mOhm")
for vi, vo, io in ((24, 48, 10), (40, 80, 10)): say(f"RHP zero {vi}->{vo} V {io} A", f"{vo/io*(vi/vo)**2/(2*np.pi*L)/1e3:.1f} kHz")
say("load dump 20 A", f"{20/CB/1e3:.1f} V/ms, in 46 us {20/CB*46e-6:.2f} V"); say("shorted: di/dt at 80 V", f"{80/L/1e6:.1f} A/us")
say("comparator voltages +27 / -27 A", f"{1.66-27*.05:.2f} / {1.66+27*.05:.2f} V, DAC codes {round((1.66-27*.05)/3.32*4095)} / {round((1.66+27*.05)/3.32*4095)}")
say("OVP 85 / 88 V at pin", [round(v * 4.7 / 204.7, 3) for v in (85, 88)])
say("offset error 10 uV", f"{10e-6/RSH*1e3:.0f} mA")

print("== temperature rise, IPC-2221 outer, I = 0.048 dT^0.44 A^0.725")
def rise(w_mm, i): return (i / (.048 * (w_mm * .035 * 1550.0031) ** .725)) ** (1 / .44)
PATHS = dict(VIN_PORT=10, VIN=11.25, VS_A=9, VS_L=15.5, VS_B=11.5, OUT_CAP=8.25, VOUT=15.25, VOUT_PORT=10.25, GND_in=16.75, GND_out=10.25, GND_thru=11.75)
say("rise at 20 A", {k: round(rise(w_, 20)) for k, w_ in PATHS.items()})
say("20 A at 30 K needs", f"{(20/(.048*30**.44))**(1/.725)/1550.0031/.035:.1f} mm"); say("OUT_CAP, VS_A current for 30 K", [round(.048 * 30**.44 * (PATHS[k] * .035 * 1550.0031) ** .725, 1) for k in ("OUT_CAP", "VS_A")])

print("== 12 V supply"); fsw = 303e3
def fbr(v): return (v - 12.11) * (40e-6 / v) / (220e3 * 3.3e-9)
say("FB ripple 15 / 15.5 / 40 / 80 V", [f"{fbr(v)*1e3:.1f} mV" for v in (15, 15.5, 40, 80)])

# ---------------------------------------------------------------- figures from formulas
vin = np.linspace(12.5, 80, 400); fig, ax = plt.subplots(figsize=(6.6, 2.7))
for vo, c in zip((13, 24, 48, 80), C): ax.plot(vin, ripple(vin, vo), color=c, label=f"{vo} V output")
ax.axhline(L and 80 / 4 / (L * F), color=GREY, lw=.8, ls=(0, (4, 3))); ax.text(13, 80 / 4 / (L * F) + .12, "largest possible, 6.7 A", color=GREY, fontsize=9)
ax.set(xlabel="input voltage (V)", ylabel="ripple, peak to peak (A)", ylim=(0, 7.6), xlim=(12, 80)); ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(.5, 1.18), handlelength=1.4); save(fig, "ripple")

i = np.linspace(0, 45, 200); fig, ax = plt.subplots(figsize=(6.6, 2.6)); ax.plot(i, 15 / np.cosh(i / 50) ** 2, color=C[0]); ax.axvspan(16.8, 23.2, color="#e5e5e5", lw=0)
ax.text(20, 1, "20 A\nwith ripple", ha="center", color=GREY, fontsize=9); ax.axvline(27, color=GREY, lw=.8, ls=(0, (4, 3))); ax.text(27.4, 1, "trip, 27 A", color=GREY, fontsize=9)
ax.plot([0, 30], [15, 10.5], "o", color=C[1], ms=7, mec="white"); ax.annotate("datasheet: −30 % at 30 A", (30, 10.5), xytext=(8, 5), textcoords="offset points", color=INK, fontsize=9)
ax.set(xlabel="inductor current (A)", ylabel="inductance (µH)", ylim=(0, 16), xlim=(0, 45)); save(fig, "saturation")

f = np.logspace(3, 7.3, 600); fig, ax = plt.subplots(figsize=(6.6, 3)); a_, b_, c_ = bank(f)
for y, c, n in ((a_, C[0], "4 electrolytic"), (b_, C[1], "4 polymer"), (c_, C[2], "ceramics, 5.3 µF")): ax.loglog(f / 1e3, abs(y) * 1e3, color=c, label=n, lw=1.4)
ax.loglog(f / 1e3, abs(par(a_, b_, c_)) * 1e3, color=INK, lw=2.2, label="whole bank"); ax.axvline(200, color=GREY, lw=.8, ls=(0, (4, 3))); ax.text(210, 450, "200 kHz", color=GREY, fontsize=9)
ax.set(xlabel="frequency (kHz)", ylabel="impedance (mΩ)", ylim=(.5, 1000), xlim=(1, 2e4)); ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(.5, 1.18), handlelength=1.4, columnspacing=1.2); save(fig, "bank_impedance")

T = np.linspace(-20, 125, 300); rt = 10e3 * np.exp(3380 * (1 / (T + 273.15) - 1 / 298.15)); fig, ax = plt.subplots(figsize=(6.6, 2.4)); ax.plot(T, 3.32 * rt / (rt + 10e3), color=C[0])
print("== NTC")
for t_ in (25, 60, 85, 100):
    r_ = 10e3 * np.exp(3380 * (1 / (t_ + 273.15) - 1 / 298.15)); u = 3.32 * r_ / (r_ + 10e3); say(f"{t_} C", f"{r_/1e3:.2f} kOhm, {u:.2f} V"); ax.plot(t_, u, "o", color=C[1], ms=6, mec="white"); ax.annotate(f"{u:.2f} V", (t_, u), xytext=(6, 4), textcoords="offset points", fontsize=9)
ax.set(xlabel="temperature of TH201 or TH202 (°C)", ylabel="voltage at the pin (V)", ylim=(0, 3.4), xlim=(-20, 125)); save(fig, "ntc")

v = np.linspace(12.5, 80, 300); fig, ax = plt.subplots(figsize=(6.6, 2.4)); ax.plot(v, fbr(v) * 1e3, color=C[0]); ax.axhline(12, color=GREY, lw=.8, ls=(0, (4, 3))); ax.text(80, 13, "TI minimum, 12 mV", ha="right", color=GREY, fontsize=9); ax.axhline(20, color=GREY, lw=.8, ls=(0, (4, 3))); ax.text(80, 21, "TI typical, 20 mV", ha="right", color=GREY, fontsize=9)
ax.set(xlabel="input voltage (V)", ylabel="ripple at FB (mV)", ylim=(0, 50), xlim=(12, 80)); save(fig, "fb_ripple")

ii = np.linspace(0, 25, 200); fig, ax = plt.subplots(figsize=(6.6, 2.7)); ax.set(ylim=(0, 70), xlim=(0, 25))
for (k, n), c in zip((("OUT_CAP", "OUT_CAP, 8.25 mm"), ("VS_A", "VS_A, 9 mm"), ("GND_out", "GND, 10.25 mm"), ("VS_L", "VS_L, 15.5 mm")), C): ax.plot(ii, rise(PATHS[k], ii), color=c, label=n)
ax.axhline(30, color=GREY, lw=.8, ls=(0, (4, 3))); ax.text(.3, 31.5, "limit, 30 K", color=GREY, fontsize=9); ax.axvline(20, color=GREY, lw=.8, ls=(0, (4, 3)))
ax.set(xlabel="current (A)", ylabel="temperature rise (K)"); ax.legend(loc="upper left", bbox_to_anchor=(0, 1.04)); save(fig, "copper_rise")

# ---------------------------------------------------------------- simulation results (../sim/build)
import main_runs, switching_runs, refresh_runs, run_all
from analyse_refresh import read_raw, analyse
M = run_all.meas("main"); SHORT = ["buck 80 → 48 V, 20 A", "boost 24 → 48 V, 10 A", "buck 80 → 13 V, 20 A", "boost 40 → 80 V, 10 A"]
RAW = [read_raw(f"build/main_{k}.raw")[0] for k in range(1, 5)]; Tp = refresh_runs.Tp
low = lambda c: {k.lower(): v for k, v in c.items()}
RAW = [(t, low(c)) for t, c in RAW]
# copper of each path at 20 A (currentmap.py), mOhm: which current it carries depends on the mode
RCU = dict(VIN_PORT=.21, VIN=1.89, VS_A_hi=.52, VS_A_lo=.26, VS_L=.05, VS_B_hi=.42, VS_B_lo=.25, OUT_CAP=1.70, VOUT=.16, VOUT_PORT=.31, GND_in=1.51, GND_out=1.89, GND_thru=1.97)
RFUSE = 2e-3   # assumed, as in the simulation
LOSS = []
for (lab, p), m in zip(main_runs.RUNS, M):
    buck = p["Vin"] > p["Vo"]; il2, ii, io = m["il_rms"]**2, m["iin_rms"], m["iout_rms"]; d = ii / m["il_avg"] if buck else 1 - io / m["il_avg"]
    sw = m["p_q1"] + m["p_q2"] if buck else m["p_q3"] + m["p_q4"]; st = m["p_q3"] + m["p_q4"] if buck else m["p_q1"] + m["p_q2"]
    ind = il2 * 2.2e-3; sh = (il2 + io**2) * RSH; cap = sum(m[f"ic{s}_{k}_rms"]**2 * r for s in ("in", "out") for k, r in (("bulk", RE/4), ("poly", RP/4), ("cer", RC))); fuse = (ii**2 + io**2) * RFUSE
    # dc currents through the copper; the return current of input and output crosses the ground between the ports
    cu = 1e-3 * (ii**2 * (RCU["VIN_PORT"] + RCU["VIN"]) + il2 * RCU["VS_L"] + io**2 * (RCU["OUT_CAP"] + RCU["VOUT"] + RCU["VOUT_PORT"]) + min(ii, io)**2 * RCU["GND_thru"]
         + (il2 * (d * RCU["VS_A_hi"] + (1 - d) * RCU["VS_A_lo"] + RCU["VS_B_hi"]) + (1 - d) * il2 * RCU["GND_in"] if buck else il2 * ((1 - d) * RCU["VS_B_hi"] + d * RCU["VS_B_lo"] + RCU["VS_A_hi"]) + d * il2 * RCU["GND_out"]))
    LOSS.append([sw, st, m["p_drv"], ind + sh, cap, fuse + cu])
NAMES = ["switching leg", "standing leg", "gate drive", "inductor and shunts", "capacitors", "fuses and copper"]
print("== main runs")
for (lab, p), m, l, (t, c) in zip(main_runs.RUNS, M, LOSS, RAW):
    print(" ", lab); tot = sum(l)
    say("Vin / Vout / IL avg / pp", f"{m['vin_avg']:.1f} / {m['vout_avg']:.2f} V / {m['il_avg']:.2f} / {m['il_pp']:.2f} A"); say("Pout, loss, efficiency", f"{m['pout']:.0f} W, {tot:.1f} W, {100*m['pout']/(m['pout']+tot):.1f} %")
    say("loss parts", ", ".join(f"{n} {x:.2f}" for n, x in zip(NAMES, l))); say("FET loss Q201..Q204", [round(m[f"p_q{q}"], 2) for q in (1, 2, 4, 3)])
    say("cap rms per electrolytic/polymer, ceramics: in", [round(m["icin_bulk_rms"]/4, 2), round(m["icin_poly_rms"]/4, 2), round(m["icin_cer_rms"], 2)]); say("  out", [round(m["icout_bulk_rms"]/4, 2), round(m["icout_poly_rms"]/4, 2), round(m["icout_cer_rms"], 2)])
    say("bus ripple in/out pp, V", [round(m["vin_pp"], 2), round(m["vout_pp"], 2)]); say("VDS max Q201 Q202 Q203 Q204", [round(m[f"vdsq{q}_max"]) for q in (1, 2, 4, 3)]); say("VBS min A / B", [round(m["vbs_a_min"], 2), round(m["vbs_b_min"], 2)])
    say("sense L: V, pp mV; out: V, pp mV", [round(m["isense_l_avg"], 3), round(m["isense_l_pp"]*1e3), round(m["isense_out_avg"], 3), round(m["isense_out_pp"]*1e3)]); say("  current from sense L / true", f"{(1.66-m['isense_l_avg'])/.05:.2f} / {m['il_avg']:.2f}")
    half = (t[0] + t[-1]) / 2; k = t < half; av = lambda y, s: np.trapezoid(y[s], t[s]) / np.ptp(t[s]); say("drift between halves: IL, Vout", f"{av(c['i(l4)'], ~k)-av(c['i(l4)'], k):+.2f} A, {av(c['v(out_cap)'], ~k)-av(c['v(out_cap)'], k):+.3f} V")

fig, ax = plt.subplots(figsize=(6.6, 2.7)); left = np.zeros(4); y = np.arange(4)[::-1]
for j, (n, c) in enumerate(zip(NAMES, C)):
    v_ = np.array([l[j] for l in LOSS]); ax.barh(y, v_, .55, left=left, color=c, label=n, edgecolor="white", lw=1.2)
    left += v_
for yy, t_, m in zip(y, left, M): ax.text(t_ + .2, yy, f"{t_:.1f} W, {100*m['pout']/(m['pout']+t_):.1f} %", va="center", color=INK, fontsize=9)
ax.set(yticks=y, yticklabels=SHORT, xlabel="loss (W)", xlim=(0, left.max() * 1.25)); ax.grid(axis="y", visible=False); ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(.4, 1.0), handlelength=1, columnspacing=1.2); save(fig, "loss")

def waves(k, name, sw, lab, col):
    t, c = RAW[k]; t0 = t[-1] - 34 * Tp / 2; t0 = np.floor(t0 / Tp) * Tp; s = (t >= t0) & (t < t0 + 3 * Tp); x = (t[s] - t0) * 1e6
    fig, ax = plt.subplots(3, 1, figsize=(6.6, 4), sharex=True)
    ax[0].plot(x, c[sw][s], color=C[0], lw=1); ax[0].set_ylabel(f"{lab} (V)"); ax[1].plot(x, c["i(l4)"][s], color=C[1]); ax[1].set_ylabel("inductor\ncurrent (A)")
    ax[2].plot(x, c["v(isense_l)"][s], color=C[2]); ax[2].set_ylabel("I_L_SENSE (V)"); ax[2].set_xlabel("time (µs)"); ax[2].set_xlim(0, 15); fig.align_ylabels(); save(fig, name)
waves(0, "wave_buck", "v(vs_a)", "VS_A", 0); waves(1, "wave_boost", "v(vs_b)", "VS_B", 0)

# turn-on of Q201 (run 1): the recovery current of Q202 on top of the inductor current
t, c = RAW[0]; vs = c["v(vs_a)"]; up = np.where((vs[1:] > 40) & (vs[:-1] <= 40))[0]; j = up[len(up) // 2]; s = (t > t[j] - 60e-9) & (t < t[j] + 140e-9); x = (t[s] - t[j]) * 1e9
fig, ax = plt.subplots(2, 1, figsize=(6.6, 3.4), sharex=True); ax[0].plot(x, vs[s], color=C[0]); ax[0].axhline(100, color=GREY, lw=.8, ls=(0, (4, 3))); ax[0].text(-59, 106, "rating, 100 V", color=GREY, fontsize=9); ax[0].set_ylabel("VS_A (V)"); ax[0].set_ylim(-5, 120)
ax[1].plot(x, c["id(q1)"][s], color=C[1], label="Q201"); ax[1].plot(x, -c["id(q2)"][s], color=C[3], label="Q202, source to drain"); ax[1].set_ylabel("current (A)"); ax[1].set_xlabel("time from the edge (ns)"); ax[1].set_xlim(-60, 140); ax[1].legend(ncol=2, loc="lower center", bbox_to_anchor=(.5, .98)); fig.align_ylabels(); save(fig, "turn_on")
say("turn-on: Q201 peak, VS_A peak, ns above 100 V", f"{c['id(q1)'][s].max():.0f} A, {vs[s].max():.0f} V, {np.trapezoid((vs[s] > 100).astype(float), t[s])*1e9:.1f} ns")

# bootstrap of the standing leg over two refresh cycles
fig, ax = plt.subplots(figsize=(6.6, 2.3))
for k, leg, c_, n in ((0, "b", C[0], "buck, leg B stands"), (1, "a", C[1], "boost, leg A stands")):
    t, c = RAW[k]; vb = c[f"v(vb_{leg})"] - c[f"v(vs_{leg})"]; ax.plot((t - t[0]) * 1e6, vb, color=c_, lw=1.2, label=n); say(f"VBS {n}", f"{vb.min():.2f} .. {vb.max():.2f} V")
ax.set(xlabel="time (µs)", ylabel="bootstrap voltage (V)", xlim=(0, 160), ylim=(9.5, 11.5)); ax.legend(ncol=2, loc="lower center", bbox_to_anchor=(.5, 1.0)); save(fig, "bootstrap")

print("== refresh")
for k, (lab, p) in enumerate(refresh_runs.RUNS, 1):
    tt_, cc = read_raw(f"build/refresh_{k}.raw")[0]; r_ = analyse(tt_, cc, p); say(lab[:46], f"{r_['exc_uJ']:.1f} ± {r_['exc_sd']:.1f} uJ (n={r_['n']}), {r_['exc_uJ']*1e-6/(16*Tp):.2f} W, every period {r_['exc_uJ']*1e-6/Tp:.1f} W, VBS {r_['vbs_min']:.2f}..{r_['vbs_max']:.2f}")

print("== switching sweep, leg A (old model: 2.2 Ohm, 4 nH, 240 nC)"); S = run_all.meas("switching"); R = switching_runs.RUNS; BASE = switching_runs.BASE; legA = [m["p_q1"] + m["p_q2"] + m["p_sn"] for m in S]
for r_, m, l_ in zip(R, S, legA): print("  ", ", ".join(f"{k} {v:.3g}" for k, v in r_.items() if v != BASE[k]) or "start", f"| Q201 {m['p_q1']:.2f}  Q202 {m['p_q2']:.2f}  snubber {m['p_sn']:.2f}  leg {l_:.2f} W | IL {m['il_avg']:.1f} A, Q201 peak {m['iq1_max']:.0f} A, VS_A {m['vdsq2_max']:.0f} V, {m['above']*1e9:.0f} ns above 100 V")

print("== diode recovery"); fig, ax = plt.subplots(figsize=(6.6, 2.3)); t, c = read_raw("build/diode_1.raw")[0]; c = low(c); D_ = run_all.meas("diode")[0]; s = (t > 1.44e-6) & (t < 1.6e-6)
ax.plot((t[s] - 1.5e-6) * 1e9, c["id(qt)"][s], color=C[0]); ax.fill_between((t[s] - 1.5e-6) * 1e9, np.clip(c["id(qt)"][s], 0, None), color=C[0], alpha=.15, lw=0); ax.set(xlabel="time from the zero crossing (ns)", ylabel="drain current (A)", xlim=(-60, 100)); say("Qrr, trr", f"{D_['qrr']*1e9:.0f} nC, {D_['trr']*1e9:.0f} ns")
ax.text(48, 2.6, f"stored charge {D_['qrr']*1e9:.0f} nC\n(datasheet 90 typical, 180 maximum)", fontsize=9); save(fig, "diode_recovery")

print("== bank and surge"); W = (2.8e-3, 3e-3); rms = lambda t, y: (np.trapezoid(y[(t >= W[0]) & (t <= W[1])]**2, t[(t >= W[0]) & (t <= W[1])]) / (W[1] - W[0]))**.5
BK = [(t, low(c)) for t, c in read_raw("build/bulk.raw")]; assert len(BK) == 4
for n, (t, c) in zip([(35, 5.3), (35, 12), (15, 5.3), (15, 12)], BK):
    say(f"ESR {n[0]} mOhm, ceramics {n[1]} uF", "; ".join(f"{w_}: {rms(t, c['i(ce1'+x+')']):.2f} / {rms(t, c['i(cp1'+x+')']):.2f} / {rms(t, c['i(cm'+x+')']):.2f} A" for w_, x in (("in", "a"), ("out", "b"))))
    say("  surge peaks 1 kV, 2 kV, 10/1000", [f"{c[f'v(port{q})'].max():.1f} V, {-c[f'i(d{q})'].min():.1f} A" for q in (3, 4, 5)])
t, c = BK[0]; fig, ax = plt.subplots(1, 2, figsize=(6.6, 2.6), sharey=True)
ax[0].plot(t*1e6, c["v(port4)"], color=C[0], label="2 kV"); ax[0].plot(t*1e6, c["v(port3)"], color=C[2], label="1 kV"); ax[0].set(xlabel="time (µs)", ylabel="port voltage (V)", xlim=(0, 300), title="IEC 61000-4-5"); ax[0].legend(loc="center right")
ax[1].plot(t*1e3, c["v(port5)"], color=C[1]); ax[1].set(xlabel="time (ms)", xlim=(0, 3), title="10/1000 µs, 41 A"); ax[0].set_ylim(78, 108)
for a in ax: a.title.set_fontsize(10); a.axhline(100, color=GREY, lw=.8, ls=(0, (4, 3))); 
ax[1].text(3, 100.6, "FET rating, 100 V", ha="right", color=GREY, fontsize=9); save(fig, "surge")

print("== gate resistor study"); import gate_runs   # every resistor against every assumption
G = {}
for k, (case, p) in enumerate(gate_runs.RUNS, 1): G.setdefault(case, {})[p["Ron"]] = gate_runs.result(k)
for case, g in G.items(): say(case[:46], " | ".join(f"{r:g} R: {v['leg']:.1f} W, hotter FET {v['ctl'] if v['ctl'] > v['syn'] else v['syn']:.1f} W, {v['peak']:.0f} A, {v['slope']:.0f} V/ns" for r, v in g.items()))
names = [c for c in G if "cross-check" not in c and {2.2, 4.7, 10} <= set(G[c])]; y = np.arange(len(names))
fig, ax = plt.subplots(1, 2, figsize=(6.6, 3.9), sharey=True, width_ratios=[1.4, 1])
for a, key, lab in ((ax[0], "leg", "loss of the leg (W)"), (ax[1], "slope", "steepest slope (V/ns)")):
    a.hlines(y, [min(G[n][r][key] for r in (2.2, 4.7, 10)) for n in names], [max(G[n][r][key] for r in (2.2, 4.7, 10)) for n in names], color="#cccccc", lw=2, zorder=1)
    for r, c, m in ((2.2, C[1], "o"), (4.7, C[3], "s"), (10, C[0], "D")): a.scatter([G[n][r][key] for n in names], y, color=c, marker=m, s=38, edgecolor="white", zorder=3, label=f"{r:g} Ω" + (" (fitted)" if r == 10 else ""))
    a.set(xlabel=lab, xlim=(0, None)); a.grid(axis="y", visible=False)
ax[1].axvline(50, color=GREY, lw=.8, ls=(0, (4, 3))); ax[1].text(49, -.75, "driver limit", color=GREY, fontsize=9, ha="right")
ax[0].set(yticks=y, yticklabels=names, ylim=(len(names) - .5, -1.1)); fig.legend(*ax[0].get_legend_handles_labels(), ncol=3, loc="upper center", bbox_to_anchor=(.6, 1)); save(fig, "gate_study", .94)

g = G["best estimate"]; x = [2.2, 4.7, 10, 22]; fig, ax = plt.subplots(figsize=(6.6, 2.7))
for key, c, n in (("leg", INK, "both"), ("ctl", C[0], "Q201"), ("syn", C[1], "Q202")): ax.semilogx(x, [g[r][key] for r in x], "o-", color=c, ms=6, mec="white", label=n)
ax.set_xticks(x, [f"{r:g}" for r in x]); ax.minorticks_off(); ax.axvline(10, color=GREY, lw=.8, ls=(0, (4, 3))); ax.text(10.2, .3, "fitted", color=GREY, fontsize=9)
ax.set(xlabel="turn-on gate resistor (Ω)", ylabel="loss (W)", ylim=(0, None)); ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(.5, 1)); save(fig, "loss_rg")

# the board (10 Ohm): what frequency, voltage, current and snubbers do to the loss and to the voltage spike
SN = "snubber 4.7 nF, 2 Ω"
CASES = [("buck 80 → 48 V, 20 A", "best estimate"), ("150 kHz", "150 kHz"), ("125 kHz", "125 kHz"), ("input 60 V", "input limit 60 V"), ("10 A", "80 to 48 V, 10 A"), ("5 A", "80 to 48 V, 5 A"),
         ("2.2 nF, 1 Ω, 1 nH", "snubber 2.2 nF, 1 Ω"), ("4.7 nF, 1 Ω, 1 nH", "snubber 4.7 nF, 1 Ω"), ("4.7 nF, 2 Ω, 1 nH", SN), ("4.7 nF, 2 Ω, 3 nH", SN + ", 3 nH in the snubber"), ("4.7 nF, 5 Ω, 3 nH", "snubber 4.7 nF, 5 Ω, 3 nH in the snubber")]
g = [G[c][10] for _, c in CASES]; y = np.array([k + (k > 5) * .6 for k in range(len(g))]); fig, ax = plt.subplots(1, 2, figsize=(6.6, 3.5), sharey=True, width_ratios=[1.7, 1]); left = np.zeros(len(g))
for key, c, n in (("ctl", C[0], "Q201"), ("syn", C[1], "Q202"), ("snub", C[2], "snubber resistor")):
    v_ = np.array([d[key] for d in g]); ax[0].barh(y, v_, .62, left=left, color=c, label=n, edgecolor="white", lw=1.2); left += v_
for yy, t_ in zip(y, left): ax[0].text(t_ + .15, yy, f"{t_:.1f}", va="center", fontsize=9)
ax[1].plot([d["vmax"] for d in g], y, "o", color=INK, ms=6, mec="white"); ax[1].axvline(100, color=GREY, lw=.8, ls=(0, (4, 3))); ax[1].text(99.5, -.85, "rating", color=GREY, fontsize=9, ha="right")
ax[0].set(yticks=y, yticklabels=[n for n, _ in CASES], xlabel="loss of leg A (W)", xlim=(0, left.max() * 1.15), ylim=(y[-1] + .6, -1.2)); ax[1].set(xlabel="peak at Q202 (V)", xlim=(80, 112))
for a in ax: a.grid(axis="y", visible=False)
fig.legend(*ax[0].get_legend_handles_labels(), ncol=3, loc="upper center", bbox_to_anchor=(.55, 1), handlelength=1); save(fig, "loss_cases", .94)
