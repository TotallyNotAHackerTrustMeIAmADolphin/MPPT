# LTspice power-stage simulation (v1.4)

`power_stage.asc` covers the full power path:

PV source → cable → input plug → input fuse (2 mΩ, cold resistance assumed) → input bulk + polymer + ceramic caps → leg A (Q1/Q2) → inductor shunt → L4 15 µH (HCZH-3218-150-M) → leg B (Q4/Q3) → output caps → output shunt → output plug → cable → resistive load.

Current sensing is the v1.4 scheme: a 1 mΩ shunt in series with the inductor and a 1 mΩ high-side shunt at the output, each read by an INA241A3 (drawn as an ideal 50 V/V amplifier, output around REF = 1.65 V, so 50 mV/A and ±33 A full scale), with its 1.1 MHz bandwidth as a 145 Ω / 1 nF pole. The ISENSE_L / ISENSE_OUT nets are what the ADC would see. The inductor shunt sits on the switch-node side, so the real INA241 sees a common mode that jumps between 0 and 80 V every edge; the ideal amplifier here has no PWM-step error, so the bench has to confirm the ripple figures below.

Caps per side: 4 × 330 µF electrolytic, 4 × 100 µF polymer and ceramics, each group modelled as one capacitor with its parallel ESR/ESL (1320 µF 11.75 mΩ 3.75 nH; 400 µF 8.75 mΩ 2 nH; 12 µF effective 0.3 mΩ 0.05 nH). Electrolytic: Ymin LKM 100 V 330 µF 12.5×25, 47 mΩ max at 100 kHz and 2.14 A ripple (LCSC C443153 datasheet, LKM table p. 102). Polymer: 217EC0028, ESR ≤ 35 mΩ at 100 kHz. Ceramic: 12 µF effective from 4.7 µF 100 V X7S 1210 parts at 48–80 V is an assumption, the Murata catalog in `Datasheets/` has no DC-bias curve for GCJ32DC72A475.

Each leg has a driver modelled as switches (analyses 1–2: IRS21867-like; analysis 3: UCC27282): source/sink switches, a bootstrap diode (SS210) with a 1 µF cap, and 2.2 Ω gate resistors with turn-off diodes. The PWM sources copy the firmware's TIM1 behaviour at the v1.4 frequency: 125 kHz, 333 ns dead time, and a fixed leg at 94 % with a 6 % refresh notch. A complementary pulse shorter than the dead time is dropped, as TIM1 does.

![schematic](power_stage_schematic.png) (still the v1.3 drawing)

Everything is in the one file `power_stage.asc`. It holds four analyses: analysis 1 (main operating points, active), analysis 2 (bootstrap refresh sweep), analysis 3 (switching-loss sweep) and analysis 4 (body-diode recovery bench), the last three commented out. To switch in the GUI, comment the `!` lines of one block and turn the `;` lines of the other into SPICE directives. Open it in LTspice and press Run. `gen_power_stage.py` regenerates the .asc (`python gen_power_stage.py power_stage.asc`). `power_stage.plt` sets up the plots (one curve per pane, fixed axes). Generated files (.raw .log .net .db) are git-ignored. A 4 ms run takes about 7 min.

