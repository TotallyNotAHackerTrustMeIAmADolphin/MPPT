#set document(title: "openMPPT v1.4 hardware design")
#set page(paper: "a4", margin: (x: 18mm, y: 18mm), numbering: "1 / 1")
#set text(size: 9.5pt, lang: "en")
#set par(justify: true)
#set heading(numbering: "1.1")
#show heading: set block(above: 1.2em, below: 0.7em)
#set table(stroke: 0.4pt + gray, inset: 4pt)
#set table.hline(stroke: 0.8pt)
#show table: set text(size: 8.5pt)
#show table: set par(justify: false)
#show table.cell.where(y: 0): strong
#let note(title, body) = block(width: 100%, inset: 7pt, stroke: 0.8pt + rgb("#b00020"), radius: 2pt)[*#title* #body]

#align(center)[
  #text(16pt, weight: "bold")[openMPPT v1.4: hardware design]

  4-switch non-inverting buck-boost solar charge controller. State of 2026-12-22.
]

This document describes the schematic in `hardware/KiCad/openMPPT.kicad_sch`. Nothing here is measured: no v1.4 board has been built. Where documents and schematic disagree, the schematic wins.

Source tags: *[NL]* netlist exported from the schematic with `kicad-cli`; *[STD]* `STANDARDS.md`; *[DEC]* design decision of December 2026, made with the owner (working notes: git history, commit 869f79f); *[SIM]* `sim/README.md`; *[FW]* limits of the old STM32F072 firmware (`Core/Inc/system_config.h` at tag `v1.3-final`); *[DS]* manufacturer datasheet; *[calc]* computed here from the values shown.


= Overview

== Specifications

#table(
  columns: (1.3fr, 2fr, 0.9fr),
  table.header[Item][Value][Source],
  [Input and output voltage], [80 V maximum; board starts above 12.0 V on the input port], [FW, calc],
  [Input and output current], [20 A maximum (design target, not yet shown thermally)], [FW, STD],
  [Topology], [4-switch synchronous buck-boost, 15 µH, 200 kHz], [NL, DEC],
  [MCU], [STM32G474RBT3, LQFP64, 16 MHz crystal Y301 (for CAN bit timing)], [NL],
  [Current sensing], [2 × 0.5 mΩ with INA241A4: inductor and output], [NL],
  [Protection], [30 A blade fuse and 78 V TVS per port; comparator trip planned in firmware], [NL, DEC],
  [Interfaces], [USB-C (data only), SWD/UART, LCD/CAN socket, I²C/GPIO, fan, NTC], [NL],
)

The 80 V and 20 A limits were taken over from the old STM32F072 firmware [FW]. No firmware exists for this board yet; see @firmware.

== Block diagram

#let blk(x, y, w, body, fill: white) = place(top + left, dx: x, dy: y,
  rect(width: w, height: 30pt, stroke: 0.7pt, fill: fill, inset: 2pt, align(center + horizon, text(7.8pt, body))))
#let hl(x, y, len) = place(top + left, dx: x, dy: y, line(length: len, stroke: 1.4pt))
#let vl(x, y, len) = place(top + left, dx: x, dy: y, line(angle: 90deg, length: len, stroke: 0.6pt))
#let lbl(x, y, body) = place(top + left, dx: x, dy: y, text(7pt, body))

#align(center, block(width: 480pt, height: 178pt, {
  blk(0pt, 0pt, 58pt)[IN XT60\ J402]
  blk(68pt, 0pt, 58pt)[F401 30 A\ D401 TVS]
  blk(136pt, 0pt, 58pt)[Leg A\ Q201/Q202]
  blk(204pt, 0pt, 74pt)[R209 shunt\ + L201 15 µH]
  blk(288pt, 0pt, 58pt)[Leg B\ Q203/Q204]
  blk(356pt, 0pt, 50pt)[R216\ shunt]
  blk(416pt, 0pt, 64pt)[F402, D402\ OUT J403]
  for x in (58pt, 126pt, 194pt, 278pt, 346pt, 406pt) { hl(x, 15pt, 10pt) }

  blk(136pt, 52pt, 58pt)[U201\ UCC27282]
  blk(204pt, 52pt, 74pt)[U203\ INA241A4 (I_L)]
  blk(288pt, 52pt, 58pt)[U202\ UCC27282]
  blk(356pt, 52pt, 62pt)[U204\ INA241A4 (I_OUT)]
  for x in (165pt, 241pt, 317pt, 381pt) { vl(x, 30pt, 22pt) }

  blk(136pt, 104pt, 282pt, fill: luma(235))[U301 STM32G474: HRTIM PWM, ADC, comparators, USB]
  for x in (165pt, 241pt, 317pt, 387pt) { vl(x, 82pt, 22pt) }

  blk(0pt, 104pt, 58pt)[U502 LM5164\ 12.1 V]
  blk(68pt, 104pt, 58pt)[U501 SY8120B\ 3.32 V]
  hl(58pt, 119pt, 10pt)
  hl(126pt, 119pt, 10pt)
  vl(29pt, 30pt, 74pt)
  lbl(32pt, 68pt)[from VIN (after F401)]

  blk(136pt, 148pt, 66pt)[J401 USB-C]
  blk(208pt, 148pt, 66pt)[J406 LCD/CAN]
  blk(280pt, 148pt, 66pt)[J404 SWD/UART]
  blk(352pt, 148pt, 66pt)[J405, J407, TH401]
  for x in (169pt, 241pt, 313pt, 385pt) { vl(x, 134pt, 14pt) }
}))

