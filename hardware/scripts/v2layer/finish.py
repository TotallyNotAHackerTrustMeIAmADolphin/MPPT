"""Close what Freerouting left open, without rerouting the board. Run with KiCad's python:
python finish.py <in.kicad_pcb> <out.kicad_pcb>
Grid A* between the unconnected copper clusters of each net; signal tracks in the way are
ripped up at a rising price and rerouted. Testpoints are left alone (parked off the board)."""
import pcbnew, sys, os, math, heapq, random, time, collections

G, W, H = 0.127, 124.0, 82.0
NX, NY = int(W / G) + 1, int(H / G) + 1
N = NX * NY
OX, OY = 50, 40
CLR, VIA_R, EDGE = 0.181, 0.3, 0.45
LAYERS = [pcbnew.F_Cu, pcbnew.B_Cu]
random.seed(1)

here = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(here, 'route2.py'), encoding='utf-8').read()
g = dict(W=124, H=82, F=pcbnew.F_Cu, B=pcbnew.B_Cu)
exec(src[src.index('BS = '):src.index('def add_zone')], g)
i = src.index('GND_CORRIDORS = [')
exec(src[i:src.index('gme = nid', i)], g)

b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
mm = lambda v: v / 1e6
XY = lambda p: (mm(p.x) - OX, mm(p.y) - OY)
V = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))

def width_of(net):
    short = net.split('/')[-1]
    return 0.3 if short.startswith(('VIN', 'VS_', 'OUT_CAP', '+12V', 'VOUT')) else 0.2

def cells_disc(x, y, r):
    for j in range(max(0, int((y - r) / G)), min(NY, int((y + r) / G) + 2)):
        for i in range(max(0, int((x - r) / G)), min(NX, int((x + r) / G) + 2)):
            if (i * G - x) ** 2 + (j * G - y) ** 2 <= r * r:
                yield j * NX + i

def cells_seg(x0, y0, x1, y1, r):
    dx, dy = x1 - x0, y1 - y0
    L2 = dx * dx + dy * dy
    for j in range(max(0, int((min(y0, y1) - r) / G)), min(NY, int((max(y0, y1) + r) / G) + 2)):
        for i in range(max(0, int((min(x0, x1) - r) / G)), min(NX, int((max(x0, x1) + r) / G) + 2)):
            x, y = i * G, j * G
            t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / L2)) if L2 else 0.0
            if (x - x0 - t * dx) ** 2 + (y - y0 - t * dy) ** 2 <= r * r:
                yield j * NX + i

def cells_rect(x0, y0, x1, y1, r):
    for j in range(max(0, int((y0 - r) / G)), min(NY, int((y1 + r) / G) + 2)):
        for i in range(max(0, int((x0 - r) / G)), min(NX, int((x1 + r) / G) + 2)):
            x, y = i * G, j * G
            if math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)) <= r:
                yield j * NX + i

def inside(x, y, poly):
    c, n = False, len(poly)
    for k in range(n):
        (ax, ay), (bx, by) = poly[k], poly[(k + 1) % n]
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            c = not c
    return c

# ---------------------------------------------------------------- pads (never move)
pads = []      # (net, layers, box, x, y, pad, hole)
for f in b.GetFootprints():
    q = f.GetPosition()
    if f.GetReference().startswith('TP') and not (0 < mm(q.x) - OX < W and 0 < mm(q.y) - OY < H):
        continue          # parked off the board until the routing is finished
    for p in f.Pads():
        r = p.GetBoundingBox()
        box = (mm(r.GetLeft()) - OX, mm(r.GetTop()) - OY, mm(r.GetRight()) - OX, mm(r.GetBottom()) - OY)
        ls = [l for l, L in enumerate(LAYERS) if p.IsOnLayer(L)]
        x, y = XY(p.GetPosition())
        pads.append((p.GetNetname(), ls, box, x, y, p, p.HasHole()))

# radius per use: 0 track 0.2, 1 track 0.3, 2 via
RAD = [CLR + 0.1, CLR + 0.15, CLR + VIA_R]
hard = [[dict() for l in LAYERS] for u in range(3)]     # cell -> net, or '' for nobody
def put(u, l, k, net):
    old = hard[u][l].get(k)
    hard[u][l][k] = net if old is None or old == net else ''

for net, ls, box, x, y, p, hole in pads:
    for u, r in enumerate(RAD):
        for l in (range(2) if hole else ls):
            for k in cells_rect(*box, r):
                put(u, l, k, net or '')
        if u == 2:                                  # no via inside any pad, own net included
            for l in ls:
                for k in cells_rect(*box, 0.25):
                    hard[2][l][k] = ''
for u, r in enumerate(RAD):
    for l in range(2):
        e = EDGE + r - CLR
        for j in range(NY):
            for i in range(NX):
                if i * G < e or j * G < e or i * G > W - e or j * G > H - e:
                    hard[u][l][j * NX + i] = ''

