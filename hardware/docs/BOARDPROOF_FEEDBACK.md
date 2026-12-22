# Boardproof feedback log (from the MPPT audit, issues #14–#18)

Delivered 2026-12-16 by SendMessage to the session named "boardproof" (items 1–21).
Format: type · tool · what I did → what happened → what I expected.

1. UX · project_open · opened openMPPT_v1.3.kicad_pro → `references` comes back lexically sorted (C1, C10, C11 … C2) as one 193-entry list → natural sort, plus a per-prefix count (C:n, R:n …).
2. UX · project_open · symbol_count 193 vs footprint_count 137 with no explanation of the gap → a breakdown (power symbols, DNP, missing footprints).
3. Good · project_open · the gate line ("NOT_RUN … call verify_board") makes the next step obvious.
4. Workflow · (cross-session) · Boardproof had no running session to report to → a `report_feedback` tool in Boardproof itself (writes to its issue tracker or a feedback file) would let any client session report bugs without a live BP session.
5. UX · sch_run_erc / pcb_run_drc / check_bom_against_lcsc · ran each on the 193-symbol project → every result was 150–450 KB and overflowed the client's tool-output limit, so I had to parse saved files with a script → add `summary=true` (counts by type/severity + only errors) or a `max_items` cap; the ERC `groups` don't shrink the output because `violations` is always sent in full.
6. UX · sch_run_erc · descriptions come back in KiCad's UI language (German here: "Pins vom Typ Unspecified …") → run kicad-cli with LANG=C / force English so agents and logs see stable text.
7. Bug/infra · search_parts · only provider registered is LCSC and it returns 500 (Akamai bot protection) → search is unusable; check_bom_against_lcsc stock lookups stop after 3 failures. Needs a working provider (Nexar/Digi-Key keys documented, or JLCPCB's own parts API) or a clear "no provider configured" at load time.
8. Feature · check_bom_against_lcsc · local JLCPCB index has only 889 parts (21 extended) → 44/137 lines "unknown". The index is too small to judge Extended parts; a bigger index or on-demand lookup per LCSC number would help.
9. Feature · audit · no tool reports electrical-stress checks (cap voltage rating vs net max voltage, FET V_DS vs rail). I checked 80 V FETs on an 80 V rail by hand, and by hand I also *wrongly* flagged C28233 as 50 V (it is 100 V, Samsung code C): a rating lookup from the part database would have avoided both the miss and the false alarm. A `check_voltage_ratings(net_max_v={...})` tool using LCSC specs would catch these.
10. Feature · audit · no tool lists nets with a single connection / floating passive pins as a schematic-design finding (U4's VIN net fed by nothing). ERC hides this among 350 warnings; a "nets driven by nothing / single-pin nets" report would surface it.
11. UX · check_bom_against_lcsc · ERROR line for D7 package mismatch was hard to find: `placed_symbols` is a count, error details are in `lines` as text → put findings in a structured `errors[]` list.
12. UX · client · load_toolset leaves the new tools deferred in Claude Code, so every toolset costs an extra ToolSearch round trip (client-side, but worth documenting in the BP README).
13. Feature · new check · the two worst bugs in the design were found by subagents reading netlists, not by any BP tool: (a) Q1–Q4 symbols have pins 1–5 only, so footprint pads 6–8 + exposed drain pad have no net; (b) leg-B FETs Q3/Q4 have drain and source swapped. → `check_symbol_pad_coverage` (every copper pad of a footprint gets a net, flag same-number pads left unconnected) and a power-stage topology check (half-bridge: high-side S = low-side D = switch node; low-side S = GND).
14. Bug · compare_footprints_to_library · rejects every easyeda2kicad footprint file as "not a footprint file" (old s-expression header), while validate_klc reads the same file fine → accept the older format or say which header it expected.
15. Feature · fetch_datasheet · LCSC datasheet URL blocked (bot protection), no fallback → try the manufacturer URL from the symbol's Datasheet field, or the JLCPCB mirror.
16. UX · check_bom_against_lcsc · reads only the `LCSC` field; this project also uses `LCSC Part` and `Supplier Part`, so 34 parts showed as missing → accept field aliases and report which field each number came from. It also ignores the MPN field, and never compares value/voltage against the LCSC part.
17. UX · sch_run_erc · for several lib_symbol_mismatch errors the reported sheet is wrong (power-stage parts reported under "MCU Stuff"); characters in German text come back garbled.
18. Bug · load_toolset("sourcing") · answered `already_loaded` while the tools were still deferred in the client → report the real state, or document that the client must fetch them.
19. Feature · filter_parts / list_part_filters · refuse without a multi-GB local jlcparts index; no lightweight online parametric search ("100 V N-FET, Rds<5 mΩ, TDSON-8, in stock") → an online fallback.
20. Feature · datasheet parameters · no helper extracts power-device parameters (MOSFET Qg/Qrr/Qoss/Rth/SOA; driver UVLO, prop delay, recommended VBS, source/sink current). The project's own CALCULATIONS.typ read the IRS21867 UVLO volts as amps; plain pdftotext garbles these tables too.
21. Feature · simulation · BP's simulation toolset (compare_spice_netlist) assumes an existing SPICE netlist; there is no path from a KiCad power stage to a runnable LTspice testbench (FET model mapping, behavioural driver, parasitics). Writing the .asc by hand took most of the sim time.

## 2026-12-17: schematic tidy-up (items 22–31, sent to "boardproof")

22. Feature (most wanted) · move/redraw · no way to move a block (symbols + wires + junctions + labels) as a unit → I scripted the offsets, deleted 145+ wires and all labels, and re-added them. A `move_region(region, offset)` that keeps the netlist would have replaced about 10 calls of large JSON.
23. Bug · move_symbols · `move_wires: false` was still refused with `ambiguous_drag` ("two moved items sit at [146.05, 43.18] and move differently") → nothing is dragged, so there is nothing ambiguous. Workaround: three separate calls.
24. Gap · find_overlaps · returned 0 findings while the render still showed: a Value over a mirrored FET body (Q3), a resistor Reference over a +3V3 power symbol, and power-symbol Value texts printed over their own arrows.
25. UX · find_overlaps · 121 of 188 findings were pin_on_wire / short_stub_to_power, and the result (180 KB) overflowed the client → default to text/symbol kinds or add summary/cap.
26. UX · set_property_positions · `justify: "center"` is refused (only `""` works); stored justify is swapped on rotated/mirrored symbols, which cost several render-and-retry rounds → accept the side as drawn. No text size option.
27. UX · set_properties · one duplicate reference (#FLG01 on two sheets) rejects the whole batch → apply the rest and report the skipped one, or allow a per-sheet edit. No selector (pattern/all) to hide one field on many symbols.
28. UX · delete_wires / set_properties · results echo every item (55 KB and more) → a summary flag.
29. Feature · library · no tool to derive a library symbol (KiCad's BSC040N10NS5 plus hidden stacked pins 6–8 to match the footprint); I wrote the .kicad_sym with a script.
30. Related to 13 · replace_symbols · swapping to a symbol with fewer pins than the footprint has pads is accepted with allow_connectivity_change → warn that pads lose their net.
31. Good · the netlist guard and its change list on every edit, set_paper's outside_page report, and replace_symbols keeping uuid/footprint/fields. These made a full sheet redraw safe.

- 2026-12-17: confirm_schematic_import with replace_footprints=true failed twice with parse_check_failed: kicad-cli pcb upgrade exited 0xC0000005 (KiCad 10.0.7, 2-layer board, 56 footprints added, 21 replaced, all copper and groups removed first). Without replace_footprints it refused because UA1/UB1 pads were missing. Worked around with a pcbnew script. Also: propose_orphan_footprint_removal keeps footprints that are group members (EasyEDA imports group everything).

32. Rule + feature · testpoints · owner's rule: testpoints may be anywhere; route the net first, then put each one on that route → a tool that moves testpoint footprints onto their routed net (track or zone, courtyard and clearance checked, GND via if needed); placement checks should ignore testpoints before routing.

33. Rule + feature · labels · owner's rule: at least one grid unit of wire between a pin and a label → find_overlaps should report a label anchored on a pin, add_labels/connect_pins should draw the stub by default, plus a bulk fix that moves such labels outward and wires them.

34. Missing tools · sheet symbols · nothing moves, resizes or restyles an existing sheet symbol or renames its Sheetname (with the net-path changes reported) → `move_sheet_symbols` and `rename_sheet` with the netlist guard. Without them the root sheet was edited by script.

## 2026-12-17: routing and placement work

35. UX · discovery · I wrote my own render, detour and placement scripts although BP has find_track_detours / jogs / end_misses. The owner had to ask why. The finders are deferred and nothing points to them when routing starts → one "inspect this routing" entry point that lists or runs them.
36. Missing tool · render · I found no 2D copper image of a board region (tracks, pads, vias, open connections); I used my own PIL script (the cell emulator has bild.py).
37. Missing tool · placement · per passive, the distance from its pad to the pin or part it serves. A script of mine found filter and divider resistors 24 to 57 mm off. (check_decoupling_placement covers capacitors; not tried here.)
38. Missing tool · power · narrowest copper width per layer between two pads of a net (max-flow over the fill), for any net, not only ground.
39. Related · find_track_detours · 19 of the nets were not measured (zones, T junctions, one unproven pad outline); find_track_jogs returned 51 KB and overflowed the result → summary by default.
40. Missing check · widths · gate-drive and regulator switch nets had no net class and were routed at 0.2 mm with a clean DRC → report power-like nets (driver outputs, SW, BOOT) that fall in the Default class.
41. Missing check · mechanics · the owner noticed by eye that the input and output connectors and fuses were not mirrored (16 mm vs 21 mm from the edge) → report near-symmetric connector and fuse pairs.
42. Inventory sent · the routing scripts of this repo (route2.py, powercheck.py, freeroute.py, finish.py, throwaway placement and render scripts) and of the cell emulator (`scripts/routing/`, `docs/routing-skill/`), as candidates for BP tools. Source offered on request.

## 2026-12-22: second routing pass

43. Missing tool · power · follow-up to 38 (BP issue 537): the narrowest cut alone missed a real bottleneck. It reported 6.25 mm for OUT_CAP, while the solved current crowds to an equivalent 2.7 mm at the shunt. At Q204 a thin gate-source resistor track ran right below the source pads and blocked their copper (0.9 mm equivalent). `hardware/scripts/currentmap.py` solves both layers together with vias (8 s for 13 paths) and lists the worst spots, resistance and loss → offer the same in BP, next to the cut width.
44. Missing tool · placement · score the rotation of a many-pin part (and connector swaps) by crossings and length of straight connections. For the MCU it gave 303 / 229 / 174 / 202 crossings at 0 / 90 / 180 / 270 degrees; the board had been routed at the worst one.
45. Missing tool · schematic · reassign nets to other pins of an MCU in one call (labels, wire stubs and no-connects move together, alternate functions listed). It took delete_no_connects, move_labels, add_wires, delete_wires and add_no_connects by hand for nine nets.
46. Repeat of 39 · finders · find_track_jogs still returns about 37 KB; I had to parse the JSON to get the counts.
47. Gap · check_bom_against_lcsc · 14 parts carried the part name (MPN or Part field) of a different part than their LCSC number, and all passed as ok → compare the name and datasheet fields with the catalogue part (BP issue 548).
48. Missing check · via-in-pad · holes of 20 x 0.3 mm under one MOSFET could hold about four times the printed solder, plus open vias under U502 and at the shunt R209; verify_board passed → report every hole inside a mask or paste opening, with hole volume against paste volume (added to BP issue 467).
49. Friction · verify_board · a changed comment in the .kicad_dru (project rename) gave INCOMPLETE, although the rule diff was complete and empty → normal verdict plus a note (BP issue 556).
50. Missing tool · project · renaming a KiCad project (files, about 300 project names in the symbol instances, references) was done by script → propose/confirm with a netlist proof (BP issue 557).
51. Follow-up to 48 (BP issue 467) · via-in-pad · report the mask state of vias in a pad per side, and allow an accepted finding with a reason; verify_board passed every variant.
52. Follow-up to 38 (BP issue 537) · widths · a new zone with higher priority cut VS_B from 5.75 to 4.75 mm with a clean DRC → compare the narrowest width per net with a baseline.
53. Missing check · pre-order (BP issue 518) · no revision on the silkscreen and old version in the file names went unnoticed; compare regenerated order files with the committed ones.
54. Field data · thermal (BP issue 136) · the via layout hardly matters without a heatsink but halves the rise with one on the bottom → ask for the cooling case.
