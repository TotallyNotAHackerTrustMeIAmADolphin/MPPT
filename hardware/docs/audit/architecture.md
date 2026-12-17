# openMPPT v1.3: architecture review from first principles

Date: 2026-12-16. Read-only review. No project file was changed.
Inputs: README, hardware/README.md, STANDARDS.md, ROADMAP_V1.3.md, CALCULATIONS.typ, system_config.h, power.c, tim.c, MPPT.ioc, bom.csv, and the vendored datasheets (STM32F072, IRS21867S, BSC030N08NS5, CC6937). I also exported a netlist from the v1.3 schematic (kicad-cli `sch export netlist`, written to the scratchpad only).
Stock and prices: JLCPCB/LCSC catalogue through the public jlcsearch.tscircuit.com API on 2026-12-16. Prices are USD per unit at quantity 1-9. Tier: B = Basic, E = Extended. Every power part here is Extended, so each one adds JLCPCB's feeder fee.

---

## 0. Bugs found along the way (fix these before any v1.4 discussion)

These are not design-choice questions. Each one would stop v1.3 from working or destroy it.

| # | Finding | Evidence | Effect |
|---|---|---|---|
| A | **The bootstrap refresh notch is shorter than the dead time, so the timer deletes it.** `BOOTSTRAP_REFRESH_TICKS` = 6 % of 3840 = 230 dithered ticks = 14.4 timer ticks = **300 ns**. TIM1 `DeadTime = 16` at 48 MHz = **333 ns**. On an STM32 advanced timer, a complementary pulse shorter than the dead time is not generated at all (RM0091, dead-time insertion). | power.c l.27, tim.c l.94, `CounterMode UP`, `Period 239` | In buck mode, current flows forward through the boost leg. When the boost high side opens for 300 ns, the node rises to Vout through the high-side body diode, never to GND. The boost-leg bootstrap cap therefore **never recharges**. Drain on it is about 250 µA (I_QBS up to 150 µA plus the 100 kΩ gate pull-down at 100 µA, plus Schottky leakage, see D). With C25 = 1 µF/25 V X5R 0402 (about 0.5 µF effective at 10 V), it falls from about 9.3 V to the 5.5 V UVLO in about 2-8 ms. HO then goes low and the full 20 A runs through Q4's body diode: about 18 W in one 5x6 package, which destroys it in seconds. The buck leg in boost mode survives only because its node is pulled down by body-diode freewheeling. With reversed power flow (e-bike regen) the failure moves to the other leg. |
| B | **The dead time is 333 ns.** That is 13 % of each 5 µs period spent in body-diode conduction per leg. | tim.c | About 2.4 W per switching leg at 20 A for nothing (0.9 V x 20 A x 2 x 333 ns x 200 kHz). IRS21867 delay matching is 35 ns max and the FET turns off in td(off) 43 ns + tf 13 ns, so **60-100 ns** is enough. |
| C | **The aux supply input is not connected.** Global label `SHUNT_IN+` (SCT2A25 VIN, its C_IN1/C_IN2, and the EN divider) appears exactly once in the whole design. It is a leftover of the INA240-shunt era and connects to nothing. | netlist: SHUNT_IN+ = {C_IN1, C_IN2, C_IN_BYPASS1, R34, U4.3} | The board never powers up. |
| D | **The SCT2A25 feedback bottom resistor R31 (15 k) has pad 2 unconnected. R15 (110 k) is unconnected on both pads.** | netlist | FB has no path to GND, so the "+10 V" rail regulates to about 1.2 V. The drivers sit in UVLO and the SY8120 (4.5 V minimum input) never starts. |
| E | **The high-side supply is below the IRS21867's recommended range.** Recommended Operating Conditions: **V_B min = V_S + 10 V**. The board makes VCC = 10 V, and the bootstrap cap charges to 10 V minus V_F(SS210) = about 9.2-9.5 V. | IRS21867S datasheet p.4 | The high side runs outside spec. Over temperature it is a step closer to UVLO (VBSUV- 4.9-6.1 V). |
| F | **CALCULATIONS.typ misreads the IRS21867 table.** It says "I_O+ 5.34-6.66 A, I_O- 4.90-6.10 A". Those rows are the **UVLO thresholds in volts**. Output current is 4.0 A typical with no minimum. | IRS21867S p.5 | The gate-drive timing derivation in CALCULATIONS is built on the wrong number. |
| G | **The bootstrap diodes are Schottky (SS210, 500 µA at 100 V at 25 °C, rising strongly with heat).** README still lists US1M. They were changed to SS210 to have one fewer part type. | BOM, STANDARDS | When the high side is on, about 70 V reverse-biases this diode. Hot leakage in the mA range drains the bootstrap cap during long high-side on-times and makes A worse. Use a silicon ultrafast diode (US1M/ES1J) or a driver with an integrated diode. |

