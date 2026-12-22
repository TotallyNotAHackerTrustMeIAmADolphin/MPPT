"""Estimates the hot-loop inductance of leg A from the pad positions on the board (mm, KiCad coordinates).
Neumann integral over the current path as flat strips (radius = geometric mean distance 0.2235 * (width + 35 um)).
Two bounds: no copper below, and an unbroken return plane 1.6 mm below (image loop). The real bottom layer lies in between:
it is GND, broken by the VIN and VS_A patches under the FETs. The lower value assumes the return
current runs back right beside the FET strip, the "both" case that it takes the long way round. Package height, capacitor ESL and vias are not in it."""
import numpy as np
W_FET, W_CAP, H = 4.0, 2.7, 1.6
def cap(vin, gnd): return [((86.5, vin), (91.5, vin), W_CAP), ((91.5, vin), (91.5, 58.4), W_FET), ((91.5, 58.4), (91.5, 66.4), W_FET),
                           ((91.5, 66.4), (91.5, gnd), W_FET), ((91.5, gnd), (86.5, gnd), W_CAP), ((86.5, gnd), (86.5, vin), W_CAP)]
def cut(path, d=0.1):
    p, v, r = [], [], []
    for a, b, w in path:
        a, b = np.array(a), np.array(b); n = int(np.ceil(np.hypot(*(b - a)) / d))
        if not n: continue
        for k in range(n): p.append(a + (b - a) * (k + .5) / n); v.append((b - a) / n); r.append(.2235 * (w + .035))
    return map(np.array, (p, v, r))
def loop(path, plane):
    p, v, r = cut(path); d2 = ((p[:, None] - p[None]) ** 2).sum(-1); dot = v @ v.T
    L = (dot / np.sqrt(d2 + r[:, None] ** 2)).sum() * .1       # mu0/4pi = 0.1 nH/mm
    return L - (dot / np.sqrt(d2 + (2 * H) ** 2)).sum() * .1 * plane
if __name__ == "__main__":
    # self-check: two 1 mm wide strips, 200 mm long, 5 mm apart
    a = loop([((0, 0), (200, 0), 1), ((200, 0), (200, 5), 1), ((200, 5), (0, 5), 1), ((0, 5), (0, 0), 1)], 0)
    assert abs(a / 200 - .4 * np.log(5 / (.2235 * 1.035))) < .06, a / 200   # long pair: 0.4 nH/mm * ln(d/r)
    for name, y in (("C241, VIN 55.5, GND 58.5", (55.52, 58.48)), ("C248, VIN 61.5, GND 64.5", (61.52, 64.47)), ("both, VIN of C241 and GND of C248", (55.52, 64.47))):
        print(f"{name}: {loop(cap(*y), 1):.1f} nH over a plane, {loop(cap(*y), 0):.1f} nH without")