# power copper is off limits (except next to other nets' pads); the ground return costs extra
price = [dict(), dict()]
for poly in g['GND_CORRIDORS']:
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    for k in cells_rect(min(xs), min(ys), max(xs), max(ys), 0):
        if inside((k % NX) * G, (k // NX) * G, poly):
            price[1][k] = 3.0
for net, l, poly in [(n, x, v[1]) for n, v in g['POURS'].items() for x in v[0]] + g['EXTRA']:
    l = LAYERS.index(l)
    free = set()
    for q in pads:
        if q[0] != net and l in q[1]:
            free.update(cells_rect(*q[2], 1.0))
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    for k in cells_rect(min(xs), min(ys), max(xs), max(ys), 0):
        if k not in free and inside((k % NX) * G, (k // NX) * G, poly):
            for u in range(3):
                if hard[u][l].get(k) is None:
                    hard[u][l][k] = net

# ---------------------------------------------------------------- tracks and vias (movable)
soft = [[collections.defaultdict(set) for l in LAYERS] for u in range(3)]
items = {}      # id -> (net, track object, cells[(u,l,k)], fixed)
serial = [0]
power_nets = set(g['POURS'])

def add_item(t):
    net = t.GetNetname()
    via = t.Type() == pcbnew.PCB_VIA_T
    x0, y0 = XY(t.GetStart())
    x1, y1 = (x0, y0) if via else XY(t.GetEnd())
    hw = VIA_R if via else mm(t.GetWidth()) / 2
    ls = [0, 1] if via else [LAYERS.index(t.GetLayer())]
    serial[0] += 1
    sid = serial[0]
    cells = []
    fixed = via and net in power_nets
    for u, r in enumerate((CLR + 0.1, CLR + 0.15, CLR + VIA_R)):
        for k in cells_seg(x0, y0, x1, y1, r + hw):
            for l in (range(2) if via else ls):
                if fixed:
                    put(u, l, k, net)
                else:
                    soft[u][l][k].add(sid)
                    cells.append((u, l, k))
    items[sid] = (net, t, cells, fixed)

for t in list(b.GetTracks()):
    add_item(t)

def rip(sid):
    net, t, cells, fixed = items.pop(sid)
    for u, l, k in cells:
        soft[u][l][k].discard(sid)
    dead.append(t)      # removed just before saving: b.Remove() breaks KiCad's swig types for later calls

dead = []

if len(sys.argv) > 3:      # a DRC report: the tracks and vias it complains about are ripped and rerouted
    import json
    bad = {i['uuid'] for v in json.load(open(sys.argv[3], encoding='utf-8'))['violations'] for i in v['items']}
    drop = [sid for sid, it in items.items() if it[1].m_Uuid.AsString() in bad and not it[3]]
    for sid in drop:
        rip(sid)
    print('ripped', len(drop), 'violating pieces', flush=True)

# ---------------------------------------------------------------- connectivity
zone_fills = collections.defaultdict(list)     # net -> [(layer, outline chain, poly set, index)]
def read_zones():
    zone_fills.clear()
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for l, L in enumerate(LAYERS):
            if z.IsOnLayer(L):
                ps = z.GetFilledPolysList(L)
                for n in range(ps.OutlineCount()):
                    zone_fills[z.GetNetname()].append((l, ps.COutline(n), ps, n))
read_zones()

def clusters(net):
    """Union-find over the net's copper. Returns a list of clusters (lists of nodes) that hold a pad."""
    nodes = []      # (kind, layers, obj)
    for q in pads:
        if q[0] == net:
            nodes.append(('pad', q[1], q))
    for sid, it in items.items():
        if it[0] == net:
            t = it[1]
            via = t.Type() == pcbnew.PCB_VIA_T
            nodes.append(('via', [0, 1], t) if via else ('seg', [LAYERS.index(t.GetLayer())], t))
    for z in zone_fills.get(net, []):
        nodes.append(('zone', [z[0]], z))
    par = list(range(len(nodes)))
    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    def points(n):
        k, ls, o = n
        if k == 'pad':
            return [(o[3], o[4])]
        if k == 'via':
            return [XY(o.GetPosition())]
        if k == 'seg':
            return [XY(o.GetStart()), XY(o.GetEnd())]
        return []
    def hit(n, x, y):
        k, ls, o = n
        if k == 'pad':
            return o[2][0] - 0.01 <= x <= o[2][2] + 0.01 and o[2][1] - 0.01 <= y <= o[2][3] + 0.01
        if k == 'via':
            vx, vy = XY(o.GetPosition())
            return math.hypot(x - vx, y - vy) <= VIA_R
        if k == 'seg':
            (ax, ay), (bx, by) = XY(o.GetStart()), XY(o.GetEnd())
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L2)) if L2 else 0.0
            return math.hypot(x - ax - t * dx, y - ay - t * dy) <= mm(o.GetWidth()) / 2 + 0.005
        return o[2].Collide(V(x, y))
    for a, n in enumerate(nodes):
        for x, y in points(n):
            for c, m in enumerate(nodes):
                if c != a and set(n[1]) & set(m[1]) and find(a) != find(c) and hit(m, x, y):
                    par[find(a)] = find(c)
    out = collections.defaultdict(list)
    for a, n in enumerate(nodes):
        out[find(a)].append(n)
    return [c for c in out.values() if any(n[0] == 'pad' for n in c)]

def cells_of(cluster):
    out = set()
    for kind, ls, o in cluster:
        if kind == 'pad':
            x0, y0, x1, y1 = o[2]
            sx, sy = min(0.1, (x1 - x0) / 4), min(0.1, (y1 - y0) / 4)
            ks = list(cells_rect(x0 + sx, y0 + sy, x1 - sx, y1 - sy, 0)) or list(cells_disc(o[3], o[4], G))
        elif kind == 'via':
            ks = list(cells_disc(*XY(o.GetPosition()), 0.15))
        elif kind == 'seg':
            ks = list(cells_seg(*XY(o.GetStart()), *XY(o.GetEnd()), G * 0.75))
        else:
            continue
        out.update((l, k) for l in ls for k in ks)
    return out

# ---------------------------------------------------------------- search
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
history = collections.defaultdict(float)

def search(net, starts, goals, pen):
    wide = 1 if width_of(net) > 0.25 else 0
    H_, S_ = hard[wide], soft[wide]
    goal_xy = [((k % NX), (k // NX)) for _, k in list(goals)[::max(1, len(goals) // 40)]]
    def h(k):
        x, y = k % NX, k // NX
        best = 1e9
        for gx, gy in goal_xy:
            dx, dy = abs(x - gx), abs(y - gy)
            d = max(dx, dy) + 0.414 * min(dx, dy)
            if d < best:
                best = d
        return best
    dist, prev, heap = {}, {}, []
    for l, k in starts:
        dist[(l, k, -1)] = 0.0
        heapq.heappush(heap, (h(k), 0.0, l, k, -1))
    def cost_of(u, l, k):
        ids = (soft[u][l].get(k) if u == 2 else S_[l].get(k))
        if not ids:
            return 0.0
        nets = {items[s][0] for s in ids} - {net}
        return pen * (1 + history[(l, k)]) if nets else 0.0
    n_exp = 0
    while heap:
        _, d, l, k, dr = heapq.heappop(heap)
        if d > dist[(l, k, dr)]:
            continue
        if (l, k) in goals:
            path, s = [], (l, k, dr)
            while s is not None:
                path.append((s[0], s[1]))
                s = prev.get(s)
            return path[::-1]
        n_exp += 1
        if n_exp > 900000:
            break
        x, y = k % NX, k // NX
        moves = []
        for nd, (dx, dy) in enumerate(DIRS):
            turn = 0 if dr < 0 else min((nd - dr) % 8, (dr - nd) % 8)
            if turn > 2:
                continue
            X, Y = x + dx, y + dy
            if 0 <= X < NX and 0 <= Y < NY:
                moves.append((l, Y * NX + X, nd, (1.414 if dx and dy else 1.0) + 0.35 * turn))
        o = 1 - l
        vias_ok = hard[2][0].get(k) in (None, net) and hard[2][1].get(k) in (None, net)
        if vias_ok:
            moves.append((o, k, -1, 14.0 + cost_of(2, 0, k) * 3 + cost_of(2, 1, k) * 3))
        for L, K, nd, step in moves:
            if nd >= 0:
                own = H_[L].get(K)
                if own is not None and own != net and (L, K) not in goals and (L, K) not in starts:
                    continue
                step += cost_of(wide, L, K) * (1.414 if nd % 2 else 1.0)
                if K in price[L]:
                    step += price[L][K]
            nd_ = d + step
            s = (L, K, nd)
            if nd_ < dist.get(s, 1e18):
                dist[s] = nd_
                prev[s] = (l, k, dr)
                heapq.heappush(heap, (nd_ + h(K), nd_, L, K, nd))
    return None

def emit(net, path):
    """path of (layer, cell) -> tracks and vias; returns the ids of what had to be ripped."""
    w = width_of(net)
    ni = b.FindNet(net)
    victims = set()
    wide = 1 if w > 0.25 else 0
    for n, (l, k) in enumerate(path):
        for s in soft[wide][l].get(k, ()):
            if items[s][0] != net:
                victims.add(s)
                history[(l, k)] += 0.5
        if n and path[n - 1][0] != l:
            for L in (0, 1):
                for s in soft[2][L].get(k, ()):
                    if items[s][0] != net:
                        victims.add(s)
    hurt = {items[s][0] for s in victims}
    for s in victims:
        rip(s)
    pt = lambda k: V((k % NX) * G, (k // NX) * G)
    start = 0
    new = []
    for n in range(1, len(path)):
        (l0, k0), (l1, k1) = path[n - 1], path[n]
        if l0 != l1:
            if n - 1 > start:
                new.append(('seg', l0, path[start][1], k0))
            new.append(('via', 0, k0, k0))
            start = n
        elif n + 1 == len(path) or path[n + 1][0] != l1 or path[n + 1][1] - k1 != k1 - k0:
            new.append(('seg', l1, path[start][1], k1))
            start = n
    for kind, l, a, c in new:
        if kind == 'via':
            t = pcbnew.PCB_VIA(b)
            t.SetPosition(pt(a)); t.SetWidth(pcbnew.FromMM(2 * VIA_R)); t.SetDrill(pcbnew.FromMM(0.3))
        else:
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pt(a)); t.SetEnd(pt(c)); t.SetWidth(pcbnew.FromMM(w)); t.SetLayer(LAYERS[l])
        t.SetNet(ni)
        b.Add(t)
        add_item(t)
    return hurt

# ---------------------------------------------------------------- main loop
nets = sorted({q[0] for q in pads if q[0] and not q[0].startswith('unconnected-')})
queue = collections.deque()
for net in nets:
    if len(clusters(net)) > 1:
        queue.append(net)
print('open nets', len(queue), flush=True)
t0, done, tries = time.time(), 0, collections.Counter()
LIMIT = float(os.environ.get('FINISH_SECONDS', '1100'))
failed = set()
while queue and time.time() - t0 < LIMIT:
    net = queue.popleft()
    cs = clusters(net)
    if len(cs) < 2:
        continue
    cs.sort(key=len)
    starts = cells_of(cs[0])
    goals = set()
    for c in cs[1:]:
        goals |= cells_of(c)
    tries[net] += 1
    path = search(net, starts, goals - starts, min(400.0, 12.0 * 1.35 ** tries[net]))
    if path is None:
        print('no path', net, 'from', [(o[0], o[2][3].__round__(1), o[2][4].__round__(1)) for o in cs[0] if o[0] == 'pad'][:3], flush=True)
        failed.add(net)
        continue
    for other in emit(net, path):
        if other not in queue:
            queue.append(other)
    queue.append(net)          # more than two clusters, or check that it really joined
    done += 1
    if tries[net] > 40:
        queue.remove(net); failed.add(net)
    if done % 25 == 0:
        print('routes', done, 'queued', len(queue), round(time.time() - t0), flush=True)

# dead ends left behind by the rip-up: a track end that touches nothing else of its net
def anchored(net, x, y, l, me):
    for q in pads:
        if q[0] == net and l in q[1] and q[2][0] - 0.01 <= x <= q[2][2] + 0.01 and q[2][1] - 0.01 <= y <= q[2][3] + 0.01:
            return True
    for sid, it in by_net[net].items():
        if sid == me:
            continue
        t = it[1]
        if t.Type() == pcbnew.PCB_VIA_T:
            vx, vy = XY(t.GetPosition())
            if math.hypot(x - vx, y - vy) <= VIA_R:
                return True
        elif t.GetLayer() == LAYERS[l]:
            (ax, ay), (bx, by) = XY(t.GetStart()), XY(t.GetEnd())
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            u = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L2)) if L2 else 0.0
            if math.hypot(x - ax - u * dx, y - ay - u * dy) <= mm(t.GetWidth()) / 2 + 0.005:
                return True
    return any(zl == l and ps.Collide(V(x, y)) for zl, _, ps, _ in zone_fills.get(net, []))

removed = 0
again = True
while again:
    again = False
    by_net = collections.defaultdict(dict)
    for sid, it in items.items():
        by_net[it[0]][sid] = it
    for sid in list(items):
        net, t, _, fixed = items[sid]
        if fixed or t.Type() == pcbnew.PCB_VIA_T:
            continue
        l = LAYERS.index(t.GetLayer())
        if not all(anchored(net, *XY(p), l, sid) for p in (t.GetStart(), t.GetEnd())):
            rip(sid); del by_net[net][sid]; removed += 1; again = True

left = [(n, len(clusters(n))) for n in nets]
left = [(n.split('/')[-1], c - 1) for n, c in left if c > 1]
print('routes', done, 'stubs removed', removed, 'failed', sorted(failed))
print('still open', sum(c for _, c in left), left)
for t in dead:
    b.Remove(t)
pcbnew.SaveBoard(sys.argv[2], b)
b = pcbnew.LoadBoard(sys.argv[2])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(sys.argv[2], b)
