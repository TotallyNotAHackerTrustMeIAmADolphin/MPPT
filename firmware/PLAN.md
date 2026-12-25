# Firmware plan: model first

State 2026-12-25: step 0 is done. Of step 1 the trips and wrong controllers are done, from step 2 the current loop with its sensor checks for power flow in both directions, and from step 3 the outputs, trips, sampling, start sequence, temperature limits, USB commands, stored settings, calibration and all modes, tested on an emulated chip only. Solar tracking exists in the simulation and on the emulated chip. **The model, every failure case and the results are in [sim/README.md](sim/README.md).** Nothing on the board is measured. Findings and decisions are logged in [issue 42](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/issues/42).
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
  target/    board/: outputs, trips, register check, start sequence, control interrupt, USB commands, stored settings. nucleo/: measures the run time
  cubemx/    set-up of the chip, generated
  emulator/  runs the finished firmware.elf on an emulated chip, against the same power stage
```

## The model

ngspice solves the power stage, called from Python; see [sim/README.md](sim/README.md).

### What `hardware/sim/power_stage.asc` does

It is the reference, not the plant of the closed loop. The LTspice reference shows no way to call C code from a simulation, and 4 ms take 75 to 81 s, so one simulated second takes over 5 hours. ngspice cannot take the file as it is; the netlist has to be translated. The `.asc` is used twice:

1. **Before:** the ngspice model must match its four operating points (average current, ripple, output voltage).
2. **After:** for the worst failure cases, the gate signals from the closed-loop run are written to files and replayed in the `.asc` (`PWL FILE=` instead of the `PULSE` sources), a few 100 µs around the event. This shows spikes and FET loss during the failure, and whether the ngspice model was right about the current.

**Not in the model:** switch-node spikes, noise on the current amplifier, real heat, wrong register settings. Only the bench shows those.

## Timers, comparators and the other peripherals

No ready-made emulator covers them: Renode has no STM32G4 and no HRTIM model, QEMU has no STM32G4 machine. So the work is split:

| What | Tested by |
|---|---|
| **Behaviour:** new duty valid one period later, dead time, minimum pulse, refresh, ADC trigger time, comparator offset and delay, fault latch, re-arm | a small model of our own beside ngspice, in every test |
| **Settings:** registers, pins, polarity, fault routing, "ignore faults" after reset | first `emulator/`: the CPU is emulated (Unicorn), the few peripherals that matter for safety are our own model. Then the real chip on a Nucleo-G474RE, no power stage. Its DAC outputs (PA4, PA5) are wired to the four trip pins, so the chip tests its own trips: threshold, polarity, all four outputs off |
| **Timing:** pin to PWM off, dead time, run time of the control loop | the same board with an oscilloscope |

Our own model only repeats how we read the manual. A wrong reading shows up on the chip, not on the PC.

Read in RM0440 Rev 9 on 2026-12-24, all to be confirmed on the Nucleo:

- **Trip direction:** the comparator's polarity bit and blanking do not reach the HRTIM. Direction is set in the fault input: FLT4P = 0 (forward current, the signal goes low), FLT1P, FLT3P and FLT6P = 1.
- **Blanking:** CubeMX switches the blanking of every configured fault input on and has no setting for it. V_OUT's trip would be deaf from the start of every period to timer A compare 3, the other three depend on timers that do not run. `COMPARATORS_Init` clears it; the bits only take a value while the fault input is off.
- **Leg B's period:** CubeMX writes it after switching the preload on, so timer E would start with the longest period and run about 2 µs out of step with leg A for good. `OUTPUTS_StartTimers` forces an update first, and every interrupt compares the two counters.
- **Switching an output on** connects the pin to the running signal at once, in the middle of a period. So the outputs go on one period before the first edge.
- **Fault source:** after reset the fault inputs listen to pins. Select the comparators (`FLTxSRC` = 01) and read it back before locking.
- **"Always on" is not a compare value:** a compare event at the period beats the period event, so leg A would be off all period. The target code has to remove the edge instead.
- **Dead time:** a low pulse shorter than the dead time is dropped, one just above it becomes arbitrarily short. The modulator therefore never makes a pulse below 200 ns.
- **Re-arm:** a fault clears the output enable. Enabling again does nothing while the fault is still active.
- **Hysteresis** only acts on the falling edge of the comparator, which would delay the forward trip. Leave it off there.

**Check first:** a [report from June 2026](https://community.st.com/stm32-mcus-embedded-software-32/stm32g474-hrtim-fault-threshold-does-not-match-comparator-threshold-166396) says that the HRTIM fault from COMP6 on PB11 through FLT3 fires about 0.4 V too early, although the comparator output itself is right. Nobody has explained it. This is exactly our reverse-current trip; 0.4 V are 8 A, so it would fire at about -19 A instead of -27 A.

## Safety logic must not depend on the controller

Earlier boards died because safety logic was wrong, among them one from overvoltage in reverse mode (commit `e34be04`): the reverse current and input voltage limits lowered the duty when they had to raise it, and the 1 ms software check was the only protection. Unit tests that share the wrong assumption cannot find this; a power stage in the loop can.

The replay of that bug and all wrong controllers are in [sim/README.md](sim/README.md): the trips alone stop them.

Rules that follow:

1. The trips are set by a small module of their own. The controller cannot change or switch them off.
2. **The board must survive a wrong controller.** Tests replace it with one that has a flipped sign in each loop, a stuck duty or random duties. Only the trips are left, and they must be enough.
3. Every limit gets a direction test against the power stage: violate it, and the reaction must make the violation smaller.
4. The outputs start only after the four trips have passed their self-test in the same power-up.

## Control structure

- Inner loop: average inductor current. One ratio V_OUT/V_IN sets both legs through buck, buck-boost and boost (`control/modulator.c`).
- The standing leg recharges its bootstrap only when needed: 400 ns every 320 µs, timed for the worst-case drain, and not at all near the crossover, where both legs switch anyway. It is always a real low-side pulse, because without it the bootstrap drains at reverse current in boost mode. The other leg is shortened by the same factor, so the average current does not see it.
- A ratio that is not a number is refused and the outputs go off. A low default would drive current backwards.
- Outer loops: V_OUT, I_OUT, I_IN, V_IN, temperature. Each asks for an inductor current, the most restrictive one wins, and the others follow it so that none winds up.
- Each side has a lowest and highest voltage and a lowest and highest current. V_OUT's upper limit is the pivot: below it the output gets as much as all limits allow, above it the current turns around if the lowest currents are negative. No limit ever pushes power, it only holds it back.
- The modes only differ in these limits. Solar: current never below 0, MPPT moves the V_IN target. Bidirectional: negative lowest current. Bench supply: lowest current 0.
- Start, see "Before every start" below: **one FET at a time for 40 Vµs**, in an order that depends on the voltages, checking the inductor current after each. Then both low sides conduct for the rest of a period, so that all outputs are on before the first edge, and the duty starts matched to both port voltages at 200 kHz, current target 0, ramp.

### Before every start

`CMD:START` starts the converter ([PROTOCOL.md](../docs/PROTOCOL.md)). The v1.3 firmware switched on by itself. Here that is a stored setting, off by default, so that a bench supply stays off. It acts once after the supply came up and not after a watchdog reset, because a fault that causes one would start again and again.

`APP_Start` in `target/board/app.c`, about 11 ms. Any failure leaves the outputs off and `app.lastStop` says why. A trip never restarts by itself.

1. **Every trip is provoked once:** its DAC threshold moves across the voltage on the pin. The HRTIM must report this trip and no other, and must refuse to switch an output on. No FET conducts, even if the trip is dead. With an empty output the pull-up of the pin lifts V_OUT's signal for this test.
2. **78 registers are compared** with `target/board/registers.c`, a table written independently of CubeMX. While the converter runs, the main loop repeats this.
3. **Fault inputs, comparators and dead time are locked** until the next reset. The locks are not set in CubeMX: its code would set them before the fault input is on.
4. **V_IN and V_OUT must be inside the limits**, and the limits inside those of the board.
5. The test for shorted FETs ([sim/README.md](sim/README.md)), then the first period. If the output had less than 10 V, the converter stops once at 10 V and tests again.

While it runs, every interrupt checks that both legs are in phase, that all samples came and that it finished in time. The main loop must call `APP_Poll` at least every 20 ms.

Switching off works two ways: the HRTIM disables its outputs, and after a crash the four pins are also taken away from it and driven low. A CPU lock-up, a flash error or a stop in the debugger disables the outputs without any code. A parity error of the SRAM does so only after the option bit `SRAM_PE` has been programmed; chips come without it.

## What the first numbers show

Rough prototype and hand calculation, not yet validated against LTspice:

1. **The overvoltage trip is blind when the V_OUT divider fails.** ADC and comparator COMP2 share pin PA7. With a dead divider and the battery pulled, a 14 V output rises to about 80 V in under 11 ms (buck from 80 V). In boost it can pass 100 V. V_IN (PB13) and I_L (one amplifier, U203) have the same weakness.
   → Done in `control/sensors.c` and `control/current_loop.c`: the four sensors are checked against each other.
2. **A fixed 85 to 88 V trip does not protect a 12 V battery system.** With a frozen duty and the battery pulled, 14.4 V peaks at 17 V; nothing trips.
   → Decided 2026-12-24: the V_OUT and V_IN trips follow the user's limits, limit + 2 V, never above 86 V.
3. **A frozen CPU is caught by the current trip, not by the watchdog.** Between two batteries, 1 V more at the input reaches 27 A in about 90 µs.
   → Trips must work before the outputs are enabled for the first time, and are tested at every start.
4. **80 V into a load below about 80 mΩ cannot be held at 20 A** with a 100 ns minimum pulse: the current climbs until it trips. That covers a short and a dead battery.
   → Done in `control/modulator.c`: whole pulses are skipped.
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
| P2 | FET shorted | found before switching starts, start refused; while running see below |
| P3 | Heat rises, fan dead | power reduced, then off |

All tests also run with random tolerances: inductor ±20 %, capacitors, cables, offsets, VREF.

**P2 while running cannot be solved in firmware.** If Q201 is shorted and V_IN is above V_OUT, current flows through the body diode of Q203 with every gate off. The same holds for Q203 in the other direction. A battery needs its own disconnect (BMS).

## Steps

| Step | Result | Done when |
|---|---|---|
| 0 | ngspice model and build | matches the four LTspice points within 5 % (ripple 10 %); runs in GitHub Actions |
| 1 | Model of the trips and the timer, then the failure catalogue, first the v1.3 reverse bug | trips survive every wrong controller (M6); table of what breaks and how fast |
| 2 | Loop gains calculated, then the hardened controller, all three modes, MPPT | catalogue green with random tolerances; worst cases replayed in the `.asc`; **you sign off the simulation** |
| 3 | Target: outputs off by default, trips, both ways to switch off, sampling, USB protocol, flash | builds without warnings; trips shown working on the Nucleo, then on our board on USB supply alone, no power on the ports; run time of the control loop measured on the chip |
| 4 | Bench at 24 V and 3 A, then up in steps as in "Measuring the spike" | measured values go back into the model, catalogue still green |

Bench supply mode (CV/CC) comes first in step 2: it is the simplest one and the one the first bench test needs. LCD, CAN and ESP32 come after step 4.

## Toolchain (2026-12-24: PlatformIO and CubeMX decided)

| Question | Choice | Why |
|---|---|---|
| Build and upload | PlatformIO | v1.3 already used it, with its own board file and USB upload. `ststm32` 20.1.0 (2026-11-30) contains STM32CubeG4 1.6.3, the newest one, and a board file for the Nucleo-G474RE. Pin the versions, the default compiler is GCC 7 |
| Setting up the hardware | CubeMX 6 generates it, the `.ioc` and the generated code are committed | clocks, pins, HRTIM, ADC, DAC and comparators have hundreds of settings, and hand-written set-up misses some: PlatformIO left the floating point unit off and only the compiled code showed it. CubeMX2 and HAL2 do not support the G4 |
| Checking the set-up | our own code reads the safety settings back from the registers before every enable | CubeMX makes valid settings, it cannot know that ours are the right ones: trip levels, polarity, fault routing, dead time, outputs off by default. A click in CubeMX can also change them later. One wrong value = outputs stay off |
| Start-up, clocks, flash | HAL | slow parts, well tested; BSD licence |
| Stored settings | the first two pages of flash bank 2, `target/board/storage.c` | the program runs in bank 1 and feeds the watchdog while a page is erased (24 ms). New settings go into the free page and are checked before the old page is erased, so the supply may fail at any moment. If they become unreadable, the converter does not start until they are saved again: the defaults allow 24 V, too much for a 12 V battery |
| Calibration | a straight line per sensor through two points, `control/calibration.c` | it also moves the trips, because comparators and ADC share the pins and the reference: a reading that was corrected and a trip that was not would drift apart. Refused when a reading would change by more than 6 % or its zero by more than 0.4 V or 0.4 A; the parts are off by at most 5.6 % (3.3 V rail 3.6 %, divider 2 %). The highest voltage trip never rises above 86 V as an uncalibrated board reads it |
| Size of the program | 64 KB at most, 58 used | the STM32G474RB has two banks of 64 KB with a gap between them: bank 2 starts at 0x08040000 like in the larger chips (RM0440 table 7, and OpenOCD's flash driver). The build stops above 64 KB. The rest of bank 2 is free, but needs a linker script of our own |
| USB | TinyUSB (MIT) | supports the G4. ST's own USB library is under SLA0048, which forbids putting it under open-source terms, and this repository is open source (MIT). USB is left out of CubeMX and set up in `target/board/serial.c`. Its 48 MHz come from the internal HSI48, which follows the beat of the PC, so no crystal is needed. Its interrupt has a lower priority than the control interrupt |
| Control interrupt | LL and registers, no HAL | ST's own `HRTIM_Buck_Boost` example does the same: HAL for the set-up, only LL in the interrupt. One user measured about 4 µs in `HAL_HRTIM_IRQHandler`; our whole period is 5 µs |
| Zephyr | no | OwnTech uses it on the same chip, but had to write its own HRTIM driver. We have one fast interrupt and a slow loop |

**Run time is the first thing to measure on the Nucleo.** One period at 200 kHz is 850 cycles. The control code compiled with GCC 14 has 582 instructions, 14 of them divisions or square roots (14 cycles each), so 750 to 850 cycles if every line ran, plus interrupt entry and ADC reading. Not every line runs in one step. That is an estimate from the compiled code, not a measurement; `target/nucleo/main.c` measures it. **The complete control interrupt is too long for one period at 200 kHz:** by the cycle table of the Cortex-M4 up to about 1250 cycles, most when it steps up with reverse current. So a duty runs for two periods from 167 to 200 kHz, and for one from 100 to 113 kHz (`MODULATOR_Repeats`, results in [sim/README.md](sim/README.md)). The interrupt then takes up to 83 % of its time by that estimate. Run it from CCM RAM. If the Nucleo shows more than about 85 %, the frequency range has to shrink.

## CubeMX project

`cubemx/board.ioc` is the set-up of the v1.4 board, `cubemx/Inc` and `cubemx/Src` are generated from it (CubeMX 6.19.0, package G4 1.6.3). Do not edit them outside the `USER CODE` sections. After a change in the `.ioc`: "Generate Code", or in CubeMX's script mode `generate code <this folder>`.

- **Clock from the internal oscillator** (HSI, 170 MHz), so a dead crystal cannot stop the converter. The crystal is only for CAN.
- **Every edge comes from a compare unit, none from the period event.** Leg A: on at compare 4, off at compare 1. Leg B: off at compare 4, on at compare 1. A compare value beyond the period means "no edge", so standing still and skipping a pulse work without touching the output settings. The shortest compare value is 0x60 (18 ns); `control/edges.c` adds 0x100 to all values, so that leg B has its new values in time. After start-up no edge can happen.
- **ADC triggers from timer A:** compare 2 = I_L and I_OUT, compare 3 = second I_L (regular conversion), period = voltages.
- **Leg B takes its new values together with leg A** (update from timer A), so one flag blocks the transfer for both.
- **Not in it yet:** CAN, LCD, ESP32, I2C. The watchdog is started in `app.c`.
- **The control interrupt is the period start of timer A** (`HRTIM1_TIMA_IRQHandler` in `app.c`), not the end of a conversion: the second current sample can come at the very end of the period, and here all samples belong to the same one. The timer interrupts on its repetition event, so at 200 kHz only every second period, and what it calculates starts with the next interrupt. A missing sample or a period that ends while it still calculates switches off.

## Sampling, oversampling, DMA

| Signal | How | Why |
|---|---|---|
| I_L, I_OUT, second I_L for the ripple check | ADC1, injected, one conversion each, triggered by HRTIM | the moment matters: averaging over a switching edge gives a wrong current |
| V_OUT, V_IN | ADC2 and ADC3, injected, sum of 8 made by the ADC (`JOVSE`, no shift) | the dividers filter with 46 µs, so 8 values within 2.8 µs cost nothing. 16 would take 5.6 µs, longer than a period |
| NTC beside Q202 (ADC3) and Q204 (ADC2), sensor in the chip (ADC5) | started by every 64th control interrupt, right behind the voltages; the main loop reads and calculates | an ADC converts nothing else at that moment, and never pauses for 1 ms (errata below) |
| External NTC (PC0) | not read | no sensor chosen yet; without one the pin reads cold like a broken sensor |

ADC clock 42.5 MHz (170 / 4); 52 MHz is the limit when all ADCs run (DS12288, table 66). One conversion is 15 clocks.

- **No DMA in the control loop.** The ADC offers it for regular conversions only, and we need the injected ones for the exact moment. It would save five register reads. The interrupt checks and clears the flag of every conversion, so it notices an old value; a DMA buffer can be old without anyone noticing. The compare values are few and go into HRTIM's preload registers, so they change together at the period boundary.
- **DMA later, only if needed:** UART to the ESP32 or a fast recording for the dashboard.
- **From the errata (ES0430 Rev 10):** an injected conversion that interrupts a regular one can convert channel 0 and return zero, so no regular conversion runs freely beside the injected ones. The first conversion after more than 1 ms of pause can be wrong, so the temperatures are measured at least every 0.8 ms. Switching channels disturbs the other ADCs by a few counts. ADCs that convert at the same time disturb each other unless their triggers keep a fixed phase to the ADC clock (2.7.11), so the period and all sample moments are multiples of 4 timer clocks. The sheet does not say how large the error is, and it asks for a timer prescaler, which would cost the fine resolution of the edges: to check on the Nucleo.
- **Oversampling does not help against switching noise,** which comes at the same moment in every period. Against that only the sampling moment helps, to be found on the bench.

## Measuring the inductor

L201 off the board, before the first power-up. The model assumes 15 µH and `L = 15 µH / cosh²(I / 50 A)`, fitted to one typical datasheet point (30 A, down 30 %). Core loss is not in the model at all.

1. **DC resistance:** 10 A from a bench supply, voltage measured directly at the leads. Expected 22 mV (2.2 mΩ).
2. **Inductance over current:** one pulse from a charged capacitor through a MOSFET, with a freewheeling diode across the inductor; oscilloscope on the inductor voltage and on a shunt. `L = V / (dI/dt)` at every current, with V measured at the inductor. At 24 V the current should reach 20 A after 12 µs, 30 A after 17 µs and 40 A after 21 µs. 2000 µF drop by less than 0.3 V. Repeat with the inductor at 80 to 100 °C. Seconds between pulses.
3. **Core loss, by temperature:** first heat the inductor with DC only (20, 30, 40 A) and note temperature rise against V × I. The datasheet gives about 11 K per watt. Then run it in the converter on short leads, away from the hot FETs, and read the loss from the same curve. This includes the DC bias and needs no exact phase between voltage and current, which is where the oscilloscope method fails. Points: 100, 150 and 200 kHz at 80 → 40 V, first with little current, then 10 and 20 A.

The curve from 2 replaces the formula in `sim/power_stage.py` and `hardware/sim/gen_power_stage.py`, then all tests run again. **If the inductance at 27 A is below 11 µH, check the trip again:** the overshoot after the trip is calculated with 11.4 µH. The loss from 3 decides how low the frequency may go.

## To check on the Nucleo, before any power

1. Run time of the control interrupt.
2. The trip test itself: does each trip fire at the right voltage (see the COMP6 report above), and does the comparator see the pin while its pull-up is on?
3. Output off within the calculated time, dead time, first and last pulse, all with the oscilloscope.
4. Whether a new repetition count (`REPxR`) acts at once or one interrupt late. The manual does not say; the simulation and the emulator pass with both.
5. Both counters (`CNTxR`) in step right after the start and after changes of the period.
6. Voltage of the bootstraps before the first pulse of a high side.
7. The first edge of a period, 47 ns after its start, in both legs and right after a change of the values.
8. Stopping in the debugger switches the outputs off.
9. USB: does a PC find the port, and does it stay when the PC sleeps or the cable is pulled? Only the commands and the descriptors are tested, not the USB part of the chip.
10. A constant voltage reads the same on all ADCs at every duty and period (ES0430 2.7.11, see above).
11. On our board, because the Nucleo has the larger chip: do saved settings survive a reset, and a supply that is pulled while saving?

**Missing before power on the ports:** the 12 V supply is not monitored. A high side that never switches on stays unnoticed: its body diode carries the current, about 18 W at 20 A. Only the temperature limit can catch that, and the NTCs sit beside the low sides (Q202, Q204).

## To decide

1. FET temperature limits. In the firmware until measured: less current from 80 °C at the NTC, off at 100 °C; the chip from 75 °C, off at 85 °C (`control/temperature.c`).
2. Decided 2026-12-24: the switching frequency varies from 200 kHz down to 100 kHz, as low as the peak current allows (`MODULATOR_Period`), without 113 to 167 kHz since the control step takes two periods. Whether the lowest frequency really has the least loss is open: the core loss of the inductor is not specified.

3. Decided 2026-12-25: starting by itself is a stored setting, off by default. Open: may it try again after a trip or a refused start? Until then it does not. The board is supplied from V_IN, so sunrise is a power-up, but a panel that is still too weak at the first try stays off for the day.
4. Decided 2026-12-25: each side has a lowest and highest voltage and a lowest and highest current, which covers CC/CV of a battery on either side. A negative lowest current lets the power flow back. The voltages decide the direction, and the limit that allows the least wins. Built the same day.
5. Settings stay in the internal flash as they are (checked 2026-12-25). The G4 has neither EEPROM nor the 100,000-cycle flash of the H5 and U5. ST's library [X-CUBE-EEPROM](https://www.st.com/resource/en/application_note/an4894-how-to-use-eeprom-emulation-on-stm32-mcus-stmicroelectronics.pdf) needs 4.3 KB (ours 0.6), and in June 2025 ST [did not support it on G4 chips with 128 KB](https://community.st.com/stm32-mcus-embedded-software-32/the-x-cube-eeprom-library-not-working-with-the-stm32g474rb-or-dual-flash-bank-problem-152886) like ours. `storage.c` does the same things that matter: two pages in the other bank, checksum, sequence number, erase before every write, NMI for words that cannot be read. Each save that changes something erases each page once, so 10,000 of them; one that changes nothing writes nothing. The Ah and Wh counter starts from zero after a reset (decided 2026-12-25). Only something that is written often, such as a log, needs more: append entries to a page, or an FRAM on the I2C header.
6. A USB ID of our own from [pid.codes](https://pid.codes) (free for open hardware). The firmware uses their number for private tests, which must not be shipped.

## Sources

How it is usually done: [Plexim, controller workflow](https://forum.plexim.com/t/digital-controller-design-and-implementation-workflow-in-plecs/2673), [Plexim, ideal switches](https://www.plexim.com/products/plecs), [MathWorks, MIL to HIL](https://www.mathworks.com/solutions/power-electronics-control/hardware-in-the-loop.html), [OPAL-RT, faults before hardware](https://www.opal-rt.com/blog/testing-converter-controls-safely-before-connecting-hardware/).
Toolchain: [platform-ststm32](https://github.com/platformio/platform-ststm32), [STM32CubeG4](https://github.com/STMicroelectronics/STM32CubeG4) (`Projects/B-G474E-DPOW1/Examples_MIX/HRTIM/HRTIM_Buck_Boost`), [CubeMX2 has no plans for older series](https://community.st.com/t5/stm32cubemx2-mcus/will-pre-c5-series-like-f4-be-compatible-with-cubemx2-and-hal2/m-p/886319), [run time of the HAL interrupt handler](https://community.st.com/t5/stm32-mcus-products/hal-hrtim-irqhandler-duration-is-very-long/td-p/258457/page/2), [OwnTech Core](https://github.com/owntech-foundation/Core).
Inductor: [saturation meter](https://antoninpvr.github.io/hardware/saturation_meter), [phase error in core loss measurements](https://arxiv.org/pdf/2610.07596).
C firmware with ngspice: [Libre Solar dcdc-control](https://github.com/LibreSolar/dcdc-control), [KiCad forum](https://forum.kicad.info/t/easier-mixed-mode-simulation-and-real-world-comparison/56530), [ngspice as a library](https://ngspice.sourceforge.io/shared.html).
