"""2-layer 1 oz: power pours, ground plane on B, grid A* router, testpoints dropped on routed nets. Usage: python route.py <project dir>
Board coordinates below are mm from the outline's top-left corner."""
import pcbnew, sys, os, shutil, heapq, math, time

os.chdir(sys.argv[1])
P = 'openMPPT_v1.3.kicad_pcb'
shutil.copy('openMPPT_v1.3.kicad_pro', 'pro.bak')
b = pcbnew.LoadBoard(P)
OX, OY, W, H = 50, 40, 124, 82
POURS_ONLY = len(sys.argv) > 2
MM, V, FM = pcbnew.ToMM, pcbnew.VECTOR2I_MM, pcbnew.FromMM
F, I1, I2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
b.SetCopperLayerCount(2)
assert not list(b.GetTracks()) and not list(b.Zones()), 'run strip3.py first'

BS = '/Buck-Boost Stuff/'
ALL = [(0.6, 0.6), (W - 0.6, 0.6), (W - 0.6, H - 0.6), (0.6, H - 0.6)]
def rect(x0, y0, x1, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
# net -> (layers, polygon). Power runs wide on F; B stays ground except under the switch nodes.
POURS = {
    'VIN': ([F], [(0.6, 8.5), (4, 8.3), (7, 7), (8, 4), (8.5, 1), (44, 1), (46, 6), (46, 17.3), (38, 17.3), (38, 29.7), (41.5, 29.7), (41.5, 32), (33.5, 32), (33.5, 61.5), (29, 61.5), (29, 65.5), (21.5, 68.5), (12, 68.5), (12, 61.3), (0.6, 61.3)]),
    '/Connectors/VIN_PORT': ([F, B], [(0.6, 61.8), (11.8, 61.8), (11.8, 68.5), (17, 71), (17, 81.4),
                            (8.2, 81.4), (8.2, 77), (7, 74.8), (5, 73.8), (0.6, 73.5)]),
    BS + 'VS_A': ([F], [(36.5, 17.7), (42.8, 17.7), (42.8, 19.6), (47.4, 19.6), (47.4, 30.8), (44, 30.8), (44, 25.4), (36.5, 25.4)]),
    BS + 'VS_L': ([F, B], [(48.4, 24.8), (62, 24.8), (62, 31.5), (48.4, 31.5)]),
    BS + 'VS_B': ([F, B], [(64, 24), (76, 17.7), (83.6, 17.7), (83.6, 19.6), (85.3, 19.6), (85.3, 25.4), (80, 27.5), (70, 35), (64, 35)]),
    BS + 'OUT_CAP': ([F], [(79, 6), (81, 1), (115.5, 1), (116, 6), (118, 8), (123, 8.5), (123, 61), (116.3, 61), (116.3, 55), (98, 55), (98, 32), (83, 32), (83, 29.8), (85.8, 29.8), (85.8, 17.3), (79, 17.3)]),
    'VOUT': ([F], [(106.8, 55.6), (115.8, 55.6), (115.8, 61.6), (123, 61.6), (123, 70.5), (111, 70.5), (111, 61.6), (106.8, 61.6)]),
    '/Connectors/VOUT_PORT': ([F], [(99, 63), (110.3, 63), (110.3, 70.5), (108, 76.6), (99, 76.6)]),
}
# VS_A also goes on B beside the low-side source vias
EXTRA = [(BS + 'VS_A', B, [(35.5, 17.7), (47.4, 17.7), (47.4, 30.8), (43.0, 30.8), (43.0, 25.4), (35.5, 25.4)]),
         ('VOUT', B, [(111, 55.6), (122, 55.6), (122, 70), (111, 70)])]   # under the shunt and fuse; ground passes left of it

def add_zone(net, layer, pts, prio, clear, solid=True):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(b.FindNet(net))
    o = z.Outline()
    o.NewOutline()
    for x, y in pts:
        o.Append(FM(OX + x), FM(OY + y))
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(FM(clear))
    z.SetMinThickness(FM(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(FM(0.3))
    z.SetThermalReliefSpokeWidth(FM(1.2))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    b.Add(z)

for net, (layers, pts) in POURS.items():
    for layer in layers:
        add_zone(net, layer, pts, 2 if 'VS_' in net or 'PORT' in net else 1, 0.4)
for net, layer, pts in EXTRA:
    add_zone(net, layer, pts, 2, 0.4)
for layer in (F, B):
    add_zone('GND', layer, ALL, 0, 0.25)

# ---------------- router ----------------
G = 0.25
NX, NY = int(W / G) + 1, int(H / G) + 1
N = NX * NY
LAYERS = [F, B]
BCOST = 4.0                   # keep the ground plane whole where possible
NL = len(LAYERS)
CLR = 0.205
VIA_D, VIA_DRILL = 0.6, 0.3

def width_of(net):
    n = net.split('/')[-1]
    if net in ('+12V', '+3V3') or n in ('AUX_SW',):
        return 0.5
    if n.endswith('_SW'):
        return 0.8
    if net in ('VIN', 'VOUT'):
        return 0.5
    if n.startswith(('HO_', 'LO_', 'BOOT_')) or 'U201-' in net or 'U202-' in net or 'UA1-HO' in net or 'UA1-LO' in net or 'UB1-HO' in net or 'UB1-LO' in net or n in ('VS_A', 'VS_B'):
        return 0.5
    return 0.2
CLASSES = [0.2, 0.3, 0.5]
FINE = ('U301', 'U203', 'U204', 'U201', 'U202', 'U501', 'J401')

netid = {}
def nid(name):
    return netid.setdefault(name, len(netid) + 1)

# occupancy: 0 free, id = blocked for all nets but id, -1 blocked for all
occ = {w: [bytearray(0)] for w in CLASSES}
occ = {w: [[0] * N for _ in range(NL)] for w in CLASSES}
viaocc = [0] * N

def mark(grid, x0, y0, x1, y1, r, net, rnd=True):
    """Block cells within r of the box (rounded corners)."""
    i0, i1 = max(0, int(math.ceil((x0 - r) / G - 1e-6))), min(NX - 1, int((x1 + r) / G + 1e-6))
    j0, j1 = max(0, int(math.ceil((y0 - r) / G - 1e-6))), min(NY - 1, int((y1 + r) / G + 1e-6))
    for j in range(j0, j1 + 1):
        y = j * G
        dy = max(y0 - y, 0, y - y1)
        for i in range(i0, i1 + 1):
            x = i * G
            dx = max(x0 - x, 0, x - x1)
            if dx * dx + dy * dy >= (r - 1e-4) ** 2:
                continue
            k = j * NX + i
            v = grid[k]
            if v == 0:
                grid[k] = net
            elif v != net:
                grid[k] = -1

def block(x0, y0, x1, y1, layers, net):
    for w in CLASSES:
        for l in layers:
            mark(occ[w][l], x0, y0, x1, y1, CLR + w / 2, net)
    mark(viaocc, x0, y0, x1, y1, CLR + VIA_D / 2, -1)

pads = []   # (ref, num, net, x, y, box, layers)
for f in b.GetFootprints():
    if f.GetReference().startswith('TP'):
        continue
    for p in f.Pads():
        q = p.GetPosition()
        x, y = MM(q.x) - OX, MM(q.y) - OY
        r = p.GetBoundingBox()
        bx = (MM(r.GetLeft()) - OX, MM(r.GetTop()) - OY, MM(r.GetRight()) - OX, MM(r.GetBottom()) - OY)
        net = p.GetNetname()
        hole = p.HasHole()
        cop = p.IsOnLayer(F) or p.IsOnLayer(B)
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            d = MM(p.GetDrillSize().x) / 2 + 0.1
            block(x - d, y - d, x + d, y + d, range(NL), -1)
            continue
        if not cop:
            continue
        layers = list(range(NL)) if hole else [i for i, l in ((0, F), (1, B)) if p.IsOnLayer(l)]
        block(*bx, layers, nid(net) if net else -1)
        if net:
            pads.append((f.GetReference(), p.GetNumber(), net, x, y, bx, layers))

# board edge and mounting holes
for w in CLASSES:
    m = 0.5 + w / 2
    for l in range(NL):
        for j in range(NY):
            for i in range(NX):
                if i * G < m or j * G < m or i * G > W - m or j * G > H - m:
                    occ[w][l][j * NX + i] = -1
for j in range(NY):
    for i in range(NX):
        if i * G < 0.9 or j * G < 0.9 or i * G > W - 0.9 or j * G > H - 0.9:
            viaocc[j * NX + i] = -1
for f in b.GetFootprints():
    if f.GetReference().startswith('H') and f.GetReference() in ('H1', 'H2', 'H3', 'H4'):
        q = f.GetPosition()
        x, y = MM(q.x) - OX, MM(q.y) - OY
        block(x - 3.1, y - 3.1, x + 3.1, y + 3.1, range(NL), -1)

for f in b.GetFootprints():
    if f.GetReference().startswith('NT'):
        q = f.GetPosition()
        x, y = MM(q.x) - OX, MM(q.y) - OY
        mark(viaocc, x - 0.8, y - 0.8, x + 0.8, y + 0.8, 0.4, -1)

def inside(x, y, poly):
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c

# extra cost for cutting through a power pour
penalty = [[0.0] * N for _ in range(NL)]
for net, (layers, poly) in POURS.items():
    ls = [LAYERS.index(x) for x in layers]
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    for j in range(int(min(ys) / G), min(NY, int(max(ys) / G) + 1)):
        for i in range(int(min(xs) / G), min(NX, int(max(xs) / G) + 1)):
            if inside(i * G, j * G, poly):
                for l in ls:
                    penalty[l][j * NX + i] = 6.0
# the switch nodes and their back-side copper are the narrowest power paths: cut them last
for net, l, poly in [(n, LAYERS.index(x), v[1]) for n, v in POURS.items() if 'VS_' in n for x in v[0]] + [(n, LAYERS.index(x), p) for n, x, p in EXTRA]:
    for j in range(NY):
        for i in range(NX):
            if inside(i * G, j * G, poly):
                penalty[l][j * NX + i] = 14.0

DIRS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
VIACOST = 12.0

def pt(k): return V(OX + (k % NX) * G, OY + (k // NX) * G)

viaset = set()
def add_via(k, net):
    if k in viaset: return
    viaset.add(k)
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pt(k)); v.SetWidth(FM(VIA_D)); v.SetDrill(FM(VIA_DRILL))
    v.SetNet(b.FindNet(net)); b.Add(v)

def add_seg(a, c, l, w, net):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(a); t.SetEnd(c); t.SetLayer(LAYERS[l]); t.SetWidth(FM(w))
    t.SetNet(b.FindNet(net)); b.Add(t)

def draw(path, net, w):
    i = 0
    while i < len(path) - 1:
        l, k = path[i]
        l2, k2 = path[i + 1]
        if l2 != l:
            add_via(k, net); i += 1; continue
        d = k2 - k
        j = i + 1
        while j + 1 < len(path) and path[j + 1][0] == l and path[j + 1][1] - path[j][1] == d:
            j += 1
        add_seg(pt(k), pt(path[j][1]), l, w, net)
        i = j

# dynamic occupancy of routed nets: key (grid, cell) -> set of nets; grid = (w, layer) or 'v'
dyn = {(w, l): {} for w in CLASSES for l in range(NL)}
dyn['v'] = {}
hist = [dict() for _ in range(NL)]
disks = {}
def disk(r):
    if r not in disks:
        n = int(r / G) + 1
        disks[r] = [(i, j) for j in range(-n, n + 1) for i in range(-n, n + 1) if (i * i + j * j) * G * G < (r - 1e-4) ** 2]
    return disks[r]

def footprint_cells(path, w):
    """All dynamic cells a routed path reserves."""
    cells = set()
    for n, (l, k) in enumerate(path):
        i, j = k % NX, k // NX
        isvia = (n + 1 < len(path) and path[n + 1][0] != l) or (n > 0 and path[n - 1][0] != l)
        for ww in CLASSES:
            for di, dj in disk(CLR + ww / 2 + w / 2):
                cells.add(((ww, l), (j + dj) * NX + i + di))
            if isvia:
                for di, dj in disk(CLR + ww / 2 + VIA_D / 2):
                    for l2 in range(NL):
                        cells.add(((ww, l2), (j + dj) * NX + i + di))
        for di, dj in disk(CLR + VIA_D / 2 + w / 2):
            cells.add(('v', (j + dj) * NX + i + di))
        if isvia:
            for di, dj in disk(CLR + VIA_D):
                cells.add(('v', (j + dj) * NX + i + di))
    return cells

PEN = [8.0]
def astar(starts, goal_test, h, net, w, limit=400000, dnet=None):
    dnet = net if dnet is None else dnet
    grid = occ[w]
    dl = [dyn[(w, l)] for l in range(NL)]
    dv = dyn['v']
    pen = PEN[0]
    best = {}
    heap = []
    for s in starts:
        best[s] = (0.0, None)
        heapq.heappush(heap, (h(s), 0.0, s))
    n = 0
    while heap:
        _, g, s = heapq.heappop(heap)
        if g > best[s][0]:
            continue
        l, k = s
        if goal_test(l, k):
            path = [s]
            while best[path[-1]][1] is not None:
                path.append(best[path[-1]][1])
            return path[::-1]
        n += 1
        if n > limit:
            return None
        i, j = k % NX, k // NX
        for dx, dy, c in DIRS:
            a, bb = i + dx, j + dy
            if not (0 <= a < NX and 0 <= bb < NY):
                continue
            kk = bb * NX + a
            v = grid[l][kk]
            if v != 0 and v != net:
                continue
            ng = g + c * (1.0 + penalty[l][kk]) * (BCOST if l == 1 else 1.0)
            o = dl[l].get(kk)
            if o and (len(o) > 1 or dnet not in o):
                ng += c * (pen + hist[l].get(kk, 0))
            t = (l, kk)
            if t not in best or ng < best[t][0]:
                best[t] = (ng, s)
                heapq.heappush(heap, (ng + h(t), ng, t))
        if viaocc[k] == 0 or viaocc[k] == net:
            o = dv.get(k)
            extra = 2 * pen + hist[l].get(k, 0) if o and (len(o) > 1 or dnet not in o) else 0.0
            for l2 in range(NL):
                if l2 == l or (grid[l2][k] != 0 and grid[l2][k] != net):
                    continue
                ng = g + VIACOST + extra
                t = (l2, k)
                if t not in best or ng < best[t][0]:
                    best[t] = (ng, s)
                    heapq.heappush(heap, (ng + h(t), ng, t))
    return None

def padcells(p):
    _, _, _, x, y, (x0, y0, x1, y1), layers = p
    mx, my = 0.3 * (x1 - x0), 0.3 * (y1 - y0)
    x0, x1, y0, y1 = x0 + mx, x1 - mx, y0 + my, y1 - my
    out = []
    for j in range(int(math.ceil(y0 / G)), int(y1 / G) + 1):
        for i in range(int(math.ceil(x0 / G)), int(x1 / G) + 1):
            for l in layers:
                out.append((l, j * NX + i))
    if not out:
        k = round(y / G) * NX + round(x / G)
        out = [(l, k) for l in layers]
    return out

failed = []
bynet = {}
for p in pads:
    bynet.setdefault(p[2], []).append(p)
def size(ps): return (max(p[3] for p in ps) - min(p[3] for p in ps)) + (max(p[4] for p in ps) - min(p[4] for p in ps))

# 2) signals with rip-up and reroute
jobs = {}
for net, ps in bynet.items():
    if net == 'GND' or net.startswith('unconnected-'):
        continue
    if net in POURS:
        layers, poly = POURS[net]
        out = [p for p in ps if not inside(p[3], p[4], poly)]
        if out:
            jobs[net] = (size(out) + 50, out, POURS[net])
    elif len(ps) > 1:
        jobs[net] = (size(ps), ps, None)

def route(net):
    """Returns (list of (path, width), list of failed pads)."""
    if net.startswith('GND:'):
        p = jobs[net][1][0]
        gme = nid('GND')
        def ok(l, k, free):
            x, y = (k % NX) * G, (k // NX) * G
            return viaocc[k] in (0, gme) and not (free and dyn['v'].get(k)) and not (p[5][0] - 0.35 < x < p[5][2] + 0.35 and p[5][1] - 0.35 < y < p[5][3] + 0.35)
        for free in (True, False):
            path = astar(padcells(p), lambda l, k: ok(l, k, free), lambda s: 0.0, gme, 0.2, 4000, dnet=nid(net))
            if path:
                l, k = path[-1]
                return [(path + [(1 if l != 1 else 0, k)], 0.2)], []
        return [], [p]
    me = nid(net)
    _, ps, to_pour = jobs[net]
    w = width_of(net)
    fine = any(q[0] in FINE for q in bynet[net])
    if fine:
        w = 0.2
    todo = list(ps)
    conn = set() if to_pour else set(padcells(todo.pop(0)))
    out, bad = [], []
    while todo:
        if to_pour:
            p = todo.pop(0)
            layers, poly = to_pour
            ls = [LAYERS.index(x) for x in layers]
            start = padcells(p)
            goal = lambda l, k: l in ls and inside((k % NX) * G, (k // NX) * G, poly) and occ[0.5][l][k] in (0, me)
            h = lambda s: 0.0
        else:
            cl = list(conn)[::7]
            p = min(todo, key=lambda q: min(abs(q[3] - (k % NX) * G) + abs(q[4] - (k // NX) * G) for _, k in cl))
            todo.remove(p)
            targets = set(padcells(p))
            start = conn
            goal = lambda l, k, T=targets: (l, k) in T
            tx, ty = p[3] / G, p[4] / G
            def h(s, tx=tx, ty=ty):
                dx, dy = abs(s[1] % NX - tx), abs(s[1] // NX - ty)
                return max(0.0, max(dx, dy) + 0.414 * min(dx, dy) - 2)
        ww = w
        path = astar(start, goal, h, me, ww)
        if not path and ww > 0.2:
            ww = 0.2
            path = astar(start, goal, h, me, ww)
        if not path:
            bad.append(p); continue
        out.append((path, ww))
        conn.update(path); conn.update(padcells(p))
    return out, bad

# via arrays for the high-current ground pads, placed before routing
def fanout(boxes, n, reach, keep=()):
    gme = nid('GND')
    cx = sum((a[0] + a[2]) / 2 for a in boxes) / len(boxes)
    cy = sum((a[1] + a[3]) / 2 for a in boxes) / len(boxes)
    cand = []
    for j in range(int((cy - reach) / G), int((cy + reach) / G) + 1):
        for i in range(int((cx - reach) / G), int((cx + reach) / G) + 1):
            x, y = i * G, j * G
            d = min(max(a[0] - x, 0, x - a[2]) + max(a[1] - y, 0, y - a[3]) for a in boxes)
            cand.append((d, (x - cx) ** 2 + (y - cy) ** 2, j * NX + i))
    got = 0
    for d, _, k in sorted(cand):
        if got >= n:
            break
        if viaocc[k] != 0:
            continue
        x, y = (k % NX) * G, (k // NX) * G
        if any(inside(x + dx, y + dy, pl) for pl in [v[1] for n, v in POURS.items() if 'VS_' in n] + [p for n, _, p in EXTRA if 'VS_' in n] for dx in (-0.6, 0.6) for dy in (-0.6, 0.6)):
            continue          # a ground via there punches a hole in a switch-node pour
        if any(math.hypot(max(a[0] - x, 0, x - a[2]), max(a[1] - y, 0, y - a[3])) < 1.6 for a in keep):
            continue          # leave the gate pad a way out
        add_via(k, 'GND')
        for ww in CLASSES:
            for l in range(NL):
                mark(occ[ww][l], x, y, x, y, CLR + ww / 2 + VIA_D / 2, gme)
        mark(viaocc, x, y, x, y, VIA_D + 0.25, -1)
        got += 1
    return got
for q in ('Q202', 'Q204'):
    boxes = [p[5] for p in pads if p[0] == q and p[2] == 'GND']
    print(q, 'source vias', fanout(boxes, 28, 6.0, [p[5] for p in pads if p[0] == q and p[1] == '4']))
for ref in ('C241', 'C248', 'C249', 'C255', 'C243', 'C252', 'C253', 'C257', 'D401', 'D402'):
    boxes = [p[5] for p in pads if p[0] == ref and p[2] == 'GND']
    if boxes:
        print(ref, fanout(boxes, 10 if ref[0] == 'D' else 6, 4.0), end=';  ')
print()

# Protected copper is a hard block, not a cost: in a long run any cost gets paid and the plane is cut to pieces.
GND_CORRIDORS = [   # back side only: the 20 A ground return
    [(14, 66), (28, 66), (45, 36), (45, 28), (33, 28), (33, 38), (14, 62)],      # input connector to Q202
    [(76, 28), (87, 28), (102, 58), (102, 72), (91, 72), (76, 40)],                # Q204 to output connector
    [(14, 70), (112, 70), (112, 81.4), (14, 81.4)]]                              # input to output connector
gme = nid('GND')
for poly in GND_CORRIDORS:
    for j in range(NY):
        for i in range(NX):
            if inside(i * G, j * G, poly):
                k = j * NX + i
                for w in CLASSES:
                    if occ[w][1][k] == 0: occ[w][1][k] = gme
                if viaocc[k] == 0: viaocc[k] = gme
for net, l, poly in [(n, x, v[1]) for n, v in POURS.items() for x in v[0]] + EXTRA:
    me, l = nid(net), LAYERS.index(l)
    escape = [p[5] for p in pads if p[2] != net and l in p[6] and inside(p[3], p[4], poly)]
    for j in range(NY):
        for i in range(NX):
            x, y = i * G, j * G
            if inside(x, y, poly) and not any(a - 2 < x < c + 2 and bb - 2 < y < d + 2 for a, bb, c, d in escape):
                k = j * NX + i
                for w in CLASSES:
                    if occ[w][l][k] == 0: occ[w][l][k] = me
                if viaocc[k] == 0: viaocc[k] = me

# ground drops are jobs too, so they can be moved
gnd = [p for p in bynet.get('GND', []) if len(p[6]) == 1]
for p in gnd:
    jobs['GND:%s.%s@%.2f,%.2f' % (p[0], p[1], p[3], p[4])] = (0, [p], None)

routes, marks = {}, {}
def rip(net):
    for g, k in marks.pop(net, ()):
        o = dyn[g].get(k)
        if o:
            o.discard(nid(net))
            if not o:
                del dyn[g][k]
    routes.pop(net, None)

names = {}
def conflicts(net):
    me = nid(net)
    hit, cells = set(), []
    for path, w in routes[net][0]:
        for n, (l, k) in enumerate(path):
            o = dyn[(w, l)].get(k)
            if o:
                x = o - {me}
                if x:
                    hit |= x; cells.append((l, k))
            if n + 1 < len(path) and path[n + 1][0] != l:
                o = dyn['v'].get(k)
                if o and o - {me}:
                    hit |= o - {me}; cells.append((l, k))
    return {names[h] for h in hit}, cells

if POURS_ONLY:
    jobs = {}
queue = sorted(jobs, key=lambda n: (0.5 if n == '+3V3' else 0 if n.startswith('GND:') and jobs[n][1][0][0] in FINE else 1 if 'ISNS' in n else 2, jobs[n][0]))
for n in queue:
    names[nid(n)] = n
t0 = time.time()
count = 0
while queue and count < 20000 and time.time() - t0 < float(os.environ.get('ROUTE_SECONDS', '540')):
    net = queue.pop(0)
    rip(net)
    routes[net] = route(net)
    c = set()
    for path, w in routes[net][0]:
        c |= footprint_cells(path, w)
    marks[net] = c
    hit, cells = conflicts(net)
    for g, k in c:
        dyn[g].setdefault(k, set()).add(nid(net))
    for l, k in cells:
        hist[l][k] = hist[l].get(k, 0) + 4
    for other in hit:
        rip(other)
        if other not in queue:
            queue.append(other)
    count += 1
    PEN[0] = min(60.0, 8.0 + count / 25.0)
    if count % 100 == 0:
        print('routed', count, 'queue', len(queue), round(time.time() - t0), flush=True)
print('rip-up done after', count, 'routes, unfinished', queue, round(time.time() - t0), flush=True)
for net, (segs, bad) in routes.items():
    for path, w in segs:
        draw(path, 'GND' if net.startswith('GND:') else net, w)
    failed += [(net, p[0], p[1]) for p in bad]
failed += [(n, 'unrouted', '') for n in queue]
for g, d in dyn.items():
    if g == 'v':
        for k in d:
            if 0 <= k < N:
                viaocc[k] = -1

# 3) stitching and power vias
def via_free(k, me):
    return viaocc[k] in (0, me)
count = 0
# power vias are part of the pours: always placed, before any routing (NO_STITCH only skips the ground grid)
for net, (layers, poly) in [(n, v) for n, v in POURS.items() if len(v[0]) > 1] + [(n, ([l], p)) for n, l, p in EXTRA]:
    me = nid(net)
    step = int((1.5 if 'VS_' in net else 3.0) / G)
    for j in range(0, NY, step):
        for i in range(0, NX, step):
            x, y = i * G, j * G
            if all(inside(x + dx, y + dy, poly) for dx in (-0.8, 0.8) for dy in (-0.8, 0.8)) and via_free(j * NX + i, me):
                add_via(j * NX + i, net)
                mark(viaocc, x, y, x, y, CLR + VIA_D, -1)
                count += 1
me = nid('GND')
step = int(3.0 / G)
for j in [] if os.environ.get('NO_STITCH') else range(4, NY, step):
    for i in range(4, NX, step):
        x, y = i * G, j * G
        if viaocc[j * NX + i] in (0, me) and not any(inside(x, y, poly) for _, poly in POURS.values()):
            add_via(j * NX + i, 'GND')
            count += 1
print('stitch vias', count, round(time.time() - t0), flush=True)

# two same-net vias with touching holes: keep one, bridge the other position with stubs
vias = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
gone = []
for i, a in enumerate(vias):
    for c in vias[i + 1:]:
        if c in gone or a in gone or a.GetNetname() != c.GetNetname():
            continue
        d = math.hypot(MM(a.GetPosition().x - c.GetPosition().x), MM(a.GetPosition().y - c.GetPosition().y))
        if d < VIA_DRILL + 0.16:
            if d > 0.01:
                for l in range(NL):
                    add_seg(c.GetPosition(), a.GetPosition(), l, 0.2, a.GetNetname())
            gone.append(c)
for c in gone:
    b.Remove(c)
print('merged vias', len(gone))

# testpoints go wherever their net already runs
def court(f):
    f.BuildCourtyardCaches(); c = f.GetCourtyard(pcbnew.F_CrtYd)
    bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    return (MM(bb.GetLeft()) - OX, MM(bb.GetTop()) - OY, MM(bb.GetRight()) - OX, MM(bb.GetBottom()) - OY)
taken = [court(f) for f in b.GetFootprints() if not f.GetReference().startswith('TP')]
def room(x, y, r=1.1):
    return 1.5 < x < W - 1.5 and 1.5 < y < H - 1.5 and not any(a - r < x < c + r and bb - r < y < d + r for a, bb, c, d in taken)
def clear_F(x, y, me):
    for j in range(int((y - 1.0) / G), int((y + 1.0) / G) + 2):
        for i in range(int((x - 1.0) / G), int((x + 1.0) / G) + 2):
            if (i * G - x) ** 2 + (j * G - y) ** 2 > 0.95 ** 2: continue
            k = j * NX + i
            if occ[0.2][0][k] not in (0, me) or dyn[(0.2, 0)].get(k, set()) - {me}: return False
    return True
def viaclear(x, y):
    return all(math.hypot(MM(v.GetPosition().x) - OX - x, MM(v.GetPosition().y) - OY - y) > 1.15 for v in b.GetTracks() if v.Type() == pcbnew.PCB_VIA_T)
lost = []
for f in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    if not f.GetReference().startswith('TP'): continue
    pad = list(f.Pads())[0]; net = pad.GetNetname(); me = nid(net)
    cands = []
    if net == 'GND':
        cands = [(x * 1.0, y * 1.0) for y in range(30, 70) for x in range(30, 95)]
    elif net in POURS:
        layers, poly = POURS[net]
        cands = [(x * 0.5, y * 0.5) for y in range(4, 160) for x in range(4, 244) if all(inside(x * 0.5 + dx, y * 0.5 + dy, poly) for dx in (-1, 1) for dy in (-1, 1))]
    else:
        for tr in b.GetTracks():
            if tr.Type() == pcbnew.PCB_TRACE_T and tr.GetNetname() == net and tr.GetLayer() == F:
                p0, p1 = tr.GetStart(), tr.GetEnd()
                L = math.hypot(MM(p1.x - p0.x), MM(p1.y - p0.y))
                for n in range(int(L / 0.5) + 1):
                    u = n * 0.5 / L if L else 0
                    cands.append((MM(p0.x + (p1.x - p0.x) * u) - OX, MM(p0.y + (p1.y - p0.y) * u) - OY))
    mine = [(p[3], p[4]) for p in pads if p[2] == net]
    cx, cy = (sum(a for a, _ in cands) / len(cands), sum(a for _, a in cands) / len(cands)) if cands else (62, 45)
    for x, y in sorted(cands, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cy) ** 2):
        if room(x, y) and clear_F(x, y, me) and viaclear(x, y):
            f.SetPosition(V(OX + x, OY + y)); taken.append((x - 1.1, y - 1.1, x + 1.1, y + 1.1))
            if net == 'GND':
                v = pcbnew.PCB_VIA(b); v.SetPosition(V(OX + x + 1.3, OY + y)); v.SetWidth(FM(VIA_D)); v.SetDrill(FM(VIA_DRILL)); v.SetNet(b.FindNet('GND'))
            break
    else:
        lost.append((f.GetReference(), net.split('/')[-1]))
print('testpoints without room', lost)

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(P, b)
shutil.copy('pro.bak', 'openMPPT_v1.3.kicad_pro')
print('FAILED', len(failed), failed[:60])