A-D are blockers. A and B are firmware or timer settings. C and D are schematic connectivity errors, which ERC should catch (a single-instance global label and floating pins); the user runs ERC by project rule.

---

## 1. Topology, power level, board, frequency

**Verdict: KEEP the 4-switch buck-boost. CHANGE the board stack-up and cooling. RECONSIDER 200 kHz (lean towards 100-125 kHz).**

### Topology
- A buck-only MPPT (most commercial units, e.g. 100 V/20-30 A class) cannot do bench-supply Vout > Vin, cannot charge a 48 V pack from one 36-40 V panel, and cannot run backwards (e-bike). The 4-switch non-inverting buck-boost is the only simple topology that covers all three use cases with one inductor. Keep it.
- A useful side effect: with all FETs off, the 4-switch stage **blocks in both directions** (Q1 and Q4 body diodes face opposite ways). A buck-only MPPT needs an extra blocking FET against night-time backfeed. This one does not.
- The cost: the "idle" leg's high side has to stay on (bootstrap problem, finding A), and the two extra FETs add conduction loss (+1.6 W at 20 A).
- **Dedicated controller ICs do not reach 80 V.** These were checked:
  - LM5176: 55 V (C2860809, $4.48, 2323 in stock).
  - LM5177: 60 V operating, 85 V abs max (TI datasheet SNVSBU4F). Not in the JLC catalogue.
  - LT8390/LT8391: 60 V.
  - MP8859: 22 V.
  - LT8210: 2.8-100 V and suitable, but about $15 at 1k (DigiKey), not stocked at JLC, and **not bidirectional**.
  - LT8228: 100 V and bidirectional, but buck *or* boost, not buck-boost.
  None of them covers 80 V + bidirectional + buck-boost. If the spec dropped to 60 V (48 V battery and 1-2 panels), LM5177 under MCU supervision (ISET/FB driven by the DAC) would remove most of the control-risk firmware. At 80 V, staying discrete and MCU-controlled is the right call.

### Loss budget (model in scratchpad `loss.py`, BSC030N08NS5 numbers, Rds hot = 3.9 mΩ, Qrr 94 nC, Qoss about 80 nC, tr+tf in-circuit about 50 ns)

| Operating point | Pout | Loss | η | Largest items |
|---|---|---|---|---|
| 60→48 V, 20 A, 200 kHz, DT 333 ns, notch actually working (both legs hard-switched) | 960 W | **27 W** | 97.2 % | V·I switching 10.8 W, dead-time diode 4.8 W |
| 60→48 V, 20 A, 200 kHz, DT 60 ns, refresh 1 cycle in 32 | 960 W | 16 W | 98.3 % | switching 6 W, FET conduction 3.1 W |
| same at **100 kHz** | 960 W | **12 W** | 98.8 % | switching 3 W |
| 80→54 V, 20 A, 200 kHz | 1080 W | 19 W | 98.3 % | switching 8 W |
| 40→13.5 V (12 V battery), 20 A, 200 kHz | 270 W | 13.6 W | 95.2 % | switching 4 W, conduction 3.1 W |

