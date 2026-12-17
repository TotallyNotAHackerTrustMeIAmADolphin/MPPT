# openMPPT documentation fact-check (v1.3)

Date: 2026-12-16. Branch `hardware/audit-v1.3`. Read-only: only this file was written.

Ground truth used:
- kicad-cli 10.0.7 netlist + BOM of `hardware/KiCad/openMPPT_v1.3.kicad_sch`, PCB footprint positions from `openMPPT_v1.3.kicad_pcb`.
- Firmware: `MPPT.ioc`, `Core/Src/tim.c`, `power.c`, `settings.c`, `gpio.c`, `Core/Inc/system_config.h`, `main.h`, `mppt.h`, `platformio.ini`, `scripts/setup_cubemx_env_auto.py`, git history of `MPPT.ioc`.
- Datasheets in `hardware/docs/Datasheets` (pdftotext; Ymin LKM read as images). No new datasheets had arrived when this was written.
- Known findings are cited as `#n` (= `hardware/docs/AUDIT_v1.3.md`) and `F-nn` (= `hardware/docs/audit/circuit.md`).

Verdicts: **WRONG** = contradicts the design, firmware or datasheet. **STALE** = was true for an older revision or plan. **UNVERIFIABLE** = no source in the repo. **CORRECT** = checked and true.

## Verdict per document