Gate supply (12 V) and logic supply (3.32 V) both come from the input port. V_IN is sensed after F401, V_OUT at `OUT_CAP`, before R216 [NL].

== Operating modes

#table(
  columns: (0.8fr, 2.6fr),
  table.header[Mode][Switching],
  [Buck (V_IN > V_OUT)], [Leg A switches; leg B high side (Q203) on, with periodic bootstrap refresh.],
  [Boost (V_IN < V_OUT)], [Leg B switches; leg A high side (Q201) on, with periodic bootstrap refresh.],
  [Buck-boost (near equal)], [Both legs switch.],
  [Bidirectional (e-bike motor)], [Power from output to input. The fuse and reverse diodes do not block it [DEC]. The input port must already be above about 12 V, because the aux supply is fed only from VIN [NL].],
  [Bench supply (CV/CC)], [Same power path; a firmware control mode.],
)

A source on the output port alone does not power the board: the aux supply hangs on VIN, and the body diode of Q203 blocks the path from `OUT_CAP` to the switch node [NL]. This is intended, so a battery cannot drain through the converter supplies at night [DEC]. The V_OUT divider and the U204 inputs stay connected to the battery (divider current 0.23 mA at 48 V [calc]).

== Why these parts

#table(
  columns: (0.9fr, 1.2fr, 3.2fr),
  table.header[Topic][Choice][Reason [DEC]],
  [MCU], [STM32G474], [HRTIM with 184 ps steps (no dithering) and separate rising and falling dead times, ADCs triggered by the PWM, comparators with DACs for a trip without the CPU, 170 MHz with FPU. The STM32F072 was out of stock at JLCPCB.],
  [Gate driver], [UCC27282], [120 V, bootstrap diode inside, input interlock (a leg cannot short even with a firmware bug) and an enable pin. The UCC27211A has neither interlock nor enable.],
  [Current sensing], [Shunts in the inductor and the output], [The inductor current allows a cycle-by-cycle trip in both directions; the output current covers the battery and backflow.],
  [Frequency], [200 kHz, 15 µH], [About 1 W more loss per switching leg than 125 kHz with 22 µH [SIM], but a cheaper inductor with less resistance.],
  [Reverse polarity], [Fuse plus TVS on each port], [No loss in normal operation and power can still flow both ways. A series MOSFET costs 0.6 to 2.6 W. The bridge itself cannot protect: a reversed source conducts through its body diodes.],
)

= Power stage

== MOSFETs

Q201 to Q204 are BSC040N10NS5 (LCSC C534334) [NL]: 100 V, R#sub[DS(on)] 4.0 mΩ maximum at 10 V, Q#sub[G] 58 nC typical and 72 nC maximum, Q#sub[rr] 90 nC typical and 180 nC maximum at 100 A/µs, R#sub[thJC] 0.9 K/W maximum, 100 % avalanche tested [DS BSC040N10NS5]. Conduction loss of one FET that is on continuously at 20 A is 20² × 4 mΩ = 1.6 W at 25 °C [calc]. The drain pad is one solder area with 63 vias of 0.2 mm, open on top and covered by solder mask on the bottom, and 23 to 27 more vias of 0.3 mm beside each FET; Q201 and Q203 have a drain copper area of about 8 × 6 mm on the bottom for the heatsink [NL]. Solder will run into the vias: they could hold about 3 mm³, the paste under one FET brings about 0.8 mm³ (0.12 mm stencil, half metal) [calc], so inspect the first joints. The covered bottom keeps the solder in and the surface flat, but trapped gas can increase the voids (Infineon board assembly recommendations, discrete packages without leads, rev. 7.0). The pads of U201, U202 (3 vias) and U502 (5 vias) keep their vias in strips covered by solder mask [NL].

*Cooling (rough estimate):* with 2.5 W in Q201 [SIM, 27 °C losses] the bare board puts its drain pad about 125 K above ambient in still air and about 90 K with moderate airflow (10 and 30 W/m²K per side, real copper, other heat sources left out) [calc]. These two figures are from the layout before the extra vias. Continuous 20 A therefore needs a heatsink with airflow or a lower current limit. With a heatsink on the bottom behind an insulating pad (1 mm, 3 W/mK), the drain pad of Q201 sits about 28 K above the heatsink (47 K before the extra vias, solder mask not counted there), Q203 about 18 K; the solder mask under the FET pads costs 1.5 K of that. With a 0.5 mm pad of the same material Q201 comes to about 23 K [calc].

*The heatsink must be electrically insulated:* the copper under the four FETs carries `VIN`, `VS_A`, `OUT_CAP` and `VS_B`, up to 80 V. Solder mask does not count as insulation. Check the surface for solder bumps before mounting. The leads of L201 and the snubber pads R223, C258, R224 and C259 are in the same area.

