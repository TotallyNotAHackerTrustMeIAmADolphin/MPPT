# openMPPT Hardware Engineering Standards

## Project Overview
This directory contains the KiCad electronic design files for the openMPPT controller.

## Core Mandates
- **Safety First**: High-power traces (VIN, VOUT, GND, VS_A, VS_B) must carry 20 A continuous at ≤ 30 K temperature rise (calculated with the IPC-2221 formula). Size them for the copper weight set in the board stackup. 3.5 mm in 1 oz copper is **not** enough (about 160 K at 20 A). v1.4 uses 1 oz.
- **Component Selection**: JLCPCB Basic parts first, then Preferred. Extended only when nothing else fits.
- **Persistent Memory (Hardware Universe)**: Every new component mapping or pinout MUST be persisted into the **Hardware Universe** section immediately.
- **Mandatory Audits**: No changes shall be merged into `main` without a clean DRC/ERC report.

# Hardware Universe (Source of Truth)

The KiCad files win if this table disagrees with them. The full pin map is in `HARDWARE_v1.4.typ`.

## 1. MCU Pin Mapping (STM32G474RBT3)
| MCU Pin | Signal | Function | Notes |
| :--- | :--- | :--- | :--- |
| PA8 / PA9 | HRTIM CHA1 / CHA2 | Leg A high / low (U201 HI / LI), PWM_AH / PWM_AL | 10k pull-downs |
| PC8 / PC9 | HRTIM CHE1 / CHE2 | Leg B high / low (U202 HI / LI), PWM_BH / PWM_BL | 10k pull-downs |
| PA1, PB11 | ADC12_IN2, COMP1 / COMP6 | Inductor current I_L (net I_L_SENSE), OC trip both directions | 1.65 V = 0 A, 50 mV/A; sign inverted (inputs crossed for the layout). Trip direction is set in the HRTIM fault polarity, not in the comparator |
| PF0 / PF1 (5, 6) | HSE OSC_IN / OSC_OUT | 16 MHz crystal, for CAN bit timing | Y301 X322516MLB4SI (C13738), C311 / C312 12 pF (C1547); measure the frequency on the first prototype |
| PA0 | ADC12_IN1 | Output current (net I_OUT_SENSE) | 1.65 V = 0 A, −50 mV/A (inverted) |
| PA7 | ADC2_IN4, COMP2 | Vout sense, OV trip | 200k/4.7k (R212/R213) |
| PB13 | ADC3_IN5, COMP5 | Vin sense, OV trip | 200k/4.7k (R202/R203) |
| PC0 | ADC12_IN6 | NTC connector (NTC_TEMP) | |
| PB1 (25) | ADC1_IN12 / ADC3_IN1 | On-board FET NTC of leg A (NTC_FET) | 10k NTC to GND, 10k to +3V3A |
| PC4 (22) | ADC2_IN5 | On-board FET NTC of leg B (NTC_FET_B) | same circuit |
| PA11 / PA12 | USB DM / DP | USB CDC, DFU | |
| PC13 | GPIO | VBUS detect | R401/R402 510R/510R from the net `VBUS` (low, so that D503 leakage cannot lift an unplugged VBUS) |
| PA13 / PA14 / PB3 | SWDIO / SWCLK / SWO | Dev header pins 2, 3, 5 (100R) | R407 pull-up, R408 pull-down |
| PG10 | NRST | Reset, dev header pin 4 (100R) | R405, C402, SW401 |
| PA2 / PA3 | USART2 TX / RX | Dev header pins 6, 7 (100R) | also a ROM bootloader port (AN2606) |
| PB8 | BOOT0 | SW402 button to 3V3, R403 10k pull-down | |
| PC10 / PB5 | SPI3 SCK / MOSI | J406 pins 5, 4 (CAN mode: PB5 = FDCAN2 RX; ESP32: PC10 = USART3 TX) | direct, no series resistor |
| PB6 | GPIO / FDCAN2 TX | J406 pin 2 (LCD CE) | direct. A high level on PA9 (PWM_AL, UCPD1_DBCC1) switches a 5.1k pull-down onto it: set UCPD1_DBDIS (datasheet note 6) |
| PC11 / PD2 / PB7 | GPIO / GPIO / TIM4_CH2 | J406 pins 1, 3, 7 (LCD RST, DC, backlight; ESP32: PC11 = USART3 RX) | RST and DC direct, backlight through R421 100R because some modules have no LED resistor. |
| PA15 / PB9 | I2C1 SCL / SDA | J407 pins 3, 4 (nets I2C_SCL, I2C_SDA) | |
| PB4, PC3, PC7, PC2, PC1, PB15 | GPIO | J407 pins 5-10: nets GPIO1, GPIO2, GPIO3, GPIO4_AIN, GPIO5_AIN, GPIO6_AIN | PC3, PC2, PC1 (ADC12_IN7) and PB15 (ADC2_IN15, ADC4_IN5) are ADC-capable; each pin has its own EXTI line (4, 3, 7, 2, 1, 15); 3.3 V signals only, PC3, PC1 and PB15 are not 5 V tolerant; PB4 is NJTRST at reset (pull-up), and a high level on PA10 (UCPD1_DBCC2) would switch a 5.1k pull-down onto it: keep PA10 low or set UCPD1_DBDIS (datasheet notes 5 and 6). Free pins: PA4, PA5, PA6, PB0, PB2, PB10, PB12, PB14, PC5, PC14, PC15. PA5 beside `V_OUT_SENSE` has no room for a via between C236 and R213 |
| PC6 | TIM3_CH1 | Fan PWM | |
| PC12 | GPIO | LED, active-high | R302 510R, D302 |
| VDDA 29 / VREF+ 28 | +3V3A | From 3V3 through FB301; C307/C308, C309/C310 | |

