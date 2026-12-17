"""Route the signals of a poured board with Freerouting. Run with KiCad's python:
python freeroute.py <in.kicad_pcb> <out.kicad_pcb> [passes]
<in> comes from route2.py in pours mode (NO_STITCH=1): pours and ground source vias, no tracks."""
import pcbnew, sys, os, subprocess, runpy

JAVA = os.environ.get('JAVA', r'C:\Users\smeyerc\tools\temurin-25\jdk-25.0.5+8-jre\bin\java.exe')
JAR = os.environ.get('FREEROUTING', r'C:\Users\smeyerc\Documents\boardproof\.tools\freerouting-2.5.0\freerouting-2.5.0.jar')
SRC, OUT = sys.argv[1], sys.argv[2]
PASSES = sys.argv[3] if len(sys.argv) > 3 else '40'
OX, OY = 50, 40
# measurement and data lines: routed first on their own (ONLY_SENSE=1), then locked for every later stage
SENSE = ('OSC_', 'ISNS', '_SENSE', 'NTC_', 'USB_D', '(U203-OUT)', '(U204-OUT)')
ONLY_SENSE = os.environ.get('ONLY_SENSE') == '1'
def is_sense(net): return any(k in net for k in SENSE)
r2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'route2.py')
src = open(r2, encoding='utf-8').read()
g = dict(W=124, H=82, F=pcbnew.F_Cu, B=pcbnew.B_Cu)
exec(src[src.index('BS = '):src.index('def add_zone')], g)
i = src.index('GND_CORRIDORS = [')
exec(src[i:src.index('gme = nid', i)], g)

b = pcbnew.LoadBoard(SRC)
FM = pcbnew.FromMM
def keepout(layer, pts):
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetLayer(layer)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False); z.SetDoNotAllowZoneFills(False)
    o = z.Outline(); o.NewOutline()
    for x, y in pts:
        o.Append(FM(OX + x), FM(OY + y))
    b.Add(z)
for poly in g['GND_CORRIDORS']:
    keepout(pcbnew.B_Cu, poly)
# power copper is off limits too, except close to other nets' pads so they can get out
def rect(x0, y0, x1, y1):
    q = pcbnew.SHAPE_POLY_SET(); q.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        q.Append(int(x), int(y))
    return q
pads = [p for f in b.GetFootprints() if not f.GetReference().startswith('TP') for p in f.Pads()]
for net, layer, pts in [(n, l, v[1]) for n, v in g['POURS'].items() for l in v[0]] + g['EXTRA']:
    q = pcbnew.SHAPE_POLY_SET(); q.NewOutline()
    for x, y in pts:
        q.Append(FM(OX + x), FM(OY + y))
    for p in pads:
        if p.GetNetname() != net and p.IsOnLayer(layer):
            r = p.GetBoundingBox(); m = FM(1.0)
            q.BooleanSubtract(rect(r.GetLeft() - m, r.GetTop() - m, r.GetRight() + m, r.GetBottom() + m))
    q.Fracture()
    for i in range(q.OutlineCount()):
        o = q.COutline(i)
        keepout(layer, [(pcbnew.ToMM(o.CPoint(k).x) - OX, pcbnew.ToMM(o.CPoint(k).y) - OY) for k in range(o.PointCount())])
for f in b.GetFootprints():              # testpoints are parked off the board; they go onto a route later
    if f.GetReference().startswith('TP'):
        for q in f.Pads():
            q.SetNetCode(0)
if os.environ.get('LOCK', '1') == '1':          # second stage: LOCK=0 lets it rip up its own first-stage tracks
    for t in b.GetTracks():
        t.SetLocked(True)
for t in b.GetTracks():
    if is_sense(t.GetNetname()):
        t.SetLocked(True)
if ONLY_SENSE:                                  # every other net is just an obstacle in this stage
    for f in b.GetFootprints():
        for q in f.Pads():
            if not is_sense(q.GetNetname()):
                q.SetNetCode(0)
base = OUT[:-len('.kicad_pcb')]
# without the top ground pour in the DSN, every ground pad gets its own via to the back plane
for z in [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetNetname() == 'GND' and z.IsOnLayer(pcbnew.F_Cu)]:
    b.Remove(z)
pcbnew.ExportSpecctraDSN(b, base + '.dsn')
with open(base + '.log', 'w') as log:
    subprocess.run([JAVA, '-jar', JAR, '--gui.enabled=false', '-de', base + '.dsn', '-do', base + '.ses', '-mp', PASSES, '-l', 'en'],
                   stdout=log, stderr=subprocess.STDOUT, check=True)
c = pcbnew.LoadBoard(SRC)
tps = [f for f in c.GetFootprints() if f.GetReference().startswith('TP')]
pcbnew.ImportSpecctraSES(c, base + '.ses')
for t in c.GetTracks():                        # Freerouting necks below the fab minimum at fine pitch
    if t.Type() == pcbnew.PCB_TRACE_T and t.GetWidth() < FM(0.2):
        t.SetWidth(FM(0.2))
pcbnew.ZONE_FILLER(c).Fill(c.Zones())
# ground stitching: a via wherever both ground pours have room
gnd = c.FindNet('GND')
fills = {l: [z.GetFilledPolysList(l) for z in c.Zones() if z.GetNetname() == 'GND' and z.IsOnLayer(l)] for l in (pcbnew.F_Cu, pcbnew.B_Cu)}
holes = [(t.GetPosition().x, t.GetPosition().y) for t in c.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
holes += [(p.GetPosition().x, p.GetPosition().y) for f in c.GetFootprints() for p in f.Pads() if p.HasHole()]
n = 0
for j in range(2, 81, 3) if os.environ.get('STITCH', '1') == '1' else []:
    for i in range(2, 123, 3):
        x, y = FM(OX + i), FM(OY + j)
        ring = [pcbnew.VECTOR2I(int(x + dx), int(y + dy)) for dx, dy in ((0, 0), (FM(.55), 0), (-FM(.55), 0), (0, FM(.55)), (0, -FM(.55)), (FM(.4), FM(.4)), (-FM(.4), -FM(.4)), (FM(.4), -FM(.4)), (-FM(.4), FM(.4)))]
        if all(any(z.Collide(q) for z in fills[l]) for l in fills for q in ring) and all((x - a) ** 2 + (y - bb) ** 2 > FM(1.5) ** 2 for a, bb in holes):
            v = pcbnew.PCB_VIA(c); v.SetPosition(pcbnew.VECTOR2I(int(x), int(y))); v.SetWidth(FM(0.6)); v.SetDrill(FM(0.3)); v.SetNet(gnd); c.Add(v); n += 1
print('stitch vias', n)
pcbnew.ZONE_FILLER(c).Fill(c.Zones())
pcbnew.SaveBoard(OUT, c)
print('tracks', len(c.GetTracks()))
