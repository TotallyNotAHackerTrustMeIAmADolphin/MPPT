# openMPPT hardware (v1.3)

80 V / 20 A four-switch non-inverting buck-boost with an STM32F072RBT6. The v1.3 board is designed but **not built**. The audit found blockers that must be fixed before ordering: see [`AUDIT_v1.3.md`](AUDIT_v1.3.md), with the ranked fix list at its end.

## Folders

| Path | Contents |
|---|---|
| `KiCad/` | KiCad 10 project `openMPPT_v1.3.kicad_pro`: root sheet plus `buck_boost`, `power`, `mcu`, `connectors`. Vendored parts in `KiCad/libraries/easyeda2kicad/`. |
| `Datasheets/` | Datasheets of the fitted parts and of the replacement candidates named in the audit. |
| `sim/` | LTspice simulation of the power path, plug to plug, plus the bootstrap-refresh timing sweep. See `sim/README.md`. |
| `audit/` | Audit details: `circuit.md`, `architecture.md`, `library.md`, `docs.md` (fact-check of the older docs). |
| `scripts/swap_part.py` | Swaps a part for another LCSC part (symbol, footprint, 3D model). |
| `STANDARDS.md` | Design rules and the Hardware Universe (parts and MCU pin map). |
| `CALCULATIONS.typ` / `.pdf` | Older design derivations. Several conclusions are wrong; check `audit/docs.md` before relying on a number. |
| `BOARDPROOF_FEEDBACK.md` | Boardproof tool problems found during this work. |
| `archive/` | Superseded files (v1.3 roadmap, datasheets of parts no longer on the board). |

## Opening the project

- **KiCad 10.0** (the files are `generator_version "10.0"`).
- Install the [`JLCPCB-Kicad-Library`](https://github.com/CDFER/JLCPCB-Kicad-Library) package with KiCad's Plugin and Content Manager, then restart KiCad.
- Known library problems (audit #21, ticket #15): the footprints point at `${KICAD8_3RD_PARTY}`, but KiCad 10 defines `KICAD10_3RD_PARTY`, so those 3D models do not show unless you define `KICAD8_3RD_PARTY` yourself. UA1/UB1 use the footprint nickname `JLCPCB:`, which is in no library table. The fix is a project-local library (#15).

## Main parts

| Ref | Part | LCSC | Role |
|---|---|---|---|
| U1 | STM32F072RBT6 | C46046 | MCU, TIM1 drives both legs at 200 kHz |
| Q1–Q4 | BSC040N10NS5 (100 V, 4.0 mΩ, PG-TDSON-8) | C534334 | Power switches |
| UA1, UB1 | IRS21867STRPBF | C52290 | Half-bridge drivers, bootstrap supply |
| D1, D4 | SS210 | C14996 | Bootstrap diodes |
| D2, D3, D5, D6 | SS210 | C14996 | Gate turn-off diodes |
| R36–R39 | 2.2 Ω | C22939 | Gate resistors |
| R9, R10, R17, R18 | 100 kΩ | C25803 | Gate-source pull-downs |
| L4 | HCZH-3218-150-M, 15 µH | C53699952 | Power inductor |
| C15–C18, C20–C23 | LKML2502A331MF 330 µF 100 V | C443153 | Input / output bulk caps (4 + 4) |
| U2, U3 | CC6937S8-3FB020 | C41421919 | Hall current sensors, input and output |
| U4 + L2 + D7 | SCT2A25STER + GXDR1207-470MT + SS510 (SMA) | C5124114, C52196367, C18199171 | 10 V gate-drive supply from the input bus |
| U5 + L3 | SY8120B1ABC + FTC201610S4R7MBCA | C88474, C5832346 | 3.3 V logic supply from 10 V |
| D10, D11 | 5.0SMDJ85CA | C42394457 | Bus surge TVS (85 V standoff, so it does not protect the 80 V FETs) |
| D8 | H12VH22U | C20615799 | 10 V rail TVS |
| VIN1, VOUT1 | XT60PW-M | C98732 | Power connectors |
| USB1 | TYPE-C-16PIN-2MD | C2765186 | USB CDC / DFU |

The full list, with the MCU pin map, is in `STANDARDS.md`.

## History

v1.0/v1.1 used through-hole CSD19505KCS FETs, isolated B1212S high-side supplies, INA240 current amplifiers and XL7005A aux bucks. v1.1 was built and run with hand patches. v1.3 is a new SMD design and has not been built yet.
