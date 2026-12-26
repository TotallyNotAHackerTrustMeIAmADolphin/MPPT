# Simulated power stage: method, failure cases, results

The C code from `firmware/control/` runs unchanged against a model of the v1.4 power stage (software in the loop, SIL). ngspice solves the circuit and calls the code once per control step (every 8.8 to 12 µs, one or two switching periods) with raw ADC counts; the code answers with timer compare values. Why it is done this way and what comes next is in [PLAN.md](../PLAN.md).

**Everything here is simulation. Nothing has been measured on a board or run on a real chip.** State: 2026-12-25.

## Run it

```
pip install -r firmware/requirements.txt
python firmware/run_tests.py firmware/sim
```

Needs ngspice: on Windows it comes with KiCad 10, on Ubuntu `libngspice0`. The script spreads the tests over all cores, about 1 min; `python -m unittest discover -s firmware/sim -k <name>` runs single ones. The very first C build takes about 2 min more. GitHub runs the tests on every push to `firmware/`.

The same power stage also runs with the finished firmware: `firmware/emulator/` executes `firmware.elf` on an emulated Cortex-M4 with the comparators, fault inputs, outputs, locks, preload registers, ADC flags and settings pages of the manual. That tests the register settings, the start sequence and the interrupt, but no timing, and only as we read the manual. `test_comms.py` lets the real `scripts/mppt_tool.py` talk to it, also while current flows; the USB connection between them is not emulated.

```
pio run -d firmware -e board
python firmware/run_tests.py firmware/emulator
```

## The model

| Part | In the model |
|---|---|
| Power stage | 4 FETs with dead time and body diodes, inductor with saturation, both capacitor banks with ESR |
| Connected to a port | supply, supply that cannot take current back, resistor, battery (pulled, reconnected, changing voltage), motor with flywheel, motor turned by the road, short circuit |
| Sensing | 0.25 µs current path, 46 µs voltage dividers, clipping, 12 bits; any pin can be made to fail |
| Trips | 4 comparators with 61 ns total delay, latched |
| Timing | one step to calculate, values that run for one or two periods, a period counter that takes a new value at once or one step late, shortest pulse, bootstrap refresh, two ADC triggers |

**Not in the model:** switching noise on the sensors, voltage spikes, heat, FET breakdown, the TVS, wrong register settings. Random noise can be added to every ADC conversion, but not to the trips. So it cannot show a false trip caused by switching noise.

Against the four LTspice points, open loop, 2 s per point (LTspice: 75 to 81 s):

| | Inductor current | Ripple | V_OUT |
|---|---|---|---|
| 80 → 48 V | 19.85 A (19.99) | 7.41 A (7.82) | 48.08 V (47.99) |
| 24 → 48 V | 20.37 A (20.52) | 4.71 A (5.06) | 47.90 V (47.77) |
| 80 → 13 V | 21.12 A (20.55) | 4.50 A (4.54) | 13.54 V (13.42) |
| 40 → 80 V | 20.08 A (20.35) | 7.81 A (8.41) | 79.72 V (79.61) |

LTspice in brackets. Its ripple is taken over 32 periods, ours is the mean within one period, so ours is expected to be a little lower. The 3 % at 80 → 13 V are probably the gate delays, which the ideal switches leave out.

## Failure cases

"Off" means that all four FETs are switched off. Limits in the tests: 57 V on a 48 V battery, 29 V on a 24 V battery, trips 2 V above. The controller aims at 20 A.

### The controller is wrong, only the trips are left

The bug that killed an earlier board (v1.3, commit `e34be04`: at too much reverse current or input voltage the duty goes down instead of up), with a 60 V supply that cannot take current back, a 48 V battery on the output and an input limit of 62 V:

| | V_IN peak | Lowest inductor current |
|---|---|---|
| No trips | passes 80 V after 5.3 ms and 100 V after 6.3 ms, 284 V in the end (no breakdown in the model) | -248 A |
| With trips | 64.1 V, off after 1.6 ms | -14.6 A |

Duty stuck at the lowest ratio, at 1 or at the highest, random duty, and a current loop with a flipped sign, each in six set-ups of supplies, batteries and a motor: at most 29.6 A, no port reaches its voltage trip.

### Batteries on both sides

