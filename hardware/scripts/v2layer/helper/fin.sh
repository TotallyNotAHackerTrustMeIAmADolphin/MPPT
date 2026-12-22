#!/bin/bash
# fin.sh base routes outdir
cd /tmp/claude-0/s/502923046273/scratchpad; rm -rf $3; python3 app.py $1 $3 $2; python3 stitch.py $3/openMPPT_v1.3.kicad_pcb 8; ./bond.sh $3; python3 gnd.py $3/openMPPT_v1.3.kicad_pcb
python3 tps.py $3/openMPPT_v1.3.kicad_pcb $3/openMPPT_v1.3.kicad_pcb | grep NO
./drcp.sh $3