Leg A: Q201 (high, drain VIN), Q202 (low), node `VS_A`. Leg B: Q203 (high, drain `OUT_CAP`), Q204 (low), node `VS_B` [NL].

== Inductor and switching frequency

L201 is an HCZH-3218-150-M (C53699952): 15 µH ±20 %, DCR 2.2 mΩ typical and 2.55 mΩ maximum, I#sub[sat] 30 A typical (inductance down 30 %), 40 A typical for a 40 K rise, THT, about 33.5 × 23 mm [DS HCZH]. It has exposed flat-wire windings; keep its stray field away from the sense pairs [DEC].

The switching frequency is 200 kHz [DEC]. It is set by firmware, not by hardware. Peak-to-peak ripple [calc]:

#table(
  columns: (1.6fr, 1.6fr, 0.8fr),
  table.header[Operating point][ΔI = V × t#sub[on] / L][ΔI],
  [Buck 80 V to 48 V], [48 × (1 − 48/80) / (15 µH × 200 kHz)], [6.4 A],
  [Buck 80 V to 40 V (worst buck)], [40 × (1 − 40/80) / 3 Ω], [6.7 A],
  [Boost 24 V to 48 V], [24 × (1 − 24/48) / 3 Ω], [4.0 A],
)

At 20 A average inductor current the 80 V to 48 V peak is 23.2 A, leaving 6.8 A to the typical saturation current. Copper loss at 20 A is at most 1.0 W [calc]. Core loss at 200 kHz and I#sub[sat] when hot are not specified in the datasheet. In boost mode the inductor carries the input current, so a 20 A input limit applies to it directly.

== Capacitors

#table(
  columns: (1.9fr, 1.1fr, 1.1fr, 2fr),
  table.header[Type (per side)][Input (`VIN`)][Output (`OUT_CAP`)][Rating],
  [4 × 330 µF 100 V electrolytic, Ymin LKML2502A331MF (C443153)], [C202, 203, 207, 210], [C204, 205, 208, 211], [47 mΩ, 2.14 A at 100 kHz [DEC]],
  [4 × 100 µF 100 V polymer, 217EC0028 (C42371899)], [C240, 246, 247, 254], [C242, 250, 251, 256], [≤ 35 mΩ, 2.5 A at 100 kHz [DEC]],
  [4 × 4.7 µF 100 V X7S 1210, GCJ32DC72A475KE01L (C437430)], [C241, 248, 249, 255], [C243, 252, 253, 257], [place at the hot loops [STD]],
  [10 × 100 nF 100 V 0805 (C28233)], [C212, 215, 216, 220, 221, 224, 226, 227, 230, 231], [C213, 217, 218, 222, 223, 225, 228, 229, 232, 233], [part number CL21B104KCF [DS]],
)

Electrolytic plus polymer capacitance is nominally 1.72 mF per side [calc]. There is no precharge or inrush limiting: connecting a battery charges this bank through the fuse and XT60 contacts, so expect a spark [NL].

The only ripple-current simulation [SIM, `v14_bulk_surge.cir`] gives 0.7 to 1.1 A RMS per electrolytic and 1.5 to 2.0 A per polymer with 4 polymers per side. *It is stale:* it uses 125 kHz and 22 µH and ideal current sources, and ESL values are guesses. It needs a rerun at 200 kHz and 15 µH. The 12 µF effective ceramic capacitance used there is also an assumption.

== Gate drive and bootstrap

One UCC27282DRC (C2677035) per leg, U201 and U202 [NL]: integrated bootstrap diode, input interlock (both inputs high turns both outputs off), enable pin, 3 A peak class outputs, 16 ns typical propagation delay. VDD is 5.5 to 16 V recommended (UVLO 5.0 V rising); the high-side UVLO is 3.0 V falling. Absolute maximum: HS 100 V DC, HB 120 V [DS UCC27282].

- VDD: +12 V, 22 µF per driver (C209, C235). Bootstrap: 1 µF 50 V (C219, C237) between HB and HS [NL].
- Gate path per FET: 2.2 Ω series (R207, R208, R217, R219) with an SS210 across it for turn-off (D201 to D204), and 100 kΩ gate to source (R210, R211, R218, R220) [NL].
- `DRV_EN` (PB12) drives both EN pins, with 10 kΩ pull-down R201 and 1 nF at each pin. 10 kΩ pull-downs on all four PWM lines (R204, R205, R214, R215) keep the FETs off while the MCU is in reset [NL].
- Gate charge power is at least 58 nC × 12 V × 200 kHz = 0.14 W per switching FET [calc].

A leg whose high side stays on cannot recharge its bootstrap capacitor, so firmware must pulse the low side periodically. *[SIM]* recommends refreshing once per 16 periods instead of every period, and a dead time of 80 to 150 ns. 80 ns is planned [DEC]. The simulation also found 1 Ω turn-on resistors 0.4 to 0.6 W better than the fitted 2.2 Ω (leg A, buck 80 V to 48 V, 20 A, 200 kHz: 3.97 W at 2.2 Ω, 3.37 W at 1 Ω) [SIM analysis 3].

