# USB serial protocol

What the web dashboard (`app.js`), `scripts/mppt_tool.py` and the firmware (`firmware/control/protocol.c`,
`firmware/target/board/comms.c`) speak. Change all of them together.

USB CDC (virtual COM port), one message per line. The baud rate does not matter.

**The board starts by itself only if `SET_AUTOSTART:1` is stored**, once after power-up. Otherwise every start needs `CMD:START`,
also after a fault or a reset. After a reset the limits are the last ones stored with `LIMITS_SAVE`. Unplugging the PC does not stop the converter.

## From the board

| `type` | When | Fields |
|---|---|---|
| `telemetry` | every 100 ms | `Vin_mV`, `Vout_mV`, `Ain_mA`, `Aout_mA`, `Win_mW`, `Wout_mW`, `duty_x100` (0.01 %), `mppt_step`, `eff` (%), `temp_C`, `state`, `fault_reason`, `Qin_mAh`, `Qout_mAh`, `Ein_mWh`, `Eout_mWh` |
| `limits` | reply to `CMD:GET_LIMITS` | `mode`, `Vmax`, `Vmin`, `VinMax`, `Imax`, `Imin`, `IinMin` (mV, mA), `Autostart`, `VoutMin`, `IinMax` |
| `cal_raw` | with telemetry, while calibrating | `Vin_raw`, `Vout_raw`, `Ain_raw`, `Aout_raw` (ADC counts) |

- `Ain_mA`, `Win_mW` and `eff` are calculated from the inductor current, there is no sensor at the input. `eff` is 0 below 5 W.
- `Qin_mAh`, `Qout_mAh`, `Ein_mWh`, `Eout_mWh`: charge and energy that went through each port since the board was switched on or `COUNTER_RESET`,
  less what came back. Only counted while the converter runs. What a battery takes from or gives to anything else is not in there
- `duty_x100`: V_OUT / V_IN that the FETs are set to, above 100 % in boost, 0 = off. `mppt_step`: the last step of the
  solar tracking in mV, 0 in other modes
- `state`: `IDLE`, `WAITING` (will start by itself when the input voltage is right), `STARTING` (test of the FETs), `FAULT`, or the limit in control: `CV` (output at its upper limit, also
  while the power flows back to keep it there), `CC` and `CC_IN` (highest current at the output and the input), `BROWNOUT` (input too low).
  While the power flows back: `REV_I_OUT` and `REV_I_IN` (reverse current limits), `REV_V` (input at its upper limit),
  `REV_BROWNOUT` (output at its lower limit). In a solar mode instead of `BROWNOUT`: `MPPT` (the panel is
  at its best voltage) and `SWEEPING` (looks at its whole curve, about 0.1 s)
- `fault_reason`: `NONE`, `INPUT_OVERVOLTAGE`, `OUTPUT_OVERVOLTAGE`, `OUTPUT_OVERCURRENT`,
  `BACKFLOW` (reverse current trip), `OVERTEMPERATURE` (or a broken temperature sensor), `SENSOR` (the
  sensors contradict each other, or the current does not follow), `SHORTED_FET`, `VOLTAGE` (outside the limits at the start),
  `LIMITS` (they contradict each other), and faults of the board itself: `REGISTER`, `TRIP_THRESHOLD`, `TRIP_TEST`, `TRIP`,
  `LOCK`, `OUT_OF_PHASE`, `NO_SAMPLE`, `TOO_SLOW`, `MAIN_LOOP`

## To the board

Commands take whole numbers in mV or mA. The answer is `ACK:<name>_OK`. The `SET_` commands add the value the board really set
after a colon: a number beyond what the board can do becomes the nearest possible one.

A refused command changes nothing and answers `NACK:<name>_<reason>`: `UNKNOWN`, `INVALID` (no whole number, or no such choice),
`RUNNING` (stop first), `BELOW_MINIMUM` (`SET_I_MAX` below the lowest current while it runs), or for `START` a `fault_reason`. A line that is longer than 63 characters or holds
anything but printable ASCII answers `NACK:LINE_UNREADABLE`.

