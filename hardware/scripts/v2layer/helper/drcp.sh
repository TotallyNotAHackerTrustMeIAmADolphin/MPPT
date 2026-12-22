#!/bin/bash
# drc.sh board : stored-fill DRC summary
S=/tmp/claude-0/s/502923046273/scratchpad
kicad-cli pcb drc "$S/$1/openMPPT_v1.3.kicad_pcb" --severity-all --schematic-parity --format json -o $S/$1/d.json >/dev/null 2>&1
python3 - "$1" <<'P'
import json,collections,sys
d=json.load(open("/tmp/claude-0/s/502923046273/scratchpad/"+sys.argv[1]+"/d.json"))
for k in('violations','unconnected_items','schematic_parity'):print(k,len(d[k]),dict(collections.Counter((v['severity'][0]+':'+v['type']) for v in d[k])))
for v in d['violations']:
    if v['type'] not in('silk_overlap','silk_over_copper','lib_footprint_mismatch','silk_edge_clearance'):
        print(v['type'],v['description'][:110],[ (i['description'][:70],round(i['pos']['x'],2),round(i['pos']['y'],2)) for i in v['items']])
if 1:
    for v in d['unconnected_items']: print([ (i['description'][:70],round(i['pos']['x'],2),round(i['pos']['y'],2)) for i in v['items']])
P