== Port protection: fuses and TVS

Each port has an ATO blade fuse in an XF-509P holder (F401, F402; C41371872) in the positive lead, followed by a 5.0SMDJ78A unidirectional TVS (D401, D402; C55967758), cathode to positive [NL, DEC]. TVS: working voltage 78 V, breakdown 86.7 to 95.8 V, clamp 126 V at the rated 39.7 A pulse, forward surge 300 A, 6.5 W steady state [DS 5.0SMDJ85CA, which covers the whole series and the ordered part].

- *Fuse rating:* 30 A recommended for 20 A operation. The user buys the fuse [DEC].
- *Fuse voltage:* a standard 32 V DC ATO fuse serves systems up to 24 V only. For 36 V, 48 V and up to 80 V an 80 V DC fuse is needed (OptiFuse ANR80) [DEC]. Only a battery or supply can blow these fuses, so its voltage is what counts. The user instructions are in the main README. The ANR80 interrupts 1000 A at 80 V DC (OptiFuse datasheet); a large battery can exceed that and needs its own fuse.
- *Reversed battery:* the TVS conducts forward and the fuse blows. Whether the diode survives the fuse's clearing energy is not verified; it may fail short [DEC].
- *Reversed panel:* the fuse does not blow. The diode is far over its power rating (estimated 10 to 15 W) and is expected to fail, usually short; this is not guaranteed [DEC].
- *Surge:* simulation with the worst-case clamp gives 86 V (3 polymers per side) and 91 V (4 polymers, as built) port peak for 1 and 2 kV IEC 61000-4-5 pulses; the TVS hardly conducts there. A 41 A 10/1000 µs pulse peaks at 102.8 V, above the 100 V parts [SIM].

== Voltage margin <margin>

The 80 V operating limit leaves little room below the 100 V parts:

#table(
  columns: (2.2fr, 1.2fr, 2.4fr),
  table.header[Part on the bus][Absolute maximum][Remark],
  [BSC040N10NS5 V#sub[DS]], [100 V breakdown], [Avalanche rated [DS]],
  [UCC27282 HS], [100 V], [HS follows the switch node [DS]],
  [LM5164 VIN, EN, SW], [100 V], [VIN is directly on the bus [DS, NL]],
  [INA241A4 inputs], [120 V (110 V operating)], [[DS]; the TVS clamp figure is 126 V],
  [TVS D401/D402 working voltage], [78 V stand-off, 86.7 V min. breakdown [DS]], [Below the 80 V operating limit; see below],
  [R503 (0603)], [75 V element rating [DEC]], [70 V at 80 V in; about 88 V at a 100 V bus [calc]],
)

The TVS working voltage is 2 V below the 80 V limit, so leakage at 80 V is not specified. Breakdown falls with temperature (typically 0.1 %/K [DS]): the 86.7 V minimum reaches 80 V only near −52 °C [calc]. The 5.0SMDJ75A chosen first would have reached it near −15 °C, when panel voltage is high. In exchange, the bus rises about 3 V higher under a full 10/1000 µs pulse [SIM]. The TVS is for surges only; keeping 80 V was decided on that basis [DEC].

The simulation shows the leg A low-side FET (Q202) avalanching at about 105 to 107 V on every turn-on of Q201, from body-diode reverse recovery, largely independent of loop inductance [SIM analysis 3]. The FET model may be pessimistic about stored charge. If the effect is real, the HS pins exceed 100 V every cycle. This needs a double-pulse test and probably RC snubbers or a slower turn-on; the schematic has no snubbers [NL].

= Sensing

== Current

R209 (between `VS_A` and L201) and R216 (between `OUT_CAP` and `VOUT`) are 0.5 mΩ RLM25FEGMR50M shunts (C710260), Kelvin-tapped through net ties NT201 to NT204. U203 and U204 are INA241A4IDDFR: gain 100 V/V, common mode −5 to 110 V, 1.1 MHz bandwidth, input offset ±10 µV maximum, supplied from 3V3 with REF1 = 3V3 and REF2 = GND, so zero current reads mid-supply [NL, DS INA241A]. Each output drives its ADC pin through 100 Ω and 1 nF (R221/C244, R222/C245), a 1.6 MHz pole [calc].

VREF+ is the filtered 3.32 V rail (@aux), 12-bit ADC [NL, calc]:

#table(
  columns: (2fr, 3fr),
  table.header[Quantity][Value [calc]],
  [Sensitivity], [0.5 mΩ × 100 = 50 mV/A],
  [Zero current], [3.32 V / 2 = 1.66 V (code 2048)],
  [Resolution], [3.32 V / 4096 / 50 mV/A = 16.2 mA per LSB],
  [Guaranteed output swing], [20 mV to V#sub[S] − 0.2 V = 3.12 V [DS]],
  [`I_L_SENSE` range (inverted)], [+32.8 A forward, −29.2 A reverse],
  [`I_OUT_SENSE` range], [+29.2 A forward, −32.8 A reverse],
  [Shunt loss at 20 A], [0.2 W each],
)