J404 (JST B8B-XH-A, upright): 1 3V3, 2 SWDIO, 3 SWCLK, 4 NRST, 5 SWO, 6 UART TX, 7 UART RX, 8 GND.
J406 (1x8 socket, order matched against a photo of the owner's red Nokia 5110 module): 1 RST, 2 CE, 3 DC, 4 DIN, 5 CLK, 6 3V3, 7 BL, 8 GND.
An ESP32 board for the radio connects there too, instead of the LCD: 5 to its RX, 1 to its TX, 6 3V3, 8 GND (`HARDWARE_v1.4.typ`, "ESP32 on J406").

## 2. Components

Standard resistors and capacitors that are not listed here are in the parts list, `fab/openMPPT_v1.4_bom.csv`.

| Ref | Part Number | Function | LCSC # |
| :--- | :--- | :--- | :--- |
| Q201-Q204 | **BSC040N10NS5** (100 V), footprint openMPPT:PG-TDSON-8_5x6_ThermalVias_0.3mm (one solder area, 28 vias 0.3 mm, open on top, solder mask on the bottom: still insulate the heatsink; see ORDER.md) | Power MOSFETs, symbol openMPPT:BSC040N10NS5_TDSON8 (1-3 S, 4 G, 5-8 D, pins 6-8 hidden on 5) | C534334 |
| U301 | **STM32G474RBT3** (LQFP64 10x10, KiCad stock symbol and footprint) | MCU | C1235414 |
| U201/U202 | **UCC27282DRMR** | Half-Bridge Gate Driver with interlock, no enable pin; footprint openMPPT:VSON-8-1EP_4x4mm_DRM_CoveredVias | C6902719 |
| R207/R208/R217/R219 | **10 Ω** | Gate resistors (turn-on) | C22859 |
| R210/R211/R218/R220 | **100 kΩ** | Gate-source pull-downs | C25803 |
| U203/U204 | **INA241A4IDDFR** | Current-sense amp, gain 100, CM -5..110 V. U203 on the inductor shunt R209, U204 on the output shunt R216. REF1 to 3V3, REF2 to GND (midpoint 1.65 V); NC pin to GND per datasheet; C238/C239 100 nF on VS | C20345440 |
| R209/R216 | **RLM25FEGMR50M** | 0.5 mΩ 2512 shunt. R209 between VS_A and L201, R216 between OUT_CAP and VOUT. Kelvin sense via net ties NT201–NT204 (nets ISNS_L_VSA/VSL, ISNS_O_P/N, P on the VS_A / OUT_CAP side; IN+/IN- are swapped on both amplifiers so that the inputs face their shunt; firmware flips the sign, Sebastian 2026-12-16 and 2026-12-24). R209-L201 node is the global net VS_L (Power_20A via VS_*) | C710260 |
| NT201–NT204 | **NetTie_2** (NetTie-2_SMD_Pad0.5mm) | Kelvin taps at the R209/R216 pads, so the sense pair leaves the shunt as its own nets | — |
| R221/R222 | **0402WGF1000TCE** | 100 Ω between INA241 OUT and the 1 nF ADC caps C244/C245 (INA241 drives at most 1 nF directly) | C25076 |
| U502 | **LM5163DDAR** (SO-8 PowerPAD, same pins as LM5164) | 12V aux buck, 100 V 0.5 A sync COT, EN/UVLO divider straight from VIN; footprint openMPPT:SO-8-1EP_LM5164_CoveredVias | C2873264 |
| R505 | 100k 0603 | U502 RON, 300 kHz at 12 V | C25803 |
| R506/C512/C513 | 220k 0805 / 3.3nF 0603 / 100pF C0G 0603 | U502 Type-3 ripple injection RA/CA/CB | C17556 / C1613 / C14858 |
| R503/R504 | 330k / 47k 0603 | U502 EN/UVLO: on 12.0 V, off 11.2 V | C23137 / C25819 |
| U501 | **SY8120B1ABC** | 3.3V Logic Buck, input net `3V3_IN` | C88474 |
| D502 / D503 | **B5819W SL**, 40 V 1 A Schottky, SOD-123, footprint PCM_JLCPCB:D_SOD-123 | Supply OR for U501: +12V (D502) or USB `VBUS` (D503) to `3V3_IN` | C8598 |
| R401/R402 | **0402WGF5100TCE**, 510 Ω 0402 | VBUS detect divider | C25123 |
| L201 | **HCZH-3218-150-M** | Buck-Boost Inductor, 15 µH | C53699952 |
| L502 | **SDRH104R-151MT** (LanTu), footprint openMPPT:L_LanTu_SDRH104R | 12V Aux Buck Inductor, 150 µH, 1.40 A, ferrite-ring shielded, 10.3x10.5 mm | C5127285 |
| L501 | **FXL0530-4R7-M** | 3.3V Buck Inductor, 4.7 µH, molded (shielded), 5.4x5.2 mm | C177246 |
| C202/C203/C207/C210,C204/C205/C208/C211 | **LKML2502A331MF** | 330uF 100 V Bulk Electrolytic Cap | C443153 |
| C501/C502 | **HMK325C7475KN-TE**, 4.7 uF 100 V X7S 1210 | U502 (LM5163) input caps | C697607 |
| D401/D402 | **5.0SMDJ78A** (hongjiacheng, unidirectional, cathode to +, SMC) | Port TVS and reverse-polarity diode behind the fuse | C55967758 |
| F401/F402 | **XF-509P** ATO blade-fuse holder, footprint openMPPT:XF-509P, symbol openMPPT:Fuse_XF-509P (pads 1+2 = one blade clip, 3+4 = the other, confirmed against the XFCN drawing rev A1; holder 50 A) | In series with J402+ / J403+; 30 A fuse bought separately | C41371872 |
| C240/C246/C247/C254, C242/C250/C251/C256 | 217EC0028, 100 uF 100 V polymer, D401 P5 | 4 per side beside the electrolytics | C42371899 |
| C241/C248/C249/C255, C243/C252/C253/C257 | HMK325C7475KN-TE, 4.7 uF 100 V X7S 1210 | 4 per side, place at the hot loops | C697607 |
| TH201 / R206 / C214, TH202 / R227 / C262 | NCP18XH103F03RB 10k NTC, 10k 0603 to +3V3A, 100 nF | FET temperature, one per leg: TH201 beside Q202, net NTC_FET on PB1 (ADC1_IN12); TH202 beside Q204, net NTC_FET_B on PC4 (ADC2_IN5) | C13564 / C25804 / C1525 |
| D501 | **H12VH22U** | +12V aux rail TVS | C20615799 |
| C219/C237 | 1 uF 50 V 0603 | Bootstrap caps (diode inside UCC27282) | C15849 |
| C209/C235 | 22 uF 25 V 0805 | Gate-driver VDD caps | C45783 |
| D201/D202/D203/D204 | **B5819W SL**, 40 V 1 A Schottky, SOD-123 | Gate Discharge Diode | C8598 |
| C509 | 22 µF 6.3 V X5R 0603 | Second 3V3 output cap beside C507 | C59461 |
| J407 | **2541WV-10P**, footprint openMPPT:PinHeader_1x10_P2.54mm_2541WV-10P | 10-pin header (GPIO/I2C): two encoders with buttons fit on GPIO1-6 and I2C stays free | C5383117 |
| J406 | 1x8 2.54 mm female header, footprint PinSocket_1x08_P2.54mm_Vertical | LCD / CAN module socket | C27438 |
| R223 / C258 (Q202), R224 / C259 (Q204), R225 / C260 (Q201), R226 / C261 (Q203) | not fitted (1206 / 0805 pads, bottom side, hand-soldered) | One RC snubber across each FET, placed around the heatsink areas (one heatsink per leg, not one across both). Buck rings at Q202, boost at Q203. Values from the bench. In the simulation 4.7 nF with 2 Ω shortens the time above 100 V but does not remove the first peak, because the pads have 4 to 8 nH; the resistor takes 5 W at 80 V, more than a 1206 can | — |
| SW401/SW402 | TS-1088-AR02016, 4 mm | Reset and BOOT0 buttons | C720477 |
| D301/D302 | KT-0603R, red 0603 | Power and status LED | C2286 |
| J404 | **B8B-XH-A** (upright) | Dev header (SWD, SWO, UART) | C157972 |
| R409-R414, R421 | 100R 0603 | Series resistors on J404 and in the backlight line of J406 | C22775 |
| FB301 | GZ1608D601TF, 600R@100MHz 0603 | VDDA/VREF+ filter | C1002 |
| TH401 | **PZ254V-11-02P** | 2-pin Header (NTC) | C492401 |
| J405 | **PZ254V-11-04P** | 4-pin Header | C2691448 |
| J401 | **TYPE-C16PIN2MD** | USB-C Connector | C2765186 |
| J402/J403 | **XT60PW-M** | Power Connector (In/Out) | C98732 |

The reasons for the part choices, and what is still unproven, are in `HARDWARE_v1.4.typ`.

## 3. PCB Net Classes (Design Rules)

Defined in `openMPPT.kicad_pro` → `net_settings` (Board Setup → Net Classes in KiCad).
Assignment is by netclass pattern, not manual per-net tagging, so newly added nets that match
a pattern pick up the right width automatically.

| Class | Track Width | Clearance | Pattern(s) | Nets covered |
| :--- | :--- | :--- | :--- | :--- |
| `Power_20A` | 3.5mm | 0.18mm (zones set their own, wider gap) | `VIN`, `VOUT`, `*VIN_PORT`, `*VOUT_PORT`, `*OUT_CAP`, `*VS_*` (incl. `VS_L`) | Input/output current path traces — the actual 20A-carrying nets, plus the shunts R209/R216 in series with L201 and the output |
| `AuxSupply` | 0.6mm | 0.18mm | `+3V3`, `+12V` | Logic and gate-driver supply rails — meaningful current but nowhere near 20A |
| `GateDrive` | 0.5mm | 0.18mm | `*/HO_?`, `*/LO_?`, `*/BOOT_?`, `*(U20?-HO)`, `*(U20?-LO)` | Gate and bootstrap tracks |
| `SwitchNode` | 0.8mm | 0.18mm | `*/AUX_SW`, `*/3V3_SW` | Switch nodes of the two auxiliary regulators; drawn at 0.5mm, the pins of U501 and U502 leave no room for more |
| `BuckBoot` | 0.3mm | 0.18mm | `*/AUX_BST`, `*/3V3_BST` | Their bootstrap nodes |
| `Default` | 0.2mm | 0.18mm | everything else, **including `GND`** | Signal/control, plus GND — a poured zone doesn't care about netclass `track_width` (that only governs hand-drawn trace segments; zone fill width is set by the zone's own "minimum thickness"), so forcing GND to 3.5mm would only have added friction on incidental GND stub traces. The gap comes from the zones: 0.4mm around the power zones, 0.25mm around the GND zones; where two zones meet, the larger one counts. |

