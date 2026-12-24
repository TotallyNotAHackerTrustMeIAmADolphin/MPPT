"""Current density in the filled power copper, both layers together, to find bottlenecks.

Solves the DC sheet-resistance network on a 0.25 mm grid. Layers join only through vias and plated holes.
Prints for each path: resistance, voltage drop, loss, and the worst spots as "effective width" (path current divided
by local density: the width a straight track would need to have the same density).
Spots within 1 mm of a source or sink pad, via or hole are left out, since current crowds at every pad edge.
Tracks are ignored, only zones and pads count. This complements powercheck.py, which gives the geometric minimum cut.

  python currentmap.py board.kicad_pcb [out_dir]     (KiCad's python, needs numpy and scipy, matplotlib for pictures)
"""
import sys, collections
import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as sla
import pcbnew
G = 0.25                       # grid, mm
RS = 1.72e-8 * 1.25 / 35e-6    # ohm per square, 1 oz copper at about 85 C
RV = 1.72e-8 * 1.25 * 1.0e-3   # rho * board thickness, divided by the barrel cross-section below
I = 20.0
PATHS = [('J402.2', 'F401.3+4', 'VIN_PORT'), ('F401.1+2', 'Q201.5+6+7+8', 'VIN'), ('Q201.1+2+3', 'R209.1', 'VS_A high side'),
         ('Q202.5+6+7+8', 'R209.1', 'VS_A low side'), ('R209.2', 'L201.1', 'VS_L'), ('L201.2', 'Q203.1+2+3', 'VS_B high side'),
         ('L201.2', 'Q204.5+6+7+8', 'VS_B low side'), ('Q203.5+6+7+8', 'R216.1', 'OUT_CAP'), ('R216.2', 'F402.1+2', 'VOUT'),
         ('F402.3+4', 'J403.2', 'VOUT_PORT'), ('J402.1', 'Q202.1+2+3', 'GND in'), ('J403.1', 'Q204.1+2+3', 'GND out'),
         ('J403.1', 'J402.1', 'GND through')]
print(sys.argv[1]); b = pcbnew.LoadBoard(sys.argv[1]); out = sys.argv[2] if len(sys.argv) > 2 else None
M = pcbnew.ToMM; fps = {f.GetReference(): f for f in b.GetFootprints()}
bb = b.GetBoardEdgesBoundingBox(); X0, Y0 = M(bb.GetLeft()), M(bb.GetTop())
NX, NY = int(M(bb.GetWidth()) / G) + 1, int(M(bb.GetHeight()) / G) + 1
LAY = (pcbnew.F_Cu, pcbnew.B_Cu)

def fill(ps, m):
    """scanline fill of a SHAPE_POLY_SET into the boolean grid m"""
    for o in range(ps.OutlineCount()):
        rings = [ps.Outline(o)] + [ps.Hole(o, h) for h in range(ps.HoleCount(o))]
        hits = collections.defaultdict(list)
        for r in rings:
            p = [(M(r.CPoint(k).x) - X0, M(r.CPoint(k).y) - Y0) for k in range(r.PointCount())]
            for (xa, ya), (xb, yb) in zip(p, p[1:] + p[:1]):
                if ya == yb: continue
                lo, hi = sorted((ya, yb))
                for j in range(max(0, int(np.ceil(lo / G))), min(NY - 1, int(np.ceil(hi / G)) - 1) + 1):
                    hits[j].append(xa + (j * G - ya) * (xb - xa) / (yb - ya))
        for j, xs in hits.items():
            xs.sort()
            for a, c in zip(xs[::2], xs[1::2]): m[j, max(0, int(np.ceil(a / G))):int(np.floor(c / G)) + 1] = True

def copper(net):
    m = np.zeros((2, NY, NX), bool); holes = []
    for l, L in enumerate(LAY):
        for z in b.Zones():
            if z.GetNetname() == net and z.IsOnLayer(L) and not z.GetIsRuleArea(): fill(z.GetFilledPolysList(L), m[l])
        for f in fps.values():
            for p in f.Pads():
                if p.GetNetname() == net and p.IsOnLayer(L):
                    ps = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(ps, L, 0, 5000, pcbnew.ERROR_INSIDE); fill(ps, m[l])
    for f in fps.values():
        for p in f.Pads():
            if p.GetNetname() == net and p.GetDrillSize().x and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                holes.append((p.GetPosition(), M(p.GetDrillSize().x), f.GetReference() + '.' + p.GetNumber()))
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == net: holes.append((t.GetPosition(), M(t.GetDrill()), ''))
    return m, holes

def pads(spec):
    r, n = spec.split('.'); return [p for p in fps[r].Pads() if p.GetNumber() in n.split('+')]

def area(ps, net):
    """cells of the given pads; a plated hole counts on both layers"""
    a = np.zeros((2, NY, NX), bool)
    for p in ps:
        for l, L in enumerate(LAY):
            if p.IsOnLayer(L):
                s = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(s, L, 0, 5000, pcbnew.ERROR_INSIDE); fill(s, a[l])
    return a

def grow(m, mm):
    n = int(mm / G); o = m.copy()
    for _ in range(n):
        q = o.copy(); q[:, 1:] |= o[:, :-1]; q[:, :-1] |= o[:, 1:]; q[:, :, 1:] |= o[:, :, :-1]; q[:, :, :-1] |= o[:, :, 1:]; o = q
    return o