The overall figure is fine. **Concentration is the problem.** The hard-switched buck high side (Q1) carries about 8 W at 200 kHz, or about 5 W at 100 kHz. One TDSON-8 on a 2-layer board without a heatsink has R_thJA of about 40-50 K/W (the datasheet says 50 K/W on 6 cm²). 8 W x 45 K/W = 360 K rise, which is impossible. Even 5 W gives 225 K. **A heatsink is mandatory at 20 A**: either a bottom-side heatsink on a thermal-via field with an insulating pad, or TO-220/TOLL parts on a bar. The CALCULATIONS "thermal flag" understates this because it used 25 ns total switching time and ignored Qrr, Coss and the dead-time diode.

### Copper on 2-layer 1 oz
A 3.5 mm trace in 1 oz (35 µm) copper is 0.14 mΩ/mm. By IPC-2221 (external), 20 A in that cross-section (190 mil²) gives **ΔT ≈ 160 K**. The rule only works with 2 oz *and* both-side pours. A 30 mm effective width on two layers drops ΔT to about 5 K. STANDARDS itself says "assumes 2 oz or dual-side reinforcement", but the board is 1 oz.
- Change to **2 oz 2-layer** (cheap at JLC), or 4-layer with 2 oz outer layers.
- Run the full 20 A path as pours on both layers.
- Keep the hot-loop length under 40 mm.

### 200 kHz
At 200 kHz, the F072 gives only 240 ticks (7.9 bit). Dithering over 16 periods produces a **12.5 kHz sub-harmonic**, which is audible as inductor whine and shows up as output ripple at 12.5 kHz. Switching loss scales with f and dominates the budget.
- **100 kHz:** 480 ticks, 8-cycle dither (25 kHz, out of the audible band), about 4 W less loss. It needs 25-33 µH for the same ripple (CALCULATIONS §inductor gave 50 µH for a 4 A ripple target at 100 kHz, 25 µH at 200 kHz). A 22 µH part with 30 A Isat exists (RSEQ32-220M, C37634008, already evaluated).
- **Keeping 200 kHz** is defensible only with a stronger, faster gate driver and a heatsink.

---

## 2. MCU (STM32F072RBT6)

**Verdict: KEEP for v1.4, but use the peripherals it already has. RECONSIDER STM32G474 for a later revision.**

The brief assumed the F072 has no comparators. **That premise is wrong.** The F072 has **2 fast rail-to-rail comparators**, and their outputs can drive the timer **break** input (DS9826 §3.12). It also has a **2-channel 12-bit DAC** that can set the comparator threshold. A hardware overcurrent and overvoltage trip with a latency under 1 µs is therefore possible today:
- Route the Iin/Iout sense outputs to **PA1 (COMP1_INP) / PA3 (COMP2_INP)**. Today ISENSEIN is on PA2.
- Use DAC1 on PA4/PA5 as the INM threshold.
- Send the COMP output to TIM1 BKIN.
- Today `BreakState = TIM_BREAK_DISABLE` and PA6/BKIN is unconnected. **Nothing in hardware stops the PWM on a fault. Every protection path goes through the roughly 1.5 kHz software loop**: a fault takes about 0.7-2 ms to act on. Example: a battery is disconnected at 20 A in CV mode. 20 A into 1.3 mF for 1 ms is +15 V on an output that already sits at the FET rating.

Other F072 gaps:
- **ADC is free-running.** The .ioc has `ContinuousConvMode`, with no TIM1 trigger. Samples land at random points on the ripple. 128x averaging hides this for the slow loop, but it rules out peak/valley sampling and fast inner loops. TIM1 TRGO can trigger the F072 ADC. That is a free change.
- **No FPU.** Not a problem: the fixed-point code is already written.
- **48 MHz on a Cortex-M0** is enough for a 1.5 kHz outer loop. It is not enough for an average-current inner loop in the tens of kHz.

Alternatives:

| MCU | LCSC | Price / stock | What it adds | Problem |
|---|---|---|---|---|
| STM32F072RBT6 (current) | C46046 | $2.36 / 1154 E | USB, 2 COMP, DAC | 240-tick PWM |
| **STM32G474RBT3** (−40..125 °C) | **C1235414** | **$4.06 / 5789 E** | HRTIM at 184 ps (about 27 000 steps at 200 kHz, no dither), 5 ADCs triggered from PWM, 7 COMP, 7 DAC, 6 op-amps, FPU, 170 MHz, crystal-less USB | Different LQFP64 pinout: schematic rework |
| STM32G474RBT6 | C529413 | $6.65 / 2542 E | same | |
| STM32G431RBT6 | C431633 | $5.78 / 950 E | 170 MHz TIM1 (850 ticks), 4 COMP, 3 op-amps, USB | no HRTIM, lower stock |
| STM32F334R8T6 | C80577 | $3.39 / 7545 E | HRTIM 217 ps | **no USB**, which rules it out (USB-CDC is the telemetry path) |
| RP2040 / RP2350A | C2040 $1.00 / C42411118 $1.30 | cheap | no comparator, no break input, weak ADC | wrong class of part for a power stage |

**Migration cost to G474:**
- HAL to HAL, and the fixed-point control code ports unchanged.
- Main work: regenerate CubeMX, rewrite `POWER_PWM_Set` and the timer init for HRTIM (about 200 LOC; the dither tables can be deleted), new ADC/DMA setup, new pin map, retest USB CDC, update the native-test mocks.
- Estimate about 1-2 weeks.
- Worth it only together with a move to peak-current or average-current-mode control. For v1.4 the F072 with COMP→BKIN and an ADC triggered from TIM1 closes the safety gap for $0.

---

## 3. MOSFETs (BSC030N08NS5, 80 V)

**Verdict: CHANGE to 100 V.**

- V_DS max = 80 V on an 80 V bus is **0 % margin**. Ringing at turn-off adds 10-20 V even with good layout. The TVS (VBR ≥ 94.4 V, Vc = 137 V) cannot clamp below the FET rating; CALCULATIONS already admits this.
- 100 V parts cost about the same, as the table shows.

| Part | LCSC | Price / stock | Rds(on) max | Qg | Notes |
|---|---|---|---|---|---|
| BSC030N08NS5 (current) | C501507 | $1.03 / 29 520 | 3.0 mΩ | 61/76 nC | 80 V |
| **BSC040N10NS5** | **C534334** | **$1.07 / 21 127** | 4.0 mΩ | 72 nC max | Same TDSON-8 footprint. Conduction +0.4 W per conducting FET at 20 A. Drop-in. **Recommended.** |
| ISC030N10NM6ATMA1 | C3278643 | $2.98 / 8 930 | 3.0 mΩ | 69 nC | OptiMOS 6, 175 °C, lower Qrr/Qoss. Better for the hard-switched Q1/Q3 positions. TDSON-8FL. |
| BSC035N10NS5 | C2832245 | $1.90 / 7 573 | 3.5 mΩ | 87 nC | middle option |
| BSC027N10NS5 | C534315 | $4.90 / 969 | 2.7 mΩ | 89 nC | low stock, expensive |
| BSC070N10NS5 | C534364 | $0.65 / 27 004 | 7 mΩ | 38 nC | only for a 10 A variant |

- **Avoid the "-VB/-HXY/(ES)" clone listings** of these parts. Their datasheets differ (see the H80N10FB lesson already in CALCULATIONS).
- For a **true 80 V PV input** (cold-morning Voc), the honest fix is either:
  - limit the spec to "PV Voc ≤ 80 V at the lowest temperature" with 100 V FETs, a hardware OV trip at about 85 V, and the TVS as last resort; or
  - move to 120-150 V FETs at 2-3x the Rds(on).
  Recommend the first.
- The CSD19505KCS datasheet in the repo (80 V TO-220) is no improvement in voltage. Its only benefit would be heatsink mounting.

---