| Case | Result |
|---|---|
| Power back and forth, 48/24, 24/48 and 48/48 V | follows the request within 0.5 A, no trip |
| Battery voltages cross under load, 40 to 55 V against 50 V | no trip |
| Either battery pulled, in either direction | the port stops at its limit, no trip |
| BMS cuts off and reconnects 1.2 ms later | keeps running |
| Loose plug, every 0.5 ms for 4 ms | keeps running, or off at 27.7 A when the battery comes back at full current |
| Both pulled at once; both full; weak batteries with 150 mΩ | inside the limits, no trip |
| Battery plugged into a running board, 14 V apart, reverse flow | off, 28 A |

### Short circuits

| Case | Result |
|---|---|
| Dead short (2 mΩ) on either port, up to 78 V, power flowing in or out of it | off, inductor below 30 A |
| 100 mΩ across a battery | off, or keeps running inside the limits if the battery holds the voltage |
| Short that comes and goes every 0.3 ms | off at the first one |
| Output shorted before the start, up to 78 V in | held at 20 A |

The firmware protects the inductor and the FETs. It cannot stop the capacitor bank or the battery at the shorted port from emptying into the short: those currents do not pass a FET. For the battery that is the job of its fuse.

A FET that fails shorted while running (tried by hand, not a permanent test):

| FET | Result |
|---|---|
| Q202 or Q204, a low side | off within 30 µs, then no current. In that time the other FET of the leg shorts the bank, which the inductor sensor does not see, so it probably dies too |
| Q201 with V_IN above V_OUT, or Q203 with V_OUT above V_IN | **all gates off does not help:** the current runs through the body diode of the other leg. Only the fuse ends it |
| Q201 in boost, or Q203 in buck | **not noticed:** that FET stands on anyway, but every bootstrap refresh now shorts the bank for 400 ns |

Found before the start instead (`start_test.c`): one FET at a time is switched on for 40 Vµs (0.5 µs at 80 V, 3.1 µs at 13 V), and a shorted FET shows as inductor current that should not be there, or that does not die away.

- **The order depends on the voltages.** No current with all FETs off proves that the high side at the clearly higher voltage is healthy, so the low side of that leg is safe and tests the other high side.
- **Nearly equal voltages (2.5 V) reverse the order.** A shorted high side charges an unconnected port to one diode drop below the other one. Then no current flows and the short looks healthy, although the first pulse would short a bank.
- **The bootstraps get about 20 µs** with both low sides on, after both high sides have passed. The short pulses would not charge them.
- **With less than 10 V at the output the test comes again** as soon as there are 10 V. At 0 V a shorted Q203 or Q204 looks healthy.

**One short of a capacitor bank cannot be avoided in some cases:** for one pulse, if a low side is shorted (without a high side there is no current that could show it), or if a high side is shorted between two sources with nearly equal voltages. The healthy FET of that leg then carries the short. Whether it survives 0.5 µs at 80 V is not known, the model has no FET that saturates. A FET that never switches on is not found at all.

### Battery and motor

| Case | Result |
|---|---|
| Drive, brake, drive; motor on either port | follows the request within 0.5 A, no trip |
| Battery cut off while the motor brakes | battery port stops at its limit, braking ends |
| Full battery | no braking current. **The converter cannot brake then, the mechanical brake has to** |
| Blocked motor | held at 20 A by skipping pulses. Before: 27 A and off |
| Wheel locks within 1 ms | off, below 30 A |
| Downhill, the road turns the motor to 75 V | off. The battery port is safe, **but the motor port follows the motor. Above 80 V only a brake resistor or a disconnect helps, not firmware** |

### A sensor is wrong

ADC and trip share one pin per signal, so a broken sensor blinds its own trip. Without the checks a stuck inductor current sensor meant 250 A and nothing switched off.

| Check | Finds |
|---|---|
| Change larger than the hardware can do (`sensors.c`) | ignores one bad ADC value, off after three in a row |
| Ripple missing in the second current sample (`sensors.c`) | stuck inductor current sensor |
| Inductor current against output current and bank voltage (`sensors.c`) | offset or stuck current sensor on either side, stuck V_OUT |
| The same over 2 ms, counted along the current: -2 to 4 A is allowed (`sensors.c`) | a current sensor that drifts away |
| Current does not follow, or the integral needs more than 3.5 V (`current_loop.c`) | stuck V_IN, dead sensor at start |
| The loop keeps pushing and the measured current does not answer (`current_loop.c`) | inductor current sensor stuck at nearly equal port voltages |