def solve(src, dst):
    net = pads(src)[0].GetNetname(); m, holes = copper(net)
    A, B = area(pads(src), net), area(pads(dst), net); m |= A | B
    idx = -np.ones(m.shape, int); idx[m] = np.arange(m.sum()); n = int(m.sum()); R, C, g = [], [], []
    def link(a, c, gg):
        R.extend((a, c, a, c)); C.extend((c, a, a, c)); g.extend((-gg, -gg, gg, gg))
    rows = []
    for ax in (1, 2):
        s1 = [slice(None)] * 3; s2 = [slice(None)] * 3; s1[ax] = slice(None, -1); s2[ax] = slice(1, None)
        i, j = idx[tuple(s1)], idx[tuple(s2)]; k = (i >= 0) & (j >= 0); rows.append((i[k], j[k]))
    i = np.concatenate([r[0] for r in rows]); j = np.concatenate([r[1] for r in rows]); gs = np.full(len(i), 1 / RS)
    near = A | B
    for p, d, ref in holes:
        x, y = int(round((M(p.x) - X0) / G)), int(round((M(p.y) - Y0) / G)); r = int(d / 2 / G) + 1
        cells = []
        for l in (0, 1):
            w = [(yy, xx) for yy in range(max(0, y - r), min(NY, y + r + 1)) for xx in range(max(0, x - r), min(NX, x + r + 1)) if idx[l, yy, xx] >= 0]
            cells.append([idx[l, yy, xx] for yy, xx in w])
            for yy, xx in w: near[l, yy, xx] = True
        if cells[0] and cells[1]:
            gv = np.pi * d * 1e-3 * 20e-6 / RV
            hub = n; n += 2
            for k, c in enumerate(cells):
                i = np.append(i, [hub + k] * len(c)); j = np.append(j, c); gs = np.append(gs, [1e4] * len(c))
            i = np.append(i, hub); j = np.append(j, hub + 1); gs = np.append(gs, gv)
    S = sp.coo_matrix((np.concatenate((-gs, -gs, gs, gs)), (np.concatenate((i, j, i, j)), np.concatenate((j, i, i, j)))), shape=(n, n)).tocsr()
    a, c = idx[A & m], idx[B & m]
    # keep only what is connected to the source
    _, lab = sp.csgraph.connected_components(S, directed=False)
    if lab[a[0]] != lab[c[0]]: return None
    V = np.zeros(n); fix = np.zeros(n, bool); V[a] = 1; fix[a] = fix[c] = True; free = np.where(~fix & (lab == lab[a[0]]))[0]
    f = np.where(fix)[0]; V[free] = sla.spsolve(S[free][:, free].tocsc(), -S[free][:, f] @ V[f])
    cur = (S @ V)[a].sum(); V *= I / cur
    phi = np.full(m.shape, np.nan); ok = m.copy(); phi[ok] = V[idx[ok]]
    J = np.zeros(m.shape)
    for ax in (1, 2):
        d = np.abs(np.diff(phi, axis=ax)) / RS / G; d[np.isnan(d)] = 0       # A per mm
        s1 = [slice(None)] * 3; s2 = [slice(None)] * 3; s1[ax] = slice(None, -1); s2[ax] = slice(1, None)
        t = np.zeros(m.shape); t[tuple(s1)] += d / 2; t[tuple(s2)] += d / 2; J += t ** 2
    return net, I / cur / I, np.sqrt(J), m, grow(near, 1.0)

plots = []
for s, d, name in PATHS:
    r = solve(s, d)
    if r is None: print(f'{name:16s} {s} -> {d}: not joined by zones'); continue
    net, res, J, m, near = r; Jm = np.where(near, 0, J); spots = []
    for _ in range(3):
        l, y, x = np.unravel_index(Jm.argmax(), Jm.shape); v = Jm[l, y, x]
        if v < .5: break
        spots.append(f"{I / v:.1f} mm at {'FB'[l]}({X0 + x * G:.0f},{Y0 + y * G:.0f})"); Jm[:, max(0, y - 16):y + 17, max(0, x - 16):x + 17] = 0
    print(f'{name:16s} {res * 1e3:5.2f} mOhm {res * I * 1e3:4.0f} mV {res * I * I:4.2f} W at {I:.0f} A | tightest: ' + ', '.join(spots)); plots.append((name, J, m))
if out:
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(11, 15)); 
    for l in (0, 1):
        T = np.zeros(plots[0][1].shape[1:]); any_ = np.zeros(T.shape, bool)
        for _, J, m in plots: T = np.maximum(T, J[l]); any_ |= m[l]
        im = ax[l].imshow(np.where(any_, np.minimum(T, 6), np.nan), extent=(X0, X0 + NX * G, Y0 + NY * G, Y0), cmap='inferno_r', vmin=0, vmax=6)
        ax[l].set_title(('Top' if l == 0 else 'Bottom') + f' layer, highest current density of all paths at {I:.0f} A'); ax[l].set_xlabel('board x, mm'); ax[l].set_ylabel('board y, mm')
        fig.colorbar(im, ax=ax[l], label='A per mm of width (capped at 6)', fraction=.03)
    fig.tight_layout(); fig.savefig(out + '/currentmap.png', dpi=130)
