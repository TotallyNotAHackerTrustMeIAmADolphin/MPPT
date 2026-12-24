# Firmware plan: model first

State 2026-12-24: step 0 is done. Of step 1 the trips and the wrong controllers are done, the rest of the failure catalogue is not. Everything after that is a proposal. Nothing on the board is measured. Findings and decisions are logged in [issue 42](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/issues/42).
Fixed decisions (trips, dead time, sampling, pins) are in the firmware section of `hardware/docs/HARDWARE_v1.4.typ` and are not repeated here.

## The idea

The controller is written once, in plain C. On the PC it runs against a model of the power stage; on the board the same files run against the real one.
There is no separate controller model in Python or Simulink, because porting it to C would be a second, untested step.
Strictly speaking this is software-in-the-loop (SIL): the usual order is a controller model first (MIL), then the C code (SIL), then the code on the processor (PIL), then real-time hardware (HIL). We calculate the loop gains first and go straight to SIL. HIL needs a real-time simulator and is left out; step 3 covers the timing on the chip.

```
          raw ADC counts                    HRTIM compare values
  ngspice ──────────────▶ control/ (C) ──────────────▶ ngspice      on the PC
  ADC     ──────────────▶ control/ (C) ──────────────▶ HRTIM        on the board
```

The border is raw counts in, compare values out. The inverted current signals, the scaling and the calibration are therefore inside the test.

```
firmware/
  control/   loops, limits, state machine, plausibility, MPPT. No ST headers.
  sim/       power stage netlist for ngspice, scenarios and tests in Python (ctypes, unittest)
  target/    HRTIM, ADC, comparators, USB, flash (from step 3 on)
```

## The model

ngspice solves the power stage with ideal switches. It runs as a library inside the test program and calls the controller through callbacks, so no solver has to be written. KiCad 10 already installs it (`ngspice.dll`, ngspice-46).

Run the tests with `pip install -r firmware/requirements.txt` and `python -m unittest discover -s firmware/sim` (45 s). The very first C build takes about 2 min.

Against the four LTspice points, open loop, 2 s per point (LTspice: 75 to 81 s):

| | Inductor current | Ripple | V_OUT |
|---|---|---|---|
| 80 → 48 V | 20.06 A (19.99) | 8.00 A (7.80) | 48.10 V (47.97) |
| 24 → 48 V | 20.57 A (20.51) | 5.11 A (5.06) | 47.81 V (47.75) |
| 80 → 13 V | 21.17 A (20.52) | 4.87 A (4.54) | 13.50 V (13.41) |
| 40 → 80 V | 20.48 A (20.33) | 8.43 A (8.41) | 79.65 V (79.58) |

LTspice in brackets. The 3 % at 80 → 13 V are probably the gate delays, which the ideal switches leave out.

Tried before with a throwaway buck stage, 80 to 48 V, and a crude current and voltage loop:

| | Result |
|---|---|
| Closed loop with a load drop from 20 A to 2 A | works, one controller call per 5 µs period |
| Run time | 0.13 s per simulated ms, so about 2 min per second |
| Ripple, open loop | 7.7 A (LTspice 7.8 A) |
| Simulation steps not forced onto the switching edges | about 0.8 A of false noise on the sampled current; 0.02 A with forced steps |

| Part | In the model |
|---|---|
| Power stage | 4 FETs with dead time and body diodes, inductor with saturation, both capacitor banks with ESR, cables |
| Sources and loads | battery, PV panel, resistor, constant power, e-bike motor; each can be connected, pulled or shorted while running |
| Sensing | 0.25 µs current path, 46 µs voltage dividers, offset, clipping, 12 bits, VREF error |
| Trips | 4 comparators with offset and delay, latched HRTIM fault |
| Timing | compare values take effect one period later, minimum pulse, bootstrap refresh |

### What `hardware/sim/power_stage.asc` does

