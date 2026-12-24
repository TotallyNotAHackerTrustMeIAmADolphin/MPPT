"""Analysis 5: which turn-on gate resistor? Every resistor against a range of assumptions, on the converter of power_stage.asc.
python gate_runs.py          runs everything (about 20 s per run, one at a time)
python gate_runs.py table    prints the table from the logs
Patches the netlist of analysis 1 instead of the schematic: adds the source inductance Ls of the package (inside the gate loop,
because the driver returns to the source pads) and can replace the body diode by one with soft recovery (Vp), which VDMOS lacks.
Losses and slopes come from the last 16 periods of 1 ms. Sources of the ranges: README.md, analysis 5."""
import os, re, subprocess, sys
import numpy as np
import refresh_runs, run_all
from analyse_refresh import read_raw, integ
BASE = dict(f=200e3, fet=1, V=80, Vo=48, Vi=40, Io=20, Csn=0, Rsn=0, Lsn=1e-9, hi=0, op=1, Tt=8.5e-9, Lhot=5e-9, Ls=0.3e-9, Vp=0, dt=80e-9)
CASES = {"best estimate": {}, "stored charge 90 nC": dict(Tt=4.5e-9), "stored charge 360 nC (hot or worst part)": dict(Tt=18e-9),
         "hot loop 3 nH": dict(Lhot=3e-9), "hot loop 9 nH": dict(Lhot=9e-9), "no source inductance": dict(Ls=1e-12),
         "source inductance 0.6 nH": dict(Ls=0.6e-9), "soft diode": dict(Vp=0.65),
         "boost 40 to 80 V": dict(op=4), "boost, 90 nC": dict(op=4, Tt=4.5e-9), "boost, 360 nC": dict(op=4, Tt=18e-9),
         "old model (cross-check)": dict(Tt=12e-9, Lhot=4e-9, Ls=1e-12),
         "150 kHz": dict(f=150e3), "125 kHz": dict(f=125e3), "boost, 150 kHz": dict(op=4, f=150e3), "boost, 125 kHz": dict(op=4, f=125e3)}
RG = [2.2, 4.7, 10]
RUNS = [(c, {**BASE, **d, "Ron": r}) for c, d in CASES.items() for r in RG + ([22] if c in ("best estimate", "boost 40 to 80 V") else [])]
# possible fixes; V is the higher of the two voltages (input in buck, output in boost)
S = lambda c, r, **d: (f"snubber {c:g} nF, {r:g} Ω" + (", boost" if d.get("op") == 4 else ""), dict(Csn=c * 1e-9, Rsn=r, **d))
FIX = [(*S(c, r), 10) for c, r in ((1, 3.3), (2.2, 3.3), (4.7, 3.3), (2.2, 1), (4.7, 1), (10, 1))] + [(*S(2.2, 3.3), 2.2), (*S(4.7, 3.3), 2.2), (*S(2.2, 3.3, op=4), 10), (*S(4.7, 3.3, op=4), 10)]
FIX += [(f"input limit {v} V", dict(V=v), r) for v in (70, 60) for r in (2.2, 10)] + [(f"boost, output limit {v} V", dict(op=4, V=v), 10) for v in (70, 60)]
# where the spike of the board with 10 R and no snubber stays below 100 V
LIM = lambda v, i, r=10, **d: (f"{v} to {d.get('Vo', 48)} V, {i} A" + (", 360 nC" if "Tt" in d else ""), dict(V=v, Io=i, **d), r)
FIX += [LIM(50, 20, Vo=24), LIM(40, 20, Vo=24), LIM(50, 10, Vo=24), LIM(60, 10), LIM(80, 10), LIM(80, 5), LIM(40, 20, Vo=24, Tt=18e-9),
        ("boost 24 to 48 V, 10 A", dict(op=4, Vi=24, V=48), 10), LIM(50, 20, 2.2, Vo=24), LIM(80, 10, 2.2)]
# does the best snubber hold with a worse board, in boost mode, with less voltage?
B = lambda c=4.7, r=1, t="", **d: (f"snubber {c:g} nF, {r:g} Ω" + t, dict(Csn=c * 1e-9, Rsn=r, **d), 10)
FIX += [B(t=", boost", op=4), B(2.2, t=", boost", op=4), B(t=", hot loop 9 nH", Lhot=9e-9), B(t=", 360 nC", Tt=18e-9), B(t=", 3 nH in the snubber", Lsn=3e-9), B(r=2),
        B(t=", 150 kHz", f=150e3), B(t=", 60 V", V=60), B(t=", boost, 60 V", op=4, V=60), B(2.2, t=", 60 V", V=60), B(t=", 60 V, all worst", V=60, Lhot=9e-9, Tt=18e-9, Lsn=3e-9)]