Result: off before it gets dangerous, except with nearly equal port voltages (up to 50 A, see open items). Sticking at 50 different moments and voltage pairs otherwise: at most 27 A.

**A sensor that drifts away:** up to 7.5 A of error once went unnoticed, 33 A instead of 20 A in the inductor. Healthy, the slow gap was -0.6 to 2.1 A in 238 runs, and tolerances add 0.5 A. The error builds up over 0.2 ms at a mean of 20 A:

| Inductor sensor reads | 2.5 A low | 4 A low | 7.5 A low | 5 A high |
|---|---|---|---|---|
| 51.2 → 25.6 V | off after 4 ms, 26 A | 2 ms, 28 A | 1 ms, 32 A | 4 ms, 25 A |
| 78 → 78 V | **runs on, 26 A** | 4 ms, 28 A | 1.3 ms, 32 A | 3 ms, 24 A |
| 25.6 ↔ 51.2 V, 0.3 µH of cable at the output | **runs on, 26 A** | **runs on, 28 A** | 2 ms, 32 A | runs on, 25 A |
| 25.6 ↔ 51.2 V, no cable | **runs on, 26 A** | **runs on, 28 A** | **runs on, 32 A** | runs on, 25 A |

The amperes are the highest true current, ripple included. What is left when stepping up is open item 6.

**A false alarm of the last check:** it switched off a healthy converter when the solar tracking raised the V_IN limit at once, because for two steps the current cannot follow. Now one step counts 4 A at most, and the limit climbs by 0.5 V per ms. That leaves 12 of the 22 A, and 2 of the 4 steps of the check above it.

**A false alarm of the last two checks:** with nearly equal port voltages from 70 V up they switched off a healthy converter while its current changed direction, in 57 of 280 random cases with ±2 to 20 A. The dead time took the 2 V that the loop asked for, the current stood still at 0, and that looks like a stuck sensor. Looser thresholds did not help: whatever let the healthy converter pass also let a stuck sensor go further. The modulator now makes up for the voltage that the dead time takes, see below. With the first version, for one leg only, none of 160 new cases switched off, and the current followed closer (0.95 instead of 1.4 A off on average while it reverses all the time).

**The current swung by 5 A at 9 kHz with nearly equal port voltages.** Near ratio 1 both legs switch and lose the dead time twice, 2.5 V at 78 V. At the change from two legs to one the same duty gave 5 A before and 30 A after, so at 20 A the loop jumped between the two. `MODULATOR_Compute` now gets the current and makes up for every leg that switches, and both legs switch until one alone gives the same voltage. 78 → 77.1 V at 20 A swings by 0.9 instead of 5.5 A, and the highest current while it reverses fell from 24.8 to 21.2 A.

| Swing of the mean current | Before | Now |
|---|---|---|
| 78 → 77.5 V, 20 A | 6.0 A | 0.9 A |
| 78 → 78 V, 10 A / 20 A | 5.0 / 6.2 A | 1.0 / 4.4 A |
| 51.2 → 51 V, 10 A / 20 A | 3.4 / 4.0 A | 0.5 / 3.0 A |
| 77.1 → 78 V, 10 A / 20 A | 4.6 / 4.1 A | 4.6 / 3.3 A |

What is left comes from the waveform: with the second leg the mean moves by about 1.2 A at once. The peak stays below 23.4 A.

The integral no longer has to make up for the dead time, so its limit went from 4 to 3.5 V. With 4 V a stuck V_IN sensor would have been noticed later: 61 V instead of 59.8 V on a 51.2 V port after its battery is pulled.

**Noise:** 10 counts rms (8 mV at the pin, 0.16 A) must not switch off a healthy converter. An earlier version of this page said that 25 counts were fine, after a test of 2.5 ms. Over 2000 s the checks of the sensors switched off every 1 to 2 minutes at 10 counts, and 60 times a second when a current sensor was 3 A off. So they no longer judge by single samples:

- One count of V_OUT between two periods looks like 12 A into the capacitor bank. The ADC sums up 8 conversions, and the gap between the currents is low-passed twice.
- Missing ripple adds up as evidence, weighted by the ripple that should be there, instead of counting 4 samples in a row.
- The longer the loop has pushed without an answer, the larger the answer must be. Before, noise passed as one: 62 A with both ports at 78 V and a stuck sensor, now 36 A.

