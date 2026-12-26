# LTspice power-stage simulation (v1.4)

`power_stage.asc` covers the full power path of the board, plug to plug: PV source → cable → plug → input fuse → capacitor bank → leg A → inductor shunt → inductor → leg B → capacitor bank → output shunt → plug → cable → load, with gate drivers, bootstrap and current sensing.

**Simulation, not measurement.** No v1.4 board has been built. It runs open loop, with fixed duty cycles. The results are explained with plots in [HARDWARE_v1.4.pdf](../docs/HARDWARE_v1.4.pdf), chapter "Simulation".

![schematic](../docs/img/power_stage_schematic.png)

Part names are older than the board: Q1 = Q201, Q2 = Q202, **Q4 = Q203, Q3 = Q204**, L4 = L201.

## Run it

- In LTspice: open `power_stage.asc` and press Run. Analysis 1 (operating points) is active. `power_stage.plt` sets up the plots.
- Everything: `python run_all.py` (about 15 min). Single parts: `python run_all.py main refresh switching diode bulk`. It starts one LTspice process per run, one after another. LTspice uses every CPU thread; several at once take many times as long.
- Gate resistor, frequency, limits and snubbers: `python gate_runs.py` (131 runs, about an hour), or single runs with their numbers.
- A run that takes longer than 5 min is stopped, and the script prints how far it got and where the time steps pile up.
- Results: `python analyse_refresh.py`, `python switching_runs.py`, `python v14_bulk_surge.py`, `python gate_runs.py table`, and `python ../docs/figures.py` for all numbers and plots of the document.
- `power_stage.asc` is generated: change `gen_power_stage.py` or a run table (`main_runs.py`, `refresh_runs.py`, `switching_runs.py`), then run `python gen_power_stage.py power_stage.asc`. Everything generated in `build/` is git-ignored.

## The model

| Part | Model |
|---|---|
| FETs | `QSW`, a VDMOS fitted to Infineon's LTspice models (`fet=1` BSC040N10NS5, `fet=2` ISC030N10NM6): R_DS(on), transfer curve, Miller plateau and gate charge within about 10 %, breakdown at 105 to 107 V. Infineon's own subcircuits stall LTspice 26.1.1 as soon as a second FET hard-commutates |
| Driver UCC27282 | switches with 1.3 Ω source, 0.85 Ω sink; 12 V; internal bootstrap diode; no propagation delay |
| Gate | 10 Ω with a B5819W SL across it, 100 kΩ gate to source. All results below are from runs with it, except the hand-edited refresh checks under analysis 2. The board on this branch still has an SS210; pull request 53 changes it |
| Inductor | 15 µH · sech²(I / 50 A), so −30 % at 30 A as in the datasheet; 2.2 mΩ; no core loss |
| Capacitors per side | 4 × 330 µF (47 mΩ, 15 nH), 4 × 100 µF polymer (35 mΩ, 8 nH), ceramics 5.3 µF effective. ESL and ceramic value are assumed |
| Current sensing | 0.5 mΩ, ideal 100 V/V around 1.66 V; bandwidth and output filter as one 245 Ω / 1 nF pole. Both signals are inverted, as on the board |
| Hot loop | 5 nH and 1 mΩ per leg, estimated from the pad positions with `loop_inductance.py` |
| Body diode | storage time 8.5 ns, so 170 nC at 20 A, assumed: between 90 nC (typical) and 180 nC (maximum) of the datasheet test |

Not in the model: copper resistance, output fuse, core loss, amplifier disturbance from the switching edges, temperature (27 °C throughout).

## Corrected on 2026-12-22

- **Shunts, amplifiers, ceramics, frequency and dead time** now match the board.
- **Hidden clamp:** the bootstrap diode was an SS210 with 100 V breakdown. Bootstrap diode and bootstrap capacitor lie between the switch node and the gate supply, so the diode clamped the ringing and burnt about 13 W that no result showed. The driver's own diode replaces it. All switching losses published before are too low (3.97 W for leg A).
- **Gate resistor, hot loop, diode:** the board changed from 2.2 Ω to 10 Ω for turn-on. The model now has 5 nH instead of 4 nH and 170 nC instead of 240 nC at 20 A.
- **Stalled runs:** the bench for the diode recovery (analysis 4) sat in the same circuit as the converter. Before its ramp starts at 1 µs it forced time steps of 0.6 ps on everything. It is now only in the diode file; a 4 ms run takes about 80 s.