# boost: the FET that rings is Q203, and the pads R224/C259 sit across Q204; hi=1 puts the snubber across Q203. Last: light load
FIX += [B(t=" across Q203, boost", op=4, hi=1), B(2.2, t=" across Q203, boost", op=4, hi=1), B(t=" across Q203, boost, 60 V", op=4, V=60, hi=1), B(t=", 5 A", Io=5), B(2.2, t=", 5 A", Io=5)]
# the pads as placed: filament estimate of the snubber path 4 nH at Q202 and Q204, 6 to 8 nH beside Q201 and Q203, less with the copper planes. Which resistor then?
FIX += [B(r=r, t=f"{t}, {l:g} nH in the snubber", Lsn=l * 1e-9, **d) for l, t, d in ((3, "", {}), (3, " across Q203, boost", dict(op=4, hi=1)), (6, " across Q203, boost", dict(op=4, hi=1))) for r in (2, 3.3, 5)]
FIX += [B(r=2, t=", 60 V, 4 nH in the snubber", V=60, Lsn=4e-9), B(r=2, t=" across Q203, boost, 60 V, 6 nH in the snubber", op=4, hi=1, V=60, Lsn=6e-9)]
# the table "Measuring the spike" of the design document: 8 nH hot loop, 100 kHz; then the fallback of 47 R. The label gives the coil current, Io is the
# value that settles there (the model runs open loop; found by repeating the runs)
SPIKE = [(24, 12, 3, 3.31), (24, 12, 6, 6.0), (24, 12, 10, 9.78), (40, 24, 3, 3.31), (40, 24, 6, 5.52), (40, 24, 10, 9.29),
         (50, 24, 3, 3.18), (50, 24, 6, 5.78), (50, 24, 10, 9.0), (60, 48, 3, 3.19), (60, 48, 6, 5.38), (60, 48, 10, 9.04)]
for q, d in (("", {}), (", 360 nC", dict(Tt=18e-9))):
    d = dict(Lhot=8e-9, f=100e3, **d)
    FIX += [(f"8 nH, 100 kHz, {v} to {o} V, {i} A{q}", dict(V=v, Vo=o, Io=io, **d), 10) for v, o, i, io in SPIKE]
    FIX += [(f"8 nH, 100 kHz, 80 to 48 V, 15 A{q}", dict(V=80, Vo=48, Io=12.29, **d), 47), (f"8 nH, 100 kHz, boost 40 to 80 V, 15 A{q}", dict(op=4, Io=20.21, **d), 47)]
RUNS += [(c, {**BASE, **d, "Ron": r}) for c, d, r in FIX]

def netlist():
    subprocess.check_call([sys.executable, "gen_power_stage.py", "build/gate.asc", "main"])
    subprocess.check_call([run_all.LT, "-netlist", os.path.abspath("build/gate.asc")], timeout=60)
    return open("build/gate.net", "rb").read().decode("utf-8").replace("\r", "")

def sub(pat, new, s):
    s, n = re.subn(pat, lambda m: new, s, flags=re.M); assert n == 1, (pat, n); return s

def point(p):
    """The operating point of main_runs.py (op 1 or 4), its timing worked out for the frequency of this run."""
    refresh_runs.Tp, keep = 1 / p["f"], refresh_runs.Tp
    try: return refresh_runs.buck(p["dt"], 200e-9, "end", Vo=p["Vo"], Vin=p["V"], Io=p["Io"]) if p["op"] == 1 else refresh_runs.boost(p["dt"], 100e-9, 2, Vin=p["Vi"], Vo=p["V"], **({} if p["Io"] == 20 else dict(Io=p["Io"] * p["Vi"] / p["V"], IL=p["Io"] + .7)))
    finally: refresh_runs.Tp = keep

