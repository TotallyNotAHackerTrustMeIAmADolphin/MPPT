"""Placement changes before hand routing (2026-12-22). Run once from hardware/KiCad."""
import pcbnew
P = 'openMPPT_v1.3.kicad_pcb'
b = pcbnew.LoadBoard(P)
MOVES = {            # ref: x, y, angle, bottom
    'C506': (139.6, 98.5, 0, False),    # SY8120 input cap: was 36 mm from its pin
    'R212': (147.75, 75.0, 180, False), # V_OUT divider: pad 1 inside the OUT_CAP area nearest the MCU
    'R223': (97.2, 61.6, 0, True),      # snubbers, not fitted: bottom side, across the VS_A / VS_B copper edge
    'C258': (101.2, 61.6, 0, True),
    'R224': (127.4, 57.2, 90, True),
    'C259': (127.4, 53.2, 90, True)}
for ref, (x, y, a, bot) in MOVES.items():
    f = b.FindFootprintByReference(ref)
    if f.IsFlipped() != bot:
        f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    f.SetPosition(pcbnew.VECTOR2I(round(x * 1e6), round(y * 1e6))); f.SetOrientationDegrees(a)
    print(ref, [(p.GetNumber(), p.GetNetname().split('/')[-1], p.GetPosition().x / 1e6, p.GetPosition().y / 1e6) for p in f.Pads()])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(P, b)
