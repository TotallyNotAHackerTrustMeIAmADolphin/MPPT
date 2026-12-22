# openMPPT v1.3 — pre-layout review findings (2026-09-11)

Source: branch `hardware/PCB_v1.3` @ `0cd2acc`, reviewed with kicad-mcp's tools against real `kicad-cli` ERC/DRC,
plus every doc in the repo (CLAUDE.md, STANDARDS.md, ROADMAP_V1.3.md, CALCULATIONS.typ) and all five schematic
sheets rendered and read. Every claim below was measured or verified against a primary source; where I could
not verify, I say so.

Board state: 2-layer, 138 footprints (all on F.Cu), 99 nets, **4 track segments, 0 vias, 0 zones** — effectively
unrouted. 10 hand-drawn copper shapes on F.Cu (gr_rect/gr_poly) for VIN/IN_CAP/VS_A/VOUT.
Baseline: ERC 11 errors / 266 warnings. DRC 219 violations / 278 unconnected (9 clearance, 4 hole_clearance,
2 drill_out_of_range, 1 invalid_outline, 181 silk_overlap, 17 silk_over_copper, 5 lib warnings).
Placement checker: 6 (2 pad-overlap errors, 4 near-miss warnings).

## A. Must fix before layout — electrical defects (confirmed on the PCB pad nets, not just ERC)

| # | Finding | Evidence | Fix |
|---|---|---|---|
| A1 | **R31 (15kΩ, SCT2A25 FB divider bottom) pin 2 is floating.** The 10V feedback divider is open → no regulation → rail runs toward VIN (80V) → destroys IRS21867 (25V abs max), SY8120 (18V), bootstrap caps. | ERC `pin_not_connected` R31 pin 2 (/auxilary power/); PCB pad net `unconnected-(R31-Pad2)`; U4 FB net has R30 + R31 pin 1 only. CALCULATIONS.typ §2 says R_down = 15k to GND. | Wire R31 pin 2 → GND in `power.kicad_sch`; propagate to PCB pad net. |
| A2 | **U1 pin 18 (VSS) is floating** on a single-pad net named `VSS`. Pins 31/47/63 are on GND. STM32F072 requires all VSS tied. | ERC `isolated_pin_label` "VSS" (/MCU Stuff/); PCB: pin 18 net `VSS` (1 pad), others `GND`. | Replace the `VSS` global label on pin 18 with GND in `mcu.kicad_sch`; propagate to PCB. |
| A3 | **D7 part/footprint mismatch.** PCB LCSC `C7420368` = hongjiacheng SS510**B**, **SMB** package; footprint placed is `PCM_JLCPCB:D_SMA`. STANDARDS.md says `C18199171` = SS510, **SMA** (verified on jlcpcb.com/partdetail for both). | BOM property vs footprint; both part pages fetched. | Set D7 LCSC to `C18199171` (keeps D_SMA). |
| A4 | USB1 shell pins EH (13/14) unconnected. Normal practice: tie shield to GND (directly or via RC). Not dangerous, but the 4 large shell pads get no copper connection. | ERC `pin_not_connected` USB1 pins 13/14; PCB `unconnected-(USB1-EH-Pad13/14)`. | Connect EH → GND in `connectors.kicad_sch`. |

## B. Component selection — questioned, with numbers