It is the reference, not the plant of the closed loop. The LTspice reference shows no way to call C code from a simulation, and 4 ms take 75 to 81 s, so one simulated second takes over 5 hours. ngspice cannot take the file as it is; the netlist has to be translated. The `.asc` is used twice:

1. **Before:** the ngspice model must match its four operating points (average current, ripple, output voltage).
2. **After:** for the worst failure cases, the gate signals from the closed-loop run are written to files and replayed in the `.asc` (`PWL FILE=` instead of the `PULSE` sources), a few 100 µs around the event. This shows spikes and FET loss during the failure, and whether the ngspice model was right about the current.

**Not in the model:** switch-node spikes, noise on the current amplifier, real heat, wrong register settings. Only the bench shows those.

## Timers, comparators and the other peripherals

No emulator covers them: Renode has no STM32G4 and no HRTIM model, QEMU has no STM32G4 machine. So the work is split:

| What | Tested by |
|---|---|
| **Behaviour:** new duty valid one period later, dead time, minimum pulse, refresh, ADC trigger time, comparator offset and delay, fault latch, re-arm | a small model of our own beside ngspice, in every test |
| **Settings:** registers, pins, polarity, fault routing, "ignore faults" after reset | the real chip on a Nucleo-G474RE, no power stage. Its DAC outputs (PA4, PA5) are wired to the four trip pins, so the chip tests its own trips: threshold, polarity, all four outputs off |
| **Timing:** pin to PWM off, dead time, run time of the control loop | the same board with an oscilloscope |

Our own model only repeats how we read the manual. A wrong reading shows up on the chip, not on the PC.

Read in RM0440 Rev 9 on 2026-12-24, all to be confirmed on the Nucleo:

- **Trip direction:** the comparator's polarity bit and blanking do not reach the HRTIM. Direction is set in the fault input: FLT4P = 0 (forward current, the signal goes low), FLT1P, FLT3P and FLT6P = 1.
- **Fault source:** after reset the fault inputs listen to pins. Select the comparators (`FLTxSRC` = 01) and read it back before locking.
- **"Always on" is not a compare value:** a compare event at the period beats the period event, so leg A would be off all period. The target code has to remove the edge instead.
- **Dead time:** a low pulse shorter than the dead time is dropped, one just above it becomes arbitrarily short. The modulator therefore never makes a pulse below 200 ns.
- **Re-arm:** a fault clears the output enable. Enabling again does nothing while the fault is still active.
- **Hysteresis** only acts on the falling edge of the comparator, which would delay the forward trip. Leave it off there.

