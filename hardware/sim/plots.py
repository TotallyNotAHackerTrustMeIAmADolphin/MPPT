"""Graphs for README.md -> img/*.svg. Needs build/switching.log (analysis 3) and build/diode.raw (analysis 4)."""
import numpy as np, matplotlib
matplotlib.use("svg"); import matplotlib.pyplot as plt
from switching_runs import RUNS, meas
from analyse_refresh import read_raw

BLUE, ORANGE, INK, GREY = "#257de0", "#f47230", "#191919", "#666666"   # dataviz default palette slots 1-2
FET = {1: ("BSC040N10NS5", BLUE), 2: ("ISC030N10NM6", ORANGE)}
plt.rcParams.update({"font.size": 10, "axes.edgecolor": GREY, "axes.labelcolor": INK, "xtick.color": GREY, "ytick.color": GREY,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#e5e5e5", "lines.linewidth": 2,
                     "svg.fonttype": "none"})
m = meas(open("build/switching.log", encoding="latin-1").read())
leg = lambda i: m["p_q1"][i] + m["p_q2"][i]
def runs(**k): return [i for i, p in enumerate(RUNS) if all(np.isclose(p[a], v) for a, v in k.items())]
def save(fig, name): fig.tight_layout(); fig.savefig(f"img/{name}.svg"); plt.close(fig)

# 1: leg A loss vs frequency at the proposed setting (12 V, 80 ns, 1 R, 4 nH)
fig, ax = plt.subplots(figsize=(6, 3.4))
for q, (n, c) in FET.items():
    ii = sorted(runs(fet=q, Vdrv=12, dt=80e-9, Ron=1, Lhot=4e-9), key=lambda i: RUNS[i]["f"])
    f = [RUNS[i]["f"] / 1e3 for i in ii]; y = [leg(i) for i in ii]
    ax.plot(f, y, "o-", color=c, ms=8, label=n); ax.annotate(f"{y[-1]:.2f} W", (f[-1], y[-1]), xytext=(6, 0), textcoords="offset points", va="center", color=INK)
ax.set(xlabel="switching frequency (kHz)", ylabel="leg A loss, Q1 + Q2 (W)", ylim=(0, None), xticks=[125, 150, 200]); ax.legend(frameon=False)
save(fig, "loss_vs_frequency")

# 2: loss vs gate resistor and 3: vs hot-loop inductance, BSC040 at 200 kHz
for key, base, xl, name, xs in [("Ron", dict(Lhot=4e-9), "gate resistor in series with the driver (Ω)", "loss_vs_rgate", 1),
                                ("Lhot", dict(Ron=1), "hot-loop inductance (nH)", "loss_vs_hotloop", 1e9)]:
    ii = sorted(runs(fet=1, f=200e3, Vdrv=12, dt=80e-9, **base), key=lambda i: RUNS[i][key])
    x = [RUNS[i][key] * xs for i in ii]
    fig, ax = plt.subplots(figsize=(6, 3.4))
    ax.bar(np.arange(len(ii)) - 0.2, [m["p_q1"][i] for i in ii], 0.38, color=BLUE, label="Q1 (switching FET)")
    ax.bar(np.arange(len(ii)) + 0.2, [m["p_q2"][i] for i in ii], 0.38, color=ORANGE, label="Q2 (synchronous FET)")
    ax.set(xticks=range(len(ii)), xticklabels=[f"{v:g}" for v in x], xlabel=xl, ylabel="loss (W)"); ax.grid(axis="x", visible=False)
    ax.legend(frameon=False); ax.set_title("BSC040N10NS5, 200 kHz, 80 → 48 V, 20 A", color=GREY, fontsize=9)
    save(fig, name)

# 4: body-diode reverse recovery on the datasheet bench (analysis 4)
fig, ax = plt.subplots(figsize=(6, 3.4))
for (t, v), (q, (n, c)) in zip(read_raw("build/diode.raw"), FET.items()):
    k = (t > 1.3e-6) & (t < 1.75e-6) if q == 1 else (t > 1.05e-6) & (t < 1.5e-6)
    t0 = t[k][np.argmax(v["Id(QT)"][k] >= 0)]
    ax.plot((t[k] - t0) * 1e9, v["Id(QT)"][k], color=c, label=n)
ax.set(xlabel="time from current zero crossing (ns)", ylabel="drain current (A)", xlim=(-60, 120)); ax.legend(frameon=False)
ax.set_title("body diode, 100 A/µs to 50 V (Infineon's Qrr test)", color=GREY, fontsize=9)
save(fig, "diode_recovery")

# 5: L4 model against the datasheet point
i = np.linspace(0, 45, 200)
fig, ax = plt.subplots(figsize=(6, 3.4))
ax.plot(i, 15 / np.cosh(i / 50) ** 2, color=BLUE, label="model: 15 µH · sech²(I / 50 A)")
ax.plot([30], [15 * 0.7], "o", ms=8, color=ORANGE, label="datasheet: Isat 30 A at −30 %")
ax.axvspan(20 - 3.2, 20 + 3.2, color="#e5e5e5", label="operating range at 20 A")
ax.set(xlabel="inductor current (A)", ylabel="inductance (µH)", ylim=(0, 16)); ax.legend(frameon=False, loc="lower left")
ax.set_title("L4 HCZH-3218-150-M", color=GREY, fontsize=9)
save(fig, "l4_saturation")