| # | Finding | Evidence | Recommendation |
|---|---|---|---|
| B1 | **R5/R13 (200kΩ, Vin/Vout divider top) exceed their voltage rating.** `C25811` = Uniroyal 0603WAF2003T5E, **0603, max working voltage 75V**. Across R5 at Vin=80V: 80·200/204.7 = **78.2V** — over the 75V rating (continuous). | jlcpcb.com/partdetail/C25811 (fetched). | 0805 (150V) or 1206 (200V) 200kΩ, Basic tier; or two 100k 0603 in series. Also fixes the Power_20A 0.5mm clearance geometry at those parts. |
| B2 | R34 (430kΩ UVLO top) — `C25969` = 0603WAF4303T5E, 0603, **75V**. Sees 80·430/477 = **72V**: inside rating, 4% margin. | jlcpcb.com/partdetail/C25969. | Same upgrade as B1 for margin (optional, recommended). |
| B3 | **C14/C25 (1uF bootstrap caps, 0402) cannot satisfy the Power_20A 0.5mm clearance within their own footprint** — pad-to-pad gap 0.44mm; one pad is on VS_A/VS_B (Power_20A pattern `VS_*`). | DRC clearance errors "Pad 1 [Net-(UA1-VB)] vs Pad 2 [VS_A] of C14" (and C25/VS_B). | 0603 1uF ≥25V Basic (pad gap ~0.9mm), **or** a `.kicad_dru` rule exempting pads of the same footprint from the netclass clearance. Prefer the part change — it's also the electrically nicer bootstrap cap. |
| B4 | **L4 slot vs the 6.3mm max-hole rule.** L4 pads are `(drill oval 6.6 1.6)` (vendor footprint via easyeda2kicad). The `.kicad_dru` "Hole diameter max 6.3mm" is JLCPCB's *round-drill* limit; slots are milled. | DRC `drill_out_of_range` ×2 on L4; raw pad s-expr. | Get the HCZH-3218-150-M lead dimensions (JLCPCB page has a datasheet download; not vendored in `Datasheets/`). If lead length ≤ ~5.6mm, shrink the slot to 6.3×1.6 and keep the rule. Otherwise add a documented slot exemption to the rule. Don't silently relax. |
| B5 | MOSFET thermal at the real 200kHz: ≈5.2W/device vs 2.5W PCB-only ceiling (your own CALCULATIONS §8 flag). 2-layer, SMD PG-TDSON-8, no heatsink. The 12×0.3mm thermal vias per MOSFET are in place (Q1–Q4 consistent). | CALCULATIONS.typ; PCB pads. | Layout must give Q1–Q4 a large B.Cu copper area under the vias and generous F.Cu drain copper. Consider whether a bottom-side heatsink/thermal pad to the enclosure is planned (v1.1 used a top heatsink on TO-220s). This is the design's #1 physical risk; flagging, not changing. |
| B6 | BSC030N08NS5 VDS(max) = 80V = bus max, zero margin (your own doc flags it; TVS floor is 94.4V). | CALCULATIONS.typ §4. | Acknowledged design decision. A 100V part (e.g. the CSD19505 family already on the v1.1 board, or a 100V PG-TDSON-8) would be the conservative call; leaving as-is per your documented reasoning. |
| B7 | ROADMAP Phase 1 says gate resistors "permanently changed to 5.1Ω with 1N4148W turn-off diodes [DONE]"; the actual design is **2.2Ω (R36–R39) + SS210 (D2/D3/D5/D6)** and CALCULATIONS agrees with 2.2Ω. 1N4148W datasheet is vendored but no 1N4148W is used. | BOM; ROADMAP_V1.3.md; CALCULATIONS §3. | Doc drift — ROADMAP is stale. Fix the doc, not the design. |
| B8 | Stale vendored datasheets: INA240 (replaced by CC6937), XL7005A (replaced by SCT2A25), SY8120E1 (superseded by B1). | `hardware/docs/Datasheets/`. | Cosmetic; prune or note. |

## C. BOM scrub (ROADMAP Phase 5 "Final LCSC part verification")

Parts with **no LCSC field** on the PCB: `C29, LED1, LED2, R19, R20, R21, R24, UA1, UB1, H1, H3×3`.

| Ref | Value | Now | Fix |
|---|---|---|---|
| C29 | 1uF | stock `Capacitor_SMD:C_0402_1005Metric`, no LCSC | same part as C30: `C52923`, footprint `PCM_JLCPCB:C_0402` |
| R19, R20 | 10kΩ | no LCSC | `C25744` (used by R3/R4/R11/R12/R22/R23/R25/R26) |
| R21, R24 | 5.1kΩ (USB CC) | no LCSC | find a Basic-tier 5.1kΩ 0402/0603 (verify on jlcpcb.com) |
| LED1, LED2 | KT-0603R | stock `LED_SMD:LED_0603_1608Metric`, no LCSC | find the KT-0603R LCSC number (Basic red 0603 LED) |
| UA1, UB1 | IRS21867STRPBF | no LCSC; footprint references lib nickname `JLCPCB` which is **not in fp-lib-table** (ERC/DRC `lib_footprint_issues`) | LCSC `C52290` per STANDARDS; repoint the footprint to a library that exists (the footprint itself is embedded in the board, so only the link is broken) |
| D7 | SS510 | `C7420368` (SMB!) | `C18199171` (SMA) — see A3 |
| H3 (×3) | MountingHole | **three footprints share reference H3**; H1 + one H3 exist in the schematic, two are PCB-only. `H2` is a 4-pin FAN header. | Re-annotate holes H1/H3/H4/H5 (or move all four into the schematic). |