#note[The inductor current reading is inverted.][U203 IN+ is on the inductor side of R209 and IN− on `VS_A` [NL]: forward current gives a voltage *below* 1.66 V. This was done for the layout [STD]. Firmware must negate it, and the comparator polarities are therefore reversed: forward overcurrent is now the low threshold (COMP1, about 0.31 V at +27 A), reverse overcurrent the high one (COMP6, about 3.01 V at −27 A, only 0.11 V below the guaranteed swing). `I_OUT_SENSE` is not inverted.]

There is no input current sensor. Input current must be derived from I_L and duty; MPPT uses V_OUT × I_OUT [DEC]. The inductor shunt sits on the switching node, so its amplifier sees 0 to 80 V edges; the simulation used an ideal amplifier and cannot predict the resulting disturbance [SIM].

== Voltage

Both dividers are 200 kΩ (0805) over 4.7 kΩ (0603) with 10 nF at the ADC pin: V_IN R202/R203/C201 to PB13, V_OUT R212/R213/C236 to PA7 [NL].

#table(
  columns: (2fr, 3fr),
  table.header[Quantity][Value [calc]],
  [Ratio], [4.7 / 204.7 = 0.02296],
  [ADC full scale], [3.32 V / 0.02296 = 144.6 V],
  [Resolution], [144.6 V / 4096 = 35.3 mV per LSB],
  [Pin voltage at 80 V], [1.84 V],
  [Planned overvoltage trip, 85 to 88 V [DEC]], [1.95 to 2.02 V at the pin],
  [Filter], [R = 200k ∥ 4.7k = 4.59 kΩ, τ = 46 µs, corner 3.5 kHz],
  [Divider loss at 80 V], [31 mW],
)

The 46 µs filter also delays the overvoltage comparators, so the voltage trip is far slower than the current trip. Fast edges and short surges will not be caught by it.

ADC and DAC accuracy follow VREF+, which is the buck rail (±2 % reference plus divider tolerance) behind ferrite FB301. Calibrate, or correct against VREFINT.

== Temperature

- *FET NTC:* TH201 (NCP18XH103F03RB, 10 kΩ) to GND with R206 10 kΩ to +3V3A and 100 nF, on PB1. Mid-scale at 25 °C. It must sit beside Q201 to Q204 [NL, STD].
- *External NTC:* TH401 header between +3V3 and PC0, with R415 100 kΩ to GND and 100 nF [NL]. The sensor value is not specified; with a 10 kΩ NTC the reading at 25 °C is 3.02 V [calc], poorly centred. A 100 kΩ NTC would match R415.

= Supplies <aux>

== 12 V: LM5164 (U502)

