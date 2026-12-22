# Path helper used for the v1.4 board (2026-12-22)

Working scripts, kept so the routing can be repeated or changed. They hold absolute scratch paths and are not a
polished tool; adjust the paths before use. Order of use:

1. `place5.py` places the parts on the unrouted board, `score.py` counts crossings per MCU rotation
2. `exp.py` writes the board geometry, `mkjobs2.py` the connections with widths and costs (`cost2.txt`)
3. `rt.cpp` (build with `g++ -O3 -std=c++17`) finds the paths, `app.py` writes them back
4. `fin.sh` runs stitching, islands (`isl.py`, `bond.sh`), testpoints (`tps.py`) and DRC
5. `post.py`, `power.py`, `patch.py`, `widen.py` are the hand corrections of this board
6. checks: `gnd.py` (ground area), `sens.py` (sense lines beside switching nets), `find.py` (Boardproof finders)