**One width per net**: a net keeps its width from end to end: gate, bootstrap, driver supply and switch nodes 0.5mm, `VIN` to the
auxiliary supply 0.8mm, `+12V` and `3V3_IN` 0.6mm, `VBUS` 0.4mm, `+3V3A`, ground stubs and the `+12V` feedback branch 0.3mm, signals 0.2mm. `+3V3` has a 0.5mm trunk
and 0.3mm branches; the width changes only where a branch leaves. Neck down only where a pin leaves no room.

**Deliberately excluded from `Power_20A` despite the naming**: `I_L_SENSE`/`I_OUT_SENSE` are the
INA241 analog *outputs* (mA-level signals to the MCU ADC); `ISNS_*` are the Kelvin sense pairs (route them as tight pairs, not as power).

**Open items, not yet resolved**:
- `Power_20A`'s 3.5mm track width is only a floor for stub tracks. The current runs in zones, whose narrowest
  widths and calculated temperature rise in 1oz are listed in `HARDWARE_v1.4.typ` (last section). `VS_A` and
  `OUT_CAP` have short necks above 30 K by the IPC-2221 formula: measure them at 20 A.
  `hardware/scripts/currentmap.py` shows where the current crowds (both layers together); run it after every
  change to the power copper, next to `powercheck.py` (narrowest width).
