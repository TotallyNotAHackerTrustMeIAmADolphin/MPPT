# openMPPT hardware (v1.4)

80 V / 20 A four-switch non-inverting buck-boost with an STM32G474RBT3, on 2 layers. The v1.4 layout is **finished, but no board has been built**; see the open checks in [`ORDER.md`](ORDER.md) before ordering. The design is described in [`HARDWARE_v1.4.typ`](docs/HARDWARE_v1.4.typ), including the open items.

## Folders

| Path | Contents |
|---|---|
| [`KiCad/`](KiCad/) | KiCad 10 project `openMPPT.kicad_pro`, libraries in `KiCad/libraries/`. |
| [`docs/`](docs/) | [Schematic](docs/SCHEMATIC_v1.4.pdf), [design document](docs/HARDWARE_v1.4.pdf) ([source](docs/HARDWARE_v1.4.typ)), [design rules and pin map](docs/STANDARDS.md), datasheets. |
| [`fab/`](fab/) | JLCPCB order files. |
| [`sim/`](sim/) | LTspice simulation, see its README. |
| [`scripts/`](scripts/) | Order files, copper checks, stock check. |

[`ORDER.md`](ORDER.md) describes how to order the board.

## Opening the project

- **KiCad 10.0** (the files are `generator_version "10.0"`).
- No extra libraries needed: everything the board uses is in `KiCad/libraries/` or ships with KiCad.

## Main parts

| Ref | Part | Role |
|---|---|---|
| U301 | STM32G474RBT3 | MCU |
| Q201–Q204 | BSC040N10NS5 (100 V) | Power switches |
| U201, U202 | UCC27282 | Half-bridge drivers, bootstrap supply |
| L201 | HCZH-3218-150-M, 15 µH | Power inductor |
| R209, R216 + U203, U204 | 0.5 mΩ + INA241A4 | Inductor and output current |
| U502 | LM5163 | 12 V supply from the input |
| U501 | SY8120B1 | 3.3 V supply from 12 V |
| F401, F402 | 30 A blade fuse | Input and output protection |
| J402, J403 | XT60 | Power connectors |

The MCU pin map is in the design document.

## Older versions

v1.1 (through-hole MOSFETs) was built and run with hand patches: [release `hw-v1.1-easyeda`](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/releases/tag/hw-v1.1-easyeda). v1.3 was never built; an audit found errors that v1.4 fixes. Its KiCad files and the old firmware are at tag [`v1.3-final`](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/tree/v1.3-final), the audit is at [commit 869f79f](https://github.com/TotallyNotAHackerTrustMeIAmADolphin/MPPT/blob/869f79f/hardware/docs/AUDIT_v1.3.md).
