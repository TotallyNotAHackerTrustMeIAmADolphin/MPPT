# Boardproof feedback log (from the MPPT audit, issues #14–#18)

Pending delivery to Boardproof session 3108fcbb-0351-4595-b9bc-dce36e710977 (not running when written).
Format: type · tool · what I did → what happened → what I expected.

1. UX · project_open · opened openMPPT_v1.3.kicad_pro → `references` comes back lexically sorted (C1, C10, C11 … C2) as one 193-entry list → natural sort, plus a per-prefix count (C:n, R:n …).
2. UX · project_open · symbol_count 193 vs footprint_count 137 with no explanation of the gap → a breakdown (power symbols, DNP, missing footprints).
3. Good · project_open · the gate line ("NOT_RUN … call verify_board") makes the next step obvious.
5. UX · sch_run_erc / pcb_run_drc / check_bom_against_lcsc · ran each on the 193-symbol project → every result was 150–450 KB and overflowed the client's tool-output limit, so I had to parse saved files with a script → add `summary=true` (counts by type/severity + only errors) or a `max_items` cap; the ERC `groups` don't shrink the output because `violations` is always sent in full.
6. UX · sch_run_erc · descriptions come back in KiCad's UI language (German here: "Pins vom Typ Unspecified …") → run kicad-cli with LANG=C / force English so agents and logs see stable text.
7. Bug/infra · search_parts · only provider registered is LCSC and it returns 500 (Akamai bot protection) → search is unusable; check_bom_against_lcsc stock lookups stop after 3 failures. Needs a working provider (Nexar/Digi-Key keys documented, or JLCPCB's own parts API) or a clear "no provider configured" at load time.
8. Feature · check_bom_against_lcsc · local JLCPCB index has only 889 parts (21 extended) → 44/137 lines "unknown". The index is too small to judge Extended parts; a bigger index or on-demand lookup per LCSC number would help.
9. Feature · audit · no tool reports electrical-stress checks (cap voltage rating vs net max voltage, FET V_DS vs rail). I found a 50 V cap on an 80 V bus and 80 V FETs on an 80 V rail by hand. A `check_voltage_ratings(net_max_v={...})` tool using LCSC specs would catch these.
10. Feature · audit · no tool lists nets with a single connection / floating passive pins as a schematic-design finding (U4's VIN net fed by nothing). ERC hides this among 350 warnings; a "nets driven by nothing / single-pin nets" report would surface it.
11. UX · check_bom_against_lcsc · ERROR line for D7 package mismatch was hard to find: `placed_symbols` is a count, error details are in `lines` as text → put findings in a structured `errors[]` list.
12. UX · client · load_toolset leaves the new tools deferred in Claude Code, so every toolset costs an extra ToolSearch round trip (client-side, but worth documenting in the BP README).
4. Workflow · (cross-session) · Boardproof had no running session to report to → a `report_feedback` tool in Boardproof itself (writes to its issue tracker or a feedback file) would let any client session report bugs without a live BP session.
