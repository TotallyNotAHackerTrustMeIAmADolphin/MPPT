# openMPPT hardware (v1.4)

80 V / 20 A four-switch non-inverting buck-boost with an STM32G474RBT3, on 2 layers. The v1.4 board is **in layout, not built and not ready to order**. The design is described in [`HARDWARE_v1.4.typ`](docs/HARDWARE_v1.4.typ), including the open items. The KiCad and order file names still say v1.3 in places.

## Folders

| Path | Contents |
|---|---|
| [`KiCad/`](KiCad/) | KiCad 10 project `openMPPT_v1.3.kicad_pro`, libraries in `KiCad/libraries/`. |
| [`docs/`](docs/) | [v1.4 design document](docs/HARDWARE_v1.4.typ), [design rules and Hardware Universe](docs/STANDARDS.md), [audit](docs/AUDIT_v1.3.md) with details in `docs/audit/`, [v1.4 worklist](docs/V1.4_WORKLIST.md) and [parts](docs/V1.4_PARTS.md), [reference designators](docs/REFDES.md), datasheets, superseded files in `docs/archive/`. |
| [`fab/`](fab/) | JLCPCB order files. |
| [`sim/`](sim/) | LTspice simulation, see its README. |
| [`scripts/`](scripts/) | Order files, copper check, part swap, layout. |
| [`CAD/`](CAD/) | Housing and other mechanical models. |

[`ORDER.md`](ORDER.md) describes how to order the board.

## Opening the project

- **KiCad 10.0** (the files are `generator_version "10.0"`).
- Install the [`JLCPCB-Kicad-Library`](https://github.com/CDFER/JLCPCB-Kicad-Library) package with KiCad's Plugin and Content Manager, then restart KiCad.

## Main parts

| Ref | Part | Role |
|---|---|---|
| U301 | STM32G474RBT3 | MCU |
| Q201–Q204 | BSC040N10NS5 (100 V) | Power switches |
| U201, U202 | UCC27282 | Half-bridge drivers, bootstrap supply |
| L201 | HCZH-3218-150-M, 15 µH | Power inductor |
| R209, R216 + U203, U204 | 0.5 mΩ + INA241A4 | Inductor and output current |
| U502 | LM5164 | 12 V supply from the input |
| U501 | SY8120B1 | 3.3 V supply from 12 V |
| F401, F402 | 30 A blade fuse | Input and output protection |
| J402, J403 | XT60 | Power connectors |

The MCU pin map is in the design document.

## History

v1.0/v1.1 used through-hole CSD19505KCS FETs, isolated B1212S high-side supplies, INA240 current amplifiers and XL7005A aux bucks. v1.1 was built and run with hand patches. v1.3 was a new SMD design that was audited and never built; v1.4 fixes its blockers.