- The 0.4mm clearance of the power zones is a rough IPC-2221-style external/uncoated margin for 80V, not
  derived from a documented calculation — sanity-check it before relying on it, ideally with the
  actual creepage table (altitude/coating/pollution-degree assumptions all matter and aren't
  pinned down anywhere yet).

## 4. JLCPCB Manufacturability Floor (Design Rules)

Board-wide DRC floor — applies regardless of net, on top of (not instead of) the net classes
above. Targets JLCPCB's **standard 2-layer FR4 service** (no HDI/special-process surcharge),
at **1oz copper, 1.0mm thickness** (chosen for economic PCBA). Split across two places, both must agree:

- `openMPPT.kicad_dru` (Board Setup → Custom Rules): track/spacing, hole/via/annular-ring,
  silkscreen, edge clearance. One rule of our own: a test point keeps 0.5 mm to pads of other nets, so that a slipping probe
  does not short them.
- `openMPPT.kicad_pro` → `board.design_settings.rules` (Board Setup → Design Rules →
  Constraints): the same floors, as the simple global minimums KiCad checks first.

| Parameter | Value | Note |
| :--- | :--- | :--- |
| Track width / spacing | 0.2mm / 0.18mm | JLCPCB's technical limit at 1oz is 0.10mm |
| Via/PTH drill | 0.3mm min | Smaller holes cost about USD 50 more on a 2-layer order (`ORDER.md`) |
| Via finished diameter | 0.6mm min | drill (0.3mm) + 2× annular ring (0.15mm) |
| Annular ring (via/PTH) | 0.15mm min | |
| NPTH hole | 0.5mm min | |
| Silkscreen line / text height | 0.15mm / 1.0mm min | matches JLCPCB's minimum legible silkscreen |
| Copper-to-board-edge | 0.3-0.5mm min | JLCPCB minimum is 0.2mm; kept conservative |

