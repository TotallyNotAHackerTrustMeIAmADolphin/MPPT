"""Per-refresh loss from the refresh sweep (analysis 2 of power_stage.asc) (LTspice batch output).

python run_all.py refresh; python analyse_refresh.py

Stage loss per 5 us period = energy in from C_in - energy out to C_out + gate-drive energy - change of L4 energy.
The fixed leg refreshes once every R=16 periods (period k, its dead-time tail runs into k+1). Excess loss of
one refresh = loss(k)+loss(k+1) minus the same two periods predicted from a quadratic fit through the plain
periods around it (removes the slow LC drift). Averaged over all refreshes after 160 us.
"""
import numpy as np
from refresh_runs import RUNS, Tp, R

def e_l4(i): return 15e-6 * (50 * i * np.tanh(i / 50) - 2500 * np.log(np.cosh(i / 50)))   # energy in L = 15u*sech^2(i/50)
T0 = 160e-6                      # settle time before analysis


def read_raw(path):
    b = open(path, "rb").read()
    i = b.find("Binary:\n".encode("utf-16-le"))
    head = b[:i].decode("utf-16-le")
    names, nvar, npts, dbl = [], 0, 0, "double" in head.split("Flags:")[1].split("\n")[0]
    lines = head.split("\n")
    for n, l in enumerate(lines):
        if l.startswith("No. Variables:"): nvar = int(l.split(":")[1])
        if l.startswith("No. Points:"): npts = int(l.split(":")[1])
        if l.startswith("Variables:"):
            names = [lines[n + 1 + k].split("\t")[2] for k in range(nvar)]
    dt = np.dtype([("t", "<f8")] + [(f"v{k}", "<f8" if dbl else "<f4") for k in range(1, nvar)])
    d = b[i + len("Binary:\n".encode("utf-16-le")):]
    a = np.frombuffer(d, dtype=dt, count=min(npts, len(d) // dt.itemsize) or len(d) // dt.itemsize)   # a stopped run holds fewer points than its header says
    t = np.abs(a["t"])
    cols = {names[k]: a[f"v{k}"].astype(float) for k in range(1, nvar)}
    cut = np.where(np.diff(t) < 0)[0] + 1   # each .step restarts at t=0
    edges = [0, *cut, len(t)]
    return [(t[s:e], {n: c[s:e] for n, c in cols.items()}) for s, e in zip(edges, edges[1:])]


def integ(t, y, t1, t2):
    m = (t >= t1) & (t <= t2)
    return np.trapezoid(y[m], t[m])


def analyse(t, v, p):
    lo = {n.lower(): c for n, c in v.items()}
    g = lambda k: lo[k.lower()]
    ploss = g("V(in_cap)") * g("I(Lloop_a)") - g("V(out_cap)") * g("I(Lloop_b)") - 12 * g("I(V12)")
    il = g("I(L4)")
    kmax = int(t[-1] / Tp) - 1
    e = np.array([integ(t, ploss, k * Tp, (k + 1) * Tp)
                  - (e_l4(np.interp((k + 1) * Tp, t, il)) - e_l4(np.interp(k * Tp, t, il)))
                  for k in range(kmax)])
    exc = []
    for k in range(int(np.ceil(T0 / Tp / R)) * R, kmax - 2, R):
        nb = [j for j in range(k - 12, k + 14) if 0 <= j < kmax and j % R not in (0, 1)]
        c = np.polyfit(nb, e[nb], 2)
        exc.append(e[k] + e[k + 1] - np.polyval(c, k) - np.polyval(c, k + 1))
    m = t >= T0
    fixed = "B" if p["RB"] > 1 else "A"
    vbs = g(f"V(vb_{fixed.lower()})") - g(f"V(vs_{fixed.lower()})")
    q_hi, q_lo = ("Q4", "Q3") if fixed == "B" else ("Q1", "Q2")
    idq = lambda q: g(f"Id({q})")
    return dict(
        exc_uJ=1e6 * np.mean(exc), exc_sd=1e6 * np.std(exc), n=len(exc),
        base_W=np.median(e[int(T0 / Tp):]) / Tp,
        vbs_min=vbs[m].min(), vbs_max=vbs[m].max(),
        il_avg=il[m].mean(), vout=g("V(vout_plug)")[m].mean(),
        vds_hi=(g(f"V(drn_{fixed.lower()})") - g(f"V(vs_{fixed.lower()})"))[m].max(),
        id_lo_pk=np.abs(idq(q_lo)[m]).max(), id_hi_pk=np.abs(idq(q_hi)[m]).max())


if __name__ == "__main__":
    print("| run | case | excess per refresh (uJ) | = W at 1/16 | base loss (W) | VBS min..max (V) | Vds fixed HS max (V) | Id peak LS / HS (A) | Vout (V) | IL avg (A) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for n, (lab, p) in enumerate(RUNS, 1):
        t, v = read_raw(f"build/refresh_{n}.raw")[0]
        r = analyse(t, v, p)
        print(f"| {n} | {lab} | {r['exc_uJ']:.2f} ± {r['exc_sd']:.2f} (n={r['n']}) | {r['exc_uJ'] / (R * Tp) * 1e-6:.2f} "
              f"| {r['base_W']:.1f} | {r['vbs_min']:.2f}..{r['vbs_max']:.2f} | {r['vds_hi']:.0f} "
              f"| {r['id_lo_pk']:.0f} / {r['id_hi_pk']:.0f} | {r['vout']:.2f} | {r['il_avg']:.1f} |")