## 4. Gate drivers (IRS21867, 600 V)

**Verdict: CHANGE.**

The IRS21867 is a 600 V level-shift part used on an 80 V bus:
- 170 ns typical / 250 ns max propagation delay, up to 35 ns mismatch.
- 4 A typical, with no minimum.
- **V_BS min 10 V recommended**, which v1.3 cannot meet (finding E).
- LCSC C52290 showed **no stock figure** in the catalogue query.

Candidates:

| Driver | LCSC | Price / stock | Why |
|---|---|---|---|
| **UCC27211A** | **C1848363** (VSON-8-EP) | **$1.86 / 8 238** | 120 V boot, **integrated boot diode**, 4 A/4 A, 16-20 ns propagation, VDD 8-17 V. Input VIH max 2.7 V, so 3.3 V logic works. Industry default for 80 V half bridges. |
| UCC27282 | C6902719 (VSON-8) | $1.73 / 1 088 | 120 V. **5 V UVLO** (robust at 10 V), input **interlock** against shoot-through, tolerates −5 V on HS. Better safety; lower stock. |

LM5106, MP1907, 2EDL8034, FD2204 and EG2104 were not found in the JLC catalogue snapshot.

**Bootstrap at 100 % duty:** no bootstrap driver solves this by itself. Three options:
1. **Firmware refresh** (what LM5176 and LT8390 do): reduce DT to about 80 ns. Instead of a 6 % notch on every cycle, insert one low-side pulse of **≥ 300 ns after dead time** every N cycles (N about 8-32). That cuts the forced boost-leg switching loss by N.
2. **Charge pump for the static leg.** In buck mode the boost-leg VS is DC at Vout, so a diode-cap pump driven from the buck switch node can feed it. The reverse holds in boost mode. Cost: about 4 small parts per leg.
3. **Isolated 1 W DC/DC per high side.** v1.1 apparently had an isolated gate supply.

Recommended: UCC27211A + option 1, with option 2 as the hardware fallback. Option 1 is pure firmware and fixes finding A even with the current driver.

Also:
- Raise VCC to about 11.5-12 V if the IRS21867 stays. That needs the 10 V TVS (H12VH22U, 12 V standoff) moved to a 15 V part.
- Change the bootstrap diodes to ultrafast silicon (finding G).
- Enlarge the bootstrap caps from 0402 1 µF/25 V to 0603/0805 1-2.2 µF/25 V.

---

## 5. Current sensing (CC6937S8-3FB020 Hall)

**Verdict: RECONSIDER, change for v1.4.**

CC6937S8-3FB020 datasheet figures (3.3 V, 66 mV/A):
- **Noise 11.25 mV RMS = 170 mA RMS**
- Zero-current error **±10 mV = ±150 mA** at 25 °C
- Offset drift **±30 mV = ±455 mA** over −40 to 125 °C
- Sensitivity error ±3 %
- 230 kHz bandwidth, 1.5 µs response

At dawn the MPPT runs at 100-300 mA, which is at or below the sensor's offset drift. 128x averaging brings noise down to about 15 mA, but the drift does not average out. The firmware's `HARD_BACKFLOW_MARGIN_MA = 500` is about the same size as the drift, so the backflow fault can either nuisance-trip or never trip.

The other reasons to keep it are weak:
- The 3750 V isolation buys nothing: the converter is non-isolated.
- The low insertion loss is matched by a 0.5 mΩ shunt.
- A Hall IC sitting near a 15 µH, 20 A inductor picks up stray field.

Recommended: a **high-side shunt (0.5-1 mΩ, 2512/4-terminal) plus a 110 V common-mode, PWM-rejecting amplifier**, one each at the input and the output.