## Results

### Analysis 1: operating points (last 32 periods of 4 ms, FET loss measured)

| | Buck 80 → 48 V, 20 A | Boost 24 → 48 V, 10 A | Buck 80 → 13 V, 20 A | Boost 40 → 80 V, 10 A |
|---|---|---|---|---|
| Output | 958 W, 48.0 V | 475 W, 47.8 V | 274 W, 13.4 V | 791 W, 79.6 V |
| Inductor current average | 20.0 A | 20.5 A | 20.5 A | 20.3 A |
| Loss Q1 / Q2 | 5.5 / 2.6 W | 1.5 / 0.0 W | 5.1 / 3.4 W | 1.5 / 0.1 W |
| Loss Q4 / Q3 | 1.5 / 0.1 W | 2.2 / 2.6 W | 1.5 / 0.0 W | 2.9 / 5.2 W |
| Gate drive | 0.34 W | 0.32 W | 0.34 W | 0.33 W |
| Peak V_DS Q1 / Q2 / Q4 / Q3 | 99 / 108 / 108 / 105 V | 45 / 105 / 108 / 72 V | 102 / 108 / 69 / 41 V | 50 / 108 / 108 / 102 V |
| Input capacitors RMS: electrolytic / polymer / ceramic group | 4.2 / 6.4 / 5.4 A | 0.8 / 1.2 / 1.7 A | 3.4 / 5.5 / 5.5 A | 1.1 / 1.6 / 1.8 A |
| Output capacitors RMS: same | 1.0 / 1.4 / 1.6 A | 4.5 / 6.6 / 6.8 A | 0.6 / 1.0 / 1.2 A | 4.4 / 6.6 / 5.6 A |
| Bootstrap minimum, leg A / B | 11.3 / 9.7 V | 11.2 / 11.1 V | 11.3 / 9.8 V | 11.1 / 11.1 V |
| Inductor sense signal | 0.661 V = 19.99 A | 0.634 V = 20.52 A | 0.632 V = 20.55 A | 0.643 V = 20.35 A |
| Output sense signal | 2.657 V = 19.94 A | 2.157 V = 9.94 A | 2.684 V = 20.48 A | 2.157 V = 9.94 A |

The copper and fuse losses are added in `../docs/figures.py`; total 15.1 / 11.6 / 14.9 / 15.0 W.

### Analysis 2: bootstrap refresh

The leg that stands still pulses once in 16 periods. Cost of one refresh = loss of that period minus the loss its neighbours predict.

| run | case | excess per refresh (uJ) | = W at 1/16 | base loss (W) | VBS min..max (V) | Vds fixed HS max (V) | Id peak LS / HS (A) | Vout (V) | IL avg (A) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | buck, notch 600 ns at period end (IL near minimum) | 16.74 ± 0.97 (n=6) | 0.21 | 10.4 | 10.90..11.12 | 108 | 60 / 41 | 48.09 | 18.1 |
| 2 | buck, notch 180 ns at period end | 15.99 ± 0.83 (n=6) | 0.20 | 10.2 | 10.65..11.09 | 108 | 58 / 40 | 48.07 | 18.3 |
| 3 | buck, notch 600 ns inside Q1 on-time (IL near maximum) | 22.38 ± 1.48 (n=6) | 0.28 | 10.3 | 10.89..11.11 | 108 | 66 / 44 | 48.09 | 18.2 |
| 4 | buck, notch 600 ns at period end, dead time 333 ns | 21.95 ± 1.50 (n=6) | 0.27 | 11.1 | 10.80..11.10 | 108 | 60 / 41 | 48.04 | 17.9 |
| 5 | boost, notch 600 ns at period end, leg B PWM mode 1 (Q1 back on at IL maximum) | 8.71 ± 0.20 (n=6) | 0.11 | 7.5 | 11.22..11.38 | 51 | 34 / 50 | 47.84 | 19.0 |
| 6 | boost, notch 600 ns at period end, leg B PWM mode 2 (Q1 back on at IL minimum) | 7.88 ± 0.17 (n=6) | 0.10 | 7.7 | 11.23..11.35 | 48 | 29 / 46 | 48.04 | 19.2 |
| 7 | boost, notch 100 ns (low side dropped), leg B PWM mode 2 | 7.51 ± 0.41 (n=6) | 0.09 | 7.6 | 11.18..11.33 | 45 | 32 / 46 | 48.06 | 19.1 |

