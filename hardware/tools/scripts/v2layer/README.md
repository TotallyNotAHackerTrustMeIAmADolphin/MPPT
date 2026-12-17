# 2-layer 1 oz redesign (work in progress)

Run with KiCad python on a copy of hardware/KiCad:

1. `kicad-cli sch export netlist --format kicadxml -o net.xml openMPPT_v1.3.kicad_sch`
2. `tosch.py <board> net.xml` (testpoints, connector footprints, pad nets)
3. `place3.py <project dir>` (needs `fix3d.py` beside it)
4. `strip3.py <in board> <out board>` (drop the old 4-layer copper)
5. `route2.py <project dir> [pours]` (`pours` = copper areas only)