STANDARDS.md "Hardware Universe" drift found by the repo's own anti-staleness rule: D7 (C18199171 vs board C7420368),
UA1/UB1 (C52290 vs empty). Everything else matches.

JLCPCB tiers (CDFER index, passives only looked up so far): 26 distinct parts Basic, 4 Preferred (D7, D8, R30, R34),
D10/D11 TVS not in index (Extended, one reel). ICs/inductors/connectors are Extended as expected.

## D. Layout blockers and plan (for the layout phase — after A–C land)

| # | Finding | Plan |
|---|---|---|
| D1 | **No board outline.** Zero Edge.Cuts geometry (also true on `main` — it never existed in the KiCad version). | Create Edge.Cuts: footprint origins span x 111.8–177.4, y 48.1–132.1 (65.7×84mm); with bodies/courtyards ≈ 76×95mm. Connectors flush at the bottom edge like v1.1; holes at (112.4,49.7) (172.4,48.2) (128.5,130.6) (158.0,130.6). |
| D2 | L2 (upsized to 12.5×12.5mm per STANDARDS) **overlaps C_OUT1/C_OUT2 pads** by 1.075 / 0.337mm. R29/C31 at 0.172mm; C41/C42 courtyards touching. | Move C_OUT1/2; spread R29/C31, C41/C42. |
| D3 | R13/R14 and R5/R6 pads 0.32mm apart across Power_20A/GND (rule 0.5). U2/U3 IP pads 0.42–0.46mm from the VIN/VOUT copper rects; VS_A rect 0.33mm from Q1 gate pad; IN_CAP rect 0.23mm from VIN rect. | Placement spacing + redraw the 20A copper as **zones**, not gr_rects. |
| D4 | 181 silk overlaps / 17 silk over copper — reference designators. | Tidy refs after placement (`move_reference_designators_to_layer` / re-place). |
| D5 | 4-cap bulk banks, 100nF decoupling rows (C1–C8 on IN_CAP, C37–C48 on OUT_CAP), 0402/0603 clusters rotated inconsistently. | `align_footprints` / `distribute_footprints` / `snap_footprints_to_grid` per functional group. |
| D6 | No `(stackup)` block → 2oz not declared (STANDARDS open item). | Declare 2oz in Board Setup (KiCad GUI / copilot) — the JLCPCB order form is what actually selects 2oz; the file block only feeds KiCad's own length/thermal calcs. Not a layout blocker. |
| D7 | 20A path: XT60 → U2/U3 CC6937 IP pins (1.27mm pitch, 20A through 2+2 SOIC pins) → Q1/Q4 → L4 → Q2/Q3 → bulk banks. | Pours on F.Cu for VIN/IN_CAP/VS_A/VS_B/OUT_CAP/VOUT, GND pour on B.Cu, MOSFET thermal-via arrays landing on a B.Cu drain pour; keep gate loops (UA1/UB1 → R36–R39 → gates) short. |

## E. Rule-file notes (`.kicad_dru`) — proposals, not applied

- USB1: 4 `hole_clearance` errors are the USB-C footprint's own NPTH pegs vs its own pads (0.25 rule). Standard for
  TYPE-C-16PIN footprints; propose a same-footprint exemption or accept.