Refreshing in every period would cost 16 times as much, 3.3 W in buck mode. Best: low-side pulse at the end or the start of the period (same loss, checked with run 1 of analysis 1), at least dead time + 100 ns wide. In boost mode with forward current, switching the high side off briefly is enough (run 7). **With reverse current it is not:** the body diode of the high side holds the switch node up. Checked on 2026-12-24 by editing the netlist of run 7 by hand (`Vbat N002 0 48.1` instead of `Rload`, `IL0=-20 Iin0=-20 Io=-10 wB=2.37u tB=0`, `V(VB_A)=8`): in seven refreshes the bootstrap falls from 7.91 to 7.50 V with the 100 ns notch and rises from 8.07 to 8.61 V with a 200 ns notch (120 ns low side). So always use a real low-side pulse.

**The firmware uses 400 ns once in 64 periods.** The two checks of this paragraph and the one above were run with the SS210 gate diode and not repeated. Checked the same way (runs 2 and 7 with `RB=64 wB=400n tB=0` or `RA=64 wA=400n tA=4.6u`, driver current 400 µA, 1.95 ms): in buck mode 17.4 µJ per refresh (0.054 W), and in five refreshes the bootstrap rises from 9.15 to 9.58 V or falls from 10.81 to 10.24 V, depending on the start. In boost mode with reverse current it rises from 9.12 to 9.58 V.

### Analysis 3: first switching sweep, with the old model and 2.2 Ω (buck 80 → 48 V, 20 A, last 10 periods of 1 ms)

**Not the board of today:** run 1 has 2.2 Ω, 4 nH and 240 nC. The sweep shows which assumptions matter; analysis 5 has the numbers for the board. The inductor current drifts a little between runs (open loop), so differences below about 10 % mean nothing.

| run | change against run 1 | P_Q1 W | P_Q2 W | snubber W | leg A W | driver W | IL A | Q1 peak A | VS_A max V | ns above 100 V |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | none | 3.46 | 10.45 | 0.00 | 13.91 | 0.31 | 21.5 | 100 | 108 | 135 |
| 2 | f 1.25e+05 | 2.77 | 6.32 | 0.00 | 9.09 | 0.20 | 22.2 | 95 | 108 | 133 |
| 3 | f 1.5e+05 | 3.09 | 7.48 | 0.00 | 10.58 | 0.24 | 21.8 | 96 | 108 | 133 |
| 4 | dt 3.33e-07 | 3.32 | 12.59 | 0.00 | 15.92 | 0.32 | 21.6 | 102 | 108 | 136 |
| 5 | f 1.25e+05, dt 3.33e-07 | 2.71 | 7.71 | 0.00 | 10.42 | 0.20 | 22.3 | 97 | 108 | 135 |
| 6 | f 1.5e+05, dt 3.33e-07 | 3.03 | 9.05 | 0.00 | 12.08 | 0.24 | 22.0 | 98 | 108 | 134 |
| 7 | Vdrv 10 | 4.71 | 7.15 | 0.00 | 11.85 | 0.22 | 21.4 | 90 | 108 | 125 |
| 8 | Ron 1 | 2.97 | 11.98 | 0.00 | 14.95 | 0.31 | 21.5 | 104 | 108 | 135 |
| 9 | Ron 4.7 | 5.07 | 6.34 | 0.00 | 11.41 | 0.32 | 21.4 | 87 | 108 | 127 |
| 10 | Ron 10 | 6.68 | 2.91 | 0.00 | 9.59 | 0.32 | 21.1 | 71 | 108 | 108 |
| 11 | Ron 22 | 8.88 | 1.49 | 0.00 | 10.37 | 0.33 | 20.8 | 54 | 108 | 72 |
| 12 | fet 2 | 2.87 | 4.46 | 0.00 | 7.33 | 0.30 | 21.5 | 69 | 106 | 46 |
| 13 | fet 2, Ron 10 | 5.11 | 1.31 | 0.00 | 6.42 | 0.31 | 21.2 | 47 | 106 | 39 |
| 14 | Lhot 2e-09 | 4.75 | 6.51 | 0.00 | 11.26 | 0.31 | 21.5 | 117 | 108 | 99 |
| 15 | Lhot 8e-09 | 2.78 | 12.10 | 0.00 | 14.87 | 0.31 | 21.4 | 79 | 108 | 172 |
| 16 | Rloop 0.01 | 3.34 | 9.29 | 0.00 | 12.63 | 0.31 | 20.7 | 97 | 108 | 106 |
| 17 | Rloop 0.03 | 3.20 | 8.03 | 0.00 | 11.23 | 0.31 | 20.1 | 94 | 108 | 79 |
| 18 | Rloop 0.1 | 2.85 | 5.27 | 0.00 | 8.12 | 0.31 | 18.5 | 87 | 108 | 47 |
| 19 | TtA 4.5e-09 | 3.22 | 5.33 | 0.00 | 8.55 | 0.31 | 21.5 | 74 | 108 | 77 |
| 20 | Ron 10, TtA 4.5e-09 | 5.45 | 1.76 | 0.00 | 7.21 | 0.32 | 21.2 | 52 | 108 | 66 |
| 21 | Rloop 0.03, TtA 4.5e-09 | 2.96 | 4.39 | 0.00 | 7.35 | 0.31 | 20.1 | 70 | 108 | 39 |
| 22 | Csn 4.7e-09 | 3.41 | 2.29 | 6.31 | 12.01 | 0.31 | 21.3 | 102 | 108 | 15 |
| 23 | Ron 10, Csn 4.7e-09 | 7.65 | 1.07 | 3.79 | 12.50 | 0.32 | 21.0 | 73 | 90 | 0 |
| 24 | f 1.25e+05, Ron 10 | 4.59 | 2.00 | 0.00 | 6.59 | 0.20 | 22.0 | 68 | 108 | 105 |

