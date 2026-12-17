#!/bin/sh
# JLCPCB order files. Usage: sh hardware/tools/scripts/fab.sh  (from the repo root, Git Bash)
set -e
K="/c/Program Files/KiCad/10.0/bin/kicad-cli.exe"
PCB=hardware/KiCad/openMPPT_v1.3.kicad_pcb
SCH=hardware/KiCad/openMPPT_v1.3.kicad_sch
OUT=hardware/KiCad/fab
rm -rf $OUT; mkdir -p $OUT/gerbers
"$K" pcb export gerbers --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask -o $OUT/gerbers/ $PCB
"$K" pcb export drill --format excellon --excellon-units mm --excellon-separate-th -o $OUT/gerbers/ $PCB
(cd $OUT/gerbers && python -c "import zipfile,glob; z=zipfile.ZipFile('../openMPPT_v1.4_gerbers.zip','w',8); [z.write(f) for f in sorted(glob.glob('*'))]")
"$K" sch export bom --fields 'Value,Reference,Footprint,LCSC' --labels 'Comment,Designator,Footprint,LCSC Part #' --group-by 'LCSC,Footprint' --ref-range-delimiter '' --exclude-dnp -o $OUT/openMPPT_v1.4_bom.csv $SCH
"$K" pcb export pos --format csv --units mm --side both --exclude-dnp --smd-only -o $OUT/pos.csv $PCB
python - <<'PY'
import csv
rows = list(csv.DictReader(open('hardware/KiCad/fab/pos.csv', encoding='utf-8')))
w = csv.writer(open('hardware/KiCad/fab/openMPPT_v1.4_cpl.csv', 'w', newline='', encoding='utf-8'))
w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
for r in rows:
    w.writerow([r['Ref'], r['PosX'], r['PosY'], r['Side'].capitalize(), r['Rot']])
PY
rm $OUT/pos.csv
# split the BOM: JLCPCB places the SMD parts, the rest is soldered by hand; net ties and holes are not parts
python - <<'PY'
import csv
smd = {r['Designator'] for r in csv.DictReader(open('hardware/KiCad/fab/openMPPT_v1.4_cpl.csv', encoding='utf-8'))}
rows = list(csv.DictReader(open('hardware/KiCad/fab/openMPPT_v1.4_bom.csv', encoding='utf-8')))
rows = [r for r in rows if r['LCSC Part #'].strip()]
for name, keep in (('bom', True), ('hand_solder', False)):
    w = csv.DictWriter(open('hardware/KiCad/fab/openMPPT_v1.4_%s.csv' % name, 'w', newline='', encoding='utf-8'), rows[0].keys())
    w.writeheader()
    for r in rows:
        refs = [x for x in r['Designator'].split(',') if (x in smd) == keep]
        if refs:
            w.writerow(dict(r, Designator=','.join(refs)))
PY
