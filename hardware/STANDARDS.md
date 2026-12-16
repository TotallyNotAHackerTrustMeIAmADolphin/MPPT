# openMPPT Hardware Engineering Standards

## Project Overview
This directory contains the KiCad electronic design files for the openMPPT controller.

## Core Mandates
- **Safety First**: High-power traces (VIN, VOUT, GND, VS_A, VS_B) must carry 20 A continuous at ≤ 30 K temperature rise (IPC-2152). Size them for the copper weight set in the board stackup. 3.5 mm in 1 oz copper is **not** enough (about 160 K at 20 A, audit #15). The v1.3 PCB defines no stackup yet, so it is 1 oz by default.
- **Component Selection**: Prioritize the **PCM-JLCPCB** library for preferred parts whenever possible.
- **Persistent Memory (Hardware Universe)**: Every new component mapping or pinout MUST be persisted into the **Hardware Universe** section immediately.
- **Mandatory Audits**: No changes shall be merged into `main` without a clean DRC/ERC report.

# Hardware Universe (Source of Truth)

Checked against the v1.3 netlist and `MPPT.ioc` (audit, 2026-12). The KiCad files win if this table disagrees with them. Known schematic errors are listed in `AUDIT_v1.3.md`.

## 1. MCU Pin Mapping (STM32F072RBT6)
| MCU Pin | Signal | Function | Notes |
| :--- | :--- | :--- | :--- |
| PA8 | TIM1_CH1 | Leg B high side (UB1 HIN) | 10k pull-down. TIM1 pins are fixed. |
| PA7 | TIM1_CH1N | Leg B low side (UB1 LIN) | 10k pull-down |
| PA9 | TIM1_CH2 | Leg A high side (UA1 HIN) | 10k pull-down |
| PB0 | TIM1_CH2N | Leg A low side (UA1 LIN) | 10k pull-down |
| PA1 | ADC_IN1 | Vin sense | 200k/4.7k divider (R5/R6) |
| PA2 | ADC_IN2 | Iin sense (U2) | |
| PA3 | ADC_IN3 | Vout sense | 200k/4.7k divider (R13/R14) |
| PA4 | ADC_IN4 | Iout sense (U3) | |
| PA5 | ADC_IN5 | NTC | |
| PA11 / PA12 | USB DM / DP | USB CDC, DFU | |
| PC13 | usbDetect | VBUS detect | R19/R20 10k/10k from VBUS |
| PB3 / PB4 / PB5 | SPI1 SCK / MISO / MOSI | LCD and GPIO1 header | |
| PD2 | CS | SPI chip select | |
| PB12 / PB13 / PB14 | LCD RST / DC / CE | Nokia 5110 on GPIO1 | |
| PB10 / PB11 | I2C2 SCL / SDA | Header | |
| PC4 / PC5 | USART3 TX / RX | UART header | |
| PC8 | TIM3_CH3 | Fan PWM | |
| PC10 | LED | Heartbeat / fault code | **Active-high**: R2 510 Ω to LED2 anode, cathode to GND |
| PA13 | SWDIO | Debug data | R25 10k pull-up, R7 47 Ω series |
| PA14 | SWCLK | Debug clock | R26 10k pull-down, R8 47 Ω series |
| NRST | NRST | Reset | R23 10k pull-up, C30 1 µF, RESET1 button |
| BOOT0 | BOOT0 | Boot mode | 10k pull-down |

Pin 18 (VSS) is not connected in v1.3 (audit #8).

## 2. Components (v1.3)
| Ref | Part Number | Function | LCSC # |
| :--- | :--- | :--- | :--- |
| Q1-Q4 | **BSC030N08NS5** | Power MOSFETs | C501507 |
| U1 | **STM32F072RBT6** | MCU | C46046 |
| UA1/UB1 | **IRS21867STRPBF** | Half-Bridge Gate Driver | C52290 |
| R36-R39 | **2.2 Ω** | Gate resistors | C22939 |
| R9/R10/R17/R18 | **100 kΩ** | Gate-source pull-downs | C25803 |
| U2/U3 | **CC6937S8-3FB020** | Hall Current Sensor (IP+ → IP− reads positive) | C41421919 |
| U4 | **SCT2A25STER** | 10V Aux Buck | C5124114 |
| U5 | **SY8120B1ABC** | 3.3V Logic Buck | C88474 |
| L4 | **HCZH-3218-150-M** | Buck-Boost Inductor, 15 µH | C53699952 |
| L2 | **GXDR1207-470MT** | 10V Aux Buck Inductor, 47 µH | C52196367 |
| L3 | **FTC201610S4R7MBCA** | 3.3V Buck Inductor, 4.7 µH | C5832346 |
| C15-C18,C20-C23 | **LKML2502A331MF** | 330uF 100 V Bulk Electrolytic Cap | C443153 |
| C_IN1/C_IN2 | **TCC1210X7R225K101MT** | U4 (SCT2A25) input caps | C5449052 |
| D10/D11 | **5.0SMDJ85CA** | Bus surge TVS (85 V standoff) | C42394457 |
| D8 | **H12VH22U** | 10V rail TVS | C20615799 |
| D1/D4 | **SS210** | Bootstrap Diode | C14996 |
| D2/D3/D5/D6 | **SS210** | Gate Discharge Diode | C14996 |
| D7 | **SS510B** (SMB part on a D_SMA footprint, audit #17) | Aux Buck Catch Diode | C7420368 |
| GPIO1/SPI-I2C1 | **2541WV-08P** | 8-pin Header (GPIO/SPI/I2C) | C5383116 |
| ST_LINK1/UART1 | **B4B-XH-A** | 4-pin JST-XH (ST-Link/UART) | C144395 |
| NTC1 | **PZ254V-11-02P** | 2-pin Header (NTC) | C492401 |
| H2 | **PZ254V-11-04P** | 4-pin Header | C2691448 |
| USB1 | **TYPE-C16PIN2MD** | USB-C Connector | C2765186 |
| VIN1/VOUT1 | **XT60PW-M** | Power Connector (In/Out) | C98732 |

Part choices and their known problems (bootstrap diode reverse voltage, bulk-cap ripple current, TVS clamp level, driver supply margin) are covered in `AUDIT_v1.3.md` and `audit/circuit.md`. The older rationale notes are in git history and in `CALCULATIONS.typ`.

## 3. Tooling
- **KiCad CLI**: `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe`
- **Vendored Library**: `hardware\KiCad\libraries\easyeda2kicad\` (16 parts not available via PCM — symbols/footprints/3D models fetched with the `easyeda2kicad` tool, registered in `sym-lib-table`/`fp-lib-table`).
- **JLCPCB Passives**: install the `CDFER/JLCPCB-Kicad-Library` package per-machine via KiCad's Plugin & Content Manager — not vendored into the repo.
- **Component swap script**: `hardware/scripts/swap_part.py` — vendors a new LCSC part and swaps it into a schematic (and optionally the PCB), handling the reformatting/UUID/net-preservation details that are easy to get wrong by hand (and have been, repeatedly). Doesn't touch STANDARDS.md/CALCULATIONS.typ or run ERC/DRC — update the docs and open KiCad to check the result yourself, same as always. See the script's own docstring for usage and its current limitations (simple passives/2-terminal parts, legacy `module`-format footprints only).

## 4. Working with Claude

Claude reads/edits the KiCad project as plain text (`.kicad_sch`/`.kicad_pcb` are S-expression
files) — it cannot open KiCad's GUI or judge layout/routing visually without a screenshot.
Workflow:

- **Visual review**: paste a screenshot of a schematic sheet, PCB layout, or 3D view. Claude
  cross-checks what's visible against this Hardware Universe table and `CALCULATIONS.typ`, and
  reads the underlying `.kicad_sch`/`.kicad_pcb` for anything a screenshot can't show precisely
  (exact net names, trace widths, footprint bindings).
- **Anti-staleness check**: before a hardware PR, or on request, Claude greps every reference
  designator in the Hardware Universe table against the actual KiCad files and reports any drift
  in footprint/value/net, rather than trusting the table from memory. Keep this table limited to
  what's genuinely hard to derive from the files (rationale, "why this part") — the KiCad project
  itself is the source of truth for raw pin/footprint data.
- **Part selection & calculations**: for new components, Claude checks datasheet specs against
  the operating envelope (MOSFET Vds/Rds(on)/Qg vs. 200kHz switching losses, inductor Isat/DCR vs.
  the 20A continuous rating, TVS clamping voltage vs. the 80V rail margin, sensor bandwidth vs. the
  ~1.5kHz control loop), checks LCSC/JLCPCB stock/package availability, and documents the
  derivation in `CALCULATIONS.typ` — not just the final part number.
- **DRC/ERC enforcement**: this is a people job. Claude does not run `kicad-cli` DRC/ERC, proactively
  or on request — board correctness review stays with the user. The "no merge without a clean
  report" mandate above is checked by the user, not by Claude.
- **Change mechanics**: hardware edits (this file, `CALCULATIONS.typ`, KiCad files) go through a
  `hardware/<name>` branch and PR, per `CLAUDE.md` — never committed straight to `main`. Example:
  `hardware/fix-resistor-values`.
