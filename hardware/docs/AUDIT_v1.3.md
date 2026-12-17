# openMPPT v1.3 design audit (issue #14)

Status: audit complete (2026-12-16). No design file has been changed yet. Fixes follow in #15 (library), #16 (tidy-up), #17 (schematic) and #18 (PCB).

Method:
- Boardproof checks: ERC, DRC (JLCPCB profile), BOM vs LCSC.
- kicad-cli netlist and BOM export.
- Vendored datasheets in `hardware/docs/Datasheets`.
- Firmware cross-check against `power.c` and `MPPT.ioc`.
- LTspice power-stage simulation in `hardware/tools/sim/` (see the Simulation section below).

Detailed reports (calculations and evidence) are in `hardware/docs/audit/`:
- `library.md`: every part checked symbol ↔ footprint ↔ datasheet ↔ LCSC.
- `circuit.md`: block-by-block review with calculations and the firmware cross-check.
- `docs.md`: claim-by-claim fact-check of CALCULATIONS.typ, STANDARDS.md, ROADMAP_V1.3.md and the READMEs. Verdicts: rewrite CALCULATIONS, the STANDARDS pin table and both READMEs; delete ROADMAP_V1.3 (its "DONE" items describe parts that are not on the board); fix CLAUDE.md lines 65 and 92.
- `architecture.md`: topology, MCU, FETs, drivers, sensing, passives, protection, alternatives with LCSC numbers, ranked v1.4 list.

