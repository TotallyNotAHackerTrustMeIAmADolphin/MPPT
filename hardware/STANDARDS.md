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
| PA8 | TIM1_CH1 | Leg B high side (UB1 HI), net PWM_BH | 10k pull-down. TIM1 pins are fixed. |
| PA7 | TIM1_CH1N | Leg B low side (UB1 LI), net PWM_BL | 10k pull-down |
| PA9 | TIM1_CH2 | Leg A high side (UA1 HI), net PWM_AH | 10k pull-down |
| PB0 | TIM1_CH2N | Leg A low side (UA1 LI), net PWM_AL | 10k pull-down |
| PA1 | ADC_IN1 | Vin sense | 200k/4.7k divider (R5/R6) |
| PA2 | ADC_IN2 | Inductor current I_L (U2 INA241A4 via R44; net name ISENSEIN kept) | 1.65 V = 0 A, 50 mV/A (±20 A = ±1 V) |
| PA3 | ADC_IN3 | Vout sense | 200k/4.7k divider (R13/R14) |
| PA4 | ADC_IN4 | Output current (U3 INA241A4 via R45) | 1.65 V = 0 A, 50 mV/A (±20 A = ±1 V) |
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
| Q1-Q4 | **BSC040N10NS5** (100 V; was BSC030N08NS5 C501507, audit #6), footprint openMPPT:PG-TDSON-8_5x6_ThermalVias (5x4 vias, 0.3 mm, bottom tented) | Power MOSFETs, symbol openMPPT:BSC040N10NS5_TDSON8 (1-3 S, 4 G, 5-8 D, pins 6-8 hidden on 5) | C534334 |
| U1 | **STM32F072RBT6** | MCU | C46046 |
| UA1/UB1 | **UCC27282DRC** | Half-Bridge Gate Driver, EN = DRV_EN | C2677035 |
| R36-R39 | **2.2 Ω** | Gate resistors | C22939 |
| R9/R10/R17/R18 | **100 kΩ** | Gate-source pull-downs | C25803 |
| U2/U3 | **INA241A4IDDFR** | Current-sense amp, gain 100, CM -5..110 V. U2 on the inductor shunt R42, U3 on the output shunt R43. REF1 to 3V3, REF2 to GND (midpoint 1.65 V); NC pin to GND per datasheet; C12/C28 100 nF on VS | C20345440 |
| R42/R43 | **RLM25FEGMR50M** | 0.5 mΩ 2512 shunt. R42 between VS_A and L4, R43 between OUT_CAP and VOUT. Kelvin sense via net ties NT1–NT4 (nets ISNS_L_P/N, ISNS_O_P/N, P on the VS_A / OUT_CAP side; IN+/IN- may be swapped at layout if it places better, firmware just flips the sign, Sebastian 2026-12-16). R42-L4 node is the global net VS_L (Power_20A via VS_*) | C710260 |
| NT1–NT4 | **NetTie_2** (NetTie-2_SMD_Pad0.5mm) | Kelvin taps at the R42/R43 pads, so the sense pair leaves the shunt as its own nets | — |
| R44/R45 | **0402WGF1000TCE** | 100 Ω between INA241 OUT and the 1 nF ADC caps C11/C27 (INA241 drives at most 1 nF directly) | C25076 |
| U4 | **LM5164DDAR** (SO-8 PowerPAD) | 12V aux buck, 100 V 1 A sync COT, EN/UVLO divider straight from VIN | C477928 |
| R40 | 100k 0603 | U4 RON, 300 kHz at 12 V | C25803 |
| R41/C51/C32 | 470k 0805 / 3.3nF 0603 / 100pF C0G 0603 | U4 Type-3 ripple injection RA/CA/CB | C17709 / C1613 / C14858 |
| R34/R35 | 330k / 47k 0603 | U4 EN/UVLO: on 12.0 V, off 11.2 V | C23137 / (unchanged) |
| U5 | **SY8120B1ABC** | 3.3V Logic Buck | C88474 |
| L4 | **HCZH-3218-150-M** | Buck-Boost Inductor, 15 µH | C53699952 |
| L2 | **GXDR1207-470MT** | 10V Aux Buck Inductor, 47 µH | C52196367 |
| L3 | **FXL0530-4R7-M** | 3.3V Buck Inductor, 4.7 µH, molded (shielded), 5.4x5.2 mm | C177246 |
| C15-C18,C20-C23 | **LKML2502A331MF** | 330uF 100 V Bulk Electrolytic Cap | C443153 |
| C_IN1/C_IN2 | **TCC1210X7R225K101MT** | U4 (LM5164) input caps | C5449052 |
| D10/D11 | **5.0SMDJ85CA** | Bus surge TVS (85 V standoff) | C42394457 |
| D8 | **H12VH22U** | +12V aux rail TVS | C20615799 |
| C14/C25 | 1 uF 50 V 0603 | Bootstrap caps (diode inside UCC27282) | C15849 |
| C9/C19 | 22 uF 25 V 0805 | Gate-driver VDD caps | C45783 |
| R46 / C52, C53 | 10k / 1 nF 0402 | DRV_EN pull-down (drivers off until the MCU drives it) and EN filter | C25744 / C1523 |
| D2/D3/D5/D6 | **SS210** | Gate Discharge Diode | C14996 |
| C49 | 22 µF 6.3 V X5R 0603 | Second 3V3 output cap beside C36 | C59461 |
| GPIO1/SPI-I2C1 | **2541WV-08P** | 8-pin Header (GPIO/SPI/I2C) | C5383116 |
| ST_LINK1/UART1 | **B4B-XH-A** | 4-pin JST-XH (ST-Link/UART) | C144395 |
| NTC1 | **PZ254V-11-02P** | 2-pin Header (NTC) | C492401 |
| H2 | **PZ254V-11-04P** | 4-pin Header | C2691448 |
| USB1 | **TYPE-C16PIN2MD** | USB-C Connector | C2765186 |
| VIN1/VOUT1 | **XT60PW-M** | Power Connector (In/Out) | C98732 |

Part choices and their known problems (bootstrap diode reverse voltage, bulk-cap ripple current, TVS clamp level, driver supply margin) are covered in `AUDIT_v1.3.md` and `audit/circuit.md`. The older rationale notes are in git history and in `CALCULATIONS.typ`.

## 3. PCB Net Classes (Design Rules)

Defined in `openMPPT_v1.3.kicad_pro` → `net_settings` (Board Setup → Net Classes in KiCad).
Assignment is by netclass pattern, not manual per-net tagging, so newly added nets that match
a pattern pick up the right width automatically.

| Class | Track Width | Clearance | Pattern(s) | Nets covered |
| :--- | :--- | :--- | :--- | :--- |
| `Power_20A` | 3.5mm | 0.5mm | `VIN`, `VOUT`, `OUT_CAP`, `VS_*` (incl. `VS_L`) | Input/output current path traces — the actual 20A-carrying nets, plus the shunts R42/R43 in series with L4 and the output (since v1.4 the former VIN and IN_CAP are one net, named VIN) |
| `AuxSupply` | 0.6mm | 0.2mm (default) | `+3V3`, `+12V` | Logic and gate-driver supply rails — meaningful current but nowhere near 20A |
| `Default` | 0.2mm | 0.2mm | everything else, **including `GND`** | Signal/control, plus GND — a poured zone doesn't care about netclass `track_width` (that only governs hand-drawn trace segments; zone fill width is set by the zone's own "minimum thickness"), so forcing GND to 3.5mm would only have added friction on incidental GND stub traces. Isolation is unaffected: DRC clearance between two nets uses the larger of the two netclasses' clearance, so the GND pour still gets pushed 0.5mm off `VIN`/`VOUT`/etc. via *their* clearance regardless of what class GND itself is in. |