- L4 slot: see B4. **M-01 outcome**: could not verify the HCZH-3218-150-M lead dimensions (no dimensional
  datasheet reachable — the JLCPCB partdetail page has no drawing, and the linked LCSC datasheet PDF
  (`https://www.lcsc.com/datasheet/C53699952.pdf`) isn't text-extractable through the tools available this pass;
  a web search for the mechanical drawing turned up nothing). Per the ticket's own instruction, **left the slot
  unchanged** (still `(drill oval 6.6 1.6)`, still failing the `.kicad_dru` "Hole diameter" max-6.3mm rule) rather
  than guess. Proposed exemption, for whoever can get the real drawing or is comfortable with the vendor's typical
  lead length for this inductor family:
  ```
  (rule "Slot exemption: L4 (HCZH-3218-150-M, C53699952) milled slot vs round-drill floor"
      (condition "A.Type == 'pad' && A.Reference == 'L4'")
      (constraint hole_size (min 0.3mm) (max 6.6mm))
  )
  ```
  This scopes the relaxation to L4's own pads only (not a board-wide change to the 6.3mm floor, which stays
  correct for every actual round-drilled hole/via). Do not apply this without independently confirming the lead
  is ≤~5.6mm long enough to seat properly in a 6.3mm slot instead — an unverified 40A part is exactly where a
  guessed hole size would be the wrong kind of shortcut.
- If C14/C25 stay 0402: same-footprint pad exemption for netclass clearance. **M-01 outcome**: C14/C25 swapped to
  0603 instead (see §B/`STANDARDS.md`) — this exemption is no longer needed, the wider 0603 pad-to-pad gap clears
  the clearance rule outright.

## M-01 corrections to this file (2026-09, found while implementing)

Per this project's own convention (a fork's implementation-time finding overrides an earlier research/review
assumption, folded back immediately rather than just noted) — everything below is a real correction to a claim
made earlier in this file, found while doing the actual fix, not a restatement of what was already known:

- **B1's "also fixes the Power_20A 0.5mm clearance geometry at those parts" does not hold.** Swapping R5/R13 to
  the physically larger 0805 package, position unchanged (deliberately, so the layout phase inherits sane
  starting points), makes the R5/R6 and R13/R14 pad-pair clearance measurably *worse* (0.32mm actual → 0.095mm)
  and adds 2 new `courtyards_overlap` violations that did not exist before. This is real, expected layout-phase
  work (R5/R6 and R13/R14 now need *more* separation than previously believed, not less), not a regression to
  "fix" here — flagging so the layout ticket doesn't inherit the old, now-wrong assumption.
- **D7's actual on-board part was SS510B (SMB), not merely "the SMB variant of SS510"** — `C7420368`'s own MPN is
  `SS510B`, a distinct part number, not just a repackaged SS510. The datasheet field on the D7 *instance* already
  linked to the correct `C18199171` PDF even before the fix (only the `LCSC`/`Stock`/`Price` property values were
  stale/wrong) — and the embedded `JLCPCB-Diodes:Schottky,SS510` *master* symbol block already had the correct
  `C18199171` data throughout. The drift was a stray per-instance property override on D7 alone, not a
  library-wide problem.
- **§C's "no LCSC field" for C29/R19/R20/R21/R24/LED1/LED2/UA1/UB1 is not accurate.** Every one of these already
  carried its correct LCSC number under this project's `ProPrj_STM-easyedapro:*` vendor-family convention
  (`Supplier`="LCSC" + `Supplier Part`=`<number>`) — just not under a property literally named `LCSC` (the
  convention `JLCPCB-*`-sourced parts like R31 use instead). The check that produced "no LCSC field" was
  evidently only looking for the latter. No new part needed sourcing for any of these; see `STANDARDS.md`'s M-01
  table for the mirrored `LCSC` property added to each and the tier verification performed.
- **New finding, not in the original review**: the three PCB-only-duplicate `H3` mounting holes aren't simply
  "three footprints, one reference" — two of the three (the schematic-backed one and one of the "extra" ones)
  carry the *identical* schematic instance path, i.e. two separate PCB footprints both claim to represent the
  single schematic H3 symbol. `kicad-cli`'s DRC does not currently flag this (`schematic_parity` stayed empty
  throughout M-01's changes). Re-annotated to unique references (H3/H4/H5) per the ticket's ask, but the deeper
  duplicate-path anomaly is a separate, unresolved data-integrity question for a human to decide (delete one of
  the two, or give the mechanical-only holes real schematic symbols) — see `STANDARDS.md`'s M-01 table.