Synchronous constant-on-time buck, 100 V input, 1 A, fed directly from `VIN`; input capacitors C501, C502 (4.7 µF 100 V) and C504 (100 nF) [NL]. Inductor L502 47 µH (GXDR1207-470MT: 90 mΩ max, I#sub[sat] 4 A, heating current 2.5 A [DS]), output C510, C511 (2 × 22 µF 25 V), TVS D501 (H12VH22U, 12 V working) [NL].

#table(
  columns: (1.3fr, 2.9fr),
  table.header[Quantity][Value [calc from NL values, formulas DS LM5164]],
  [Output], [1.2 V × (1 + R507 300k / R508 33k) = 12.11 V],
  [Frequency (R505 = 100 kΩ)], [V#sub[OUT] × 2500 / R#sub[ON] (kΩ) = 303 kHz; t#sub[on] = 40 µs·V / V#sub[IN]],
  [Enable (R503 330k, R504 47k)], [on 1.5 V × 377/47 = 12.0 V, off 1.4 V × 377/47 = 11.2 V; EN = 10.0 V at 80 V in],
  [Inductor ripple at 80 V], [12.11 × (1 − 12.11/80) / (47 µH × 303 kHz) = 0.72 A p-p],
  [Current limit], [1.5 A typical peak, 1.25 A minimum [DS]],
)

*Type-3 ripple network.* The ceramic output has too little ESR ripple for the on-time comparator, so a ramp is synthesised from the switch node: R506 (R#sub[A] = 470 kΩ) from `AUX_SW` to a node tied to +12 V by C512 (C#sub[A] = 3.3 nF), coupled into FB by C513 (C#sub[B] = 100 pF) [NL].

- C#sub[A] ≥ 10 / (f#sub[SW] × (R507 ∥ R508)) = 10 / (303 kHz × 29.7 kΩ) = 1.11 nF: met [calc].
- FB ripple ΔV = (V#sub[IN] − V#sub[OUT]) × t#sub[on] / (R#sub[A] × C#sub[A]): *5.0 mV at 15 V*, 18 mV at 40 V, 22 mV at 80 V [calc]. TI recommends 20 mV typical and at least 12 mV at minimum input [DS], so check for jitter near low input. The formula gives 12 mV at about 23 V input [calc].
- C#sub[B] settling time 3 × R507 × C513 = 90 µs [calc].

C508, between BST and SW (U502 pins 7 and 8) [NL], is 2.2 nF 50 V X7R (C1604). The datasheet gives 1.5 to 2.5 nF as absolute maximum [DS LM5164].

== 3.3 V: SY8120B (U501)

SY8120B1ABC (C88474), 2 A, 500 kHz, input 4.5 to 18 V, fed from +12 V with EN tied to it [NL, DS SY8120B1]. Output = 0.6 V × (1 + 68 kΩ / 15 kΩ) = 3.32 V [calc]; feedforward C503 47 pF, bootstrap C505 100 nF, inductor L501 4.7 µH (FXL0530-4R7-M, C177246), output C507 + C509 (2 × 22 µF 6.3 V), input C506 10 µF [NL].

+3V3A for VDDA and VREF+ is taken through ferrite FB301 (600 Ω at 100 MHz) with 1 µF + 10 nF at VDDA and 1 µF + 100 nF at VREF+ [NL].

*USB does not power the board.* VBUS only feeds the detect divider (R401/R402, PC13). DFU or SWD needs the input above 12 V, or 3V3 supplied from outside (J404 pin 1) [NL].

= MCU pin map and connectors

== STM32G474RBT3 (U301)

#table(
  columns: (0.9fr, 1.3fr, 2.8fr),
  table.header[Pin (number)][Net][Function],
  [PA8 (42), PA9 (43)], [PWM_AH, PWM_AL], [HRTIM CHA1/CHA2, leg A],
  [PC8 (40), PC9 (41)], [PWM_BH, PWM_BL], [HRTIM CHE1/CHE2, leg B],
  [PB12 (34)], [DRV_EN], [Enable of both gate drivers],
  [PA1 (13), PB11 (33)], [I_L_SENSE], [ADC12_IN2; COMP1 and COMP6 (inverted signal)],
  [PA0 (12)], [I_OUT_SENSE], [ADC12_IN1],
  [PA7 (21)], [V_OUT_SENSE], [ADC2_IN4, COMP2],
  [PB13 (35)], [V_IN_SENSE], [ADC3_IN5, COMP5],
  [PB1 (25), PC0 (8)], [NTC_FET, NTC_TEMP], [ADC1_IN12 or ADC3_IN1, ADC12_IN6],
  [PA11 (45), PA12 (46)], [USB_DM, USB_DP], [USB CDC and DFU; HSI48 with CRS, independent of the crystal],
  [PC13 (2)], [VBUS_SENSE], [10k/10k from VBUS],
  [PA13 (49), PA14 (50), PB3 (56)], [SWDIO, SWCLK, SWO], [J404 through 100 Ω],
  [PG10 (7)], [NRST], [J404, SW401, 10k up, 1 µF],
  [PB8 (61)], [BOOT0], [SW402 to 3V3, R403 10k down],
  [PA2 (14), PA3 (17)], [UART_TX, UART_RX], [USART2, J404],
  [PC10 (52), PB5 (58)], [LCD_CLK, LCD_DIN_CAN_RX], [SPI3 SCK/MOSI; PB5 = FDCAN2 RX],
  [PB6 (59)], [LCD_CE_CAN_TX], [GPIO or FDCAN2 TX],
  [PC11 (53), PD2 (55), PB7 (60)], [LCD_RST, LCD_DC, LCD_BL], [GPIO, GPIO, TIM4_CH2],
  [PA15 (51), PB9 (62)], [I2C_SCL, I2C_SDA], [I2C1],
  [PB4 (57), PC3 (11), PC7 (39), PC2 (10)], [GPIO1 to GPIO4_AIN], [J407; PC3 and PC2 are ADC capable, PB4 has a pull-up at reset (NJTRST)],
  [PC6 (38)], [FAN_PWM], [TIM3_CH1],
  [PC12 (54)], [LED_STATUS], [D302 through 510 Ω; D301 is a 3V3 power LED],
)

== Connectors

#table(
  columns: (1.1fr, 1.3fr, 3fr),
  table.header[Ref][Type][Pins [NL]],
  [J402 (in), J403 (out)], [XT60PW-M], [2 = + (to fuse); 1, 3, 4 = GND],
  [J401], [USB-C], [data and CC (5.1 kΩ); no ESD array on D+/D−],
  [J404], [JST B8B-XH-A, upright], [1 3V3, 2 SWDIO, 3 SWCLK, 4 NRST, 5 SWO, 6 TX, 7 RX, 8 GND],
  [J405], [1×4 header], [1 GND, 2 +12 V, 3 not connected, 4 fan PWM (3.3 V, no series resistor)],
  [J406 (not fitted)], [1×8 socket, 2.54 mm], [1 RST, 2 CE, 3 DC, 4 DIN, 5 CLK, 6 3V3, 7 BL, 8 GND],
  [J407 (not fitted)], [1×8 header], [1 GND, 2 3V3, 3 SCL, 4 SDA, 5 to 7 GPIO1 to 3, 8 GPIO4/AIN. No I²C pull-ups on the board.],
  [TH401], [1×2 header], [1 3V3, 2 NTC],
)

Input, output and USB share one ground. Mind ground offsets when connecting a PC to a powered system. Test points TP301 to TP317 cover the supplies, ground, PWM, DRV_EN and the four sense signals [NL]. They have a 0.7 mm plated hole so that a probe tip centres itself or a wire can be soldered in. TP306, TP314 and TP315 are flat pads, because tracks run on the other side of the board; TP314 is on the bottom.

=== LCD / CAN header J406

The signals run directly to the MCU; only the backlight has 100 Ω in series (R421), because some modules have no LED resistor of their own. R416 to R420 were removed on 2026-12-22, so do not plug or unplug the module while powered. The pin order was matched against the owner's photo of a red Nokia 5110 (PCD8544) module: 1 RST, 2 CE, 3 DC, 4 DIN, 5 CLK, 6 VCC 3V3, 7 BL, 8 GND (owner's information, matches [NL]). Backlight polarity differs between modules, so PB7 polarity is a firmware setting. For CAN, an external transceiver module uses pins 2 (TX), 4 (RX), 6 and 8 [DEC]; the board has no transceiver.

