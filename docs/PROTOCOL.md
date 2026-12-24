# USB serial protocol

What the web dashboard (`app.js`) and `scripts/mppt_tool.py` speak. It was taken from the old STM32F072 firmware
([`comms.c` at `v1.3-final`](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/blob/v1.3-final/Core/Src/comms.c)).
New firmware should keep it, or change all three together.

USB CDC (virtual COM port), 115200 baud, one message per line.

## From the board

| `type` | When | Fields |
|---|---|---|
| `telemetry` | every 100 ms | `Vin_mV`, `Vout_mV`, `Ain_mA`, `Aout_mA`, `Win_mW`, `Wout_mW`, `duty_x100` (0.01 %), `mppt_step`, `eff` (%), `temp_C`, `state`, `fault_reason` |
| `limits` | reply to `CMD:GET_LIMITS` | `mode`, `Vmax`, `Vmin`, `VinMax`, `Imax`, `Imin`, `IinMin` (mV, mA) |
| `cal_raw` | with telemetry, while calibrating | `Vin_raw`, `Vout_raw`, `Ain_raw`, `Aout_raw` (ADC counts) |

- `state`: `IDLE`, `SWEEPING`, `FAULT`, `RECOVERY`, or the limit in control: `MPPT` (none), `CV`, `CC`, `BROWNOUT` (input
  too low), `REV_V` (input at its upper limit in reverse flow), `REV_I_IN`, `REV_I_OUT` (reverse current limits)
- `fault_reason`: `NONE`, `INPUT_OVERVOLTAGE`, `INPUT_UNDERVOLTAGE`, `INPUT_OVERCURRENT`, `OUTPUT_OVERVOLTAGE`,
  `OUTPUT_OVERCURRENT`, `BACKFLOW`, `OVERTEMPERATURE`

## To the board

Commands take whole numbers in mV or mA. The answer is `ACK:<name>_OK`. The `SET_` commands add the value the board really set
after a colon.

| Command | Effect |
|---|---|
| `CMD:GET_LIMITS` | send the limits |
| `CMD:SET_V_MAX:<mV>`, `CMD:SET_I_MAX:<mA>` | output voltage and current limit |
| `CMD:SET_V_MIN:<mV>`, `CMD:SET_VIN_MAX:<mV>` | lower and upper input voltage limit |
| `CMD:SET_I_MIN:<mA>`, `CMD:SET_I_IN_MIN:<mA>` | reverse current limit at the output and the input (negative) |
| `CMD:SET_MODE:<n>` | 0 solar, 1 bidirectional, 2 bench supply; anything else answers `NACK:SET_MODE_INVALID:<n>` |
| `CMD:LIMITS_SAVE` | store the limits; switches the output off first |
| `CMD:RESET_FAULT` | leave the fault state |
| `CMD:CAL_ENTER`, `CMD:CAL_EXIT` | start and stop calibration. **`CAL_ENTER` clears a fault and starts the power stage** |
| `CMD:CAL_MODE_V`, `CMD:CAL_MODE_I` | steps of the dashboard's wizard, acknowledged without any effect |
| `CMD:CAL_V_LOW:<mV>`, `CMD:CAL_V_HIGH:<mV>` | take the present reading as this voltage, input and output together; at most 65535 mV. The answer carries the two ADC readings: `ACK:CAL_V_LOW_OK:<in>,<out>` |
| `CMD:CAL_I_LOW:<mA>`, `CMD:CAL_I_HIGH:<mA>` | the same for current |
| `CMD:CAL_SAVE` | store the calibration; switches the output off first |

The old firmware also knew `CMD:HELP` and tuning commands for its MPPT search (`CMD:TUNE_...`). Neither the dashboard nor
`mppt_tool.py` uses them, so new firmware can leave them out.