| Amp | LCSC | Price / stock | Notes |
|---|---|---|---|
| **INA241A3** (−5..110 V CM, 50 V/V, 1.1 MHz, bidirectional, enhanced PWM rejection) | **C6051860** | **$3.47 / 5 444** | 110 V CM gives margin over the 80 V bus |
| INA296A3 | C19712055 | $3.33 / 1 718 | similar part |
| COSINA241A2TR (second-source clone) | C54934062 | $1.57 / 1 645 | unverified clone; datasheet check needed |
| INA240A1 (already in repo) | C2060769 | $0.94 / 13 404 | **80 V CM max = bus max**, no margin, so not for this bus |
| INA181A2 / INA186 | C2058784 $0.37 / C2869854 $0.83 | | **26 V / 40 V CM**: only usable as low-side sensors in the negative returns. That breaks if PV− and BAT− are tied externally. Not recommended. |

Low-current figures with 1 mΩ and 50 V/V: 16 mA per ADC LSB, about 10 µV offset, and roughly 50x lower offset drift than the Hall part. Auto-zero at startup with PWM off.

Bandwidth for protection: 1.1 MHz into F072 COMP → BKIN gives a trip under 2 µs. **A hardware OC trip is needed** (see §2). The 1.5 kHz software loop cannot protect against a shorted output or an inductor driven into saturation.

Integrated alternatives (TMCS1100 C2873352, 80 kHz; ACS724 120 kHz, 5 V; ACS781) have no accuracy advantage at low current and need a 5 V supply.

---

## 6. Passives

**Verdict: CHANGE the bulk capacitor sizing and add MLCCs. KEEP the inductor concept, re-pick it when f changes.**

**Inductor L4.** The 15 µH HCZH-3218-150-M (C53699952, $3.87):
- No stock figure showed in the catalogue query today, and STANDARDS said 88 pcs. That is a sourcing risk.
- LCSC lists it as **SMD-3P 33.5x28 mm**, while the BOM footprint is `IND-TH`. Verify before ordering.
- Core loss at 200 kHz with 6.7 A ripple is not in the datasheet budget; assume about 1 W.
- SMD 15-33 µH parts with ≥ 30 A Isat are effectively absent at JLC. Keep a THT/large SMD flat-wire part.
- At 100 kHz: 22-33 µH, Isat ≥ 30 A (RSEQ32-220M C37634008 already evaluated). Peak current must be checked against the hardware OC trip threshold.

**Bulk caps (LKML2502A331MF, C443153, $0.41, 22 103 stock, 47 mΩ, 2.14 A at 100 kHz).** CALCULATIONS sizes the banks for ΔI_L/(2√3) = 1.15 A RMS. That is only right for the **output cap in buck mode**.
- The **input** cap in buck mode carries Iout·√(D(1−D)) = **10 A RMS at D = 0.5**.
- The **output** cap in boost mode carries Iout·√(D/(1−D)). At 36→48 V with Iin limited to 20 A (Iout 15 A), that is about 8.7 A.
- Because the board runs in both directions, **both banks need about 10 A RMS**. 4 x 2.14 A = 8.6 A is under that, even before accounting for heat.
- The 100 V rating on an 80 V bus is 20 % derating, which is thin.

Fix, per side:
- **4-6 x 4.7 µF/100 V X7S 1210** (GCJ32DC72A475KE01L, C437430, $1.07, 4 010 stock) right at each half bridge, so the MLCCs carry the switching ripple.
- **1-2 polymer hybrid 100 V** parts (e.g. 217EC0028 100 µF/100 V, 35 mΩ, 2.5 A, C42371899, $0.49; or JBLH2101M100E150, C19270696).
- Keep 2-3 electrolytics for bulk.

Today each half bridge has only 0805 100 nF/100 V caps (CL21B104KCFNNNE): 9 on IN_CAP, 11 on OUT_CAP. At 60 V their effective capacitance is about 30-40 % of nominal. That is too little HF decoupling for 20 A edges, and the result is VDS overshoot on 80 V FETs.

---

## 7. Aux power

**Verdict: CHANGE (small).**