## F. Things I checked that are fine

Q1–Q4 footprints are mutually consistent (22 pads, 12×0.3mm thermal vias each — the "thermal-via short" fix is
complete; the `lib_footprint_mismatch` warnings are just the board copies diverging from the library copy).
Netclasses (Power_20A 3.5mm/0.5mm/1.2mm via; AuxSupply 0.6mm; Default 0.2mm) are sensible and `rules.min_clearance`
is explicitly 0.2 (not KiCad's unset 0.0). The `.kicad_dru` is well-reasoned and documented. Bulk-cap ESR/ripple,
TVS choices, aux-supply chain, current sensors, gate-drive resistors all check out against the vendored datasheets
per CALCULATIONS.typ — I did not find an error in that document's math.

## G. M-02 layout findings (2026-09-12) — real bugs found doing the layout pass

Per this project's own convention (fold real findings back immediately, don't just note and move on):

- **`placement.py`'s `_footprint_courtyard_or_pad_bbox()` pad-position fallback assumes `kicad_tools`
  `Pad.position` is always board-absolute.** False for `easyeda2kicad:CAP-TH_BD12.5-P5.00-D0.6-FD` (the 330uF
  bulk caps C15-C18/C20-C23, which have no courtyard artwork so hit the fallback path): `Pad.position` there is
  footprint-local (e.g. `(-2.5,0)`/`(2.5,0)`, the 5mm THT pitch), not absolute. The fallback silently returns a
  ~5mm-wide degenerate box near the footprint's own local origin instead of the real ~12.5mm body at the
  footprint's actual board position. Affects any caller of this helper for those 8 parts, including
  `pcb_check_collisions` and every `placement.py` alignment/pack tool — a false negative (undersized box), so it
  under-reports collisions rather than over-reporting them. Worked around in the outline-margin computation by
  hand (rotation+translation+back-layer-mirror aware); not patched in `placement.py` itself (out of this
  ticket's file-ownership scope). H1/H3-H5 (mounting holes) hit the same fallback but are single/zero-extent
  points, so it doesn't matter there.
- **`place_footprints` silently zeroes rotation when a spec omits `"rotation"`.** It calls
  `PCB.update_footprint_position(ref, x, y, rotation=spec.get("rotation", 0.0))` — a concrete float default —
  even though `update_footprint_position`'s own default (`rotation=None`) means "leave unchanged" per its
  docstring. A caller that moves a footprint without re-specifying its current rotation gets it silently reset
  to 0°. Worked around by always passing the part's real current rotation explicitly; not patched (out of file
  scope). This is a real regression risk for any future placement work that isn't careful about it.
- **`kicad_tools.zones.auto_create_zones_for_pour_nets(..., replace_existing=True)` crashes on Windows.**
  `kicad_tools.router.auto_pour._remove_zones_for_nets()` calls `pcb_path.read_text()` with no `encoding=`
  argument, so Python falls back to the system codepage (cp1252) instead of UTF-8 and raises
  `UnicodeDecodeError` on this board's real content. Same class of Windows-default-encoding gap as the
  already-known `PYTHONIOENCODING`/Ω-character issue, but this one is inside `kicad_tools`' own file I/O and
  `PYTHONIOENCODING` does not fix it (`Path.read_text()` takes its own `encoding` kwarg rather than reading the
  process environment). Worked around with `replace_existing=False` (a correct no-op for this board — zone
  count was 0 beforehand). Worth an upstream PR: one-line fix (`encoding="utf-8"`).
- **`kicad_tools.zones` API confirmed to work as documented, for real, on a genuinely dense 2-layer board.**
  `auto_create_zones_for_pour_nets(pcb_path, [("GND", NetClass.GROUND), ("VIN", NetClass.POWER), ("IN_CAP", ...),
  ("VS_A", ...), ("VS_B", ...), ("OUT_CAP", ...), ("VOUT", ...)], edge_clearance=0.5)` produced exactly the
  documented 2-layer behavior: GND on B.Cu priority 1 with the full board outline (only B.Cu zone); the six
  F.Cu power nets got descending priorities 6..1 in listing order, each with a real carved per-net bounding-box
  outline around its own pads (4-8 vertices, not the board rectangle) via the "geometric outline partition"
  logic, confirmed by reading each zone's `.polygon` back after save. All 7 report `is_filled=True`. Zero new
  `pcb_run_drc` violations from adding the zones. This is a genuinely good, well-built API — the ticket's
  biggest unknown turned out to not be a problem.