Now there is no false alarm in 2000 s at 10 counts, for five pairs of voltages and offsets. At 15 counts there is one every few seconds. The noise in the model is random; noise in step with the switching is not averaged away.

### Heat

Only the calculation and the reaction are tested, the model has no heat. `control/temperature.c` in the simulation, the reading on the emulated chip:

| | Result |
|---|---|
| NTC at 80 to 100 °C, chip at 75 to 85 °C | the maximum current falls from 100 % to 0 |
| NTC above 100 °C, chip above 85 °C | off, no start |
| NTC open (reads -101 °C) or shorted, no new value for 20 ms, no factory calibration in the chip | off, no start |
| One wrong value | no effect (filter over 16 values, about 5 to 10 ms) |

The hotter one of both NTCs counts. 80 and 100 °C are guesses until the difference between FET and NTC is measured.

### The control loop stops

While the control loop stands still, the timers repeat the last values. The watchdog resets the chip after about 1.1 ms, and only the control interrupt feeds it.

| Stopped exactly when | Result |
|---|---|
| the battery that is being charged is pulled, 10 or 100 µs | keeps running, the port stops at its limit |
| the same, for good | the watchdog switches off, the port is still below its limit |
| one of two batteries with nearly equal voltages rises by 1 V, for good | the current trip switches off after 70 to 150 µs at 27 to 28 A, long before the watchdog |

Without a watchdog, stops of up to 7 ms were also tried by hand: the ports stay within limit + 2.1 V or trip there.

## Do the tests notice a mistake?

Each of these was broken on purpose in a copy, and tests failed every time: forward trip, reverse trip, voltage trips, ripple check, current comparison, "does not follow" check, bad-sample filter, pulse skipping, the voltage limits swapped between the two directions, and a frequency that drops at once, the integral part of the voltage limits missing, too fast, without its cap or not reset for the other port. The same goes for the USB commands: a start without the command or by `RESET_FAULT`, a stop that does nothing, limits that change while the converter runs or do not reach it, half a number taken as a limit. And for the stored settings, with the supply failing at each of the seven steps of saving, with flipped bits and with words that the flash refuses to read: the old ones erased too early, damaged ones or those of another firmware accepted, the older of two taken, the defaults used silently, a write not checked, saving while current flows.

The limits for both sides, broken on purpose the same way: each of the eight limits ignored, a range unchecked, the current limit counted at the wrong port, a low input that blocks reverse flow, a bench supply that takes power back, an integral that keeps growing or that nobody resets, a current that jumps instead of ramping back, a limit that is not a number, a wrong name in the telemetry. One of them was no error at all: the altered line gave the same results.

The 305 faults and changes of load, control before and after this change: the same ones switch off, and none got worse by more than 3 A or 1 V.

## Variable frequency

**One control step takes longer than one period at 200 kHz** (850 cycles; up to about 1310 needed, estimated from the compiled code). So from 167 to 200 kHz every duty runs for two periods, and from 100 to 113 kHz for one. A step then has 8.8 to 12 µs. The range between is not used: two periods would take too long there, one is too short. A wider gap would cost peak current: the first long period starts at the valley of the short ones, and with 106 instead of 113 kHz the peak at 25.6 → 51.2 V rose from 24.8 to 25.6 A. Compared with a step every period, over 305 faults and changes of load, old and new loop:

- Every healthy case among them still runs. No fault got through that did not before.
- Hard shorts end at 28 to 29 A instead of 24 to 25 A, because the trip is now often faster than the software.
- The loop is slower: after a 7 V step at the input the current is up to 5 A off for a moment, before 3 A.

`MODULATOR_Period` picks the lowest frequency between 100 and 200 kHz that keeps the peak current at 22.5 A or less. Full load with a large voltage step stays at 200 kHz; less current, or port voltages close together, brings it down.

| Inductor current | 80 → 40 V | 51 → 26 V | 51 → 50 V |
|---|---|---|---|
| 20 A | 200 kHz | 171 kHz | 100 kHz |
| 14 A or less | 100 kHz | 100 kHz | 100 kHz |

