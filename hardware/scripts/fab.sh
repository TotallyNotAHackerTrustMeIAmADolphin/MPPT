#!/bin/sh
# JLCPCB order files. Usage: sh hardware/scripts/fab.sh  (from the repo root; Linux or Git Bash)
set -e
K=$(command -v kicad-cli || echo "/c/Program Files/KiCad/10.0/bin/kicad-cli.exe")
PCB=hardware/KiCad/openMPPT.kicad_pcb
SCH=hardware/KiCad/openMPPT.kicad_sch
OUT=hardware/fab
rm -rf $OUT; mkdir -p $OUT/gerbers
"$K" pcb export gerbers --layers F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask -o $OUT/gerbers/ $PCB
"$K" pcb export drill --format excellon --excellon-units mm --excellon-separate-th -o $OUT/gerbers/ $PCB
(cd $OUT/gerbers && python -c "import zipfile,glob; z=zipfile.ZipFile('../openMPPT_v1.4_gerbers.zip','w',8); [z.write(f) for f in sorted(glob.glob('*'))]")
"$K" sch export bom --fields 'Value,Reference,Footprint,LCSC' --labels 'Comment,Designator,Footprint,LCSC Part #' --group-by 'LCSC' --ref-range-delimiter '' --exclude-dnp -o $OUT/openMPPT_v1.4_bom.csv $SCH
"$K" pcb export pos --format csv --units mm --side both --exclude-dnp -o $OUT/pos.csv $PCB
python - <<'PY'
import csv, math
# JLCPCB's models of these packages are turned against KiCad's footprints (seen in their preview, 2026-12-22).
# J404 matters most: the wrong way round, a keyed cable would swap 3.3 V and GND
TURN = {'U301': -90, 'J404': 180, 'J406': -90}
# KiCad puts the origin of these footprints on pin 1, JLCPCB places by the middle: way from pin 1 to the middle in mm
# (x right, y up, footprint not rotated)
MIDDLE = {'CP_Radial_D10.0mm_P5.00mm': (2.5, 0), 'JST_XH_B8B-XH-A_1x08_P2.50mm_Vertical': (8.75, 0),
          'PinSocket_1x08_P2.54mm_Vertical': (0, -8.89)}
# drop unplaced lines (net ties, holes, test points have no LCSC number in the BOM)
bom = [r for r in csv.DictReader(open('hardware/fab/openMPPT_v1.4_bom.csv', encoding='utf-8')) if r['LCSC Part #'].strip()]
# JLCPCB deselects a part whose number is on two lines, so it would not be placed
assert len({r['LCSC Part #'] for r in bom}) == len(bom), 'an LCSC number is on two BOM lines'
with open('hardware/fab/openMPPT_v1.4_bom.csv', 'w', newline='', encoding='utf-8') as f:
    b = csv.DictWriter(f, bom[0].keys())
    b.writeheader()
    b.writerows(bom)
parts = {x for r in bom for x in r['Designator'].split(',')}
rows = [r for r in csv.DictReader(open('hardware/fab/pos.csv', encoding='utf-8')) if r['Ref'] in parts]
assert {r['Ref'] for r in rows} == parts, 'BOM and placement list differ'
w = csv.writer(open('hardware/fab/openMPPT_v1.4_cpl.csv', 'w', newline='', encoding='utf-8'))
w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
for r in rows:
    (x, y), a = MIDDLE.get(r['Package'], (0, 0)), math.radians(float(r['Rot']))
    w.writerow([r['Ref'], round(float(r['PosX']) + x * math.cos(a) - y * math.sin(a), 4),
                round(float(r['PosY']) + x * math.sin(a) + y * math.cos(a), 4),
                r['Side'].capitalize(), (float(r['Rot']) + TURN.get(r['Ref'], 0)) % 360])
PY
rm $OUT/pos.csv
# schematic as PDF for reading without KiCad; the empty config keeps the sheet labels in English
CFG=$(mktemp -d); mkdir "$CFG/10.0"
# kicad-cli crashes on Windows without the library tables in its config
cp "${APPDATA:-$HOME/.config}/kicad/10.0/"*-lib-table "$CFG/10.0/" 2>/dev/null || true
echo '{"system":{"language":"English"}}' > "$CFG/10.0/kicad_common.json"
KICAD_CONFIG_HOME="$CFG" "$K" sch export pdf -o hardware/docs/SCHEMATIC_v1.4.pdf $SCH; rm -r "$CFG"