Lhot, Rloop and TtA (charge storage time of the body diode) are assumptions about parts nobody has measured. Csn is the snubber capacitor on the empty pads, with 1 Ω. In all runs but 23 the switch node reaches the breakdown voltage.

### Analysis 4: body diode in the datasheet test (50 V, 100 A/µs)

| | model | datasheet |
|---|---|---|
| BSC040N10NS5, 50 A: Qrr / trr / V_SD | 86 nC / 42 ns / 0.84 V | 90 nC typ., 180 nC max. / 54 ns / 0.86 V |
| ISC030N10NM6, 25 A: Qrr / trr | 96 nC / 44 ns | 56 nC typ., 84 nC max. / 46.5 ns |

### Analysis 5: gate resistor, frequency, limits and snubbers (`gate_runs.py`)

Buck 80 → 48 V at 20 A or boost 40 → 80 V at 10 A unless the row says otherwise; last 16 periods of 1 ms. "Switching FET" is the one that turns on (buck Q201, boost Q204), "diode FET" the one that rings (buck Q202, boost Q203). Best estimate: 5 nH hot loop, 170 nC, 0.3 nH source inductance in the gate loop. The range of the stored charge comes from the datasheet, 360 nC stands for a hot worst-case part.

| case | R_G Ω | switching FET W | diode FET W | leg W | peak A | V_DS max V | ns above 100 V | slope V/ns |
|---|---|---|---|---|---|---|---|---|
| best estimate | 2.2 | 4.0 | 6.7 | 10.6 | 73 | 108 | 104 | 58 |
| best estimate | 4.7 | 5.0 | 4.5 | 9.4 | 66 | 108 | 105 | 51 |
| best estimate | 10 | 6.3 | 2.4 | 8.7 | 56 | 108 | 105 | 41 |
| best estimate | 22 | 8.4 | 1.5 | 9.9 | 45 | 108 | 92 | 29 |
| stored charge 90 nC | 2.2 | 3.7 | 4.5 | 8.2 | 62 | 108 | 74 | 46 |
| stored charge 90 nC | 4.7 | 4.5 | 3.0 | 7.5 | 56 | 108 | 76 | 40 |
| stored charge 90 nC | 10 | 5.6 | 1.8 | 7.5 | 47 | 108 | 78 | 32 |
| stored charge 360 nC (hot or worst part) | 2.2 | 4.5 | 12.5 | 17.1 | 96 | 108 | 175 | 83 |
| stored charge 360 nC (hot or worst part) | 4.7 | 6.0 | 8.9 | 14.9 | 87 | 108 | 177 | 74 |
| stored charge 360 nC (hot or worst part) | 10 | 7.9 | 4.6 | 12.5 | 74 | 108 | 168 | 61 |
| hot loop 3 nH | 2.2 | 4.8 | 4.3 | 9.1 | 77 | 108 | 68 | 61 |
| hot loop 3 nH | 4.7 | 5.6 | 2.7 | 8.4 | 69 | 108 | 68 | 53 |
| hot loop 3 nH | 10 | 6.7 | 1.6 | 8.3 | 58 | 108 | 65 | 42 |
| hot loop 9 nH | 2.2 | 3.2 | 8.7 | 12.0 | 65 | 108 | 165 | 49 |
| hot loop 9 nH | 4.7 | 4.1 | 6.8 | 10.9 | 60 | 108 | 161 | 46 |
| hot loop 9 nH | 10 | 5.6 | 3.9 | 9.5 | 52 | 108 | 161 | 38 |
| no source inductance | 2.2 | 3.1 | 8.6 | 11.7 | 83 | 108 | 126 | 67 |
| no source inductance | 4.7 | 4.2 | 5.8 | 10.0 | 74 | 108 | 124 | 59 |
| no source inductance | 10 | 5.8 | 2.8 | 8.6 | 61 | 108 | 114 | 48 |
| source inductance 0.6 nH | 2.2 | 4.9 | 4.8 | 9.7 | 64 | 108 | 67 | 46 |
| source inductance 0.6 nH | 4.7 | 5.7 | 3.4 | 9.1 | 59 | 108 | 69 | 42 |
| source inductance 0.6 nH | 10 | 6.7 | 2.1 | 8.8 | 51 | 108 | 73 | 35 |
| soft diode | 2.2 | 3.8 | 6.1 | 9.9 | 68 | 108 | 28 | 40 |
| soft diode | 4.7 | 4.8 | 4.4 | 9.2 | 62 | 108 | 28 | 36 |
| soft diode | 10 | 6.3 | 2.8 | 9.1 | 54 | 108 | 44 | 31 |
| boost 40 to 80 V | 2.2 | 3.2 | 6.7 | 9.9 | 71 | 108 | 81 | 6 |
| boost 40 to 80 V | 4.7 | 4.1 | 4.4 | 8.5 | 63 | 108 | 76 | 5 |
| boost 40 to 80 V | 10 | 5.0 | 2.3 | 7.3 | 52 | 108 | 65 | 4 |
| boost 40 to 80 V | 22 | 6.2 | 1.2 | 7.4 | 39 | 108 | 40 | 3 |
| boost, 90 nC | 2.2 | 3.0 | 4.6 | 7.6 | 60 | 108 | 53 | 6 |
| boost, 90 nC | 4.7 | 3.7 | 3.0 | 6.7 | 53 | 108 | 50 | 5 |
| boost, 90 nC | 10 | 4.5 | 1.7 | 6.2 | 44 | 108 | 45 | 4 |
| boost, 360 nC | 2.2 | 3.7 | 12.5 | 16.2 | 94 | 108 | 145 | 5 |
| boost, 360 nC | 4.7 | 4.9 | 8.8 | 13.7 | 84 | 108 | 138 | 4 |
| boost, 360 nC | 10 | 6.4 | 4.2 | 10.6 | 70 | 108 | 120 | 3 |
| old model (cross-check) | 2.2 | 3.6 | 10.2 | 13.8 | 99 | 108 | 144 | 82 |
| old model (cross-check) | 4.7 | 4.9 | 6.7 | 11.6 | 89 | 108 | 137 | 73 |
| old model (cross-check) | 10 | 6.7 | 3.0 | 9.7 | 72 | 108 | 121 | 58 |
| 150 kHz | 2.2 | 3.3 | 5.0 | 8.4 | 72 | 108 | 104 | 57 |
| 150 kHz | 4.7 | 4.1 | 3.4 | 7.5 | 64 | 108 | 104 | 50 |
| 150 kHz | 10 | 5.0 | 2.0 | 7.0 | 54 | 108 | 103 | 41 |
| 125 kHz | 2.2 | 3.0 | 4.2 | 7.3 | 70 | 108 | 105 | 56 |
| 125 kHz | 4.7 | 3.6 | 2.9 | 6.6 | 63 | 108 | 104 | 49 |
| 125 kHz | 10 | 4.4 | 1.8 | 6.2 | 53 | 108 | 103 | 40 |
| boost, 150 kHz | 2.2 | 2.5 | 4.8 | 7.3 | 67 | 108 | 79 | 6 |
| boost, 150 kHz | 4.7 | 3.1 | 3.2 | 6.3 | 59 | 108 | 75 | 5 |
| boost, 150 kHz | 10 | 3.8 | 1.7 | 5.5 | 49 | 108 | 66 | 4 |
| boost, 125 kHz | 2.2 | 2.2 | 3.8 | 6.0 | 64 | 108 | 78 | 6 |
| boost, 125 kHz | 4.7 | 2.7 | 2.6 | 5.2 | 57 | 108 | 74 | 5 |
| boost, 125 kHz | 10 | 3.2 | 1.4 | 4.6 | 47 | 108 | 64 | 4 |