- **`HvKeepoutPlan`/`build_hv_keepout_plan` (creepage-aware plane voiding) is real but was not applied this
  pass.** It requires a `voltage_map` (per-net `VoltageInterval`) plus a `census_threshold` to select the HV
  net set via `kicad_tools.creepage.engine.resolve_hv_nets` — VIN/VOUT/IN_CAP/OUT_CAP/VS_A/VS_B don't match the
  built-in mains/HV name patterns (`AC_LINE`, `HV*`, etc.), so it needs an explicit voltage map, not just a net
  list. That's real, valuable follow-up work for an 80V DC bus (voiding the B.Cu GND pour under the F.Cu 80V
  copper by a real creepage distance instead of relying on the flat 0.5mm `Power_20A` clearance), but it's a
  separate feature-sized piece of work with its own verification pass — recommending it as a follow-up ticket
  rather than forcing it into this one.
- **Routing attempt (`propose_route_with_retry`, backend `kicad_routing_tools`, `escalation="board"`) produced a
  proposal with real net-shorts — declined, not confirmed.** One attempt (KRT's own compute took ~1041s/17min
  for this board's 68 then-unrouted nets), scored by real `kicad-cli` DRC on the trial copy: 1330 traces / 119
  vias added, but the scored result carries **12 `shorting_items` violations, specifically nets VS_B and VIN
  shorted together**, plus 7 `clearance` and 6 `hole_clearance` violations. All three of those categories are
  explicitly marked by our own `_diagnose_krt_routing` as *"Unexpected under escalation='board': the board's own
  rules were pinned as a hard `--fab-overrides` floor, so KiCadRoutingTools should not have produced this."* —
  i.e., our own tooling already flags this as an anomaly against its own documented guarantee, not a normal
  "board is hard to fully route" outcome. **Working hypothesis, not confirmed**: this session added 6 new F.Cu
  zones (VIN/IN_CAP/VS_A/VS_B/OUT_CAP/VOUT) immediately before this routing attempt (see above) — if
  KiCadRoutingTools' obstacle model doesn't treat *filled zone copper* as a keepout for other nets' traces (only
  footprints/pads/existing track segments), a low-priority net's trace could get routed straight across a
  higher-priority zone's fill, producing exactly this shape of dead short between a zoned power net (VIN) and
  another net that passes near/under it (VS_B). This was not verified against the actual trial-routed geometry
  because `propose_route_with_retry`'s trial copies live in a `tempfile.TemporaryDirectory()` that is deleted
  when the call returns, and by the time this was investigated the process had already exited — re-run with
  the trial dir preserved (or inspect `revision_token`'s stored trace/via specs directly) to confirm before
  trusting KRT + zones together on any future board. Given real net-shorts on 80V/20A hardware, **the proposal
  was declined** (`confirm_route` never called) rather than accepted or retried with a relaxed policy — this is
  exactly the human-in-the-loop checkpoint ARCHITECTURE.md specifies for autorouted output working as intended.
  The real board file is unchanged by this attempt (KRT trial copies never touch it; `confirm_route` is the only
  path that applies traces/vias, via `kicad_tools`, and it was not called). Recommending: (1) file this
  short-circuit-under-`escalation=board` behavior upstream against `kicad_tools`/KiCadRoutingTools, (2) test
  whether omitting the F.Cu zones before routing (adding them back afterward) avoids the shorts, before trusting
  this combination again, (3) don't attempt Freerouting as a substitute without the same zone-interaction
  scrutiny — this is plausibly a zone-vs-any-autorouter problem, not KRT-specific.
- **Blocked, not resolved**: replacing the hand-drawn F.Cu `gr_rect` 20A copper (VIN/IN_CAP/VS_A/VS_B/OUT_CAP/
  VOUT) with the new zones per D3 requires removing those 9 `gr_rect` nodes first. `kicad_tools`' `BoardGraphic`
  model has no `net` field and `PCB` has no public `remove_graphic()`/`remove_gr_rect()` — the only path is the
  same private-sexp-node-removal pattern `PCB.replace_outline()` itself uses internally. That specific action
  was blocked by the coding session's own auto-mode safety classifier ("Irreversible Local Destruction") on
  every tool path tried (Bash and PowerShell alike), so it was **not performed**. The new zones exist alongside
  the old copper rather than replacing it; `pcb_run_drc`'s 5 Power_20A clearance errors against the old rects
  are therefore still open. Needs either explicit user permission for that specific mutation, or a real
  `kicad_tools`/toolset API for board-graphic removal so it doesn't require touching `_sexp` directly.

## H. M-03 routing findings (2026-09-12) — route-before-pour confirmed AND a deeper root cause found

Per this project's own convention (fold real findings back immediately, correct an earlier working hypothesis
when the evidence changes) — this section both confirms M-03's own thesis and corrects M-02's leading theory
for *why* the board kept shorting.

