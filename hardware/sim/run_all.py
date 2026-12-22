"""Runs the LTspice analyses of power_stage.asc, one process per step, one after another, into build/.
python run_all.py [main refresh switching diode bulk]   (default: all, about 30 min)
One at a time on purpose: LTspice uses every thread, and four runs side by side take 15 times as long each."""
import os, re, subprocess, sys, time
import main_runs, refresh_runs, switching_runs
LT = os.environ.get("LTSPICE", r"C:\Program Files\ADI\LTspice\LTspice.exe")
N = {"main": len(main_runs.RUNS), "refresh": len(refresh_runs.RUNS), "switching": len(switching_runs.RUNS), "diode": 2}

def jobs(names):
    os.makedirs("build", exist_ok=True); out = []
    for n in names:
        if n == "bulk":
            open("build/bulk.cir", "w").write(open("v14_bulk_surge.cir").read()); out.append("build/bulk.cir"); continue
        subprocess.check_call([sys.executable, "gen_power_stage.py", f"build/{n}.asc", n])
        s = open(f"build/{n}.asc", encoding="ascii", newline="").read()
        for k in range(1, N[n] + 1):
            t, c = re.subn(r"!\.step param (run|fet) [^\r\n]*", rf"!.param \1={k}", s); assert c == 1, (n, c)
            f = f"build/{n}_{k}.asc"; open(f, "w", encoding="ascii", newline="").write(t); out.append(f)
    return out

LIMIT = 300   # s; a normal run takes 20 to 100 s

def stuck(raw):
    """Where a stopped run spent its time steps: the crowded 100 ns windows point at the event that stalls the solver."""
    if not os.path.exists(raw) or not os.path.getsize(raw): return "nothing saved yet (the .tran start time comes later)"
    import numpy as np
    from analyse_refresh import read_raw
    t = np.concatenate([x[0] for x in read_raw(raw)]); n, w = np.histogram(t, np.arange(0, t.max() + 1e-7, 1e-7)); top = np.argsort(n)[-3:][::-1]
    return f"reached {t.max()*1e6:.2f} us, {len(t)} points, median step {np.median(np.diff(t))*1e12:.2f} ps, most points at " + ", ".join(f"{w[k]*1e6:.1f} us ({n[k]})" for k in top)

def run(f):
    base = os.path.splitext(f)[0]; log = base + ".log"; t0 = time.time()
    if os.path.exists(log): os.remove(log)   # an old log must not count as this run's result
    p = subprocess.Popen([LT, "-b", os.path.abspath(f)])
    try: p.wait(LIMIT)
    except subprocess.TimeoutExpired:
        p.kill(); p.wait(); print(f"STUCK {f} after {LIMIT} s: {stuck(base + '.raw')}", flush=True); return False
    t = open(log, "rb").read().replace(b"\0", b"").decode("latin-1") if os.path.exists(log) else ""
    ok = "elapsed" in t.lower() and "fatal" not in t.lower()
    print("ok   " if ok else "FAIL ", f, f"{time.time() - t0:.0f} s", flush=True); return ok

def meas(name):
    """[{measurement: value} per run] from the logs in build/"""
    out = []
    for k in range(1, N[name] + 1):
        t = open(f"build/{name}_{k}.log", "rb").read().replace(b"\0", b"").decode("latin-1")
        out.append({m[0].lower(): float(m[1]) for m in re.findall(r"^(\w+): .*?=\s*\(?(-?[\d.]+(?:e[-+]?\d+)?)", t, re.M | re.I)})
    return out

if __name__ == "__main__":
    res = [run(f) for f in jobs(sys.argv[1:] or [*N, "bulk"])]
    sys.exit(not all(res))