10 Ω has the lowest loss of 2.2, 4.7 and 10 Ω in every case (level with 4.7 Ω at 90 nC). A lower frequency lowers the loss, not the spike.

**Lower voltage or current, no snubber:** the peak stays at 108 V everywhere, so there is no voltage limit that the model calls safe.

| case | R_G Ω | switching FET W | diode FET W | leg W | peak A | V_DS max V | ns above 100 V | slope V/ns |
|---|---|---|---|---|---|---|---|---|
| input limit 70 V | 2.2 | 3.2 | 4.9 | 8.2 | 72 | 108 | 81 | 52 |
| input limit 70 V | 10 | 5.3 | 2.2 | 7.4 | 56 | 108 | 78 | 38 |
| input limit 60 V | 2.2 | 2.7 | 3.6 | 6.3 | 70 | 108 | 65 | 45 |
| input limit 60 V | 10 | 4.4 | 1.8 | 6.2 | 56 | 108 | 63 | 34 |
| boost, output limit 70 V | 10 | 3.6 | 1.8 | 5.4 | 48 | 108 | 50 | 4 |
| boost, output limit 60 V | 10 | 2.5 | 1.3 | 3.8 | 45 | 108 | 40 | 3 |
| 50 to 24 V, 20 A | 10 | 3.1 | 2.1 | 5.2 | 55 | 108 | 48 | 29 |
| 40 to 24 V, 20 A | 10 | 2.6 | 1.6 | 4.3 | 53 | 108 | 34 | 23 |
| 50 to 24 V, 10 A | 10 | 1.7 | 0.7 | 2.5 | 37 | 108 | 35 | 19 |
| 60 to 48 V, 10 A | 10 | 2.4 | 0.7 | 3.1 | 38 | 108 | 50 | 23 |
| 80 to 48 V, 10 A | 10 | 3.4 | 0.9 | 4.3 | 37 | 108 | 91 | 32 |
| 80 to 48 V, 5 A | 10 | 2.1 | 0.3 | 2.4 | 24 | 108 | 73 | 23 |
| 40 to 24 V, 20 A, 360 nC | 10 | 3.0 | 2.2 | 5.2 | 70 | 108 | 63 | 35 |
| boost 24 to 48 V, 10 A | 10 | 2.6 | 1.7 | 4.4 | 53 | 108 | 35 | 2 |
| 50 to 24 V, 20 A | 2.2 | 1.9 | 3.0 | 4.9 | 66 | 108 | 52 | 37 |
| 80 to 48 V, 10 A | 2.2 | 2.1 | 3.5 | 5.6 | 51 | 108 | 96 | 45 |