| Command | Effect |
|---|---|
| `CMD:GET_LIMITS` | send the limits |
| `CMD:START` | test the FETs, then run. `ACK` means that the test has begun, its result comes with the telemetry. |
| `CMD:STOP` | all FETs off |
| `CMD:SET_V_MAX:<mV>`, `CMD:SET_V_OUT_MIN:<mV>` | upper and lower output voltage limit. Reverse flow stops at the lower one |
| `CMD:SET_I_MAX:<mA>` | highest current at the output. The only setting that also works while the converter runs. Below 0 in mode 1 the power has to flow back, and `SET_I_MIN` must allow it |
| `CMD:SET_I_IN_MAX:<mA>` | highest current from the input. The inductor never carries more than 20 A |
| `CMD:SET_V_MIN:<mV>`, `CMD:SET_VIN_MAX:<mV>` | lower and upper input voltage limit |
| `CMD:SET_I_MIN:<mA>`, `CMD:SET_I_IN_MIN:<mA>` | reverse current limit at the output and the input (negative). Only mode 1 uses them, in the others no power flows back |
| `CMD:SET_MODE:<n>` | 0 solar, 1 bidirectional, 2 bench supply, 3 solar without sweeps, 4 solar with classic perturb and observe. The solar modes hold the input at the voltage where the panel gives the most, never below `SET_V_MIN`. When it gives less than 2 W for 10 s they switch off, send `WAITING` and try again every minute; any command except `GET_LIMITS` ends that. In mode 1 the voltages decide: below `SET_V_MAX` the output is supplied, above it, for example by a braking motor, the power flows back. The limit that allows the least wins |
| `CMD:SET_AUTOSTART:<n>` | 0 off (default), 1 on. Counts from the next power-up, after `LIMITS_SAVE`: the board starts when the input voltage has been within its limits for 1 s, and sends the answer of `START`. It tries once, not after a reset by the watchdog or the debugger. Any command except `GET_LIMITS` cancels it until the next power-up |
| `CMD:LIMITS_SAVE` | store the mode and all limits, so that they survive a reset; switches the output off first. Writes only when something has changed. If stored ones become unreadable, `START` answers `NACK:START_SETTINGS_LOST` until they are saved again |
| `CMD:RESET_FAULT` | leave the fault state. Does not start anything |
| `CMD:COUNTER_RESET` | count charge and energy from zero. Also works while the converter runs |
| `CMD:CAL_ENTER`, `CMD:CAL_EXIT` | start and end calibration. Both switch the output off and `CAL_ENTER` forgets all points |
| `CMD:CAL_MODE_V` | voltage: connect input and output to the same supply. `START` answers `NACK:START_CALIBRATING` |
| `CMD:CAL_MODE_I` | current: `START` works, and the output voltage must be well below the input voltage, so that the inductor and the output carry the same current |
| `CMD:CAL_V_LOW:<mV>`, `CMD:CAL_V_HIGH:<mV>` | take the present reading as this voltage, input and output together; at most 80000 mV, the two at least 5 V apart. The answer carries the two ADC readings: `ACK:CAL_V_LOW_OK:<in>,<out>` |
| `CMD:CAL_I_LOW:<mA>`, `CMD:CAL_I_HIGH:<mA>` | the same for the current at the output, for the sensors of inductor (`Ain`) and output; at most 20000 mA, the two at least 1 A apart |
| `CMD:CAL_SAVE` | use and store the calibration of voltage, current or both; switches the output off first. `NACK:CAL_SAVE_INCOMPLETE`: a point is missing. `NACK:CAL_SAVE_IMPLAUSIBLE`: a reading would change by more than 6 %, or its zero by more than 0.4 V or 0.4 A. The parts cannot be that far off |