- The aux supply is fed from VIN only. Its net is in fact unconnected today (finding C).
- E-bike and battery-side use, bench supply from a battery, and night-time telemetry all need power from **VOUT** too.
- Fix: **diode-OR VIN and VOUT** into the SCT2A25 with 2x SS210 (C14996, Basic, $0.03) or 2x US1M. Keep the 12.5 V UVLO, which then applies to the higher of the two rails.
- SCT2A25 (C5124114, $2.13, 7 726 stock, 5.5-100 V) is a sensible part. Two notes:
  - Its datasheet is marked "Preliminary".
  - Its 4 A peak current is high for a 47 µH inductor.
  An alternative with a long track record is LM5164/LMR38010 (100 V sync, not in the catalogue snapshot). No need to change.
- Mind the standby drain from a battery: about 5-20 mA. Add a way to sleep, for example the SCT2A25 EN driven from the MCU with a latch.

---

## 8. Protection expected in this product class

**Verdict: CHANGE. Currently missing almost entirely.**

| Function | Status v1.3 | Recommendation |
|---|---|---|
| Reverse polarity, **battery port** | none. Reversed battery → Q3+Q4 body diodes short it → kA, fire | **onboard fuse (ATO/Mini blade 30 A, or SMD 30-40 A fuse) on VOUT**, sized so the body diodes survive until it blows. A real reverse-protection FET is better. |
| Reverse polarity, **PV port** | none. Reversed panel → Q2+Q1 body diodes carry Isc continuously (about 9 W per FET) | N-FET in the PV− return (BSC040N10NS5 C534334, gate from PV+ via R + 12 V zener, about 1.6 W at 20 A), or an ideal-diode controller **LTC4359** (4-80 V, C688238, $5.59, 3 704 stock) with a high-side N-FET. LM74700 (65 V) and LM5050-1 (75 V) are **too low** for 80 V. |
| Backfeed at night | inherent blocking of the 4-switch stage when off (good). Firmware backflow limit when on, but the CC6937 offset is ±0.45 A | ok after the §5 sensor fix |
| Fuse | none in BOM | fuse on battery side mandatory. PV side optional (panels are current-limited) |
| Inrush / anti-spark when connecting a battery to 1.3 mF | none | precharge resistor + MOSFET, or an anti-spark XT90-S style connector |
| Fast OC/OV trip | none (software only) | COMP + DAC → TIM1 BKIN (§2) |
| TVS coordination | 5.0SMDJ85CA: Vc 137 V > any 80/100 V FET | keep as a last-resort surge clamp. With 100 V FETs, rely on FET avalanche rating (EAS) and a hardware OV trip at about 85 V. Do not claim the TVS protects the FETs. |
| Temperature | NTC header + MCU internal sensor | put the NTC **on the FET heatsink**, with derating in firmware |
| 3V3 rail | TVS removed (correctly) | fine |

---

## Ranked recommendations for v1.4

1. **Fix the blockers (A-D):** connect the SCT2A25 input; fix the R31/R15 feedback divider; set dead time to about 80 ns; replace the every-cycle 6 % notch with a refresh pulse every N cycles, at least 300 ns after dead time (or a charge pump). *Firmware: small, `power.c` + `tim.c`.*
2. **100 V MOSFETs:** BSC040N10NS5 (C534334), same footprint, about the same price. Optionally ISC030N10NM6 (C3278643) on the hard-switched positions. *Firmware: none.*
3. **Hardware fault trip:** route the current-sense (and Vout-sense) outputs to the COMP inputs, use the DAC as threshold, COMP → TIM1 BKIN. Also trigger the ADC from TIM1. *Firmware: about 100-150 LOC plus an .ioc change.*
4. **Battery-side fuse, reverse-polarity protection, and precharge/anti-spark.** *Firmware: none (optional precharge control).*
5. **2 oz copper, both-side pours, heatsink with thermal-via field (or TO-220/TOLL on a bar), NTC on the heatsink.** Without a heatsink, derate to about 10 A. *Firmware: thermal derating, small.*
6. **Gate driver to UCC27211A (C1848363) or UCC27282 (C6902719)**, ultrafast bootstrap diodes, bigger bootstrap caps. *Firmware: dead-time constant only.*
7. **Current sensing to shunt + INA241A3 (C6051860)**, with auto-zero at startup. *Firmware: calibration constants and an auto-zero routine, small.*
8. **Capacitor rework:** 1210 100 V MLCCs at each leg plus polymer hybrids. Size both banks for about 10 A RMS. *Firmware: none.*
9. **Aux diode-OR from VOUT.** *Firmware: none (optional sleep).*
10. **Lower the switching frequency to 100-125 kHz** with a 22-33 µH inductor (removes the audible 12.5 kHz dither tone, about 4 W less loss). *Firmware: `TIMER_PERIOD` comes from the .ioc; `DITHER_TABLE_SIZE` 16→8; MPPT/sweep step sizes rescaled; retune PI.*
11. *(v1.5, optional)* **STM32G474RBT3 (C1235414)** with HRTIM and peak/average current-mode control. *Firmware: 1-2 weeks port.*