**Snubbers, R_G = 10 Ω.** Across the lower FET unless the row says "across Q203". The snubber path has 1 nH unless stated.

| snubber | switching FET W | diode FET W | snubber resistor W | leg W | peak A | V_DS max V | ns above 100 V | slope V/ns |
|---|---|---|---|---|---|---|---|---|
| 1 nF, 3.3 Ω | 6.2 | 1.2 | 1.2 | 8.6 | 57 | 108 | 4 | 34 |
| 2.2 nF, 3.3 Ω | 6.4 | 1.1 | 2.5 | 10.0 | 57 | 107 | 2 | 33 |
| 4.7 nF, 3.3 Ω | 6.5 | 1.1 | 5.5 | 13.1 | 57 | 103 | 1 | 33 |
| 2.2 nF, 1 Ω | 6.8 | 1.1 | 1.6 | 9.5 | 57 | 100 | 0 | 23 |
| 4.7 nF, 1 Ω | 7.2 | 1.1 | 3.6 | 11.9 | 58 | 93 | 0 | 9 |
| 10 nF, 1 Ω | 7.7 | 1.0 | 8.3 | 17.0 | 59 | 91 | 0 | 7 |
| 2.2 nF, 3.3 Ω, boost | 5.6 | 2.2 | 1.7 | 9.4 | 57 | 108 | 57 | 4 |
| 4.7 nF, 3.3 Ω, boost | 6.0 | 2.1 | 4.5 | 12.6 | 60 | 108 | 58 | 4 |
| 4.7 nF, 1 Ω, boost | 6.9 | 2.1 | 2.4 | 11.4 | 65 | 108 | 50 | 4 |
| 2.2 nF, 1 Ω, boost | 5.9 | 2.1 | 0.8 | 8.9 | 59 | 108 | 47 | 4 |
| 4.7 nF, 1 Ω, hot loop 9 nH | 6.0 | 1.1 | 4.4 | 11.6 | 56 | 108 | 11 | 9 |
| 4.7 nF, 1 Ω, 360 nC | 8.4 | 1.1 | 4.5 | 14.0 | 75 | 101 | 1 | 46 |
| 4.7 nF, 1 Ω, 3 nH in the snubber | 7.1 | 1.1 | 3.8 | 12.0 | 57 | 107 | 4 | 32 |
| 4.7 nF, 2 Ω | 6.8 | 1.1 | 4.8 | 12.6 | 57 | 85 | 0 | 29 |
| 4.7 nF, 1 Ω, 150 kHz | 5.7 | 1.0 | 2.7 | 9.4 | 56 | 93 | 0 | 9 |
| 4.7 nF, 1 Ω, 60 V | 4.8 | 0.8 | 2.6 | 8.2 | 59 | 76 | 0 | 23 |
| 4.7 nF, 1 Ω, boost, 60 V | 3.5 | 1.2 | 1.4 | 6.2 | 56 | 108 | 28 | 3 |
| 2.2 nF, 1 Ω, 60 V | 4.6 | 0.8 | 1.4 | 6.8 | 58 | 89 | 0 | 24 |
| 4.7 nF, 1 Ω, 60 V, all worst | 4.0 | 0.8 | 4.7 | 9.5 | 69 | 108 | 6 | 40 |
| 4.7 nF, 1 Ω across Q203, boost | 6.1 | 1.1 | 3.6 | 10.8 | 56 | 95 | 0 | 3 |
| 2.2 nF, 1 Ω across Q203, boost | 5.6 | 1.1 | 1.6 | 8.3 | 55 | 101 | 3 | 3 |
| 4.7 nF, 1 Ω across Q203, boost, 60 V | 3.0 | 0.8 | 2.3 | 6.1 | 48 | 76 | 0 | 3 |
| 4.7 nF, 1 Ω, 5 A | 3.5 | 0.1 | 2.1 | 5.7 | 30 | 91 | 0 | 6 |
| 2.2 nF, 1 Ω, 5 A | 3.0 | 0.1 | 0.7 | 3.9 | 27 | 89 | 0 | 8 |
| 4.7 nF, 2 Ω, 3 nH in the snubber | 6.7 | 1.1 | 5.0 | 12.7 | 57 | 102 | 1 | 34 |
| 4.7 nF, 3.3 Ω, 3 nH in the snubber | 6.5 | 1.1 | 5.6 | 13.2 | 56 | 108 | 2 | 35 |
| 4.7 nF, 5 Ω, 3 nH in the snubber | 6.3 | 1.1 | 5.9 | 13.4 | 56 | 108 | 3 | 37 |
| 4.7 nF, 2 Ω across Q203, boost, 3 nH in the snubber | 5.6 | 1.1 | 4.9 | 11.5 | 54 | 102 | 1 | 4 |
| 4.7 nF, 3.3 Ω across Q203, boost, 3 nH in the snubber | 5.3 | 1.0 | 5.6 | 12.0 | 54 | 108 | 2 | 4 |
| 4.7 nF, 5 Ω across Q203, boost, 3 nH in the snubber | 5.2 | 1.1 | 5.9 | 12.2 | 53 | 108 | 3 | 4 |
| 4.7 nF, 2 Ω across Q203, boost, 6 nH in the snubber | 5.5 | 1.1 | 5.2 | 11.7 | 54 | 108 | 6 | 4 |
| 4.7 nF, 3.3 Ω across Q203, boost, 6 nH in the snubber | 5.3 | 1.1 | 5.7 | 12.1 | 54 | 108 | 4 | 4 |
| 4.7 nF, 5 Ω across Q203, boost, 6 nH in the snubber | 5.2 | 1.1 | 5.9 | 12.2 | 53 | 108 | 4 | 4 |
| 4.7 nF, 2 Ω, 60 V, 4 nH in the snubber | 4.5 | 0.8 | 3.4 | 8.7 | 57 | 107 | 1 | 30 |
| 4.7 nF, 2 Ω across Q203, boost, 60 V, 6 nH in the snubber | 2.7 | 0.8 | 3.2 | 6.6 | 46 | 104 | 1 | 3 |

