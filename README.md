<div align="center">

# ☀️ openMPPT

**An open-source solar charge controller that steps voltage up or down and lets power flow both ways.**

Up to 80 V and 20 A by design · 4-switch buck-boost · KiCad board, C firmware and a browser dashboard

[Live dashboard](https://totallynotahackertrustmeiamadolphin.github.io/MPPT/) · [Design document](hardware/docs/HARDWARE_v1.4.typ) · [Order a board](hardware/ORDER.md) · [Tuning guide](docs/tuning_guide.md)

<img src="images/openmppt_v1.4_render.png" width="760" alt="3D render of the openMPPT v1.4 board: XT60 connector and fuse holder on each side, capacitor banks behind them, the large power inductor at the top and the microcontroller in the middle">

<sub>openMPPT v1.4, rendered from the KiCad files. This version has not been built yet.</sub>

</div>

## Project status

> [!WARNING]
> **v1.4 is a prototype design, not a finished product.** It is calculated and simulated, but nobody has built or measured one. There is also no firmware for it yet, so a v1.4 board you order today cannot convert power.

| Part | Status |
|---|---|
| **Board v1.4** (STM32G474) | Layout finished, ready for a first prototype batch |
| **Firmware for v1.4** | Not started. Porting to the STM32G474 is the next step |
| **Firmware in this repo** | For the older STM32F072 boards, no longer developed. The unit tests pass, but the firmware build currently fails |
| **Board v1.1** | The only version that was built and run ([photo](#where-it-came-from)) |

## Why openMPPT?

- **Panel and battery voltage don't have to match.** A plain buck controller needs the panel above the battery. This one works with the panel above, below or right at the battery voltage.
- **Power can flow both ways.** The same hardware can feed energy back, for example from an e-bike motor that brakes.
- **It doubles as a bench supply.** Constant voltage and constant current are just another mode.
- **Everything is open.** Schematic, layout, parts list, simulations, firmware and the list of what is still unproven.

## How it works

```mermaid
flowchart LR
    PV["☀️ Panel<br/>XT60"] --> F1["30 A fuse<br/>+ surge clamp"] --> A["Leg A<br/>2 MOSFETs"] --> L["Current sensor<br/>+ 15 µH inductor"] --> B["Leg B<br/>2 MOSFETs"] --> S["Current<br/>sensor"] --> F2["30 A fuse<br/>+ surge clamp"] --> BAT["🔋 Battery<br/>XT60"]
    MCU["STM32G474"] -- "200 kHz PWM" --> A & B
    L & S -. "current" .-> MCU
    MCU <--> USB["USB-C, display/CAN,<br/>I²C, UART"]
```

Four switches surround one inductor. Leg A switches to step the voltage down, leg B to step it up, and both switch when the two sides are nearly equal. The controller keeps adjusting the duty cycle to find the voltage and current at which the panel gives the most power.

## Hardware v1.4

| | |
|---|---|
| **Voltage** | Input 12.5 to 80 V, output up to 80 V |
| **Current** | 20 A design target. Continuous 20 A needs an insulated heatsink with airflow, or a lower limit |
| **Microcontroller** | STM32G474RBT3 |
| **Power stage** | 4 × BSC040N10NS5 (100 V), 2 × UCC27282 drivers, 200 kHz |
| **Current sensing** | 0.5 mΩ shunts with INA241A4, on the inductor and the output |
| **Own supply** | LM5164 (input to 12 V), then SY8120B (12 V to 3.3 V) |
| **Protection** | Fuse holder and surge clamp on each port, drivers that block both switches of a leg turning on together. Fast overcurrent trip is wired but needs firmware |
| **Connections** | XT60 in and out, USB-C (data only), debug/UART, display or CAN, I²C/GPIO, fan, temperature sensor |
| **Board** | 124 × 82 mm, 2 layers, 1 oz copper, chosen for JLCPCB's economic assembly |

These are design values, not measurements. The [design document](hardware/docs/HARDWARE_v1.4.typ) shows where each one comes from and lists every open question.

### Build one

1. Read the open checks in [`hardware/ORDER.md`](hardware/ORDER.md). The order files are still marked as a draft.
2. Upload the files from [`hardware/fab/`](hardware/fab/) to JLCPCB with the settings listed there.
3. Solder the large parts by hand: capacitors, inductor, XT60s, fuse holders and the debug connector.
4. Buy two fuses. Read the next section first.

### Choosing the fuses (v1.4)

> ⚠️ **An ordinary car fuse is not safe above 32 V.** When it blows at a higher voltage, the arc inside may not stop: the current keeps flowing and the fuse can catch fire. It works normally until then, so you will not notice the wrong fuse beforehand.

The board has two holders for regular-size (ATO/ATC) blade fuses: F401 at the input and F402 at the output. The fuses are not included. Go by the highest voltage your battery or power supply can reach, **including while charging**:

| Battery or supply | Fuse for **both** holders |
|---|---|
| Never above 32 V (12 V and 24 V batteries) | 30 A ATO, 32 V DC |
| Above 32 V (36 V and 48 V batteries), up to the board's 80 V | 30 A ATO, **80 V DC**, for example OptiFuse ANR80-30A or ANR80-UL-30A |

- **If in doubt, use the 80 V fuse.** It is also fine at low voltage.
- **Read the DC voltage** on the fuse or in its datasheet. The colour only shows the current, so a green 30 A fuse can be either type.
- **Use 30 A for 20 A operation.** 25 A is the minimum, because blade fuses should not carry more than about 80 % of their rating all the time. Never fit more than 30 A.
- **Solar panels:** a panel whose short-circuit current is well below 30 A cannot blow the fuse, so its voltage does not matter here. If your array can deliver more than that, its open-circuit voltage counts too.
- **Large batteries need their own fuse.** The ANR80 can interrupt up to 1000 A, and a big lithium pack can deliver more in a short circuit. Fit a DC fuse with a higher breaking capacity close to the battery. It also protects the cable, which the fuse on the board does not.
- **Disconnect the battery and the panel** before changing a fuse. The capacitors stay charged for a while, so measure first.

### Before you connect anything

- **Up to 80 V DC can injure you and start fires.** Use a current-limited supply for first tests and never leave a prototype alone.
- **Expect a spark when you connect a battery.** The capacitors charge at once, because there is no inrush limiter.
- **Insulate the heatsink.** The copper under the MOSFETs carries up to 80 V, and solder mask is not insulation.
- **USB does not power the board.** It needs more than 12 V on the input, even for flashing.
- **Input, output and USB share one ground.** Keep that in mind when you plug in a computer.

## Firmware

> [!NOTE]
> This describes the existing STM32F072 firmware. It does **not** run on v1.4. The [`v1.3-final`](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/tree/v1.3-final) tag marks the last state of the old board and its firmware.

- **Finds the best operating point.** Incremental conductance by default, perturb and observe as an option, plus a regular sweep of the whole range so it doesn't get stuck on a local peak.
- **One control loop for every limit.** Voltage, current and reverse-flow limits all propose a change, and the most cautious one wins. There are no separate mode loops to switch between.
- **Three modes.** Solar tracking, bidirectional and bench supply.
- **Fine control on a small chip.** Dithering stretches 240 PWM steps to 3840, and all maths is done in integers because the chip has no floating-point unit.
- **Shuts down on faults.** Over- and undervoltage, overcurrent, reverse flow and overtemperature. An LED blinks the fault code.
- **Works alone.** No computer needed. A Nokia 5110 display shows live values.

### Build and test

You need [PlatformIO](https://platformio.org/).

```bash
pio test -e native        # unit tests on your computer, no board needed
pio run                   # build the STM32F072 firmware (currently fails)
pio run -t upload         # flash over USB (DFU)
pio device monitor        # serial monitor, 115200 baud
```

PWM settings are read from `MPPT.ioc` during the build, so change them there and not in the code.

## Dashboard and serial protocol

Open the **[live dashboard](https://totallynotahackertrustmeiamadolphin.github.io/MPPT/)** in Chrome or Edge, plug in a board with the existing firmware, and click *Connect to Device*. There is nothing to install.

To write your own tool, read the USB serial port. The board sends one JSON line every 100 ms (example values):

```json
{"type":"telemetry","Vin_mV":36120,"Vout_mV":25400,"Ain_mA":4210,"Aout_mA":5800,"Win_mW":152065,"Wout_mW":147320,"duty_x100":7032,"mppt_step":26,"eff":96,"temp_C":41,"state":"MPPT","fault_reason":"NONE"}
```

Commands are plain text, such as `CMD:GET_LIMITS`, `CMD:SET_V_MAX:14400` (mV) or `CMD:RESET_FAULT`. All of them are in [`comms.c`](Core/Src/comms.c).

Two Python scripts help on the bench (`pip install pyserial`):

```bash
python scripts/mppt_tool.py --monitor              # log live values to a CSV file
python scripts/tune_mppt.py --port /dev/ttyACM0    # search for better tracking settings
```

## What's in the repo

| Path | Contents |
|---|---|
| [`hardware/`](hardware/README.md) | KiCad 10 project, order files, datasheets, simulations, design rules |
| [`Core/`](Core/) | Firmware source |
| [`test/`](test/) | Unit tests that run on your computer |
| [`docs/`](docs/) | Web dashboard and tuning guide |
| [`scripts/`](scripts/) | Logging, tuning and build scripts |

## Roadmap

- [x] v1.4 schematic, layout and order files
- [ ] Build the first v1.4 prototypes
- [ ] Port the firmware to the STM32G474
- [ ] Bench tests: switching overshoot, temperatures at 20 A, efficiency
- [ ] Publish the measured results here

## Where it came from

<img src="images/openmppt_assembled_board.jpg" width="380" alt="Assembled openMPPT v1.1 board on a wooden table, with a hand-wound copper inductor, a heatsink, and XT60 and USB cables connected">

v1.1 was built and run on the bench, hand patches included. v1.3 was a full redesign that was [audited](hardware/docs/AUDIT_v1.3.md) and never built. v1.4 fixes the blockers that audit found.

## Contributing

Bug reports, design reviews and measurements are welcome in the [issues](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/issues). For changes:

- Work on a `feature/`, `fix/` or `hardware/` branch and open a pull request to `main`.
- Say what you tested: unit tests, simulation or a real board.
- In firmware, use integers only and put the unit in the name, as in `currentIn_mA`.
- Hardware changes need a clean KiCad ERC and DRC, and must follow the [design rules](hardware/docs/STANDARDS.md).

## License

[GNU General Public License v3.0](LICENSE)