**Bottom line**
- v1.3 cannot work as drawn: it does not power up (#3, #4), and leg B shorts the output (#1).
- With those fixed, the firmware's bootstrap scheme would destroy Q4 within milliseconds in buck mode (#5).
- The 4-switch buck-boost topology and the STM32F072 can stay.
- The FETs, gate drive, current sensing, capacitors, protection and copper weight need to change.

## Baseline (Boardproof, KiCad 10.0.7)

| Check | Result |
|---|---|
| ERC | 363 violations. 13 errors (5 pin not connected, 4 power pin not driven, 4 pin not driven). About 190 warnings come only from missing libraries. |
| DRC (JLCPCB profile) | 402 violations, 310 unconnected items, 12 shorts. The layout is unfinished. |
| BOM vs LCSC | 137 lines: 88 Basic, 5 Preferred Extended, 44 unknown. 34 parts have no number in the `LCSC` field that JLCPCB reads. |

## Findings

CRIT = the board cannot work or will fail. MAJ = out of spec, unbuildable or a real risk. MIN = cleanup.

| # | Sev | Where | Finding | Fix |
|---|---|---|---|---|
| 1 | CRIT | Q3/Q4 (leg B) | **Drain and source are swapped.** Q3 has D = GND and S = VS_B. Q4 has D = VS_B and S = OUT_CAP. The two body diodes short OUT_CAP to GND, so a battery on VOUT is shorted with no limit. Q4's gate drive is also referenced to the wrong node. Leg A is correct. | Mirror leg A: Q3 D = VS_B, S = GND; Q4 D = OUT_CAP, S = VS_B. |
| 2 | CRIT | Q1–Q4 symbol | **Drain tab and pads 6–8 have no net.** The schematic's embedded copy of the symbol has only pins 1–5; the library symbol has all of them. 20 A has to go through one 1.3 × 0.75 mm pad, and there is no thermal path. | Update the symbols from the library and re-sync the PCB. Give the exposed pad the drain net. |
| 3 | CRIT | U4 SCT2A25 aux buck | VIN is on the global label `SHUNT_IN+`. That label appears once and nothing feeds it, so +10 V never comes up and nothing on the board starts. | Feed it from VIN. For battery/e-bike mode, use a diode-OR of VIN and VOUT (2× SS210, C14996). |
| 4 | CRIT | U4 feedback | R31 pad 2 is unconnected and R15 is fully unconnected, so "+10 V" regulates to about 1.2 V. | Connect R31 pad 2 to GND (110k/15k with the 1.2 V reference gives 10.0 V). Delete R15. |
| 5 | CRIT | Firmware + gate drive | **The fixed leg's bootstrap never refreshes.** The refresh notch is 6 % = 300 ns, but TIM1 dead time is 16 ticks = 333 ns, and TIM1 drops a complementary pulse shorter than the dead time. In buck mode C25 (leg B) drains until Q4 loses its gate drive, and 20 A then runs through Q4's body diode (about 18 W). LTspice confirms it: V_BS(B) falls to 0.08 V at 80→48 V and 2.5 V at 80→13 V, so Q4 never turns on; with 120 ns dead time and a 12 % notch it stays at 9.7 V. In boost mode leg A survives, because Q2's body diode pulls VS_A low during the notch. | Dead time 80–150 ns. Refresh **once per 16-period dither pass**, not every period: a notch in every period costs about 5 W at 960 W buck, once per 16 about 0.3 W (simulation, `tools/sim/README.md` → Bootstrap refresh timing). Buck: notch at the period end (IL minimum), width ≥ dead time + 100 ns, guarded by a `_Static_assert`. Boost: the high-side-off notch alone refreshes leg A through Q2's body diode. |
| 6 | CRIT | Q1–Q4 BSC030N08NS5 | 80 V FETs on an 80 V system: 0 % margin. In LTspice the switch node rings to about 104 V in buck, and in boost Q4's body-diode reverse recovery drives about 200 V spikes (4 nH loop assumed): a real 80 V part avalanches every cycle. Shorter dead time does not remove it; loop layout, snubbers and low-Qrr 100 V FETs do. | 100 V parts: BSC040N10NS5 (C534334) is a drop-in on the same footprint. Also tighten the hot loop and add MLCCs (#12). |
| 7 | CRIT | SCT2A25 EN pin | At 80 V input, the R34/R35 divider puts 7.9 V on EN. EN's absolute maximum is 6 V, exceeded above 60.9 V input. This bites as soon as #3 is fixed. | 5.1 V zener on EN, or a new divider. |
| 8 | MAJ | U1 pin 18 (VSS) | Sits alone on a net named `VSS`, so one MCU ground pin floats. | Tie it to GND. |
| 9 | MAJ | D10/D11 5.0SMDJ85CA | Breakdown 104 V, clamping 137 V: no protection for 80 V or 100 V FETs. The part is bidirectional, so it does nothing for reverse polarity either, and it uses a unidirectional symbol. | Treat it as surge-only. Coordinate it with the 100 V FETs, or use a lower clamp. Add real protection (#13). |
| 10 | MAJ | U2/U3 CC6937S8-3FB020 | Linear range ±20 A, which equals the system limit, so there is no headroom. Noise is 170 mA RMS and offset ±150 mA (±455 mA over temperature), about the size of the 500 mA backflow margin. U2 and U3 are mounted in opposite orientations, so output current reads with the wrong sign until calibrated. | Short term: the ±30 A variant (3FB030), both mounted the same way. For v1.4: a 0.5–1 mΩ shunt with INA241A3 (C6051860, −5 to 110 V), zeroed at startup. |
| 11 | MAJ | Fault path | TIM1 break input is disabled, so every fault goes through the ~1.5 kHz software loop. The sensors sit in the DC paths and never see inductor current. | v1.3, firmware only: PA1 (VsenseIn) = COMP1_INP and PA3 (VsenseOut) = COMP2_INP already, so an input/output overvoltage trip (threshold from the internal VREFINT fractions) → TIM1 break works on this board. v1.4: pins are free to move, see the pin plan below. Trigger the ADC from the PWM timer. |
| 12 | MAJ | Capacitors | Input bank sees about 10 A RMS in buck, output bank about 9 A in boost (LTspice at 80→48 V / 20 A: 8 A in the input bulk). Rated 4 × 2.14 A. Only 8–10 × 100 nF per side as HF bypass. The 100 nF C28233 caps are 100 V, which is fine; an earlier draft wrongly said 50 V. | Add 4–6 × 4.7 µF/100 V 1210 (C437430) per leg plus 100 V polymer caps. Re-rate the electrolytics. |
| 13 | MAJ | Protection | No fuse and no reverse-polarity protection on either port. A reversed battery is shorted through the body diodes. No precharge or anti-spark. | Fuse both ports. N-FET in PV− or LTC4359 (C688238). Add precharge. |
| 14 | MAJ | Bootstrap parts | D1/D4 are SS210 100 V Schottkys that see about 90 V reverse, so leakage is high when hot. V_BS is about 9.3 V, below the 10 V the IRS21867 datasheet recommends. C14/C25 are 1 µF 0402, about 0.4 µF effective at 10 V. | Ultrafast silicon diodes (ES1D/US1D, 200 V). 1–2.2 µF in 0603/0805. |
| 15 | MAJ | Thermal / copper | A 3.5 mm trace in 1 oz copper rises about 160 K at 20 A. About 8 W lands in Q1. The NTC is a 2-pin probe about 45 mm from the FETs, and the firmware never checks it. | 2 oz copper with pours on both layers. Heatsink. NTC at the FETs, wired into the fault logic. |
| 16 | MAJ | USB | No crystal, and the firmware never starts the CRS (clock recovery). Untrimmed HSI48 is about ±3 %; USB needs ±0.25 %. | Enable CRS synced to USB SOF. |
| 17 | MAJ | D7 SS510 | C7420368 is an SS510B in an SMB package, but the footprint is SMA. | Use an SMA part number or change the footprint. |
| 18 | MAJ | BOM fields | Three field names are in use (`LCSC`, `LCSC Part`, `Supplier Part`). JLCPCB reads only `LCSC`, so 34 parts (power parts, MCU, drivers, connectors) would be skipped. | One `LCSC` field (#15). |
| 19 | MAJ | Board rules | 0.09 mm track/clearance, 0 annular ring and 0.8/0.08 mm text are all below JLCPCB minimums. | JLCPCB 2-layer rules (#18). |
| 20 | MAJ | Dead time 333 ns | Costs about 2.4 W of extra body-diode loss per switching leg. | 80–150 ns (see #5). |
| 21 | MIN | Libraries | PCM_JLCPCB, JLCPCB-* and the `JLCPCB` footprint library are not registered anywhere. That causes ~95 ERC and ~97 DRC warnings that hide real issues. 3D model paths use an undefined variable. | One project-local library (#15). |
| 22 | MIN | USB1 | Shell pins 13/14 unconnected; the locating pegs are plated. | Shell to GND via RC. Make the pegs NPTH. |
| 23 | MIN | Sheets / ref-des | Sheet names are vague ("MCU Stuff", "Buck-Boost Stuff", "auxilary power"). Mixed ref-des schemes (UA1, CC_Boot1, C_IN1). ERC reports the power-stage lib_symbol_mismatch items under "/MCU Stuff/" although the parts are in buck_boost.kicad_sch. | #16. |
| 24 | MIN | Docs | CALCULATIONS.typ reads the IRS21867 UVLO thresholds (5.34–6.66 V) as output current; the actual output current is 4 A typical. The README still says US1M bootstrap diodes. | Fix with #17. |
| 25 | MIN | 200 kHz with 16-step dither | The dither produces an audible 12.5 kHz tone. 100–125 kHz would save about 4 W of switching loss. | Consider 100–125 kHz with 22–33 µH. |

## Verdicts on the premise

| Question | Verdict |
|---|---|
| Topology (4-switch buck-boost) | **KEEP.** It is the only simple topology that covers MPPT, bench supply and bidirectional use. No controller IC covers 80 V + bidirectional + buck-boost: LM5176 (55 V), LM5177 (60 V) and LT8390 (60 V) are too low; LT8210 is not bidirectional. |
| MCU STM32F072 | **KEEP for v1.4.** It has 2 comparators and a DAC that can stop the PWM in hardware; v1.3 just doesn't use them. **Later option: STM32G474RBT3** (C1235414), for high-resolution PWM, which would drop the dither and its audible tone. The F334 has no USB. RP2040/RP2350 have no comparators and no break input. |
| FETs | **CHANGE to 100 V** (BSC040N10NS5, drop-in). |
| Gate driver IRS21867 | **CHANGE:** UCC27211A (C1848363, 120 V, integrated bootstrap diode) or UCC27282. |
| Current sensors CC6937 | **CHANGE** to a shunt + INA241A3, with a comparator trip into the timer break input. |
| Capacitors / protection / copper | **CHANGE / ADD**, see #12, #13, #15. |

## Simulation (LTspice, `hardware/tools/sim/power_stage.asc`)

These are simulation results, not measurements. The model:
- Covers the whole power path from plug to plug, with the hall sensors and bootstrap gate drivers.
- Runs open loop with the firmware's duty-cycle map.
- Uses BSC026N08NS5, the LTspice model closest to the fitted FET. The model has no avalanche voltage, so peaks above 80 V show unclamped ringing.

Results: see the table in `tools/sim/README.md`.

## v1.4 analog pin plan (pins may move, except the TIM1 PWM pins PA8, PA9, PA7, PB0)

| Pin | Function | Why |
|---|---|---|
| PA1 | I_L: inductor current, shunt + INA241A3 at the switch node | ADC_IN1 + COMP1_INP. The INA241 is built for PWM common-mode swing. Cycle-by-cycle overcurrent in both directions, and later peak-current-mode control. |
| PA3 | I_OUT: battery/output current | ADC_IN3 + COMP2_INP. Backflow and battery overcurrent trip. MPPT can maximise V_OUT × I_OUT, so no input current sensor is needed. |
| PA4 / PA5 | DAC1 / DAC2 = trip thresholds | They feed COMP1/COMP2 inverting inputs internally. The pins carry the DAC voltage, so nothing else goes there. |
| — | COMP1/COMP2 outputs → TIM1_BKIN internally | No pin needed. |
| PC0 / PC1 | V_IN / V_OUT sense | ADC_IN10/11. Fast overvoltage through the ADC analog watchdog interrupt (a few µs), since both comparators are used for current. |
| PC2 | NTC on the FET heatsink | ADC_IN12 |
| PA0 / PA2 | Spare ADC channels | For example a second NTC or aux-rail monitoring. |

## Ranked v1.4 list

1. Blockers: #1 to #5 and #7.
2. 100 V FETs.
3. Comparator + DAC into the break input; ADC triggered by the timer.
4. Fuses, reverse-polarity protection, precharge.
5. 2 oz copper, heatsink, NTC at the FETs.
6. New gate driver and bootstrap parts.
7. Shunt + INA241.
8. MLCC and polymer caps.
9. Aux supply diode-OR.
10. 100–125 kHz switching.

Firmware follow-up is about 1 week: power.c, tim.c/.ioc, sensors.c, settings.c, system_config.h and the tests.

## Not verified

- D8 (H12VH22U) pinout: the datasheet download was blocked.
- XT60 polarity and hole size: no drawing in the repo.
- L4 saturation current and stock: LCSC lists it as SMD, but the footprint is THT.
- Voltage rating of C_IN1/C_IN2.
- Full land-pattern dimensions: only spot-checked.
- All loss figures are first-order estimates.

## Delta audit: what the PCB_v1.3 branch changed (2026-12-16)

This audit was written against `main`. The unmerged branch `hardware/PCB_v1.3` (Aug–Sep 2026) had already changed parts of the design; it is now merged into `hardware/v1.4`. This section audits only those differences: a kicad-cli netlist of `main` against the merge commit `0c99775`, plus DRC of the merged PCB.

### Status of the 25 findings

| Status | Findings |
|---|---|
| Fixed by the branch | #2 (drain pins 5–8), #4 (R31 to GND, R15 deleted), #8 (VSS to GND), #17 (D7 = C18199171, SMA), #19 (`.kicad_dru` rewritten to the JLCPCB 2 oz floor; power rules moved to net classes), #22 (shell to GND directly, no RC; pegs now NPTH) |
| Fixed on `hardware/v1.4` | #1 (leg B swap; the branch still had it). #18: every part now has exactly one `LCSC` field (48 `LCSC Part` and 14 duplicate `Supplier Part` fields renamed, 2026-12-16). The 29 parts that seemed to have no number had it under `LCSC Part`. Only the H1/H3 mounting holes have none. |
| Still open | #3, #5, #6, #7, #9–#16, #20, #21, #23–#25 |

### New findings from the delta

| # | Sev | Where | Finding | Fix |
|---|---|---|---|---|
| Δ1 | MIN | U5 SY8120B1ABC | Its LCSC number (C88474, correct) was in a field named `LCSC Part`, which JLCPCB does not read (#18). An earlier note here said the field held a resistor; that was a parser error in this audit (U5 is the last component, and the parse ran into the netlist's library section). | Done 2026-12-16: field renamed to `LCSC`. |
| Δ2 | MIN | R30 (110k), R34 (430k) | Preferred, not Basic. All other resistors are Basic. | Done 2026-12-16: R30/R31 110k/15k → **220k/30k** (C22961/C22984, both Basic), still exactly 10.0 V with V_FB = 1.2 V. R34 is redone with #7; use a Basic 0805 part there (0603 is rated 75 V, B2 in `REVIEW_FINDINGS.md`). |
| Δ3 | MIN | R19/R20/R21/R24 | Stock KiCad `R_0402_1005Metric` footprint and no `Class` field, unlike the other 0402s (`PCM_JLCPCB:R_0402`). Parts are Basic. | Use the house footprint. |
| Δ4 | MAJ | PCB DRC | 6 errors: USB1 pads A1B12/A4B9/B1A12/B4A9 are 0.22 mm from the NPTH pegs (rule 0.25 mm); the L4 slots are 6.6 mm (rule max 6.3 mm). 182 unconnected (partial autoroute), 5 dangling vias, 3 dangling tracks. | USB: footprint check against the datasheet. L4: goes away with the MSY2617. Routing is redone in v1.4. |
| Δ5 | MIN | UA1/UB1, Q1/Q3/Q4 | UA1/UB1 moved from the unregistered `JLCPCB` SOIC-8 to `easyeda2kicad` SOP-8; pin nets unchanged. DRC reports these five footprints differ from their library copies. | Compare before any "update from library". |
| Δ6 | MIN | Docs | The merge brought `KiCad/docs/` copies of CALCULATIONS/ROADMAP/STANDARDS and `REVIEW_FINDINGS.md`. | Delete the copies; fold REVIEW_FINDINGS sections D–H into the v1.4 layout notes. |

Schematic-to-PCB parity was 0 at the merge. After today's leg B fix the PCB needs "Update PCB from schematic".