**Overall firmware impact for items 1-10:** about 1 week. The changes are in `power.c` (refresh scheme, dead time), `tim.c`/.ioc (DT, BKIN, ADC trigger, COMP/DAC), `sensors.c` (new current scaling, auto-zero), `settings.c` defaults, `system_config.h` (dither, steps), plus native-test updates for the new PWM map. The architecture (superloop, fixed-point, min-selector controller) stays.

---

## Boardproof feedback

1. **`search_parts` was unusable all session.** The only registered provider is `lcsc`, and every query returned `code=500 … Akamai bot protection`. No Nexar or Digi-Key provider is configured. The fallback it suggests (`lookup_jlcpcb_part_tiers`) has no stock or price data, so a sourcing review cannot be done with Boardproof alone. I used jlcsearch.tscircuit.com through curl instead.
2. **`lookup_jlcpcb_part_tiers` covers only 889 parts** (the CDFER Basic/Preferred library). 45 of 46 identifiers came back "unknown", **including the project's own BOM parts** (C501507, C46046, C52290, C443153, C53699952). In power electronics nearly every relevant part is Extended, so the tool gives almost no signal. It needs a full-catalogue tier source, or at least a lookup by LCSC number against the whole catalogue.
3. **`filter_parts` / `list_part_filters` refuse without a local jlcparts index**, and getting one means a multi-GB download that needs user consent. There is no lightweight online parametric fallback (for example "100 V N-FET, Rds < 5 mΩ, TDSON-8, in stock").
4. **`load_toolset("sourcing")` answered `already_loaded`, yet the tools were still deferred** and had to be fetched with ToolSearch first. The status is misleading.
5. **Nothing for power-stage datasheet parameters.** A helper that extracts Qrr/Qoss/td(on/off)/Rth/SOA for MOSFETs and propagation delay, UVLO and recommended VBS for drivers would have caught finding F (UVLO volts misread as amps), which plain-text PDF extraction also garbles. I did not try `inspect_datasheet` / `fetch_datasheet`, so it is untested whether they do this.
6. **No connectivity sanity check outside ERC.** A plain netlist export showed a single-instance global label (`SHUNT_IN+`) and floating feedback resistors. A cheap read-only "suspicious net" report (single-member global labels, nets with one pin, power ICs with an unconnected FB/VIN) would fit Boardproof's verification toolset and does not depend on running full ERC. I did not run `sch_run_erc` or `check_bom_against_lcsc`.
7. Side note, not Boardproof: jlcsearch returned `stock=null` for exact LCSC-number lookups (C52290, C53699952, C1848363) while the MPN search returned stock. Stock figures here come from the MPN search.

Sources: TI LM5177 datasheet SNVSBU4F (https://www.ti.com/product/LM5177); ADI LT8210 / LT8228 product pages (https://www.analog.com/en/products/lt8210.html, https://www.analog.com/en/products/lt8228.html); vendored datasheets in hardware/docs/Datasheets; JLC catalogue through https://jlcsearch.tscircuit.com.