| Document | Verdict | Why |
|---|---|---|
| `hardware/docs/CALCULATIONS.typ` | **Rewrite** | Most single numbers and arithmetic check out. But it describes the board as intended, not as drawn (aux supply dead, #3/#4), and several conclusions are wrong: the "200 kHz since the first commit" story, the bootstrap-safe claim, driver current, capacitor RMS current, boost-mode ripple, current-sensor polarity. Keep the datasheet tables; redo sections 2, 3, 6, 9, 10. |
| `hardware/docs/STANDARDS.md` | **Rewrite the Hardware Universe, keep the mandates** | The pin table has 4 of ~30 used pins, and one of them (LED) is wrong. One LCSC number is wrong (D7). The long part-change notes are stale or duplicate CALCULATIONS. |
| `hardware/ROADMAP_V1.3.md` | **Delete** (replace with the ranked v1.4 list in `AUDIT_v1.3.md`) | Several "[DONE]" items are not done or describe parts not on the board (5.1 Ω, 1N4148W, 33-47 µH, R1/R3). One open item cannot be done (SWO on Cortex-M0). |
| `hardware/README.md` | **Rewrite** | The part table and "Critical Design Fixes" list parts that are not on the board (US1M, 1N4148W, 5.1 Ω). Points to a folder that does not exist. Setup notes miss two library problems. |
| `README.md` (hardware parts) | **Rewrite the hardware section** | The "Board" section is entirely v1.1 (CSD19505KCS, isolated B1212S supplies, INA240, XL7005A). Three of four hardware folders it lists do not exist. Vout limit and upload method are wrong. |
| `CLAUDE.md` (hardware statements) | **Keep, fix 2 lines** | Pins, limits, PWM and ADC facts are right. The bootstrap-window sentence (#5) and the 3.5 mm / 20 A rule (#15) are wrong. |

## Claims

Sorted WRONG, STALE, UNVERIFIABLE, CORRECT. Line numbers refer to the current files. CALC = `hardware/docs/CALCULATIONS.typ`, STD = `hardware/docs/STANDARDS.md`, RM = `hardware/ROADMAP_V1.3.md`, HWR = `hardware/README.md`, README = root `README.md`.

### WRONG

| Doc:line | Claim | Verdict | Correct value + evidence |
|---|---|---|---|
| CALC:21, 35, 301, 422; STD:56-57; RM:43-45 | `TIMER_PERIOD=240` (200 kHz) "since the earliest commit", "confirmed via git history" | WRONG | First commit `ddbbde8` (2024-06-01) has `TIM1.Period=479` = 48 MHz/480 = **100 kHz**. It became 239 (200 kHz) in `86a8402` (2025-08-01). That 200 kHz is the current setting is correct. |
| CALC:21; RM:43 | `TIMER_PERIOD = 240` is "in `system_config.h`" | WRONG | Not in `system_config.h`. `MPPT.ioc` has `TIM1.Period=239`; `scripts/setup_cubemx_env_auto.py` adds 1 and passes `-DTIMER_PERIOD=240`. |
| CALC:37-41; RM:49-51; CLAUDE.md:65 | The PWM map is "bootstrap-cap-safe"; the reserved low-side window keeps the idle leg's bootstrap cap charged | WRONG | **#5.** Window = 6 % = 300 ns, TIM1 dead time = 16 ticks = 333 ns (`tim.c:94`); TIM1 drops a complementary pulse shorter than the dead time, so leg B never refreshes in buck mode. |
| CALC:47-51, 73-81; RM:10 | SCT2A25 10 V aux supply is done and "verified"; divider gives 10.0 V | WRONG (as drawn) | Math is right (1.2 × (1 + 110/15) = 10.0 V), but U4 VIN sits on `SHUNT_IN+`, which nothing feeds (**#3**), R31 pad 2 is unconnected and R15 is orphaned, so the rail would regulate to about 1.2 V (**#4**). EN exceeds 6 V abs max above 60.9 V input (**#7**). |
| CALC:55-56; STD:40 | D7 SS510 is LCSC **C18199171** | WRONG | Schematic `LCSC` field is **C7420368** = SS510B in **SMB**, on a `D_SMA` footprint (**#17**). |
| CALC:76-77 | 10 V rail load is about 150-500 mA | WRONG | About 70 mA without fan/LCD backlight: gate charge 4 × 76 nC × 200 kHz ≈ 49 mA + drivers + 3V3 load (circuit.md key calculations). The conclusion (current is not the limit) still holds. |
| CALC:25, 115-117 | 10 V gate drive is "comfortably mid-range" of the driver supply; "optimized for IRS21867 thermals" | WRONG | IRS21867 recommended operating conditions: VB ≥ VS + 10 V (datasheet p.4). 10 V is the minimum, and after the SS210 bootstrap diode V_BS ≈ 9.3-9.5 V, below it (**#14**). |
| CALC:118-123 | Driver output current I_O+ 5.34-6.66 A, I_O− 4.90-6.10 A; 10 V/2.2 Ω = 4.55 A, so the gate resistor is the dominant limit | WRONG | 5.34-6.66 / 4.90-6.10 are the **VCC/VBS UVLO thresholds in volts**, misread from the table (**#24**). Output current is **4.0 A typ** (datasheet p.1 and p.5; CALC:392 itself says 4.0 A). Real peak ≈ 10 V / (2.2 Ω + 1.6 Ω FET internal R_G typ + driver output resistance) ≈ 2-2.6 A, so the driver and the FET's own R_G limit it as much as R36-R39. |
| CALC:170 | 10 V TVS "protects IRS21867 drivers from regulator failure" | WRONG | D8 is a transient part (6 kW, 8/20 µs). If U4's high-side switch fails short, the 80 V bus sits on +10 V with no fuse; a TVS cannot hold that, it will fail. It only covers transients. |
| CALC:183-185; HWR:43-44; RM:37-38 | 3.3 V rail protection "rests on the SY8120B1's own regulation and the upstream Vin OV/UV limits in `system_config.h`" | WRONG | The firmware Vin limits only stop the PWM; they do nothing for the 3V3 rail. The 3V3 rail has no overvoltage protection (fine as a decision, but say so). The D9 removal itself is correct (no D9 in the netlist). |
| CALC:213-214 | LKM ESR 47 mΩ **and** ripple 2.14 A are both "at 100 kHz/25 °C" | WRONG (minor) | Ymin LKM p.102: ESR 0.047 Ω max is at 100 kHz/25 °C, but ripple 2140 mA is at **105 °C**/100 kHz. Temperature factors p.99: ×1.4 at 85 °C, ×2.1 at 50 °C. So the rating is conservative. |
| CALC:216-218 | Bank RMS ripple current ≈ ΔI_L/(2√3) ≈ 1.15 A | WRONG | That formula holds only for the output bank in buck mode, with the 4 A target ripple. Input bank in buck: Io·√(D(1−D)) = **10 A rms** at D = 0.5, 20 A. Output bank in boost: about **10 A** (**#12**, LTspice 8 A). Even buck output with the fitted L4 (ΔI = 6.67 A) is 1.93 A. |
| CALC:226-233 | "3 caps per bank would already suffice" | WRONG | See the row above. 4 × 2.14 A = 8.56 A (at 105 °C) is already below the ~10 A worst case (**#12**). Do not drop to 3. |
| CALC:417, 421-425, 446; STD:53-55 | L4 at 200 kHz gives ΔVout = 78 mV, so it meets the < 100 mV target | WRONG (only buck) | 6.67 A × 11.75 mΩ = 78 mV is the buck case only. In boost the output bank sees the pulsed inductor current: ≈ 23.3 A × 11.75 mΩ ≈ **274 mV** plus ESL. Also ΔI_L = 6.67 A is 33 %, not the 20 % (4 A) target set in CALC:189. |
| CALC:326 | Conduction loss 20² × 3.0 mΩ = 1.2 W per FET | WRONG (low) | Uses R_DS(on) max at 25 °C. At Tj ≈ 100 °C R_DS(on) is about 1.5-1.7× (datasheet R_DS(on)=f(Tj) curve), so ≈ 1.9 W. Audit estimate is about 8 W total in Q1 (**#15**). Also, with the drain tab unconnected (**#2**) the 50 K/W PCB path in CALC:320 does not exist on this board. |
| CALC:290-293 | Current-sensor polarity "isn't derivable from the datasheet alone" | WRONG | CC6937 datasheet p.28: current from IP+ (pins 1-2) to IP− (3-4) reads positive. Netlist: U2 IP− = VIN, IP+ = IN_CAP, so forward input current reads **falling** (1229 @ 10 A is right for Iin). U3 IP+ = OUT_CAP, IP− = VOUT, so forward output current reads **rising**: Iout needs 2867 @ 10 A. `settings.c` uses 1229 for both, so Iout has the wrong sign (**#10**, F-07). |
| CALC:251 | CC6937 supply "3.0-3.3 V nominal" | WRONG (minor) | 3.0-3.6 V, 3.3 V typ (CC6937 electrical table, VCC = 3.3 V series). |
| CALC:409, 445 | HCZH-3218-150-M is "THT 33.5x28mm" | WRONG (minor) | Footprint `IND-TH_L33.5-W23.0-P12.00_HCZH-3218` = 33.5 × 23 mm. (Audit: LCSC lists the part as SMD, not checked.) |
| STD:20 | PC10 LED is "Active-Low" | WRONG | Netlist: PC10 (`LED`) → R2 510 Ω → LED2 anode, LED2 cathode → GND. **Active-high.** `gpio.c:57` initialises it RESET (off), which matches. |
| STD:14-20 | Hardware Universe = "Source of Truth" for the MCU pin map | WRONG (incomplete) | Lists 4 pins. Missing (netlist + `.ioc` agree): PA8 TIM1_CH1 → UB1 HIN, PA7 TIM1_CH1N → UB1 LIN, PA9 TIM1_CH2 → UA1 HIN, PB0 TIM1_CH2N → UA1 LIN (10 k pulldowns R11/R12/R3/R4); PA1 VsenseIn, PA2 IsenseIn, PA3 VsenseOut, PA4 IsenseOut, PA5 NTC (ADC_IN1-5); PA11/PA12 USB; PC13 usbDetect (R19/R20 10k/10k from VBUS); PB3/PB4/PB5 SPI1, PD2 CS; PB12/13/14 LCD RST/DC/CE (on GPIO1); PB10/PB11 I2C2; PC4/PC5 USART3; PC8 fan (TIM3_CH3); NRST (R23 10 k, C30 1 µF). Pin 18 VSS floats (**#8**). |
| STD:35 | C_IN1/C_IN2 are the "Input Filter Cap" | WRONG | They are U4 (SCT2A25) VIN caps on net `SHUNT_IN+`, not the power-stage input filter. Part and LCSC C5449052 are right. |
| STD:7; CLAUDE.md:92 | 3.5 mm traces carry 20 A continuous ("assumes 2oz copper") | WRONG | The PCB file defines no stackup, so copper weight is the 1 oz default. 3.5 mm in 1 oz rises about 160 K at 20 A (**#15**). |
| STD:76-84 | SS210 "comfortably meets every requirement" of both the bootstrap and gate-discharge roles | WRONG (bootstrap) | Fine for D2/D3/D5/D6. For D1/D4 it sees up to ~90 V reverse on a 100 V Schottky, with high hot leakage (**#14**). |
| STD:62; RM:46 | The L4 comparison / 200 kHz re-check is "CALCULATIONS.typ Section 8" | WRONG | It is section 10 (10.3 for L4). Section 8 is "Current Sense". |
| RM:8 | "Change `R1`, `R3` to 200k/4.7k" | WRONG | Dividers are **R5/R6** (Vin) and **R13/R14** (Vout), 200 k/4.7 k. R1 = 510 Ω (LED1), R3 = 10 k pulldown on TIM1_CH2. |
| RM:12; HWR:38 | Gate resistors 5.1 Ω with 1N4148W turn-off diodes [DONE] | WRONG | R36-R39 = **2.2 Ω** (C22939); turn-off diodes D2/D3/D5/D6 = **SS210** (C14996). No 1N4148W in the netlist. |
| RM:23 | "SWO Support: break out SWO to debug header" | WRONG | STM32F072 is a Cortex-M0: no SWO/ITM trace. Cannot be done. |
| RM:34-35 | Overvoltage protection done: 5.0SMDJ85CA "(80V)" | WRONG | 85 V standoff, 104 V max breakdown, 137 V clamp @ 36.5 A (symbol description). It does not protect the 80 V FETs (**#9**, **#6**). Surge-only. |
| HWR:22 | Bootstrap diode US1M, 1 kV | WRONG | D1/D4 = **SS210** 100 V Schottky (**#24**). |
| HWR:23 | Gate-off diode 1N4148W | WRONG | **SS210** (D2/D3/D5/D6). |
| HWR:35 | "Current Filter: C10, C11 removed" | WRONG | C10 and C11 exist: 1 nF on U2 VREF and U2 VOUT (same as C26/C27 on U3). |
| HWR:7-12 | Installing the CDFER PCM package makes `KICAD8_3RD_PARTY` resolve | WRONG | KiCad 10 PCM defines `KICAD10_3RD_PARTY`. The footprints use `${KICAD8_3RD_PARTY}`, which stays undefined (**#21**). |
| HWR:13-14 | Everything else is vendored and "needs no setup" | WRONG | UA1/UB1 use footprint nickname `JLCPCB:`, which is in no library table; the `JLCPCB-*` symbol libraries are not registered either (**#21**, library.md MAJ). |
| HWR:48 | Production files in `hardware/PCB manufacturing/` | WRONG | Folder does not exist. |
| README:37 | Over-voltage limit 60 V on Vout | WRONG | `HARD_LIMIT_VOUT_MAX_MV 80000` (`system_config.h`). The default user limit is 24 V (`settings.c`). |
| README:79-80 | Upload via Black Magic Probe is "standard in platformio.ini" | WRONG | `upload_protocol = dfu`; `blackmagic` is commented out. |
| README:100-103 | `hardware/schematics/`, `hardware/PCB manufacturing/`, `hardware/models/`, `hardware/EasyEDA/` | WRONG | None exist. Only `hardware/KiCad/` (plus `Datasheets`, `sim`, `scripts`, `audit`). |
| README:34 | MPPT is Perturb & Observe | WRONG (firmware) | Default is `MPPT_ALGO_INC_COND` (`mppt.h:18`); P&O is the compile-time alternative. |

### STALE

| Doc:line | Claim | Verdict | Correct value + evidence |
|---|---|---|---|
| CALC:457-458; STD:48-51 | L4 HCZH-3218-150-M is in the schematic but "not yet applied to the PCB" | STALE | PCB L4 already uses `easyeda2kicad:IND-TH_L33.5-W23.0-P12.00_HCZH-3218` at (133.6, 68.0). Schematic-to-PCB parity is clean (library.md). |
| CALC:198-199; RM:28 | Target L4 33-47 µH, Isat > 25 A | STALE | Fitted L4 = 15 µH (sized for 200 kHz, CALC section 10.3). |
| CALC:354-356 | Thermal design must land "before or alongside the 200kHz switch" | STALE | 200 kHz has been the firmware setting since 2025-08-01. The thermal work is still open (#15). |
| CALC:407-409 | FC-SE2822-150M data (15 µH, 30.5 A, 3.5 mΩ, $2.30) | STALE | No longer on the board; only a comparison baseline. Its symbol and `APS0650M470A` still sit in `easyeda2kicad.kicad_sym` (18 symbols, 16 used). |
| RM:13-15 | Reset & debug pinout open: add 10 k SWDIO pull-up, 10 k SWCLK pull-down, 47 Ω series | STALE (done) | Already in the schematic: R25 10 k SWDIO→3V3, R26 10 k SWCLK→GND, R7/R8 47 Ω to ST_LINK1, RESET1 on NRST with R23 10 k pull-up. |
| RM:41 | "...or keeping BRCS030N10SHRA (TO-220)" | STALE | BSC030N08NS5 is fitted. The 100 V option in the audit is BSC040N10NS5 (#6). |
| HWR:30-31 | v1.1 build status | STALE | v1.1 history; not v1.3. Date unverifiable. |
| README:47-55 | Board = openMPPT v1.1: 4× CSD19505KCS, isolated B1212S-1W high-side supplies, INA240A4DR (+ACS712 footprints), XL7005A for 12 V and 3.3 V | STALE | v1.3: BSC030N08NS5 (SMD), bootstrap-only high side, CC6937S8-3FB020 Hall sensors, SCT2A25 (10 V) + SY8120B1 (3.3 V). CSD19505KCS / INA240 / XL7005A / 1N4148W datasheets in `hardware/docs/Datasheets` belong to old revisions. |

### UNVERIFIABLE

| Doc:line | Claim | Verdict | Note |
|---|---|---|---|
| CALC:101-107; STD:69-74 | L2 GXDR1207-470MT: Isat 4.0 A, DCR 90 mΩ, $0.207, 11735 stock; APS0650M470A 2.62 A / 227 mΩ | UNVERIFIABLE | No datasheets. LCSC number C52196367 and 12.5 × 12.5 mm footprint match. Note: SCT2A25 ILIM is "4 A" typ only, so Isat = 4 A has no margin. |
| CALC:88-92 | L3 Isat 2 A | UNVERIFIABLE | No FTC201610S4R7MBCA datasheet. |
| CALC:124 | Gate charge time ≈ 20-25 ns | UNVERIFIABLE (optimistic) | With ~2-2.6 A peak and ~1 A at the 4.6 V plateau, 76 nC takes closer to 40-60 ns. First-order only. |
| CALC:147-148 | 5.0SMDJ85CA 5 kW is a 10/1000 µs rating | UNVERIFIABLE | No TVS datasheet in the repo. Symbol description gives 5 kW, 137 V @ 36.5 A, 5 µA. |
| CALC:162-169 | H12VH22U clamps at 13-15 V @ 20 A | UNVERIFIABLE | No datasheet. Symbol description confirms 12 V standoff, 6 kW, 210 A, 30 V max clamp. Pinout also unverified (audit "Not verified"). |
| CALC:172-182 | H3V3L06B, PTVS3V3S1UR, SMF3.3 clamp figures | UNVERIFIABLE | No datasheets. STM32 VDD abs max 4.0 V is right (DS Table 21). |
| CALC:226-229 | Cheaper LKM alternatives trade 10000 h for 5000 h | UNVERIFIABLE | No survey data in the repo. LKM 12.5 mm is 10000 h at 105 °C (p.99), correct. |
| CALC:368-374 | H80N10FB t_r 92 ns / t_f 82.4 ns | UNVERIFIABLE | No datasheet. The 14 W arithmetic is right. |
| CALC:427-448; STD:48, 61-67 | Candidate inductors' stock, price, Isat, DCR; HCZH Isat 30 A | UNVERIFIABLE | No datasheets; LCSC numbers only. All derived figures (ripple, margins, 0.36/0.88/1.20/1.40 W) recompute correctly from the stated inputs. |
| CALC:271-273 | Old v1.1 defaults were ~3.3× off | UNVERIFIABLE | Old defaults not in the repo. |

### CORRECT

| Doc:line | Claim | Verdict | Evidence |
|---|---|---|---|
| CALC:21-23 | 200 kHz, Vin max 80 V, Iout max 20 A | CORRECT | 48 MHz / 240; `system_config.h` hard limits. |
| CALC:52, 73-81 | SCT2A25: 5.5-100 V in, VFB 1.2 V ±2 %, 2 A cont. / 4 A peak limit, 300 kHz, asynchronous (so D7 is needed), "Preliminary Rev 0.8" | CORRECT | SCT2A25 datasheet pp.1-5 (revision history also lists 0.81). |
| CALC:54 | UVLO 430 k / 47 k starts at ~12.5 V, both E24 | CORRECT | 1.24 V × 477/47 − 0.3 µA × 430 k ≈ 12.45-12.6 V. But EN > 6 V abs max above 60.9 V in (**#7**). |
| CALC:55, 79, 94-99 | D7 is SS510 (100 V, 5 A); SS210 2 A would be overstressed by the 4 A limit | CORRECT | Netlist D7 K = SW, A = GND; symbol description. (LCSC number wrong, see WRONG.) |
| CALC:59-65, 83-88 | SY8120B1: VFB 0.6 V, 68 k/15 k → 3.32 V (E24), 4.5-18 V in, fed from +10 V, ILIM,TOP 2-3.6 A, 500 kHz, 4.7 µH, LCSC C88474 | CORRECT | SY8120B1 datasheet; netlist U5 IN/EN = +10V, R32 68 k / R33 15 k. |
| CALC:51 | 110 k / 15 k are E96 values | CORRECT | Also E24. |
| CALC:124-128 | Miller plateau 4.6 V, Qg 76 nC max; 170-250 ns delay = 4-5.5 % of 5 µs | CORRECT | BSC030N08NS5 Table 6; IRS21867 p.5. |
| CALC:129-135 | 100 k gate pulldowns R9/R10/R17/R18 give a defined off state; 100 µA at 10 V | CORRECT | Netlist: R9 HO_A–VS_A, R10 LO_A–GND, R17 HO_B–VS_B, R18 LO_B–GND. Note R9/R17 drain the bootstrap caps (part of #5). |
| CALC:140-149, 159 | 5.0SMDJ85CA: VRWM 85 V, VBR max 104 V, VC 137 V @ 36.5 A ≈ 5 kW, IR 5 µA, bidirectional "CA" on a "TVS-Uni" symbol; placed next to the XT60s | CORRECT | Symbol description; **#9**. PCB: D10 (106.7, 111.3) vs VIN1 (106.7, 120.0); D11 (160.4, 111.0) vs VOUT1 (160.3, 120.1). |
| CALC:150-158 | BSC030N08NS5 VDS max = 80 V, zero margin; no 85 V TVS can protect it | CORRECT | Datasheet p.1; **#6**. |
| CALC:172 | D9 removed | CORRECT | No D9 in the netlist. |
| CALC:189-195, 405 | L = Vout(Vin−Vout)/(ΔI·f·Vin): 50 µH at 100 kHz, 25 µH at 200 kHz for 80→40 V, 4 A | CORRECT | Recomputed. |
| CALC:203-215 | ESR max 0.1 V / 4 A = 25 mΩ; part-number decode LKM-L-250-2A-331-M-F = 12.5 × 25 mm, 100 V, 330 µF, ±20 %; 47/4 = 11.75 mΩ (53 % margin); 4 × 2.14 = 8.56 A; C15-C18 on IN_CAP, C20-C23 on OUT_CAP | CORRECT | Ymin LKM pp.6, 102; netlist. |
| CALC:219-225 | 100 V on 80 V = 20 % derating; ripple frequency factors 0.40/0.50/0.80/0.90/1.00 | CORRECT | Ymin LKM p.99. |
| CALC:237-241 | 200 k / 4.7 k, R_th 4.59 kΩ, 10 nF, f_c 3.47 kHz | CORRECT | Netlist R5/R6 + C13, R13/R14 + C24; 1/(2π·4592·10 nF) = 3466 Hz. 80 V → 1.837 V; full scale 143.7 V. |
| CALC:248-266 | CC6937S8-3FB020: 3750 V_RMS, 66 mV/A, V_OUTQ 1.65 V, 0.33-2.97 V at ±20 A, 1.5 µs, 230 kHz, 0.5 mΩ; C10/C26 1 nF VREF, C12 100 nF VCC, 1 nF on VOUT (C11/C27) | CORRECT | CC6937 datasheet; netlist (C28 is the VCC cap for U3). ±20 A = system limit (**#10**). |
| CALC:275-287, 294 | Defaults 285 @ 10 V, 855 @ 30 V, 2048 @ 0 A, 1229 or 2867 @ 10 A | CORRECT (arithmetic) | Recomputed; matches `settings.c`. Sign: see WRONG. |
| CALC:309-322 | BSC030N08NS5 table: R_DS(on) 2.6/3.0 mΩ, Qg 61/76 nC, t_r 12 ns, t_f 13 ns (R_G,ext 3 Ω), C_oss 700/910 pF, R_thJA 50 K/W (6 cm², 1 layer, 70 µm), Tj 150 °C, Rev 2.3 | CORRECT | Datasheet Tables 2-6. |
| CALC:328-338, 349, 357-358 | P_sw = ½·80·20·25 ns·f = 2.0 / 4.0 W; total 3.2 / 5.2 W; P_tot = 125/50 = 2.5 W; R_thJC 0.5/0.9 K/W | CORRECT (arithmetic) | First-order model; real loss is higher (**#15**, #20 dead-time loss). |
| CALC:363-366 | Gate power 76 nC × 10 V × f = 76 / 152 mW | CORRECT | Recomputed. |
| CALC:385-399 | IRS21867 t_on/t_off 170/250 ns, MT 35 ns, t_r 22/38 ns, t_f 18/30 ns, 4.0 A; delay 1.7-2.5 % → 3.4-5 % of period | CORRECT | IRS21867 p.5. |
| CALC:411-419 | 15 µH: ΔI 13.3 / 6.67 A, peak 26.7 / 23.3 A, Isat margin 14 % / 31 %, 157 / 78 mV, 20² × 3.5 mΩ = 1.40 W | CORRECT (arithmetic) | Recomputed (78 mV holds in buck only, see WRONG). |
| CALC:441-455 | Comparison table: 89 %, 29 %, 304 % margins; 53.4 mV; 1.20/0.88/0.36 W; $1.56 premium | CORRECT (arithmetic) | Recomputed from the stated inputs. |
| STD:17-19 | SWDIO 10 k pull-up + 47 Ω; SWCLK 10 k pull-down + 47 Ω; BOOT0 10 k pull-down | CORRECT | R25, R7; R26, R8; R22. |
| STD:25-34, 36-39, 41-46 | LCSC numbers for Q1-Q4, U1, UA1/UB1 (C52290), U2/U3, U4, U5, L2, L3, L4, C15-C23, D8, D10/D11, D1-D6, all connectors | CORRECT | Netlist fields. UA1/UB1's C52290 is in `Supplier Part`, not `LCSC`, so JLCPCB would skip it (**#18**). |
| STD:86-92 | D2/D3/D5/D6 are now D_SMA on the PCB; board not routed | CORRECT | PCB footprints; 310 unconnected items (audit baseline). |
| STD:95-98 | kicad-cli path; 16 vendored parts; `hardware/tools/scripts/swap_part.py` | CORRECT | Files exist; 16 easyeda2kicad parts in use (18 symbols in the lib). |
| RM:9, 11, 16, 29, 30 | Male XT60PW-M both ports; SY8120 10→3.3 V; 3.47 kHz filter; 4 × 330 µF 100 V; CC6937 replaces INA240 | CORRECT | Netlist/BOM. |
| RM:21-22, 31-33, 54-56 | Nokia header, UI header, thermal design, DRC/ERC audit still open | CORRECT | LCD split over GPIO1 + SPI/I2C1 (F-21); ERC 363 / DRC 402 violations. |
| RM:37; RM:41 | D9 removed; BSC030N08NS5 SMD migration done | CORRECT | Netlist. (80 V margin: **#6**.) |
| HWR:5 | KiCad 10.0 format | CORRECT | `generator_version "10.0"` in .kicad_sch/.kicad_pcb. |
| HWR:19-21, 24-26, 34, 36-37, 49 | SCT2A25 100 V, SY8120B1, BSC030N08NS5 PG-TDSON-8 80 V/100 A/3.0 mΩ/76 nC, CC6937, H12VH22U 12 V/6 kW, 5.0SMDJ85CA 85 V/5 kW; 200 k/4.7 k; aux SCT2A25/SY8120; male XT60; vendored path | CORRECT | Netlist/BOM, datasheets. |
| README:10-12, 15-17 | 200 kHz, 16-step dither 240 → 3840 steps, TIM1 + DMA; 6 ADC channels (Vin, Vout, Iin, Iout, MOSFET temp, MCU temp) | CORRECT | `MPPT.ioc`, `system_config.h`, `adc.c` (IN1-IN5 + TEMPSENSOR). |
| README:38-40, 51-52, 56 | 20 A in/out; 12.5 V Vin floor; 85 °C internal; STM32F072RBT6 @ 48 MHz; 4-switch buck-boost; LCD on SPI1 | CORRECT | `system_config.h`; RCC HSI48; netlist. (FET NTC is never checked, F-14.) |
| CLAUDE.md:15, 52, 65-68, 72, 90 | DFU upload default; 6 ADC channels; 200 kHz / `TIMER_PERIOD=240` / 3840 steps; bootstrap-only high side; LCD CLK PB3, DIN PB5, DC PB13, CE PB14, RST PB12; LED PC10; fault codes 1-7 in `FaultReason_t` order; hard limits 80/12.5/80 V, 20 A, 85 °C | CORRECT | `platformio.ini`, `.ioc`, `main.h:117-122`, `system_types.h`, `system_config.h`, netlist. |

## Counts

| Doc | WRONG | STALE | UNVERIFIABLE | CORRECT |
|---|---|---|---|---|
| CALCULATIONS.typ | 18 | 4 | 10 | 23 |
| STANDARDS.md | 9 | 1 | 2 | 4 |
| ROADMAP_V1.3.md | 10 | 3 | 0 | 3 |
| hardware/README.md | 8 | 1 | 0 | 2 |
| README.md (hardware) | 4 | 1 | 0 | 2 |
| CLAUDE.md | 2 | 0 | 0 | 1 |

A row that names several docs is counted once for each doc it names.

## Not checked

- No datasheet for L2, L3, L4, D1-D8, D10/D11, the TVS alternatives or the candidate inductors and MOSFETs, so their specs stay unverifiable.
- Prices and stock were not re-queried.
- Firmware-only claims in the root README (telemetry fields, 15 s sweep, PI details) were out of scope.
