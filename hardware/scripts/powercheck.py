"""Copper width (minimum cut, capped at 50 mm) of each high-current path through the filled zones, per layer,
with the board position (mm from the outline corner) of the narrowest point on F.
  python powercheck.py board.kicad_pcb     (KiCad's python)"""
import collections, os, sys, time, pcbnew
PCB = os.path.abspath(sys.argv[1])      # no default: it once measured an old copy in the current folder
print(PCB, 'saved', time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(PCB))))
b = pcbnew.LoadBoard(PCB)
M, G = pcbnew.ToMM, 0.25
fps = {f.GetReference(): f for f in b.GetFootprints()}
PATHS = [('J402', '2', 'F401', '3+4'), ('F401', '1+2', 'Q201', '5+6+7+8'), ('F401', '1+2', 'C202', '1'), ('Q201', '1+2+3', 'R209', '1'),
         ('Q202', '5+6+7+8', 'R209', '1'), ('R209', '2', 'L201', '1'), ('L201', '2', 'Q203', '1+2+3'), ('L201', '2', 'Q204', '5+6+7+8'),
         ('Q203', '5+6+7+8', 'R216', '1'), ('Q203', '5+6+7+8', 'C204', '1'), ('R216', '2', 'F402', '1+2'), ('F402', '3+4', 'J403', '2'),
         ('J402', '1', 'Q202', '1+2+3'), ('J403', '1', 'Q204', '1+2+3'), ('J403', '1', 'J402', '1'), ('Q204', '1+2+3', 'J402', '1')]
fills = collections.defaultdict(list)
for z in b.Zones():
    for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        if z.IsOnLayer(l):
            fills[z.GetNetname(), l].append(z)
cache = {}
def raster(net, layer):
    if (net, layer) not in cache:
        cells = set()
        for z in fills[net, layer]:
            ps = z.GetFilledPolysList(layer)
            bb = z.GetBoundingBox()
            for j in range(int(M(bb.GetTop()) / G), int(M(bb.GetBottom()) / G) + 1):
                for i in range(int(M(bb.GetLeft()) / G), int(M(bb.GetRight()) / G) + 1):
                    if ps.Collide(pcbnew.VECTOR2I_MM(i * G, j * G)):
                        cells.add((i, j))
        cache[net, layer] = cells
    return cache[net, layer]
def pads(ref, num):
    return [p for p in fps[ref].Pads() if p.GetNumber() in num.split('+')]
def near(cells, ps, m=2):
    out = set()
    for p in ps:
        r = p.GetBoundingBox()
        for j in range(int(M(r.GetTop()) / G) - m, int(M(r.GetBottom()) / G) + m + 1):
            for i in range(int(M(r.GetLeft()) / G) - m, int(M(r.GetRight()) / G) + m + 1):
                if (i, j) in cells:
                    out.add((i, j))
    return out
where = []
def cutwidth(cells, src, dst, cap=200):
    """Minimum cut between two cell sets = number of node-disjoint 4-connected lanes (max flow)."""
    used, flow_edge, n = set(), set(), 0      # used: interior cells carrying a lane
    src = src - dst
    while n < cap:
        prev, todo, end = {}, collections.deque(), None
        for c in src:
            prev[c, 0] = None; todo.append((c, 0))     # state (cell, 0=in 1=out)
        while todo and end is None:
            c, side = todo.popleft()
            i, j = c
            nxt = []
            if side == 0:
                if c not in used or c in src or c in dst:
                    nxt.append((c, 1))
                for d in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                    if (d, c) in flow_edge:
                        nxt.append((d, 1))             # undo a lane d -> c
            else:
                if c in used:
                    nxt.append((c, 0))                 # undo the lane through c
                for d in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                    if d in cells and (c, d) not in flow_edge:
                        nxt.append((d, 0))
            for s in nxt:
                if s not in prev:
                    prev[s] = (c, side); todo.append(s)
                    if s[0] in dst:
                        end = s; break
        if end is None:
            break
        s = end
        while prev[s] is not None:
            p = prev[s]
            (c, sc), (d, sd) = p, s
            if c == d:
                used.add(c) if sc == 0 else used.discard(c)
            elif sc == 1:                              # forward edge c -> d
                flow_edge.discard((d, c)) if (d, c) in flow_edge else flow_edge.add((c, d))
            else:                                      # backward over d -> c
                flow_edge.discard((d, c))
            s = p
        n += 1
    cut = [c for c in used if (c, 0) in prev and (c, 1) not in prev] if end is None and n < cap else []
    where.append((min(i for i, _ in cut) * G - 50, max(i for i, _ in cut) * G - 50, min(j for _, j in cut) * G - 40, max(j for _, j in cut) * G - 40) if cut else None)
    return n
for r1, n1, r2, n2 in PATHS:
    net = pads(r1, n1)[0].GetNetname()
    res = []
    for layer, name in [(pcbnew.F_Cu, 'F'), (pcbnew.B_Cu, 'B')] + ([(pcbnew.In1_Cu, 'In1'), (pcbnew.In2_Cu, 'In2')] if net == 'GND' else []):
        cells = raster(net, layer)
        m = 20 if net == 'GND' else 2     # ground enters and leaves through via arrays around the pads
        best = cutwidth(cells, near(cells, pads(r1, n1), m), near(cells, pads(r2, n2), m)) * G
        res.append('%s %s' % (name, best))
    if net != 'GND' and where[-2]:
        res.append('neck x%.0f..%.0f y%.0f..%.0f' % where[-2])
    print('%-10s %s.%s -> %s.%s  cut width mm: %s' % (net.split('/')[-1], r1, n1, r2, n2, ', '.join(res)))