- **What it saves:** in LTspice at 80 → 48 V and 20 A the switching leg loses 8.7 W at 200 kHz, 7.0 W at 150 kHz and 6.2 W at 125 kHz (`hardware/sim/README.md`). That is the trend, not a value for the points above; 100 kHz has not been simulated there. **The core loss of the inductor grows with the ripple and is not in any of these numbers**, its datasheet does not give it. Only a measurement shows the best frequency at light load.
- **It rises at once and falls slowly**, 2.3 ms for the whole range. Without that, pulling a battery lowered the target, then the frequency, and the slower loop peaked at 26.5 A or switched off by mistake.
- Gains, sensor checks and the ADC triggers follow the period. The bootstrap refresh comes every 320 µs at any frequency.
- At 100 kHz, shorts still end below 29 A.
- **Always start at 200 kHz.** At 100 kHz and 78 V to 40 V the first ripple alone looked like a current out of control and switched off a healthy converter.

## Tuning

PI on the inductor current with feedforward from both port voltages, no D part. Each limit of a port reduces the allowed current. Tried with the inductor 20 % too small and too large:

| Gain | Tried | Chosen | Why |
|---|---|---|---|
| Current, P | 0.4 to 1.6 V/A | 0.8 for a step every 5 µs, divided by the real delay (0.38 to 0.46) | tried with a step every 5 µs: **1.6 is unstable** with the inductor 20 % too small. The slower steps were tried again with 0.8 only, and are stable with the inductor 20 % off |
| Current, I | 0.0125 to 0.1 V/A per step | 0.025 | little difference |
| Voltage limit, P | 5.4 to 43 A/V | 10.8 | pulling a battery overshoots no more than with 5.4. Half of it would let a disconnected load reach the trip |
| Voltage limit, I | 0 and 0.034 A/V per 5 µs | 0.034 | without it the port stayed up to 1.6 V below its limit at 18 A |

**At a voltage limit** the port now settles within 0.1 V of it, on either side, in both directions and with a weak source. Noise of 8 counts at nearly full current costs 0.4 V, noise of 20 counts 1.7 V. When 19 A of load are disconnected right there, the voltage rises by at most 1.7 V, also with the inductor 25 % and the capacitors 20 % off. The trip comes at 2 V. **An error of the comparator can use up that margin**: then the converter switches off, which is safe, but it has to be started again. Forgetting the integral faster above the limit was tried and left out: it saves 0.2 V, but the current can no longer follow, and healthy converters switched off.

Over the 305 faults and changes of load, old and new loop: the same ones switch off. Two peaks are higher than before, a short at 78 → 13 V (26.8 A instead of 22.8 A) and a stuck current sensor at 78 → 14 V (25.3 A instead of 20.6 A), both within 30 A.

## Both directions

`BothWays` in `test_firmware.py`. Nobody tells the converter where the power goes: V_OUT's upper limit is the pivot. A battery at the input, at the output a motor that the road turns, its port held at 48 V:

| | Result |
|---|---|
| Motor at 47 V, then 49 V, then 47 V | drives with 10 A, brakes with 10 A, drives again, the port stays at 48 V |
| Each of the eight limits in turn | holds within 0.4 A or 0.05 V, and the telemetry names it |
| Lowest current 0, motor faster than the limit | no current flows back; above the limit + 2 V the trip switches off |
| Highest current below 0 | the output battery charges the input battery, up or down, until the input is full or the output empty |
| Battery at its upper limit | rests, less than 1 A in either direction |
| Input battery full while the motor brakes | the energy has nowhere to go: off by the trip, the battery stays below its limit + 0.4 V |
| Input battery unplugged while the motor brakes | input below 59.5 V with a limit of 57 V |

## Solar tracking

