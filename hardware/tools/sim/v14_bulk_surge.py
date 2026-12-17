"""Results of v14_bulk_surge.cir (LTspice batch output): ripple per capacitor and port surge peaks.
Usage: python v14_bulk_surge.py [v14_bulk_surge.raw]"""
import sys, numpy as np
from analyse_refresh import read_raw, integ

sys.stdout.reconfigure(encoding="utf-8")
STEPS = [f"{n} polymers per side, polymer ESR {r}" for r in ("35 mΩ (datasheet max)", "15 mΩ (assumed low)") for n in (3, 4)]  # step order in the log
W = (2.8e-3, 3.0e-3)  # 25 periods after settling


def rms(t, y):
    return (integ(t, y * y, *W) / (W[1] - W[0])) ** 0.5


for name, (t, c) in zip(STEPS, read_raw(sys.argv[1] if len(sys.argv) > 1 else "v14_bulk_surge.raw")):
    print(f"\n== {name}")
    for side, x, v in (("buck 80→48 V 20 A, input bank", "a", "V(in1)"), ("boost 24→48 V 10 A, output bank", "b", "V(out2)")):
        e, p, m = (rms(t, c[f"I(C{k}{x})"]) for k in ("e1", "p1", "m"))
        m_ = (t >= W[0]) & (t <= W[1])
        print(f"{side}: per electrolytic {e:.2f} A (rated 2.14), per polymer {p:.2f} A (rated 2.5), "
              f"ceramics total {m:.2f} A; "
              f"bus ripple {np.ptp(c[v][m_])*1e3:.0f} mV p-p")
    for port, d, what in (("port3", "D3", "IEC 61000-4-5 1 kV"), ("port4", "D4", "IEC 61000-4-5 2 kV"), ("port5", "D5", "10/1000 µs 41 A (TVS rating)")):
        v, i = c[f"V({port})"], -c[f"I({d})"]  # D is anode 0, cathode port: reverse current is negative
        k = np.argmax(v)
        print(f"{what}: port peak {v[k]:.1f} V at {t[k]*1e6:.0f} µs, TVS peak {i.max():.1f} A, "
              f"TVS energy {integ(t, np.clip(i, 0, None) * v, 0, t[-1])*1e3:.1f} mJ, time above 100 V {integ(t, (v > 100).astype(float), 0, t[-1])*1e6:.0f} µs")