The connector is a 2.54 mm female socket (`PinSocket_1x08_P2.54mm`, C27438), so a module with male pins plugs in directly (decided 2026-12-22).

= Protection limits

#table(
  columns: (1.5fr, 1.6fr, 2.3fr),
  table.header[Quantity][Limit][Mechanism and status],
  [V_IN, V_OUT], [80 V], [Firmware [FW]],
  [V_IN minimum], [12.5 V], [Firmware [FW]; aux supply off below 11.2 V [calc]],
  [I_IN, I_OUT], [20 A], [Firmware [FW]; I_IN must now be derived],
  [Backflow margin], [500 mA], [Firmware [FW]],
  [Temperature], [85 °C (MCU sensor in [FW])], [Firmware; FET NTC threshold not yet defined],
  [Overcurrent trip], [about ±27 A inductor current], [COMP + DAC into HRTIM fault, planned [DEC]],
  [Overvoltage trip], [85 to 88 V], [Same, planned [DEC]; 46 µs input filter],
  [Shoot-through], [both inputs high: both FETs off], [Driver interlock (hardware)],
  [MCU in reset], [all FETs off], [Pull-downs on PWM and DRV_EN (hardware)],
  [Port overcurrent], [30 A fuse], [Blade fuse],
  [Port surge, reversal], [TVS 78 V stand-off], [See @margin],
)

The hardware pins for the comparator trips are wired, but nothing trips until firmware configures the comparators, DACs and HRTIM faults.

= Notes for the new firmware <firmware>

The firmware will be written from scratch. The old STM32F072 code is only a reference (tag `v1.3-final`). Decided so far [DEC], none of it tested:

#table(
  columns: (1.5fr, 1.5fr, 1.2fr, 1fr),
  table.header[Trip (stops all four FETs in hardware)][Pin, comparator][Threshold from][HRTIM fault],
  [Inductor current forward, about +27 A (signal *low*)], [PA1, COMP1], [DAC3_CH1], [FLT4],
  [Inductor current reverse, about −27 A (signal *high*)], [PB11, COMP6], [DAC4_CH2], [FLT3],
  [V_OUT, 85 to 88 V], [PA7, COMP2], [DAC3_CH2], [FLT1],
  [V_IN, 85 to 88 V], [PB13, COMP5], [DAC4_CH1], [FLT6],
)

- *Current polarity:* the inductor signal is inverted, so set the comparator output polarities for the table above, not for the usual direction.
- *Other faults into HRTIM:* watchdog (a hung loop), supply dip (PVD/BOR), flash ECC error and clock failure should stop the PWM without the CPU.
- *Dead time:* about 80 ns, set separately for rising and falling edges. Check it with the double-pulse test.
- *Bootstrap refresh:* in buck and boost mode one leg stands still with its high side on. Refresh it about once in 16 periods, not in every one (about 3 W less loss). Buck: low-side pulse at the end of the period, at least dead time + 100 ns wide. Boost: switching the high side off briefly is enough [SIM].
- *Sampling:* trigger the ADC from HRTIM in the middle of the on-time, so that one sample is the average inductor current.
- *Input current* is not measured; derive it from inductor current and duty.
- *Start-up:* set the duty to match the two port voltages before closing the loop, or current flows backwards at once.
- *Settings in flash:* the G474 writes 64 bits at a time. Switch the PWM off before a write.
- *USB* runs from HSI48 with clock recovery and does not need the crystal. The crystal is for CAN; measure its frequency on the first board, because the 12 pF load capacitors are calculated.
- *Controller tuning:* take the start values from the simulation (`hardware/sim`), then confirm them on the bench. The simulation is open loop today and needs a closed-loop model first.
- *Floating point* is fine on this MCU; the integer-only rule belonged to the STM32F072.

= Open items

Everything below is calculated or simulated only.

== Fix or decide before ordering

+ TVS leakage at 80 V, 2 V above its stand-off voltage: measure it, cold and hot (@margin).
+ Voltage margin (@margin): switch-node overshoot and TVS clamp against 100 V parts; unfitted RC snubber pads are on the board (R223/C258, R224/C259).

== Bench tests

The new firmware comes first: without it no comparator trip exists, so no powered test of the power stage is protected. Raise the current in steps while watching the temperature of Q201.