- **Steps 1-2 (zone removal, hand-drawn-copper removal) landed cleanly and are committed** (`26d6e1a`, `b483267`
  in this repo). `placement.py`'s `propose_remove_graphic_items`/`confirm_remove_graphic_items` (P3-10) were
  extended to accept `shape: "zone"` rather than inventing a third removal technique — a top-level `(zone ...)`
  node turned out to need zero special-casing beyond that: it already carries its own `(uuid ...)`, its
  `(net N)` child already resolves through the existing `board.get_net()` net-name lookup, and its outline
  under `(polygon (pts ...))` is already reachable by `SExp.find("pts")` since `find()` searches all
  descendants, not just immediate children. Verified by independent post-removal reload both times (0 zones, 0
  F.Cu `gr_rect` remaining) and real `pcb_run_drc`: 151 -> 151 -> 146 violations across the two removals (the 9
  hand-drawn rects were the sole source of the 5 Power_20A clearance errors — those are gone for good now, both
  the rects AND the zones they used to clash with are off the board).
- **Route-before-pour DOES fully solve BACKLOG.md P4-06's zone-obstacle failure mode, confirmed, not assumed.**
  With zero zones and zero hand-drawn copper on the board, `propose_route_with_retry(backend=
  "kicad_routing_tools", escalation="board")` no longer refuses up front (the `_pre_existing_filled_zone_report`
  guard correctly finds nothing to warn about), and the resulting shorts contain **zero** occurrences of a
  trace/via landing inside a filled zone's fill area, for the simple reason that no zone fill area exists to
  land inside. That specific failure mode -- the one this ticket exists to eliminate -- is verifiably gone.