**Check first:** a [report from June 2026](https://community.st.com/stm32-mcus-embedded-software-32/stm32g474-hrtim-fault-threshold-does-not-match-comparator-threshold-166396) says that the HRTIM fault from COMP6 on PB11 through FLT3 fires about 0.4 V too early, although the comparator output itself is right. Nobody has explained it. This is exactly our reverse-current trip; 0.4 V are 8 A, so it would fire at about -19 A instead of -27 A.

## Safety logic must not depend on the controller

Earlier boards died because safety logic was wrong, among them one from overvoltage in reverse mode (commit `e34be04`): the reverse current and input voltage limits lowered the duty when they had to raise it, and the 1 ms software check was the only protection. Unit tests that share the wrong assumption cannot find this; a power stage in the loop can.

Replay of that bug with the v1.3 gains on the v1.4 power stage (60 V supply that cannot take current back, 48 V battery on the output, input limit 62 V). The model has no FET breakdown and no TVS:

| Case | V_IN peak | Lowest inductor current |
|---|---|---|
| No trips | 267 V within 25 ms, so the board is dead long before | -248 A |
| Trips from `control/trips.c` | 64.2 V, voltage trip after 3.3 ms | -11.8 A |

The trips alone also stop a stuck duty (lowest, 1, highest), random duty and a current loop with a flipped sign, each in four set-ups of supplies and batteries: at most 29.6 A, and no port more than 0.2 V above its trip. With an inductor 20 % too small and trips 0.9 A late the peak is 31.2 A. Not covered yet: a sensor that fails, because then its trip is blind too.

Rules that follow:

1. The trips are set by a small module of their own. The controller cannot change or switch them off.
2. **The board must survive a wrong controller.** Tests replace it with one that has a flipped sign in each loop, a stuck duty or random duties. Only the trips are left, and they must be enough.
3. Every limit gets a direction test against the power stage: violate it, and the reaction must make the violation smaller.
4. The outputs start only after the four trips have passed their self-test in the same power-up.

## Control structure

- Inner loop: average inductor current. One ratio V_OUT/V_IN sets both legs through buck, buck-boost and boost (`control/modulator.c`).
- The standing leg recharges its bootstrap only when needed: 400 ns every 64 periods, timed for the worst-case drain, and not at all near the crossover, where both legs switch anyway. It is always a real low-side pulse, because without it the bootstrap drains at reverse current in boost mode. The other leg is shortened by the same factor, so the average current does not see it.
- A ratio that is not a number is refused and the outputs go off. A low default would drive current backwards.
- Outer loops: V_OUT, I_OUT, I_IN, V_IN, temperature. Each asks for an inductor current, the most restrictive one wins, and the others follow it so that none winds up.
- The modes only differ in their limits. Solar: current never below 0, MPPT moves the V_IN target. Bidirectional: negative limit allowed. Bench supply: CV/CC.
- Start: both low sides on for about 10 µs with no current in the inductor, which charges both bootstraps. Then duty matched to both port voltages, current target 0, ramp.

## What the first numbers show

Rough prototype and hand calculation, not yet validated against LTspice:

1. **The overvoltage trip is blind when the V_OUT divider fails.** ADC and comparator COMP2 share pin PA7. With a dead divider and the battery pulled, a 14 V output rises to about 80 V in under 11 ms (buck from 80 V). In boost it can pass 100 V. V_IN (PB13) and I_L (one amplifier, U203) have the same weakness.
   → Check the four sensors against each other: V_OUT ≈ V_IN × duty ratio, and I_OUT against I_L.
2. **A fixed 85 to 88 V trip does not protect a 12 V battery system.** With a frozen duty and the battery pulled, 14.4 V peaks at 17 V; nothing trips.
   → Decided 2026-12-24: the V_OUT and V_IN trips follow the user's limits, limit + 2 V, never above 86 V.
3. **A frozen CPU is caught by the current trip, not by the watchdog.** Between two batteries, 1 V more at the input reaches 27 A in about 90 µs.
   → Trips must work before the outputs are enabled for the first time, and are tested at every start.
4. **80 V into a load below about 80 mΩ cannot be held at 20 A** with a 100 ns minimum pulse: the current climbs until it trips. That covers a short and a dead battery.
   → Skip pulses.
5. **Little room between full load and trip.** 40 → 80 V with an inductor 20 % low peaks at about 25.5 A. With VREF and comparator tolerance the trip can come at 26.1 A.
   → The current loop may overshoot by about 0.6 A at most, or the current limit has to fall at that point.
6. **Sampling in the middle of the on-time reads 0.6 to 0.8 A wrong**, because the signal arrives 0.25 µs late.
   → Trigger the ADC 0.25 µs after the middle.

## Failure catalogue

Each line becomes a test. It runs against a naive controller first and has to fail there where we expect it to; then the controller is hardened until it passes.

| # | Failure | Must happen |
|---|---|---|
| L1 | Battery pulled at full current (14, 57, 80 V) | V_OUT stays within limit + 2 V, or trips there |
| L2 | Output shorted | outputs off by comparator, inductor below 30 A |
| L3 | Very low load resistance, deeply discharged battery | current limited, no trip loop |
| L4 | Input step, shading, panel plugged in | no trip, back in regulation |
| L5 | V_IN falls below 12.5 V | clean stop before the 12 V supply dies, no restart loop |
| L6 | V_IN crosses V_OUT, slowly and fast | no current jump that trips |
| L7 | Input battery disconnects during reverse flow, or the source cannot take current back | V_IN stays within limit + 2 V, or trips there |
| L8 | Night, battery on the output | converter stops and does not feed the panel |
| L9 | Start into a charged output | no reverse current beyond 0.5 A |
| L10 | Restart after every kind of trip | loops reset, same sequence every time, no second trip |
| S1 | V_OUT or V_IN reads 0, freezes for 5 ms, jumps or is 10 % off | off before the port passes limit + 2 V |
| S2 | I_L reads 0 A or sticks | off below 30 A |
| S3 | I_OUT reads 0 A or sticks | off, or I_L limit holds |
| S4 | VREF ±2 %, offsets, bad calibration | limits still hold; nonsense calibration is refused |
| S5 | NTC open or shorted | treated as a fault (an open NTC reads cold) |
| S6 | Single wrong ADC samples | no trip, no jump |
| M1 | Control loop stops for 10 µs to 10 ms, during L1, L2 and L4 | trips alone keep the board inside its limits |
| M2 | Loop runs late, old ADC data | detected, off |
| M3 | Reset at full load | FETs off, clean restart |
| M4 | USB only, 12 V missing, then appears | outputs stay off, no wound-up start |
| M5 | A trip does not work | found by the self-test, start refused |
| M6 | Controller is wrong: flipped sign, stuck or random duty | trips alone keep the board inside its limits |
| P1 | FET stays off, bootstrap lost | detected, off |
| P2 | FET shorted | alarm; see below |
| P3 | Heat rises, fan dead | power reduced, then off |

All tests also run with random tolerances: inductor ±20 %, capacitors, cables, offsets, VREF.

**P2 cannot be solved in firmware.** If Q201 is shorted and V_IN is above V_OUT, current flows through the body diode of Q203 with every gate off. The same holds for Q203 in the other direction. A battery needs its own disconnect (BMS).

## Steps

| Step | Result | Done when |
|---|---|---|
| 0 | ngspice model and build | matches the four LTspice points within 5 % (ripple 10 %); runs in GitHub Actions |
| 1 | Model of the trips and the timer, then the failure catalogue, first the v1.3 reverse bug | trips survive every wrong controller (M6); table of what breaks and how fast |
| 2 | Loop gains calculated, then the hardened controller, all three modes, MPPT | catalogue green with random tolerances; worst cases replayed in the `.asc`; **you sign off the simulation** |
| 3 | Target: outputs off by default, trips, both ways to switch off, sampling, USB protocol, flash | builds without warnings; trips shown working on the Nucleo, then on our board on USB supply alone, no power on the ports; run time of the control loop measured on the chip |
| 4 | Bench at 24 V and 3 A, then up in steps as in "Measuring the spike" | measured values go back into the model, catalogue still green |

Bench supply mode (CV/CC) comes first in step 2: it is the simplest one and the one the first bench test needs. LCD, CAN and ESP32 come after step 4.

## To decide

1. FET temperature limits. Proposal until measured: reduce power from 80 °C at the NTC, off at 100 °C.
2. Switching frequency stays 200 kHz as designed, but the spike table in the hardware document uses 100 kHz. At 100 kHz the ripple doubles and 20 A at 80 V would hit the 27 A trip.

## Sources

How it is usually done: [Plexim, controller workflow](https://forum.plexim.com/t/digital-controller-design-and-implementation-workflow-in-plecs/2673), [Plexim, ideal switches](https://www.plexim.com/products/plecs), [MathWorks, MIL to HIL](https://www.mathworks.com/solutions/power-electronics-control/hardware-in-the-loop.html), [OPAL-RT, faults before hardware](https://www.opal-rt.com/blog/testing-converter-controls-safely-before-connecting-hardware/).
C firmware with ngspice: [Libre Solar dcdc-control](https://github.com/LibreSolar/dcdc-control), [KiCad forum](https://forum.kicad.info/t/easier-mixed-mode-simulation-and-real-world-comparison/56530), [ngspice as a library](https://ngspice.sourceforge.io/shared.html).