- Aux supply: start-up and stability from 12 to 80 V, FB ripple and jitter below 23 V, rail voltage under gate-drive and fan load.
- Double-pulse test: V#sub[DS] and HS overshoot, body-diode recovery.
- Gate drive: dead time, gate resistor value, bootstrap refresh interval, HB voltage in single-leg modes.
- Inductor: temperature at 20 A and 200 kHz, saturation near the trip level.
- Capacitor ripple current and temperature; polymer capacitors run closest to their rating in simulation.
- Current sense: offset, gain, sign, edge disturbance on U203, ADC sampling point.
- Trip thresholds and response time; calibration of VREF+.
- Surge and reverse polarity behaviour; fuse clearing against the TVS.
- Efficiency. The simulated losses are open loop and leave out driver, aux and copper losses.
- USB DFU: the ROM bootloader runs USB from HSI48 with clock recovery, so no crystal is needed (AN2606 Rev 71, table 118); try it on the first board.

== State of the simulation

#table(
  columns: (1.4fr, 3.4fr),
  table.header[Result][Why it does not match this schematic [SIM]],
  [Analyses 1, 2], [125 kHz, IRS21867-like driver, old FET stand-in model; due for a rerun],
  [Analysis 3], [200 kHz, 15 µH, UCC27282-like driver; open loop, leg B held on],
  [Bulk capacitors], [125 kHz, 22 µH, ideal current sources: stale],
  [Current sense], [1 mΩ with INA241A3; the board has 0.5 mΩ with A4 (same 50 mV/A)],
)

= Copper widths and temperature rise

Two layers, 1 oz copper (35 µm), 1.6 mm. Widths are the narrowest cut through the filled copper of the routed board, both layers, measured with `hardware/scripts/powercheck.py`.

#table(
  columns: (1fr, 1.3fr, 0.8fr, 0.8fr, 1.1fr),
  table.header[Net][Path][Top, mm][Bottom, mm][Rise at 20 A [calc]],
  [`VIN_PORT`], [J402 to F401], [5.75], [5.75], [22 K],
  [`VIN`], [F401 to Q201], [11.25], [0], [23 K],
  [`VS_A`], [Q201 to R209], [4.5], [4.5], [33 K],
  [`VS_L`], [R209 to L201], [7.5], [7.5], [14 K],
  [`VS_B`], [L201 to Q203], [5.75], [5.75], [22 K],
  [`OUT_CAP`], [Q203 to R216], [6.5], [0], [57 K],
  [`VOUT`], [R216 to F402], [2.75], [9.5], [20 K],
  [`VOUT_PORT`], [F402 to J403], [10.25], [0], [27 K],
  [`GND`], [J402 to Q202], [0], [16.75], [11 K],
  [`GND`], [J403 to Q204], [0], [10.25], [27 K],
  [`GND`], [J403 to J402], [0.25], [10.25], [24 K],
)

The rise is the IPC-2221 formula for outer layers, applied to the narrowest width as if the whole path were that narrow. It reads high for short necks. `VS_A` and `OUT_CAP` are above the 30 K requirement by this formula. C256 is turned round against its neighbours, so its plus pin feeds the shunt R216 directly: mind the polarity when soldering it. Whether both stay below 30 K has to be measured at 20 A.

`hardware/scripts/currentmap.py` solves the current flow in both layers together (vias and plated holes included) and lists the spots with the highest density. Copper resistance at 85 °C and 20 A through each path [calc]:

#table(
  columns: (1fr, 1.3fr, 1fr, 1fr),
  table.header[Net][Path][Resistance, mΩ][Loss at 20 A, W],
  [`VIN_PORT`], [J402 to F401], [0.27], [0.11],
  [`VIN`], [F401 to Q201], [2.16], [0.87],
  [`VS_A`], [Q201 to R209], [0.50], [0.20],
  [`VS_A`], [Q202 to R209], [0.27], [0.11],
  [`VS_L`], [R209 to L201], [0.05], [0.02],
  [`VS_B`], [L201 to Q203], [0.41], [0.17],
  [`VS_B`], [L201 to Q204], [0.24], [0.09],
  [`OUT_CAP`], [Q203 to R216], [2.41], [0.97],
  [`VOUT`], [R216 to F402], [0.52], [0.21],
  [`VOUT_PORT`], [F402 to J403], [0.31], [0.12],
  [`GND`], [J402 to Q202], [1.40], [0.56],
  [`GND`], [J403 to Q204], [1.89], [0.76],
  [`GND`], [J403 to J402], [1.94], [0.78],
)

#figure(
  image("currentmap_v1.4.png", width: 88%),
  caption: [Current density in the power copper at 20 A, both layers; each point shows the highest value of all paths. Dark spots are bottlenecks. Calculated with `currentmap.py`, not measured.],
)

The tightest spots left are at the shunt R216 (as dense as in a 2.9 mm wide track), below Q204 on the bottom (3.8 mm) and at the drain of Q203 (4 mm). They are only a few millimetres long.

Each FET loses its heat through 63 vias of 0.2 mm in its pad and 23 to 27 vias of 0.3 mm beside it into the bottom copper. Nothing here has been measured.