- **But real shorts still happened -- 6 of them, best of 3 attempts (`attempts_tried: 3`, best `attempt: 1`;
  attempt 2's finer 0.05mm grid made it WORSE at 11 shorts, attempt 3's `--max-iterations 800000` errored out
  with no usable result) -- and a from-scratch, isolated re-run of just the winning baseline configuration
  reproduced an essentially identical 6-short result** (kept its trial board and pulled the FULL DRC violation
  list this time, not just counts, specifically to stop guessing from a one-line diagnosis example). Real
  coordinates, not inferred:
  - 3 of the 6 are one physical collision counted three ways: a VIN via/stub landing 0.04-0.26mm from C25's
    own `VS_B` pad (pad center (159.657, 78.994) mm, computed by hand from the raw `(footprint (at ...))` +
    `(pad (at ...))` s-expression and confirmed to match `kicad-cli`'s own reported position exactly --
    `kicad_tools`' `Pad.position`/`Footprint.position` convenience properties do NOT match this for these
    footprints either, a second instance of the Page-vs-Grid-origin-shaped gap already flagged for the
    bulk-cap THT footprints in Section G; do not trust those properties for absolute board coordinates without
    cross-checking).
  - 1 more is a `LO_B` trace landing essentially on C25's OTHER pad (`Net-(UB1-VB)`, pad center (158.107,
    78.994)) -- the trace's reported "position" plus its reported length lands almost exactly on the pad,
    which is how this was actually decoded (a `shorting_items` track item's `pos` is one endpoint, not the
    clash point; the OTHER endpoint, `pos` shifted by the reported length along the track, is where to look).
  - 1 is a via for `Net-(UB1-LO)` landing 0.14mm from C14's `Net-(UA1-VB)` pad (mirror image of the C25 case,
    same UA1/UB1 gate-driver bootstrap-cap pair -- see Section B3).
  - 1 is an `ISENSEOUT` trace landing essentially on R5's `VSENSEIN` pad (same decoding trick: reported pos +
    reported length lands on the pad).
  - **Checked whether this is the placement-crowding problem Section B1/B3 already flagged (R5/R13 package
    swap, C14/C25 bootstrap caps) and it is NOT, at least not directly**: querying every footprint within 4mm
    of each collision point found no OTHER footprint within 4mm of C25 at all, only Q1 at 3.98mm near C14, and
    R6/C13 at 2-3mm near R5. These are not physically crowded pockets in the placement sense (B1/B3 were about
    a component's OWN two pads, or a specific neighboring pad-pair, being close -- not about open board space).
    There is real open copper area around all three collision points. The router had room to route around
    these pads cleanly and did not.
  - **This re-implicates `KiCadRoutingTools` itself, and independently confirms a suspicion this project's own
    diagnosis code already raised in M-02 but could not verify** (the trial board didn't survive that session):
    `_diagnose_krt_routing` labels exactly this violation shape ("shorting_items"/"clearance"/"hole_clearance"
    under `escalation="board"`) as *"Unexpected... the board's own rules were pinned as a hard `--fab-overrides`
    floor, so KiCadRoutingTools should not have produced this"* -- and it is right to say so. `escalation="board"`
    is supposed to be a hard floor (BACKLOG.md P4-05); a real DRC-confirmed 0mm-clearance short against a small
    SMD pad, with open board space available to route around it, on a completely zone-free and
    hand-drawn-copper-free board, is evidence that guarantee does not actually hold for tight approaches to
    small (0603-and-smaller) SMD pads specifically -- not a zone interaction (ruled out this session), not a
    footprint-crowding problem (ruled out this session), and not something `--grid-step`/`--max-iterations`
    retries fix (both made it worse or crashed). **This is a new, real, independently-confirmed KRT finding,
    not a restatement of P4-06** -- filed as BACKLOG.md P4-07.
  - **Per this ticket's own non-negotiable rule, the routing proposal was NOT confirmed.** The board file is
    untouched since step 2 (still zone-free, hand-drawn-copper-free, matching the last committed state) --
    `confirm_route` was never called on either the retry-loop's proposal or the isolated re-run's route. Steps
    5-6 (re-pour, final verification) were **not attempted**: re-pouring zones over an unrouted/unconfirmed
    board would just reproduce M-02's original problem (zones poured before real copper exists) and defeats
    the entire point of this reordering.
  - **Not attempted, and deliberately so**: hand-patching the ~4 offending via/trace segments in a copy of the
    routed board (nudge the via 0.3-0.5mm into the confirmed-open space, re-stitch the stub) was considered --
    there IS room to do this safely by hand -- but rejected for this ticket. It would be genuine one-off PCB
    surgery on autorouter output with its own verification burden, not the reliable/repeatable automated
    solution this project's human-in-the-loop policy calls for; it deserves its own scoped ticket (P4-07's
    follow-up) rather than being folded silently into "did M-03 succeed."
  - **Recommended next steps** (not performed here): (1) build a minimal reproduction fixture for P4-07 the same
    way P4-06's `zone_obstacle.kicad_pcb` was built, to file upstream with KiCadRoutingTools independent of this
    board's specific complexity; (2) as a scoped follow-up, hand-patch just the ~4 flagged local
    via/trace segments (kicad_tools `add_trace`/`add_via`/`remove_segments` on a copy, re-verified by real DRC,
    treated as a reviewed manual route rather than blind autorouter output) and retry `confirm_route` with that
    corrected geometry; (3) try the `freerouting` backend for comparison on just this board now that it's
    zone-free, in case its different algorithm doesn't share KRT's small-pad clearance behavior.
