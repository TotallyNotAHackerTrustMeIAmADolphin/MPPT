# LTspice power-stage simulation (v1.3)

`power_stage.asc` covers the full power path:

PV source → cable → input plug → CC6937 hall model (U2) → input bulk + ceramic caps → leg A (Q1/Q2) → L4 15 µH → leg B (Q4/Q3) → output caps → CC6937 hall model (U3) → output plug → cable → resistive load.

Each leg has an IRS21867-like driver: source/sink switches, a bootstrap diode (SS210) with a 1 µF cap, and 2.2 Ω gate resistors with turn-off diodes. The PWM sources copy the firmware's TIM1 behaviour: 200 kHz, 333 ns dead time, and a fixed leg at 94 % with a 6 % refresh notch. A complementary pulse shorter than the dead time is dropped, as TIM1 does.

![schematic](power_stage_schematic.png)

Open `power_stage.asc` in LTspice and press Run. `gen_power_stage.py` regenerates the .asc (`python gen_power_stage.py power_stage.asc`). `power_stage.plt` sets up the plots (one curve per pane, fixed axes). Generated files (.raw .log .net .db) are git-ignored. A run takes about 7 min.

**Simulation, not measurement.** Open loop, with the duty cycles the firmware map would set. Leg B is wired as intended, not with the swapped Q3/Q4 of the v1.3 schematic (audit #1). FET model: BSC026N08NS5, the closest LTspice model to the fitted BSC030N08NS5. It has no breakdown voltage, so peaks above 80 V are unclamped ringing. Hot-loop inductance (4 nH per leg) and cable inductance are assumptions.

## Results (last 100 µs of 4 ms)

| | Run 1: buck 80→48 V, 20 A | Run 2: boost 24→48 V, 10 A | Run 3: deep buck 80→13 V, 20 A | Run 4: run 1 with fixed timing (dead time 120 ns, notch 12 %) |
|---|---|---|---|---|
| Leg B bootstrap V_BS min | **0.08 V** | 9.7 V | **2.5 V** | 9.7 V |
| Q4 gate drive max | **0.09 V, never on** | 9.7 V | **2.5 V, never on** | 9.7 V |
| V_out avg (target 48 / 48 / 13 / 48 V) | 40.2 V | 39.0 V | 6.6 V | 45.8 V |
| Efficiency | 95.7 % | 95.0 % | 80.7 % | 96.8 % |
| Loss | 29.9 W | 16.6 W | 16.1 W | 28.5 W |
| Input bulk cap RMS | 8.6 A | 5.5 A | 3.3 A | 10.8 A |
| Output bulk cap RMS | 1.9 A | 8.3 A | 0.7 A | 7.1 A |
| Inductor ripple p-p | 6.6 A | 3.3 A | 2.3 A | 5.8 A |
| Peak V_DS Q1 / Q2 / Q4 | 104 / 103 / – V | 43 / 102 / **210** V | 94 / 102 / – V | 108 / 104 / **207** V |

How to read this:
- **Leg B never switches in buck (runs 1 and 3).** The 300 ns refresh notch is shorter than the 333 ns dead time, so TIM1 drops Q3's pulse and C_boot B drains. All output current then flows through Q4's body diode. The output can't reach its target, and Q4 dissipates about 0.8 V × 20 A, roughly 16 W. Run 4, with dead time 120 ns and notch 12 %, keeps V_BS at 9.7 V. (Audit #5.)
- **Boost spikes on Q4 (runs 2 and 4).** These come from body-diode reverse recovery. During the dead time, Q4's body diode carries the inductor current. Q3's turn-on then recovers it hard: a −26 A spike into the 4 nH loop gives about 200 V for about 2 ns, ringing at about 50 MHz for about 300 ns. A real part would avalanche at about 85–90 V every cycle. Shorter dead time does not remove it. Fixes: hot loop as small as possible with 100 V MLCCs right at each leg, an RC snubber on each switch node, 100 V FETs with low Qrr. (Audit #6, #12.)
- Peaks of about 103 V on Q1/Q2 have the same cause, at a lower level.
- The input bulk capacitor carries about 10 A RMS in buck, and the output bulk about 8 A in boost, against 4 × 2.14 A rated. (Audit #12.)
- The efficiency figures are open-loop and exclude driver, aux supply and copper losses.
