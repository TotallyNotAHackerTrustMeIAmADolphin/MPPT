# openMPPT v1.3 design audit (issue #14) — DRAFT, in progress

Tool: Boardproof MCP (ERC/DRC via kicad-cli 10.0.7, JLCPCB 2-layer 1 oz profile, local JLCPCB tier index).
Date: 2026-12-16. Status: schematic net review + BOM pass done; datasheet checks for items marked *verify* still open.

## Baseline numbers

| Check | Result |
|---|---|
| ERC | 13 errors, 350 warnings (190 = JLCPCB symbol/footprint libs not in the project's lib tables, 140 pin-type warnings from easyeda2kicad symbols with "Unspecified" pins) |
| DRC | 402 violations (28 courtyard overlaps, 24 mask bridges, 18 clearance, **12 shorts**, 8 malformed courtyards, invalid board outline), **310 unconnected items** |
| JLCPCB floor | board rules below fab minimums: track/clearance 0.09 mm (inner-layer rule on a 2-layer board), annular ring 0, hole-to-hole 0.25 mm, silk text 0.8 mm / 0.08 mm |
| BOM | 137 lines: 88 Basic, 5 Preferred Extended, 44 with **no/unknown LCSC number** (all easyeda2kicad parts, Q1–Q4, U1–U5, UA1/UB1, L2–L4, C15–C23, C_IN1/2, USB1, XT60, LEDs, R19–R24, C29) |
| verify_board | not run yet (PCB will be re-laid out, #18) |

Conclusion on the PCB: it is far from routed and has shorts; it is a rework from scratch, not a fix-up.

## Findings (severity: CRIT = board won't work or will fail in the field, MAJ = out of spec / unbuildable at JLCPCB, MIN = cleanup)

| # | Sev | Where | Finding | Proposed fix |
|---|---|---|---|---|
| 1 | CRIT | U4 (SCT2A25 aux buck) | U4 VIN (pin 3) is on net `SHUNT_IN+`, which connects only C_IN1/2, C_IN_BYPASS1 and R34 — **nothing feeds it**. The +10 V rail (gate drivers, 3V3 buck, MCU) never comes up. | Feed `SHUNT_IN+` from VIN; for bidirectional/e-bike mode, diode-OR VIN and VOUT into it. |
| 2 | CRIT | U4 feedback | R31 pin 2 unconnected: FB divider has no bottom leg (R30 110k to +10 V, R31 15k to nothing). | R31 pin 2 → GND (110k/15k gives 10 V at 1.2 V ref — *verify* SCT2A25 V_FB). |
| 3 | CRIT | Q1–Q4 BSC030N08NS5 | 80 V V_DS on a design with 80 V max Vin/Vout (system_config.h) — zero margin before ringing on the switch node. | 100 V FETs, same PG-TDSON-8 footprint (e.g. BSC040N10NS5 / BSC070N10NS5 — pick by LCSC stock). Or derate the system to ≤60 V. |
| 4 | CRIT | D10/D11 TVS "85V" | 85 V standoff ⇒ clamps ≈130+ V, far above the FETs' 80 V. They protect nothing. | Coordinate: TVS standoff ≥ max operating V (80 V), clamp < FET V_DS — only possible with 100 V+ FETs (#3) or a lower system max. |
| 5 | CRIT | C1–C8, C37–C48 (100 nF 0805, C28233) | C28233 is a 50 V part, placed on IN_CAP / OUT_CAP (up to 80 V). | 100 V X7R 0805/1206 (e.g. C1206 100 nF 100 V, Basic if available). |
| 6 | MAJ | C15–C23 330 µF (LKML2502A331MF) | No LCSC number; voltage rating unconfirmed (*verify* — must be ≥100 V for 80 V bus, plus ripple-current rating at 20 A). 8× 12.5 mm THT cans. | Pick a JLCPCB-stocked 100 V low-ESR part; add LCSC number. |
| 7 | MAJ | C_IN1/C_IN2 2.2 µF 1210 | No LCSC number, voltage unknown; sit on the (to-be-fixed) VIN aux input. | 100 V X7R 1210. |
| 8 | MAJ | U2/U3 CC6937S8-3FB020 hall current sensors | Range *verify*: if ±20 A, full scale = max current (no headroom for ripple peaks / overcurrent detection at 20 A limit). | Confirm range; if 20 A, use a higher-range variant. |
| 9 | MAJ | L4 HCZH-3218-150-M 15 µH THT | Saturation/RMS current *verify* vs 20 A + ripple. No LCSC number. | Confirm I_sat ≥ ~25 A. |
| 10 | MAJ | D7 SS510 (C7420368) | Boardproof package check: LCSC part's package does not match the D_SMA footprint. | Use an SMA SS510 part number or change the footprint. |
| 11 | MAJ | Board rules (.kicad_dru / .kicad_pro) | Inner-layer 0.09 mm track rule and 0 annular ring on a 2-layer board; silk text below JLCPCB minimum. | Reset to JLCPCB 2-layer rules (0.127/0.127 mm, 0.3 mm drill, 0.15 mm ring, 1 mm/0.15 mm text). |
| 12 | MIN | R15 (110k) | Completely unconnected leftover. | Delete. |
| 13 | MIN | USB1 pins 13/14 (shell) | Unconnected. | Shell → GND (or via RC to GND). |
| 14 | MIN | IRS21867 at 10 V VCC | V_BS after the SS210 bootstrap diode ≈ 9.4 V, close to the driver's VBS UVLO (≈8–9 V, *verify*). Low margin at long on-times (also why BOOTSTRAP_REFRESH_TICKS exists in firmware). | Consider 12 V aux rail (D8 is already a 12 V TVS — re-check). |
| 15 | MIN | Libraries | 190 ERC warnings: symbols/footprints point at `PCM_JLCPCB`, `JLCPCB-*`, `easyeda2kicad`, `ProPrj_STM-easyedapro` libraries that the project tables don't contain; 16 symbols differ from their library copy. | Issue #15: one project-local library. |
| 16 | MIN | Sheet structure | Power-stage parts (Q1–Q4, L4) and aux supplies show up under the sheet named "MCU Stuff"; sheet names like "Buck-Boost Stuff", "auxilary power". Mixed ref-des schemes (C_IN1, CC_Boot1, UA1, gaps R16/R27/R28). | Issue #16. |
| 17 | MIN | ERC power flags | 4× power_pin_not_driven (VIN, +10V, ...) and 4× pin_not_driven on Connectors sheet (R19/R21/R24/C29). | PWR_FLAGs on VIN/VOUT/GND; check connector-sheet nets. |

## Still to check
- Datasheet confirmation of items marked *verify* (Boardproof live search was down: LCSC 500 behind bot protection).
- Gate resistor / dead-time values vs IRS21867 and BSC0xx Qg; bootstrap cap sizing.
- Sense dividers: R5/R6 200k/4.7k ⇒ 80 V → 1.84 V (OK for 3.3 V ADC); check NTC divider and ADC filter caps.
- USB-C CC resistors 5.1k (R21/R24) — OK for sink; confirm wiring once connector sheet is cleaned.