**Simulation, not measurement.** Open loop, with the duty cycles the firmware map would set (tuned for v1.3, so V_out lands below target). Leg B is wired as intended; the swapped Q3/Q4 of the v1.3 schematic (audit #1) is fixed on the v1.4 branch. FET model: `QSW`, a VDMOS defined in the file and fitted to Infineon's own LTspice models (`.param fet=1` BSC040N10NS5, `fet=2` ISC030N10NM6). R_DS(on), transfer curve at 40 V, Miller plateau and gate charge match Infineon's within about 10 %; body diode, capacitances and the 105–107 V avalanche are copied over. Infineon's subcircuits themselves stall LTspice 26.1.1 as soon as a second FET hard-commutates. **The results of analyses 1 and 2 below were made with the earlier stand-in model (an 80 V BSC026N08NS5 with R_DS(on) raised, no avalanche) and are due for a rerun.** Hot-loop inductance (4 nH per leg) and cable inductance are assumptions.

## Results (last 96 µs = 12 periods of a 30 ms run)

A 4 ms run gives the same numbers within about 1 %, except run 2's input power, which needs longer to settle.

| | Run 1: buck 80→48 V, 20 A | Run 2: boost 24→48 V, 10 A | Run 3: deep buck 80→13 V, 20 A | Run 4: run 1 with dead time 120 ns, notch 12 % |
|---|---|---|---|---|
| Leg A / B bootstrap V_BS min | 9.8 / 9.6 V | 10.1 / 9.7 V | 9.9 / 9.6 V | 9.7 / 9.7 V |
| V_out avg (target 48 / 48 / 13 / 48 V) | 43.7 V | 42.2 V | 9.3 V | 47.0 V |
| Efficiency | 97.9 % | 97.0 % | 92.3 % | 97.8 % |
| Loss | 17.2 W | 11.5 W | 11.0 W | 20.5 W |
| Input caps RMS: bulk group / polymer group / ceramics | 4.1 / 5.7 / 4.2 A | 2.4 / 3.7 / 4.3 A | 2.1 / 3.1 / 3.3 A | 4.8 / 6.7 / 4.9 A |
| Output caps RMS: same | 1.5 / 2.2 / 3.9 A | 3.9 / 5.4 / 4.6 A | 0.9 / 1.4 / 2.7 A | 3.2 / 4.5 / 5.0 A |
| Inductor current avg / ripple p-p | 18.5 / 7.0 A | 18.0 / 3.8 A | 14.5 / 3.0 A | 21.6 / 6.3 A |
| Peak V_DS Q1 / Q2 / Q4 | 106 / 103 / **213** V | 45 / 102 / **213** V | 100 / 103 / 122 V | 109 / 104 / **209** V |
| Inductor amp avg → A (true) | 2.577 V → 18.54 A (18.53) | 2.551 V → 18.02 A (18.01) | 2.373 V → 14.46 A (14.46) | 2.732 V → 21.64 A (21.64) |
| Output amp avg → A (true) | 2.559 V → 18.18 A (18.17) | 2.089 V → 8.78 A (8.79) | 2.359 V → 14.18 A (14.19) | 2.627 V → 19.54 A (19.54) |
| Ripple at the ADC pin p-p, inductor / output | 334 / 1.5 mV | 184 / 1.6 mV | 141 / 1.5 mV | 298 / 2.8 mV |

How to read this:
- **The v1.3 buck failure is gone at 125 kHz.** The 6 % notch is now 480 ns, longer than the 333 ns dead time, so TIM1 no longer drops Q3's pulse and leg B's bootstrap holds 9.6 V. The firmware should still not rely on this margin (see the refresh section and audit #5, #20).
- **The Q4 spike of about 210 V is still there** in buck and boost, at the settled operating point, so it is not a start-up transient. It is body-diode reverse recovery: during the dead time Q4's body diode carries the inductor current, Q3's turn-on recovers it hard, and the current step rings in the assumed 4 nH loop for a few ns. the model's body diode is the 80 V part's, and a real 100 V FET avalanches at about 105–110 V instead. Fixes are unchanged: small hot loop, 100 V MLCCs at each leg, RC snubber on each switch node (audit #6, #12).
- **Caps.** Per part (÷4), the worst case is run 4: 1.2 A per electrolytic and 1.7 A per polymer on the input, against 2.14 A and 2.5 A ratings. The split between the groups depends on the ESL guesses.
- **Losses** are open-loop and exclude driver, aux supply and copper losses. They fell from 30 W (v1.3, run 1) to 17 W, from the lower frequency, the 4 mΩ FETs and the lower-DCR inductor. The two shunts add about 0.7 W at run 1 (18.5² + 18.2² A² × 1 mΩ), the fuse about 0.2 W.
- **Shunt sensing reads true current.** Both amplifiers average to the true current within 0.02 A. The inductor amp carries the full inductor ripple (up to 7 A p-p, 334 mV at the pin), so the firmware has to average over whole PWM periods or sample at mid-on-time; the output amp sees under 3 mV.

## Bootstrap refresh timing (analysis 2 of `power_stage.asc`)

Question: in single-mode operation one leg sits with its high side on. When and how should that leg briefly turn its low side on so its bootstrap cap recharges, at the lowest cost?

It is analysis 2 in the same `power_stage.asc` (run table in `refresh_runs.py`). For a batch run, `python gen_power_stage.py build/refresh.asc refresh` writes a copy with analysis 2 active into the git-ignored `build/` folder; run it with `LTspice.exe -b build/refresh.asc`, then `python analyse_refresh.py`. The fixed leg refreshes only **once every 16 periods** (one pass of the 16-step DMA dither table). The cost of one refresh is the loss of that period, minus the loss the 15 plain periods around it predict. `python analyse_refresh.py` reads the .raw file and prints the table below. Dead time is 120 ns unless noted. Each run is 640 µs long (80 periods at 125 kHz), with 3 refreshes analysed after 160 µs. Takes about 2.5 min, and the .raw file is about 0.6 GB.

| Run | Case | Cost per refresh | Cost at 1 refresh / 16 periods | V_BS of the fixed leg |
|---|---|---|---|---|
| 1 | buck 80→48 V 20 A, notch 600 ns at the period end (IL minimum) | 24.6 ± 2.0 µJ | 0.19 W | 9.61–9.73 V |
| 2 | buck, notch 230 ns at the period end | 23.3 ± 2.6 µJ | 0.18 W | 9.50–9.65 V |
| 3 | buck, notch 600 ns inside Q1's on-time (IL near maximum) | 35.3 ± 2.4 µJ | 0.28 W | 9.58–9.70 V |
| 4 | as run 1, dead time 333 ns (today's value) | 29.2 ± 2.5 µJ | 0.23 W | 9.58–9.70 V |
| 5 | boost 24→48 V 10 A, notch 600 ns at the period end, leg B PWM mode 1 (Q1 back on at IL maximum) | 15.5 ± 0.2 µJ | 0.12 W | 10.05–10.53 V |
| 6 | as run 5, leg B PWM mode 2 (Q1 back on at IL minimum) | 13.4 ± 0.2 µJ | 0.10 W | 10.08–10.53 V |
| 7 | as run 6, notch 100 ns (low-side pulse dropped) | 12.9 ± 0.3 µJ | 0.10 W | 10.07–10.53 V |

How to read this:
- **Buck (leg B fixed).** The refresh is a hard edge: Q3 turns on while Q4's body diode carries the output current, so it recovers hard. That costs less at low inductor current. A notch at the end of the period, where leg A is off and IL is at its minimum, costs 25 µJ. The same notch in the middle of Q1's on-time costs 34 µJ. Notch width barely matters (230 vs 600 ns). The 333 ns dead time adds about 5 µJ.
- **Boost (leg A fixed).** The refresh needs no low-side pulse at all: during the notch the inductor current pulls VS_A down through Q2's body diode, and that recharges C_boot A (run 7, V_BS up to 10.5 V). Phase hardly matters, 13–16 µJ, because IL ripple (about 3.5 A) is small next to 20 A.
- **How often matters most.** 25 µJ once per 16 periods (128 µs at 125 kHz) is 0.2 W. The same notch in every period, which is today's firmware scheme and run 4 of the main simulation, is 16 times that: about 3 W at 960 W (main run 4 shows 20.5 W loss against 15.1 W for the plain periods here). Droop between refreshes is small: about 250 µA of bootstrap drain from 1 µF gives 0.25 V/ms, so 128 µs between refreshes costs about 30 mV.
- Each buck refresh also produces the same roughly 210 V reverse-recovery spike on Q4 as boost does in every period (main run 2). Rarer refreshes mean fewer avalanche events; the layout and snubber fixes (audit #6) are still needed.

Firmware recommendation (from simulation only, to be checked on the bench):
1. Do not notch every period. Refresh the fixed leg once per 16-period dither pass, for example by writing one entry of the DMA table, or once per N update events with a counter.
2. Buck: put the notch at the end of the period (CCR = ARR − notch), where leg A is off. Width at least dead time + 100 ns, for example dead time 120 ns and notch ≥ 230 ns.
3. Boost: the high-side-off notch alone refreshes leg A. Leg B in PWM mode 2 places Q1's turn-on at IL minimum, but saves only about 1.4 µJ, so this is optional.
4. Dead time 80–150 ns (audit #20). Add `_Static_assert(notch > deadtime + margin)` so the low-side pulse can never be dropped silently.

## Switching-loss sweep (analysis 3 of `power_stage.asc`)

Buck 80→48 V at 20 A, leg A switching, leg B held on, FETs at the default 27 °C, with UCC27282-strength drivers (1.3 Ω source, 0.85 Ω sink). L4 is the 15 µH HCZH at every frequency. Batch: `python gen_power_stage.py build/switching.asc switching`, `LTspice.exe -b build/switching.asc`, then `python switching_runs.py` (37 runs, about 10 min). Losses are measured per FET (V_DS·I_D over the last 10 periods of 1 ms), because the output caps haven't settled enough for P_in − P_out. Open loop, so I_L drifts between 19.3 and 21.3 A, which skews the comparisons by a few percent.

Leg A loss (Q1 + Q2), in W; dead time 333 → 80 ns:

| | BSC040, 10 V | BSC040, 12 V | ISC030, 10 V | ISC030, 12 V |
|---|---|---|---|---|
| 125 kHz | 4.42 → 3.49 | 3.69 → 2.77 | 3.95 → 3.09 | 3.22 → 2.36 |
| 150 kHz | 5.26 → 4.09 | 4.40 → 3.23 | 4.72 → 3.63 | 3.85 → 2.76 |
| 200 kHz | 6.79 → 5.16 | 5.53 → 3.97 | 6.08 → 4.61 | 5.03 → 3.51 |

Turn-on resistor at BSC040, 200 kHz, 12 V, 80 ns: 0 Ω 2.96 W, 2.2 Ω 3.97 W, 4.7 Ω 5.65 W. Proposed setting 12 V, 80 ns, Ron 1 Ω, leg A loss at 125 / 150 / 200 kHz: BSC040 2.36 / 2.72 / 3.37 W, ISC030 1.97 / 2.29 / 2.86 W (0.4–0.6 W below 2.2 Ω). Gate-drive power is 0.14–0.31 W per leg (both FETs).

- Each lever is worth about 1 W at 200 kHz: dead time 80 ns, 12 V gate drive, 0 Ω turn-on resistor. ISC030 saves another 0.4–0.5 W.
- With all four, 200 kHz costs about the same as today's 125 kHz setup (BSC040, 10 V, 333 ns): roughly 2.5–3 W vs 4.4 W.
- Q2 avalanches at about 105 V on every Q1 turn-on, in every case. Runs 33–35 (hot loop 0.5 / 1 / 2 nH, against 4 nH in run 29; BSC040, 200 kHz, 12 V, 80 ns, 1 Ω) show the loop inductance is not what drives it: Q2 still peaks at 107 V, and Q1's loss *rises* from 2.49 W (4 nH) to 3.41 / 5.06 / 6.70 W at 2 / 1 / 0.5 nH, leg A total from 3.37 to 4.30 / 5.99 / 7.66 W at 2 / 1 / 0.5 nH (3.4 W at 4 nH). The cause is Q2's body-diode reverse recovery: Q1 turns on into Q2's stored charge, the recovery current peaks at 120–220 A (more with less loop inductance to limit di/dt), and the snap-off rings Q2 into avalanche. The model's diode (Tt 20 ns, copied from Infineon's) stores about Tt × 20 A = 400 nC; the datasheet gives Qrr 90 nC typ / 180 nC max, but at 100 A/µs, far slower than the ~10 A/ns here, so how pessimistic the model is cannot be told from the datasheet. A bench double-pulse test on v1.4 decides it.

## v1.4 bulk caps and port surge (`v14_bulk_surge.cir`)

A plain netlist with four independent circuits, for the v1.4 part list (`../docs/V1.4_PARTS.md`). The converter legs are ideal current sources at 125 kHz with 22 µH ripple, not switched FETs. Bank per side: 4 × 330 µF electrolytic (47 mΩ, 15 nH assumed), 3 or 4 × 100 µF polymer (35 mΩ datasheet max, or 15 mΩ as a low case; 8 nH assumed), and ceramics as 12 µF effective. The TVS in the netlist is the 5.0SMDJ78A at its worst-case clamp: V_BR 95.8 V, 126 V at 39.7 A. The surge table below was made with the earlier 5.0SMDJ75A (V_BR 92.1 V, 121 V at 41.3 A). Run `LTspice.exe -b v14_bulk_surge.cir`, then `python v14_bulk_surge.py`. About 40 s; the .raw is about 0.4 GB.

| | 3 polymers, ESR 35 mΩ | 3 polymers, ESR 15 mΩ | 4 polymers, ESR 35 mΩ | 4 polymers, ESR 15 mΩ |
|---|---|---|---|---|
| Buck input bank: per electrolytic / per polymer / ceramics (A RMS) | 1.26 / 1.78 / 3.9 | 0.89 / **2.43** / 4.6 | 1.08 / 1.52 / 3.8 | 0.73 / 1.98 / 4.5 |
| Boost output bank: same | 1.27 / 1.79 / 3.9 | 0.90 / **2.45** / 4.5 | 1.09 / 1.53 / 3.8 | 0.74 / 2.00 / 4.5 |

Ratings: electrolytic 2.14 A, polymer 2.5 A. Bus ripple is about 0.4 V p-p in all cases. The polymers take more than their share because, with these ESL guesses, the electrolytics are already inductive at 125 kHz and the two groups resonate near 150 kHz; layout inductance moves this.

v1.4 uses 4 polymers per side (part list). Port surge (80 V on the port, the panel side behind 1 kΩ so it absorbs nothing; bank with 3 polymers, so v1.4's 4th makes it slightly better):

| Pulse | Port peak | TVS peak current | TVS energy | Time above 100 V |
|---|---|---|---|---|
| IEC 61000-4-5 1 kV, 2 Ω, 18 µF coupling | 85.9 V | 0 A | 0 | 0 |
| IEC 61000-4-5 2 kV | 91.9 V | 0.1 A | 0 | 0 |
| 10/1000 µs at the TVS's full 41 A | 100.4 V | 11.5 A | 2.3 J | 0.8 ms |

The bank, not the TVS, absorbs IEC surges: 1.6 mF swallows the charge the 18 µF coupling capacitor can deliver. The IEC source is an ideal 1.2/50 µs double exponential, which delivers more charge than a real generator. Only a long pulse brings the TVS into play, and then the bus sits at the FETs' 100 V minimum breakdown. 

Comparison for the change to the 5.0SMDJ78A (2026-12-22, ngspice version of circuits 4 and 5, worst-case clamp at 25 °C; with the 75A and 3 polymers it gives 91.9 V and 100.5 V, matching the table):

| 4 polymers per side | 5.0SMDJ75A | 5.0SMDJ78A | 5.0SMDJ85A |
|---|---|---|---|
| IEC 61000-4-5 2 kV, port peak | 91.2 V | 91.2 V | 91.2 V |
| 10/1000 µs, 41 A, port peak | 100.1 V | 102.8 V | 108.4 V |
| TVS peak current in that pulse | 10.8 A | 8.6 A | 4.4 A |

Not modelled: common-mode surge to earth, cable resonances, and the FET breakdown itself.
