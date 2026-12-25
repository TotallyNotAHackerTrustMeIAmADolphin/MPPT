<div align="center">

# ☀️ openMPPT

**An open-source solar charge controller that steps voltage up or down and lets power flow both ways.**

Up to 80 V and 20 A by design · 4-switch buck-boost · KiCad board and a browser dashboard

[Live dashboard](https://totallynotahackertrustmeiamadolphin.github.io/MPPT/) · [Schematic](hardware/docs/SCHEMATIC_v1.4.pdf) · [Design document](hardware/docs/HARDWARE_v1.4.pdf) · [Order a board](hardware/ORDER.md) · [USB protocol](docs/PROTOCOL.md)

<img src="images/openmppt_v1.4_render.png" width="760" alt="3D render of the openMPPT v1.4 board: XT60 connector and fuse holder on each side, capacitor banks behind them, the large power inductor at the top and the microcontroller in the middle">

<sub>openMPPT v1.4, rendered from the KiCad files. This version has not been built yet.</sub>

</div>

## Project status

> [!WARNING]
> **v1.4 is a prototype design, not a finished product.** It is calculated and simulated, but nobody has built or measured one. There is also no firmware for it yet, so a v1.4 board you order today cannot convert power.

| Part | Status |
|---|---|
| **Board v1.4** (STM32G474) | Layout finished, ready for a first prototype batch |
| **Firmware for v1.4** | Just started, runs only in simulation: [plan](firmware/PLAN.md), [simulation results](firmware/sim/README.md) |
| **Board v1.1** | The only version that was built and run ([photo](#where-it-came-from)) |

## Why openMPPT?

- **Panel and battery voltage don't have to match.** A plain buck controller needs the panel above the battery. This one works with the panel above, below or right at the battery voltage.
- **Power can flow both ways.** The same hardware can feed energy back, for example from an e-bike motor that brakes.
- **It can double as a bench supply.** Constant voltage and constant current use the same power path.
- **Everything is open.** Schematic, layout, parts list, simulations and the list of what is still unproven.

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
| **Own supply** | LM5163 (input to 12 V), then SY8120B (12 V to 3.3 V). USB can feed the 3.3 V part alone, for flashing |
| **Protection** | Fuse holder and surge clamp on each port, drivers that block both switches of a leg turning on together. Fast overcurrent trip is wired but needs firmware |
| **Connections** | XT60 in and out, USB-C (data, 3.3 V supply for flashing), debug/UART, display or CAN, I²C/GPIO, fan, temperature sensor |
| **Board** | 124 × 82 mm, 2 layers, 1 oz copper, chosen for JLCPCB's economic assembly |

These are design values, not measurements. The [design document](hardware/docs/HARDWARE_v1.4.pdf) shows where each one comes from and lists every open question.

### Build one

1. Read the open checks in [`hardware/ORDER.md`](hardware/ORDER.md). The order files are still marked as a draft.
2. Upload the files from [`hardware/fab/`](hardware/fab/) to JLCPCB with the settings listed there.
3. JLCPCB solders all parts, the large ones and the headers for fan, temperature sensor, display and GPIO too.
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
- **Insulate the heatsink, and use one per leg.** Pads for snubbers lie between the two. The copper under the MOSFETs carries up to 80 V, and solder mask is not insulation.
- **USB powers only the microcontroller side.** That is enough for flashing. The power stage needs more than 12 V on the input.
- **Input, output and USB share one ground.** Keep that in mind when you plug in a computer.

## Firmware

There is none for v1.4 that runs on a board yet. It is being written from scratch for the STM32G474 and first tested against a [simulated power stage](firmware/sim/README.md); the [design document](hardware/docs/HARDWARE_v1.4.pdf) already lists the decisions it has to follow. The old STM32F072 firmware is kept for reference at tag [`v1.3-final`](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/tree/v1.3-final).

## Dashboard and serial protocol

The **[dashboard](https://totallynotahackertrustmeiamadolphin.github.io/MPPT/)** runs in Chrome or Edge with nothing to install. It shows live values and changes the limits over USB. The new firmware speaks the same protocol, but has not run on a board yet.

The board talks in plain text: JSON lines out, commands such as `CMD:SET_V_MAX:14400` in. The full list is in [`docs/PROTOCOL.md`](docs/PROTOCOL.md). To log to a CSV file and send commands from a terminal:

```bash
pip install pyserial
python scripts/mppt_tool.py --port /dev/ttyACM0 --monitor
```

## What's in the repo

| Path | Contents |
|---|---|
| [`hardware/`](hardware/README.md) | KiCad 10 project, order files, datasheets, simulations, design rules |
| [`firmware/`](firmware/PLAN.md) | New firmware for the STM32G474, its simulation and its tests |
| [`docs/`](docs/) | Web dashboard and USB protocol |
| [`scripts/`](scripts/) | Serial monitor and command tool |

## Roadmap

- [x] v1.4 schematic, layout and order files
- [ ] Build the first v1.4 prototypes
- [ ] Write the STM32G474 firmware
- [ ] Bench tests: switching overshoot, temperatures at 20 A, efficiency
- [ ] Publish the measured results here

## Where it came from

<img src="images/openmppt_assembled_board.jpg" width="380" alt="Assembled openMPPT v1.1 board on a wooden table, with a hand-wound copper inductor, a heatsink, and XT60 and USB cables connected">

v1.1 was built and run on the bench, hand patches included. v1.3 was a full redesign that was [audited](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/blob/869f79f/hardware/docs/AUDIT_v1.3.md) and never built. v1.4 fixes the blockers that audit found.

## Contributing

Bug reports, design reviews and measurements are welcome in the [issues](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/issues). For changes:

- Work on a `feature/`, `fix/` or `hardware/` branch and open a pull request to `main`.
- Say what you tested: simulation or a real board.
- In code, put the unit in the name, as in `currentIn_mA`.
- Hardware changes need a clean KiCad ERC and DRC, and must follow the [design rules](hardware/docs/STANDARDS.md).

## License

[MIT](LICENSE), for the hardware, firmware, dashboard and scripts. Third-party files (KiCad libraries, datasheets, code generated by STM32CubeMX) keep their own terms.
