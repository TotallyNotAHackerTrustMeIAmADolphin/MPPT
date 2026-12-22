#!/bin/bash
# bond.sh dir : join leftover pour islands to the main pour, everything else fixed
cd /tmp/claude-0/s/502923046273/scratchpad; B=$1/openMPPT_v1.3.kicad_pcb
python3 isl.py $B GND VIN | cut -c1-150; mkdir -p $1; python3 exp.py $B $1/g.txt $1.json
python3 - <<P > $1/j.txt
import json
for n,p in json.load(open("$1.json"))[1]:
    if p: print("JOB",n,"ZONE .4 .2 1 1 6 2 0",p[0])
P
cat $1/j.txt; [ -s $1/j.txt ] && ./rt $1/g.txt $1/j.txt $1/r.txt 12 2>&1 | tail -3 && python3 app.py $1 $1 $1/r.txt && python3 isl.py $B GND VIN | cut -c1-150