- With 2.2 Ω the snubbers do not help: 2.2 nF and 4.7 nF with 3.3 Ω both stay at 108 V.
- In boost mode the snubber must sit across Q203. Across Q204 it does nothing for the peak.
- **The inductance of the snubber path decides.** The pads on the board have about 4 nH at Q202 and Q204 and 6 to 8 nH beside Q201 and Q203 (filament estimate without the copper planes, so an upper bound). With 3 nH or more the peak stays at 102 to 108 V, but the time above 100 V falls from about 100 ns to a few ns per period.
- Runs 104 to 131 give the table in the section "Measuring the spike" of the document: 8 nH hot loop, 100 kHz, 170 and 360 nC. The current there is the average in the inductor.
- The snubber resistor takes 2 to 6 W with 4.7 nF, depending on voltage and current. A 1206 part does not survive that.

The model may be pessimistic: Infineon measured 94.4 V on a 100 V buck stage at 80 V and 10 A without a snubber. Sources and comparison with other designs: [HARDWARE_v1.4.pdf](../docs/HARDWARE_v1.4.pdf), section "Snubbers".

### `v14_bulk_surge.cir`: capacitor current and port surge

Ideal current sources instead of FETs, 200 kHz, 4 polymers per side, TVS 5.0SMDJ78A at its worst-case clamp.

| Polymer ESR, ceramics | Buck input: electrolytic / polymer / all ceramics | Boost output: same |
|---|---|---|
| 35 mΩ, 5.3 µF | 1.06 / 1.60 / 4.27 A | 1.07 / 1.61 / 4.21 A |
| 35 mΩ, 12 µF | 1.05 / 1.56 / 4.53 A | 1.06 / 1.57 / 4.42 A |
| 15 mΩ, 5.3 µF | 0.75 / 2.04 / 5.30 A | 0.75 / 2.06 / 5.25 A |
| 15 mΩ, 12 µF | 0.72 / 2.02 / 5.45 A | 0.71 / 2.02 / 4.99 A |

Ratings: electrolytic 2.14 A, polymer 2.5 A.

| Surge on an 80 V port | Port peak | TVS peak current | Time above 100 V |
|---|---|---|---|
| IEC 61000-4-5 1 kV | 85.6 V | 0.1 A | 0 |
| IEC 61000-4-5 2 kV | 91.2 V | 0.2 A | 0 |
| 10/1000 µs, 41 A | 102.7 V | 8.8 A | 1.7 ms |

The bank absorbs the IEC surges, not the TVS. Not modelled: common-mode surge, cable resonance, breakdown of the FETs.