def patch(s, p):
    s = sub(r"^\.step param run .*$", ".param " + " ".join(f"{k}={v:.9g}" for k, v in point(p).items()), s)
    s, n = re.subn(r"^\.param \w+=table\(run,.*(\n\+.*)*\n", "", s, flags=re.M); assert n == 3, n
    s = sub(r"^\.tran .*$", f".tran 0 1m {{1m-16*Tp}} 2n uic", s)
    s = sub(r"^\.param fet=1 .*$", f".param fet={p['fet']} f={p['f']} Vdrv=12 Ron={p['Ron']} Rsrc=1.3 Rsnk=0.85 Lhot={p['Lhot']} Rloop=1m TtA={0 if p['Vp'] else p['Tt']}", s)
    s = sub(r"^\.save [^\n]*(\n\+[^\n]*)*", ".save V(DRN_A) V(DRN_B) V(VS_A) V(VS_B) V(S1) V(S2) V(S3) V(S4) Id(Q1) Id(Q2) Id(Q3) Id(Q4) I(L4)" + (" I(Db1) I(Db2) I(Db3) I(Db4)" if p["Vp"] else "") + (" I(Rsn)" if p["Csn"] else ""), s)
    s = re.sub(r"^\.meas .*(\n\+.*)*\n", "", s, flags=re.M)
    add = []
    for q, d, src in ((1, "DRN_A", "VS_A"), (2, "VS_A", "0"), (4, "DRN_B", "VS_B"), (3, "VS_B", "0")):
        s = sub(rf"^(M.)Q{q} .*$", f"M§Q{q} {d} G{q} S{q} S{q} QSW", s); add.append(f"Ls{q} S{q} {src} {p['Ls']} Rser=50u")
        if p["Vp"]: add.append(f"Db{q} S{q} {d} DSOFT")
    s, n = re.subn(r"Tt=\{table\(fet,1,TtA,2,2n\)\}", "Tt={TtA}", s); assert n == 1, n
    if p["Csn"]:   # on the empty pads R223/C258 or R224/C259, 1 nH of its own unless Lsn says otherwise (assumed)
        add += [f"Rsn VS_{'A' if p['op'] == 1 else 'B'} SN {p['Rsn']}", f"Lsn SN SN2 {p['Lsn']}", f"Csn SN2 {('DRN_A' if p['op'] == 1 else 'DRN_B') if p['hi'] else 0} {p['Csn']}"]
    if p["Vp"]:   # the FET's own junction keeps its capacitance and breakdown but no longer carries the current
        s, n = re.subn(r"Is=\{table\(fet,1,40\.6p,2,196p\)\}", "Is=1e-22", s); assert n == 1, n
        add.append(f".model DSOFT D(Is=40.6p N=1.12 Rs=1m Tt={p['Tt']} Vp={p['Vp']} Bv=200)")
    return sub(r"^\.end$", "\n".join(add) + "\n.end", s)

def edges(t, v, top):
    """Steepest 20-80 % slope of the node, V/ns, rising and falling."""
    out = []
    for y in (v, top - v):
        lo, hi = (y > .2 * top).astype(int), (y > .8 * top).astype(int)
        a, b = np.where(np.diff(lo) > 0)[0], np.where(np.diff(hi) > 0)[0]
        x = lambda k, l: t[k] + (l - y[k]) * (t[k + 1] - t[k]) / (y[k + 1] - y[k])
        d = [x(k, .8 * top) - x(a[a <= k][-1], .2 * top) for k in b if (a <= k).any()]
        out.append(.6 * top / min(d) * 1e-9 if d else 0)
    return out

def result(k):
    (t, c), = read_raw(f"build/gate_{k}.raw"); c = {n.lower(): v for n, v in c.items()}; p = RUNS[k - 1][1]
    leg, hi, lo = ("a", 1, 2) if p["op"] == 1 else ("b", 4, 3)
    ctl, syn = (hi, lo) if p["op"] == 1 else (lo, hi)
    cur = lambda q: c[f"id(q{q})"] - c.get(f"i(db{q})", 0)
    vds = {hi: c[f"v(drn_{leg})"] - c[f"v(s{hi})"], lo: c[f"v(vs_{leg})"] - c[f"v(s{lo})"]}
    P = {q: integ(t, vds[q] * cur(q), t[0], t[-1]) / (t[-1] - t[0]) for q in vds}
    period = (t[-1] - t[0]) / 16; over = integ(t, (vds[syn] > 100).astype(float), t[0], t[-1]) / 16
    r, f = edges(t, c[f"v(vs_{leg})"], p["V"])
    return dict(ctl=P[ctl], syn=P[syn], snub=(sn := integ(t, c["i(rsn)"] ** 2 * p["Rsn"], t[0], t[-1]) / (t[-1] - t[0]) if p["Csn"] else 0), leg=P[ctl] + P[syn] + sn, peak=cur(ctl).max(), vmax=vds[syn].max(), over=over * 1e9, slope=r if p["op"] == 1 else f,
                other=f if p["op"] == 1 else r, IL=integ(t, c["i(l4)"], t[0], t[-1]) / (t[-1] - t[0]))

def table():
    print("| case | R_G Ω | switching FET W | diode FET W | snubber W | leg W | hotter FET W | peak A | V_DS max V | ns above 100 V | hard edge V/ns | IL A |\n" + "|---" * 12 + "|")
    for k, (c, p) in enumerate(RUNS, 1):
        if not os.path.exists(f"build/gate_{k}.raw"): continue
        g = result(k); print(f"| {c} | {p['Ron']} | {g['ctl']:.2f} | {g['syn']:.2f} | {g['snub']:.2f} | {g['leg']:.2f} | {max(g['ctl'], g['syn']):.2f} | {g['peak']:.0f} | {g['vmax']:.0f} | {g['over']:.0f} | {g['slope']:.0f} | {g['IL']:.1f} |")

if __name__ == "__main__":
    if "table" in sys.argv: sys.stdout.reconfigure(encoding="utf-8"); table(); sys.exit()
    s = netlist(); ks = [int(a) for a in sys.argv[1:]] or range(1, len(RUNS) + 1); ok = True
    for k in ks:
        f = f"build/gate_{k}.net"; open(f, "w", encoding="utf-8", newline="\r\n").write(patch(s, RUNS[k - 1][1])); ok &= run_all.run(f)
    sys.exit(not ok)