Source: JLCPCB's [PCB Capabilities page](https://jlcpcb.com/capabilities/pcb-capabilities). JLCPCB's own
gerber-upload checker is the final word before ordering.

## 5. Tooling

- **KiCad 10 CLI:** `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe` for ERC, DRC, netlist and order files.
- **Schematic and board edits:** through Boardproof, not by editing the KiCad files as text. Boardproof bugs and wishes go to its own issue tracker.
- **Libraries:** everything the board uses is in `hardware/KiCad/libraries/` or ships with KiCad.
- **`hardware/scripts/`:** `fab.sh` (order files), `powercheck.py` (narrowest copper), `currentmap.py` (where the current crowds), `stock.py` (JLCPCB stock of the parts list), `render.py` (3D picture for the README).
  Render and measure only the board in `hardware/KiCad/`: in a copy without `libraries/` KiCad does not find the 3D
  models and parts sit in the wrong place. `render.py` stops if a model file is missing.

## 6. Checks before a hardware PR

- ERC and DRC with schematic parity: 0 errors. The user signs off before the merge (see `CLAUDE.md`).
- The table above still matches the KiCad files: compare every reference, value and net.
- New part: check the datasheet against 80 V, 20 A and 200 kHz, check stock, and write the reasoning into `HARDWARE_v1.4.typ`.