`control/tracker.c` moves the lower limit of V_IN, nothing else: the current loop holds the panel there and every other limit still counts. It decides 250 times a second. Three modes to choose from: three samples per decision with sweeps (the default), the same without sweeps, and classic perturb and observe. `solar_panel.py` is a panel of three groups of cells with bypass diodes, 50 V and 516 W unless noted. Its diode and its resistance are the medians of the 17411 monocrystalline panels in [NREL's list](https://github.com/NREL/SAM/blob/develop/deploy/libraries/CEC%20Modules.csv). It has no temperature and no capacitance, all its groups are alike, and it was never compared with a measured panel.

**Speed matters more than the method.** With 100 ms per decision the ramps of EN 50530 gave 63 to 99 % of the possible energy, with 4 ms 99.6 to 99.9 % even for the classic one. All three methods are within 0.4 % of each other then. (Steps of 1 % without sweeps, averaged converter.)

| Averaged converter, `test_tracker.py` | With sweeps | Without |
|---|---|---|
| Constant light, 1000 / 300 / 100 W/m² | 99.6 / 99.3 / 98.9 % | 99.8 / 99.6 / 99.2 % |
| Ramps of EN 50530, and one ten times as steep | 99.1 to 99.6 %, 98.3 % | 99.7 to 99.8 % |
| Parked, one of three groups in the shade | 99.6 % | 34 % |
| Three rides under trees, new shade every 0.2 / 0.6 / 3 s | 92 / 94 / 98 % | 95 / 96 / 96 % |

**Noise:** the tracker gets the mean of all samples that the main loop has seen since the last call, about 8 per ms by a count of the instructions. With single samples and 10 counts rms, a fifth to a quarter of the power was lost at 200 W/m².

| 10 counts rms, finished firmware, no sweeps | Single samples | Mean of the samples |
|---|---|---|
| 1000 W/m² | 98 % | 99.5 % (98 to 99.9 %) |
| 200 W/m² | 73 to 81 % | 95 % (83 to 99.4 %) |

The brackets are the range over 24 and 60 sequences of noise, each measured for 40 ms. An earlier version of this page said 99.4 % for weak light, after a single lucky sequence. There the averaged noise is about 1 % of the power, more than a step of 1 % changes near the best point, so the steps wander. Not solved: longer averaging or larger steps would help in weak light and cost power on fast changes. Measure the real noise first.

- **A sweep takes about 80 ms** and costs as much as 25 ms without power. One at the start, every 10 s, and when the power has halved or doubled, at most one per second. More often cost more than it found: moving shade shakes the steps loose by itself.
- **Not found:** with two of three groups in the shade the best point of a single 42 V panel is at 11 V, below the 12.5 V that the board needs. 68 % is left.
- **Small panels** (52 and 105 W, best at 18 V) reach 98 to 99.7 % down to 200 W/m² and 82 to 99 % at 100 W/m². With one of three groups in the shade the best point is at 11.8 V, too low for the board: 93 % is left. The board's own consumption is not in these figures.
- **Night:** less than 2 W on average for 10 s switches off, and it tries again every minute. The 2 W are a guess until the losses are measured.
- With every switching edge (`OnThePowerStage`), 12 ms around the start, the rise, the fall and the return of a sweep: no trip.

The finished firmware on the emulated chip, with the converter averaged over a period (`emulator/test_solar.py`):

| | Result |
|---|---|
| One board, full sun | at 99.9 % after 80 ms with a sweep, after 40 ms without |
| One of three groups in the shade | 99.9 % with a sweep, 33 % without |
| Panels of 52 and 105 W, best at 18 V, on 13, 25.6 and 51.2 V, 10 counts of noise | 97 % on average from 80 ms after the start, 87 to 99.9 % for single sequences of noise (40 each at 1000 and 200 W/m², 52 W on 51.2 V) |
| Two boards with a panel each on one battery | each finds its own maximum, one of them in partial shade |
| Battery nearly full, the two boards measure 0.5 % apart | calm: less than 1 A of movement, nothing flows back |
| One panel in the dark | its board takes nothing from the other one |
| The battery disconnects itself while both charge, 42 random cases, in 26 of them it comes back after 3 or 30 ms | both keep running, 58.4 V at most with a limit of 57 V. For a moment up to 11 A flow from one board into the capacitors of the other, not through its converter |

## Counting charge and energy

`control/counter.c` counts Ah and Wh at both ports, forwards less backwards. There is no sensor at the input, and the one at the output reads up to 2 A low without a cable, so both currents come from the inductor current and the time for which each high side conducts. In `test_counter.py` ten operating points between 78 → 13 V and 13 → 40 V, in both directions, agree with the true currents within 1 % + 30 mA.

- **The dead time matters.** For 80 ns at each edge a body diode decides where the current goes. Without that the input was 3 % off at 78 → 13 V and the output 3 % at 13 → 40 V.
- **The zero of the sensor is measured while the converter is off:** the body diodes of the two high sides block in both directions, so no current flows. 50 mA would add up to 1.2 Ah a day. What the zero drifts while it runs, with the temperature, stays in.
- **Not a fuel gauge:** only what goes through the converter counts, not a load that is connected to the battery directly. The tolerance of the current sensor comes on top, see Calibration.
- It starts from zero after every reset, on purpose. So nothing has to be written to the flash all the time.

## Calibration

`test_calibration.py` takes 300 boards with random errors within the tolerances (rail, dividers, shunts, zero), calibrates them with 15 and 24 V and with 1 and 5 A, and checks 80 V, 20 A and all trips against the true values. The emulator does the same through the USB commands on a board that is off by 3.5 to 5 %, with current flowing: 8 A set, 8.0 A in the inductor.

- **What nonsense can do:** the worst calibration that still passes moves a current trip from 27 to 29.2 A, just inside what the amplifiers are sure to reach. Voltages: 6.5 % at most, 80 V would be 85 V, and the trip stays at 86 V or below as an uncalibrated board reads it.
- **Refused:** a supply that was not turned up between the points, a wrong digit, millivolts for volts, swapped points, 1 V added to both, an output that is not connected, no current, a sensor that reads backwards, points too close together.
- **The output current needs a cable at the output.** The ADC takes it at the lowest point of its ripple. With a battery directly at the connector, as in most of these tests, it reads 0.2 A low at 48 → 23 V and 1 to 2 A low when stepping up. A cable of 0.3 µH, about 30 cm, smooths the ripple and the error is below 0.05 A. The regulation does not use this value.
- **Exactness:** without noise the ADC reads whole steps of 35 mV. With 15 and 24 V that can be 0.3 V at 80 V. A higher second point is better.

## Open

1. **Inductor current sensor sticks while both port voltages are nearly equal:** up to 50 A before it switches off, because there is hardly any ripple to judge by. Worst when it sticks 1 to 2 A before the target (78 → 77.5 V at 20 A): the loop then has little to push for. A lower threshold does not help there. If it sticks exactly at the target nothing looks wrong, and the true current drifts: off after 1 to 3.2 ms and at most 30 A, but one case (14 → 13.7 V, 12 A) still ran after 7 ms, at 18 A. The threshold is 22 A summed over the steps, healthy converters reach 14 A. **Worse, and not solved: a sensor that suddenly shows only half of the current,** up to 70 A at 51.2 → 51 V and 54 A at 78 → 77 V, depending on the moment (11 and 12 moments in two series). The output sensor does not help to find it sooner: while a battery is plugged in, a healthy converter shows the same difference between the two sensors.
2. **The 3.5 V limit of the integral is tight with wrong dividers:** a healthy run needs up to 1.8 V, and 3.4 V at 78 → 78 V when the dividers differ by 3 %. Uncalibrated 1 % resistors can reach 2 %, and more with both dividers at opposite ends (4 %). Calibrated ones agree within 0.5 %, see Calibration.
3. **Noise:** 10 counts rms of random noise are fine, 15 are not. The real noise, and above all the part in step with the switching, needs the bench. Measure it before the first run with power.
4. **Shorted high side in the leg that stands still** is not noticed while running, see short circuits. The start test finds it at the next start. An output that never reaches 10 V is not tested again, so there a shorted Q203 or Q204 stays unnoticed.
5. **A port voltage that jumps by 7 V within 100 µs switches a healthy converter off** at 20 A in 19 of 30 cases (20 with a step every period), always below 30 A. Within 300 µs it is 1 of 30 (0). Worst with nearly equal port voltages. For that jump 140 A must flow into the capacitor bank, so a stiff battery or a loose plug can do it, a load cannot.
6. **Inductor current sensor that drifts away while stepping up:** only V_IN / V_OUT of the inductor current reaches the output sensor, and so does only that part of the error. Without a cable the output also reads up to 2 A low, which hides more of it. An error of 7.5 A can go unnoticed there: 27.5 A on average instead of 20 A. From 20 to 78 V it does so even with a cable. Firmware alone cannot show it. A second amplifier on the same shunt, compared with the first in every step, does: in the simulation, with an ideal amplifier, it switched off this fault and the one in item 1 at no more than 25.3 A. The board does not have it. Before each start the start test refuses more than 1 A at rest.