**Deliberately excluded from `Power_20A` despite the naming**: `ISENSEIN`/`ISENSEOUT` are the
INA241 analog *outputs*; `ISNS_*` are the Kelvin sense pairs (route them as tight pairs, not as power) (mA-level signal to the MCU ADC). (v1.3 also excluded `SHUNT_IN+`, U4's input tap; since v1.4 U4 sits directly on VIN.)

**Open items, not yet resolved**:
- `Power_20A`'s 3.5mm width assumes **2oz copper** per the Core Mandate above, but the board has
  no explicit stackup block (`.kicad_pcb` has no `(stackup ...)` section) — it's silently on
  KiCad's default, likely 1oz. **Set this explicitly**: Board Setup → Physical Stackup → Copper
  Layers → 70µm (2oz) for both F.Cu/B.Cu, or the 3.5mm figure understates what's needed. Not
  done here — no `kicad-cli` available on this machine to validate a hand-edited stackup block,
  and a malformed one would be a bad way to find out.
- `Power_20A` clearance (0.5mm) is a rough IPC-2221-style external/uncoated margin for 80V, not
  derived from a documented calculation — sanity-check it before relying on it, ideally with the
  actual creepage table (altitude/coating/pollution-degree assumptions all matter and aren't
  pinned down anywhere yet).

## 4. JLCPCB Manufacturability Floor (Design Rules)

Board-wide DRC floor — applies regardless of net, on top of (not instead of) the net classes
above. Targets JLCPCB's **standard 2-layer FR4 service** (no HDI/special-process surcharge),
at this board's chosen **2oz copper, 1.6mm thickness** (both already JLCPCB's own defaults for
"2oz" and "standard thickness" respectively). Split across two places, both must agree:

- `openMPPT_v1.3.kicad_dru` (Board Setup → Custom Rules): track/spacing, hole/via/annular-ring,
  silkscreen, edge clearance.
- `openMPPT_v1.3.kicad_pro` → `board.design_settings.rules` (Board Setup → Design Rules →
  Constraints): the same floors, as the simple global minimums KiCad checks first.

| Parameter | Value | Note |
| :--- | :--- | :--- |
| Track width / spacing | 0.2mm | JLCPCB's published 2oz minimum is 0.16mm (6.5mil) — 0.2mm (8mil) is used instead as the practical margin recommended for 2oz copper (thicker copper etches less precisely than 1oz) |
| Via/PTH drill | 0.3mm min | JLCPCB's absolute technical minimum is 0.15mm, but sub-~0.3mm on the standard 2-layer service tends to trigger their special-process fee — 0.3mm stays in the no-surcharge tier |
| Via finished diameter | 0.7mm min | drill (0.3mm) + 2× annular ring (0.2mm) |
| Annular ring (via/PTH) | 0.2mm min | JLCPCB's recommended value (vs. an 0.13mm absolute minimum) — again biased toward 2oz margin |
| NPTH hole | 0.5mm min | |
| Silkscreen line / text height | 0.15mm / 1.0mm min | matches JLCPCB's minimum legible silkscreen |
| Copper-to-board-edge | 0.3-0.5mm min | JLCPCB minimum is 0.2mm; kept conservative |

Previously (before this pass) `.kicad_dru` had its own copy of the 20A power-net rule,
independently of the net classes in §3 — it had drifted: it referenced a `PHASE` net that
doesn't exist in this design (should have been `VS_A`/`VS_B`), still included `GND` (see §3 for
why that's wrong), and assumed 1oz copper. Removed rather than fixed in place, since keeping the
power-net width/clearance mandate in one place (net classes) is what avoids this kind of drift
recurring — `.kicad_dru` now only carries fab-capability floors that don't depend on which net.

Sourced from JLCPCB's [PCB Capabilities page](https://jlcpcb.com/capabilities/pcb-capabilities)
plus community-verified 2oz-specific guidance, current as of 2026-08; JLCPCB's own gerber-upload
checker is the final word before ordering, and per-part pricing/surcharge tiers weren't verified
precisely here (that page's exact cutoffs shift over time) — treat the "stays in the cheap tier"
framing above as a reasonable rule of thumb, not a guarantee.

## 5. Tooling
- **KiCad CLI**: `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe`
- **Vendored Library**: `hardware\KiCad\libraries\easyeda2kicad\` (16 parts not available via PCM — symbols/footprints/3D models fetched with the `easyeda2kicad` tool, registered in `sym-lib-table`/`fp-lib-table`).
- **JLCPCB Passives**: install the `CDFER/JLCPCB-Kicad-Library` package per-machine via KiCad's Plugin & Content Manager — not vendored into the repo.
- **Component swap script**: `hardware/scripts/swap_part.py` — vendors a new LCSC part and swaps it into a schematic (and optionally the PCB), handling the reformatting/UUID/net-preservation details that are easy to get wrong by hand (and have been, repeatedly). Doesn't touch STANDARDS.md/CALCULATIONS.typ or run ERC/DRC — update the docs and open KiCad to check the result yourself, same as always. See the script's own docstring for usage and its current limitations (simple passives/2-terminal parts, legacy `module`-format footprints only).

## 6. Working with Claude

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
- **DRC/ERC**: Claude may run `kicad-cli` DRC/ERC directly (installed in the Linux dev environment,
  see §5) to check its own edits and report actual violations, rather than reasoning about
  geometry by hand or waiting on a pasted screenshot. This doesn't change the merge gate in
  `CLAUDE.md`: a clean report from Claude is informative, not sign-off — the user still confirms
  hardware verification (or explicit simulation) before a PR touching control/safety logic merges,
  same as before.
- **Change mechanics**: hardware edits (this file, `CALCULATIONS.typ`, KiCad files) go through a
  `hardware/<name>` branch and PR, per `CLAUDE.md` — never committed straight to `main`. Example:
  `hardware/fix-resistor-values`.
