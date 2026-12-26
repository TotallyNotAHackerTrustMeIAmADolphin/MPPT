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
#set math.equation(numbering: "(1)", supplement: [Eq.])
#show math.equation.where(block: true): set block(above: 1.1em, below: 1.1em)
#show figure: set block(above: 1.4em, below: 1.4em)
#show figure.caption: set text(size: 8.5pt)
#let plot(name, caption, width: 86%, placement: auto) = figure(image("img/" + name + ".svg", width: width), caption: caption, placement: placement)
#show table: set block(breakable: false)
#let note(title, body) = block(width: 100%, inset: 7pt, stroke: 0.8pt + rgb("#b00020"), radius: 2pt)[*#title* #body]

#align(center)[
  #text(16pt, weight: "bold")[openMPPT v1.4: hardware design]

  4-switch non-inverting buck-boost solar charge controller. State of 2026-12-24.
]

This document describes the schematic in `hardware/KiCad/openMPPT.kicad_sch`. Nothing here is measured: no v1.4 board has been built. Where documents and schematic disagree, the schematic wins.

Source tags: *[NL]* netlist exported from the schematic with `kicad-cli`; *[STD]* `STANDARDS.md`; *[DEC]* design decision of December 2026, made with the owner (working notes: git history, commit 869f79f); *[SIM]* LTspice simulation of this board, @simulation and `sim/README.md`; *[FW]* limits of the old STM32F072 firmware (`Core/Inc/system_config.h` at tag `v1.3-final`); *[DS]* manufacturer datasheet; *[calc]* computed here from the values shown; `docs/figures.py` repeats every calculation and draws the plots.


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
  [Interfaces], [USB-C (data, and 3.3 V supply for flashing), SWD/UART, LCD/CAN socket, I²C/GPIO, fan, NTC], [NL],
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

  blk(0pt, 104pt, 58pt)[U502 LM5163\ 12.1 V]
  blk(68pt, 104pt, 58pt)[U501 SY8120B\ 3.32 V]
  blk(68pt, 148pt, 58pt)[D503 from\ USB VBUS]
  vl(97pt, 134pt, 14pt)
  hl(126pt, 163pt, 10pt)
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

Gate supply (12 V) and logic supply (3.32 V) both come from the input port. USB can feed the logic supply alone, not the gate supply. V_IN is sensed after F401, V_OUT at `OUT_CAP`, before R216 [NL].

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
  [Gate driver], [UCC27282], [120 V, bootstrap diode inside, and input interlock (a leg cannot short even with a firmware bug), which the UCC27211A lacks. The 8-pin package has no enable pin; it costs less than half of the 10-pin one that has it.],
  [Current sensing], [Shunts in the inductor and the output], [The inductor current allows a cycle-by-cycle trip in both directions; the output current covers the battery and backflow.],
  [Frequency], [200 kHz, 15 µH], [A cheaper inductor with less resistance than 22 µH at 125 kHz. The price is about 2.5 W more loss in the switching leg at 80 V to 48 V and 20 A [SIM].],
  [Reverse polarity], [Fuse plus TVS on each port], [No loss in normal operation and power can still flow both ways. A series MOSFET costs 0.6 to 2.6 W. The bridge itself cannot protect: a reversed source conducts through its body diodes.],
)

= Power stage

== MOSFETs

Q201 to Q204 are BSC040N10NS5 (LCSC C534334) [NL]: 100 V, R#sub[DS(on)] 4.0 mΩ maximum at 10 V, Q#sub[G] 58 nC typical and 72 nC maximum, Q#sub[rr] 90 nC typical and 180 nC maximum at 100 A/µs, R#sub[thJC] 0.9 K/W maximum, 100 % avalanche tested [DS BSC040N10NS5]. The drain pad is one solder area with 28 vias of 0.3 mm, open on top and covered by solder mask on the bottom, and 23 to 27 more vias of 0.3 mm beside each FET; Q201 and Q203 have a drain copper area of about 8 × 6 mm on the bottom for the heatsink [NL]. Solder will run into the vias: they could hold about 3 mm³, the paste under one FET brings about 0.8 mm³ (0.12 mm stencil, half metal) [calc], so inspect the first joints. The covered bottom keeps the solder in and the surface flat, but trapped gas can increase the voids (Infineon board assembly recommendations, discrete packages without leads, rev. 7.0). The pads of U201, U202 (3 vias) and U502 (5 vias) keep their vias in strips covered by solder mask [NL].

=== Loss in the switching leg <loss>

The worst case is buck operation from 80 V to 48 V at 20 A. The duty cycle is $D = V_"out" slash V_"in" = 0.6$ and the ripple $Delta I = 6.4 thin "A"$ (@eq-ripple). The inductor current heats both FETs in turn:

$ P_"cond" = D I_"rms"^2 R_"DS(on)" + (1 - D) I_"rms"^2 R_"DS(on)", quad I_"rms"^2 = I_"L"^2 + (Delta I^2) / 12 = 403 thin "A"^2 $ <eq-cond>
$ P_"cond" = underbrace(0.97 thin "W", "Q201") + underbrace(0.65 thin "W", "Q202") $

The driver has to move the charge $Q_"sw" = 19 thin "nC"$ through the gate resistors while voltage and current overlap. $V_"pl" = 4.6 thin "V"$ is the gate voltage at which that happens:

$ t_"on" = Q_"sw" (R_"source" + R_"g" + R_"g,int") / (V_"drv" - V_"pl") = 19 thin "nC" times ((1.3 + 10 + 1.3) thin Omega) / ((12 - 4.6) thin "V") = 32.4 thin "ns" $ <eq-ton>
$ t_"off" = Q_"sw" (R_"sink" + R_"g,int") / (V_"pl" - V_"F") = 19 thin "nC" times ((0.85 + 1.3) thin Omega) / ((4.6 - 0.4) thin "V") = 9.7 thin "ns" $ <eq-toff>
$ P_"sw" = 1/2 V_"in" f_"sw" [ (I_"L" - (Delta I)/2) t_"on" + (I_"L" + (Delta I)/2) t_"off" ] = 4.35 thin "W" + 1.81 thin "W" $ <eq-sw>

Turning Q201 on also charges the output capacitance and clears the charge stored in the body diode of Q202. During the dead time that diode carries the current:

$ P_"oss" + P_"rr" = V_"in" f_"sw" (Q_"oss" + Q_"rr") = 80 thin "V" times 200 thin "kHz" times (75 + 90) thin "nC" = 1.20 thin "W" + 1.44 thin "W" $ <eq-charge>
$ P_"dt" = 2 V_"SD" I_"L" t_"dt" f_"sw" = 2 times 0.86 thin "V" times 20 thin "A" times 80 thin "ns" times 200 thin "kHz" = 0.55 thin "W" $ <eq-dt>

The sum is *11.0 W* in leg A with typical datasheet charges, 9.8 W of it in Q201 [calc]. The simulation gives *8.1 W*: 5.5 W in Q201 and 2.6 W in Q202. The formulas count the full voltage and the full current for the whole edge, which is too much for Q201. They also put all recovery loss into Q201, while the simulation shows part of it, and the ringing, in Q202 (@switching). The older value of 3.97 W was wrong, see @simulation. The gate drive adds $2 Q_"G" V_"drv" f_"sw" = 0.28 thin "W"$ per leg, mostly in the driver and the gate resistors.

=== Cooling

The thermal model of the board [calc] gives the temperature of a drain pad per watt. The figures without a heatsink are from the layout before the extra vias; other heat sources are left out. The table was calculated with 63 vias of 0.2 mm in the pad. The 28 vias of 0.3 mm used since 2026-12-22 add about 0.6 K/W, so 3 K at 5.5 W (estimate from the copper and solder in the holes).

#table(
  columns: (2.6fr, 1fr, 1fr, 1fr),
  table.header[Drain pad of Q201][per watt][at 5.5 W (simulated)][at 9.8 W (@loss)],
  [Bare board, still air (10 W/m²K per side), above ambient], [50 K/W], [275 K], [490 K],
  [Bare board, moderate airflow (30 W/m²K), above ambient], [36 K/W], [200 K], [350 K],
  [Heatsink on the bottom, 1 mm pad of 3 W/mK, above the heatsink], [11 K/W], [61 K], [108 K],
  [The same with a 0.5 mm pad], [9 K/W], [50 K], [88 K],
)

*20 A at 80 V input is not possible without a heatsink and airflow.* Q201 is the hottest part, about 61 K above the heatsink with a 1 mm pad and 50 K with a 0.5 mm pad. Q202 has not been modelled thermally; if its path to the heatsink is as good as that of Q201, its 2.6 W put it about 29 K above. In boost mode Q204 takes the place of Q201 with 5.2 W. *Whether 20 A at 80 V can be held is still open;* expect to need a lower current limit at high input voltage until the temperatures are measured. Q203 as the standing FET sits about 17 K above the heatsink. The solder mask under the FET pads costs 1.5 K at 2.5 W.

*The heatsink must be electrically insulated:* the copper under the four FETs carries `VIN`, `VS_A`, `OUT_CAP` and `VS_B`, up to 80 V. Solder mask does not count as insulation. Check the surface for solder bumps before mounting. The bottom also carries `VIN` and `OUT_CAP` beside the FETs (towards the capacitors), under both capacitor blocks and along the board edge beside C204 to C256: keep a metal case or rail away from there. 

*Use one heatsink per leg, not one across both.* The snubber pads lie around the two FET areas on the bottom: beside Q201 and Q203 towards the inductor, and below Q202 and Q204. The leads of L201 come through between the legs. Seen from the bottom, a heatsink may cover each FET pair up to 0.5 mm before those pads.

Leg A: Q201 (high, drain VIN), Q202 (low), node `VS_A`. Leg B: Q203 (high, drain `OUT_CAP`), Q204 (low), node `VS_B` [NL].

== Inductor and switching frequency

L201 is an HCZH-3218-150-M (C53699952): 15 µH ±20 %, DCR 2.2 mΩ typical and 2.55 mΩ maximum, I#sub[sat] 30 A typical (inductance down 30 %), 40 A typical for a 40 K rise, THT, about 33.5 × 23 mm [DS HCZH]. It has exposed flat-wire windings; keep its stray field away from the sense pairs [DEC].

The switching frequency is 200 kHz [DEC]. It is set by firmware, not by hardware. The peak-to-peak ripple follows from the voltage across the inductor and the time it is applied:

$ Delta I_"buck" = (V_"out" (1 - V_"out" / V_"in")) / (L f_"sw"), quad quad Delta I_"boost" = (V_"in" (1 - V_"in" / V_"out")) / (L f_"sw") $ <eq-ripple>

For 80 V to 48 V this is

$ Delta I = (48 thin "V" times (1 - 48 slash 80)) / (15 thin µ"H" times 200 thin "kHz") = 6.4 thin "A", quad hat(I) = I_"L" + (Delta I) / 2 = 20 + 3.2 = 23.2 thin "A". $

The ripple is largest when the lower voltage is half of the higher one, $V_"max" slash (4 L f_"sw") = 6.7 thin "A"$ at 80 V.

#plot("ripple", [Inductor ripple over the input voltage for four output voltages, @eq-ripple with constant 15 µH [calc].])

The inductance falls with current. The datasheet gives one point, −30 % at 30 A. The simulation uses a smooth curve through it:

$ L(I) = L_0 / (cosh^2 (I slash I_0)), quad L_0 = 15 thin µ"H", quad I_0 = 50 thin "A" $ <eq-sat>

This leaves 12.8 µH at 20 A and 11.4 µH at the 27 A trip level, so the real ripple is larger than @eq-ripple says: 7.8 A instead of 6.4 A in the simulation at 80 V to 48 V. The shape between the two datasheet points is an assumption.

#plot("saturation", [Assumed inductance over current, @eq-sat, with the two datasheet points.])

Copper loss at 20 A is at most $I_"rms"^2 R_"DC" = 403 thin "A"^2 times 2.55 thin "mΩ" = 1.0 thin "W"$ [calc]. Core loss at 200 kHz and I#sub[sat] when hot are not specified in the datasheet, and no calculation here contains them. In boost mode the inductor carries the input current, so a 20 A input limit applies to it directly.

== Capacitors

#table(
  columns: (1.9fr, 1.1fr, 1.1fr, 2fr),
  table.header[Type (per side)][Input (`VIN`)][Output (`OUT_CAP`)][Rating],
  [4 × 330 µF 100 V electrolytic, Ymin LKML2502A331MF (C443153)], [C202, 203, 207, 210], [C204, 205, 208, 211], [47 mΩ, 2.14 A at 100 kHz [DEC]],
  [4 × 100 µF 100 V polymer, 217EC0028 (C42371899)], [C240, 246, 247, 254], [C242, 250, 251, 256], [≤ 35 mΩ, 2.5 A at 100 kHz [DEC]],
  [4 × 4.7 µF 100 V X7S 1210, HMK325C7475KN-TE (C697607)], [C241, 248, 249, 255], [C243, 252, 253, 257], [place at the hot loops [STD]],
  [10 × 100 nF 100 V 0805 (C28233)], [C212, 215, 216, 220, 221, 224, 226, 227, 230, 231], [C213, 217, 218, 222, 223, 225, 228, 229, 232, 233], [part number CL21B104KCF [DS]],
)

=== Ripple current

The side of the converter that is switched sees a pulsed current. Its RMS value lands in the capacitors (buck: input, boost: output):

$ I_"C,rms" = sqrt(D [(1 - D) I_"L"^2 + (Delta I^2) / 12]) $ <eq-caprms>

Buck 80 V to 48 V at 20 A ($D = 0.6$): $sqrt(0.6 times [0.4 times 400 + 3.4]) = 9.9 thin "A"$. Boost to twice the input voltage with 20 A in the inductor ($D = 0.5$): 10.0 A from 24 V, 10.1 A from 40 V [calc].

The three groups share this current by their impedance. For $n$ equal parts in parallel

$ Z(f) = 1/n (R_"ESR" + "j" 2 pi f L_"ESL" + 1 / ("j" 2 pi f C)) $ <eq-z>

At 200 kHz this is 12.4 mΩ for the electrolytics, 8.8 mΩ for the polymers, 150 mΩ for the ceramics and 5.2 mΩ for the whole bank. The ceramics hardly help at 200 kHz; they carry the fast edges.

#plot("bank_impedance", [Impedance of one capacitor bank, @eq-z. ESL (15 nH, 8 nH) and the ceramic capacitance under bias (5.3 µF) are assumed.])

Simulated RMS current per part [SIM, `v14_bulk_surge.cir`: ideal current sources, 200 kHz, 15 µH]:

#table(
  columns: (2fr, 1.2fr, 1.2fr, 1.2fr),
  table.header[Bank][per electrolytic][per polymer][ceramics together],
  [Buck 80 → 48 V, 20 A, input; ESR 35 mΩ / 15 mΩ], [1.06 / 0.75 A], [1.60 / 2.04 A], [4.3 / 5.3 A],
  [Boost 24 → 48 V, 10 A, output; ESR 35 mΩ / 15 mΩ], [1.07 / 0.75 A], [1.61 / 2.06 A], [4.2 / 5.3 A],
  [Rating at 100 kHz], [2.14 A], [2.5 A], [not specified],
)

35 mΩ is the datasheet maximum of the polymer, 15 mΩ an assumed low value. All parts stay inside their rating. The switched model of @simulation agrees within 0.25 A for the electrolytics and the polymers.

The *ceramics* have no soft termination: a crack from bending can short the port behind its 30 A fuse. Do not bend the board.

They are also weaker than their label. 4 × 4.7 µF are assumed to keep about 1.2 µF each at 48 to 80 V and 10 × 100 nF about 50 nF each, together 5.3 µF. The datasheets have no curve for this voltage. With 12 µF the results change by less than 0.3 A.

=== Stored energy and connection spark

Electrolytic plus polymer capacitance is nominally 1.72 mF per side. At 80 V one bank holds

$ E = 1/2 C V^2 = 1/2 times 1.72 thin "mF" times (80 thin "V")^2 = 5.5 thin "J". $

There is no precharge or inrush limiting. A 48 V battery connected to the empty bank through 1 µH of cable and 15 mΩ (10 mΩ of cable and contacts, 5 mΩ ESR, both assumed) forms a damped resonant circuit with $sqrt(L slash C) = 24 thin "mΩ"$. The peak is about *1300 A* for a fraction of a millisecond [calc], through the fuse and the XT60 contacts. Expect a spark; use a precharge resistor or an anti-spark plug.

== Gate drive and bootstrap

One UCC27282DRMR (C6902719) per leg, U201 and U202 [NL]: integrated bootstrap diode, input interlock (both inputs high turns both outputs off), 3 A peak class outputs, 16 ns typical propagation delay. VDD is 5.5 to 16 V recommended (UVLO 5.0 V rising); the high-side UVLO is 3.3 V falling, 4.1 V at most. Absolute maximum: HS 100 V DC, HB 120 V [DS UCC27282]. The 8-pin VSON package (4 × 4 mm) has no enable pin. It replaced the 10-pin version on 2026-12-23 because it costs less than half as much at JLCPCB. TI gives no thermal data for it, so measure the temperature of both drivers on the first board.

- VDD: +12 V, 22 µF per driver (C209, C235). Bootstrap: 1 µF 50 V (C219, C237) between HB and HS [NL].
- Gate path per FET: 10 Ω series (R207, R208, R217, R219) with an SS210 across it for turn-off (D201 to D204), and 100 kΩ gate to source (R210, R211, R218, R220) [NL]. The simulation already uses the B5819W SL that pull request 53 puts there instead.
- *No common enable line.* 10 kΩ pull-downs on all four PWM lines (R204, R205, R214, R215) keep the FETs off while the MCU is in reset [NL]. After that only the PWM outputs of the MCU switch the drivers off, so every shutdown must act on all four, on two independent ways (@firmware).
- *Flashing over USB with a supply connected:* the ROM bootloader uses three of the PWM pins as I²C lines with a weak pull-up; the 10 kΩ pull-downs hold them at 0.6 V, 0.9 V with the strongest pull-up (25 kΩ), below the turn-on threshold of the driver (1.9 V minimum, 2.1 V typical). An input that is already high may stay high down to 0.9 V, so firmware that jumps into the bootloader must first drive all four PWM pins low; entering it by reset is safe. PA9 (`PWM_AL`) becomes a UART output and can go high (AN2606 Rev 71, table 118). Then only Q202 is on. It connects `VS_A` to ground while Q201 is off and the body diode of Q203 blocks the output, so no current flows [calc]. Flashing without a supply avoids the case.
- Gate charge power is $Q_"G" V_"drv" f_"sw" = 58 thin "nC" times 12 thin "V" times 200 thin "kHz" = 0.14 thin "W"$ per switching FET [calc].

A leg whose high side stays on cannot recharge its bootstrap capacitor, so firmware must pulse the low side periodically. Between two refreshes the capacitor supplies the driver (0.4 mA maximum) and the 100 kΩ gate resistor. With one refresh every 16 periods the voltage falls by

$ Delta V_"BS" = ((I_"HB" + V_"drv" slash R_"GS") times 16 slash f_"sw") / C_"BS" = ((0.4 + 0.12) thin "mA" times 80 thin µ"s") / (1 thin µ"F") = 42 thin "mV" $ <eq-boot>

and by $Q_"G" slash C_"BS" = 58 thin "mV"$ at each turn-on. Both are negligible against the undervoltage threshold of at most 4.1 V: the driver simply does not need a refresh in every period.

#plot("bootstrap", [Simulated bootstrap voltage of the leg that stands still, two refresh cycles. In buck mode it settles lower because the 200 ns pulse is short [SIM].])

One refresh costs about 17 µJ in buck mode and 7 to 9 µJ in boost mode [SIM]. Once in 16 periods that is 0.21 W and 0.10 W; in every period it would be 3.3 W and 1.6 W. A refresh pulse at the end of the period, where the inductor current is lowest, costs a quarter less than one in the middle of the on-time. Its width hardly matters (600 ns or 180 ns). The planned dead time is 80 ns [DEC]; 333 ns costs a third more per refresh.

*Every refresh needs a real low-side pulse.* With forward current in boost mode, switching Q201 off is enough, because the body diode of Q202 pulls `VS_A` to ground. With reverse current the body diode of Q201 conducts instead, `VS_A` stays at V_IN and nothing is charged. Simulated with 48 V pushing current back into 24 V, starting from 8 V on the bootstrap capacitor: without a low-side pulse it falls by 0.06 V per refresh, with 120 ns it rises by 0.06 to 0.09 V [SIM]. From full charge the driver would reach its undervoltage limit after about 8 ms [calc], and Q201 would then carry the whole current in its body diode. The pulse costs at most 1 µJ more, 0.01 W [SIM].

*Rarer and longer is better.* Every refresh costs about the same, however long it is, so the firmware uses 400 ns once in 64 periods instead of 200 ns once in 16 [DEC, 2026-12-24]. In buck mode the loss falls from 0.20 W to 0.05 W. With the highest supply current of the driver (0.4 mA) the capacitor settles between 9.6 and 10.2 V, starting from below and from above [SIM]. The formulas and the plot above show the older 16 periods. Close to V_IN = V_OUT both legs switch in every period and no refresh is needed.

*Gate resistor:* 10 Ω for turn-on since 2026-12-22 (C22859, JLCPCB Basic), 2.2 Ω before. The reason is in @switching.

== Port protection: fuses and TVS

Each port has an ATO blade fuse in an XF-509P holder (F401, F402; C41371872) in the positive lead, followed by a 5.0SMDJ78A unidirectional TVS (D401, D402; C55967758), cathode to positive [NL, DEC]. TVS: working voltage 78 V, breakdown 86.7 to 95.8 V, clamp 126 V at the rated 39.7 A pulse, forward surge 300 A, 6.5 W steady state [DS 5.0SMDJ85CA, which covers the whole series and the ordered part].

- *Fuse rating:* 30 A recommended for 20 A operation. The user buys the fuse [DEC].
- *Fuse voltage:* a standard 32 V DC ATO fuse serves systems up to 24 V only. For 36 V, 48 V and up to 80 V an 80 V DC fuse is needed (OptiFuse ANR80) [DEC]. Only a battery or supply can blow these fuses, so its voltage is what counts. The user instructions are in the main README. The ANR80 interrupts 1000 A at 80 V DC (OptiFuse datasheet); a large battery can exceed that and needs its own fuse.
- *Reversed battery:* the TVS conducts forward and the fuse blows. Whether the diode survives the fuse's clearing energy is not verified; it may fail short [DEC].
- *Reversed panel:* the fuse does not blow. The diode is far over its power rating (estimated 10 to 15 W) and is expected to fail, usually short; this is not guaranteed [DEC].
- *Surge:* a surge of 1 kV and 2 kV after IEC 61000-4-5 lifts an 80 V port to 85.6 V and 91.2 V. The capacitor bank absorbs it, the TVS hardly conducts. A 41 A pulse of 10/1000 µs is different: the TVS takes 8.8 A and the port peaks at *102.7 V*, above the 100 V parts, for 1.7 ms [SIM, worst-case clamp at 25 °C].

#plot("surge", [Simulated port voltage during a surge, starting from 80 V, 4 polymers per side [SIM].])

== Voltage margin <margin>

The 80 V operating limit leaves little room below the 100 V parts:

#table(
  columns: (2.2fr, 1.2fr, 2.4fr),
  table.header[Part on the bus][Absolute maximum][Remark],
  [BSC040N10NS5 V#sub[DS]], [100 V breakdown], [Avalanche rated [DS]],
  [UCC27282 HS], [100 V], [HS follows the switch node [DS]],
  [LM5163 VIN, EN, SW], [100 V], [VIN is directly on the bus [DS, NL]],
  [INA241A4 inputs], [120 V (110 V operating)], [[DS]; the TVS clamp figure is 126 V],
  [TVS D401/D402 working voltage], [78 V stand-off, 86.7 V min. breakdown [DS]], [Below the 80 V operating limit; see below],
  [R503 (0603)], [75 V element rating [DEC]], [70 V at 80 V in; about 88 V at a 100 V bus [calc]],
)

The TVS working voltage is 2 V below the 80 V limit, so leakage at 80 V is not specified. Breakdown falls with temperature (typically 0.1 %/K [DS]): the 86.7 V minimum reaches 80 V only near −52 °C [calc]. The 5.0SMDJ75A chosen first would have reached it near −15 °C, when panel voltage is high. In exchange, the bus rises about 3 V higher under a full 10/1000 µs pulse [SIM, 2026-12-22]. The TVS is for surges only; keeping 80 V was decided on that basis [DEC].

*Overshoot:* in all four simulated operating points one FET reaches its breakdown voltage, about 108 V in the model, at every turn-on of the control FET (@switching). In buck mode it is Q202, so the switch node itself goes to 108 V while the HS pin of the driver is rated 100 V. In boost mode it is Q203. The driver also limits the slope of HS to 50 V/ns [DS UCC27282]; the simulation gives 41 V/ns with 10 Ω and 61 V/ns with the worst diode. The size of the overshoot depends on the body diode and the stray inductance, which only a double-pulse test can show.

*No voltage limit is proven safe.* Without a snubber the model reaches 108 V even at 40 V in, 24 V out and 20 A. Limiting the first board to 60 V lowers the loss and the energy in the ringing, not the peak; the first measurement therefore starts at 24 V and 3 A (@spike). The pads for four RC snubbers, one across each FET, are on the board but not fitted [NL]; what they can do is in @snubber.

*The board keeps 10 Ω and the spike is measured* [DEC, 2026-12-24]. If it is too high, the four gate resistors are changed to 47 Ω (@spike).

= Sensing

== Current

R209 (between `VS_A` and L201) and R216 (between `OUT_CAP` and `VOUT`) are 0.5 mΩ RLM25FEGMR50M shunts (C710260), Kelvin-tapped through net ties NT201 to NT204. U203 and U204 are INA241A4IDDFR: gain 100 V/V, common mode −5 to 110 V, 1.1 MHz bandwidth, input offset ±10 µV maximum, supplied from 3V3 with REF1 = 3V3 and REF2 = GND, so zero current reads mid-supply [NL, DS INA241A]. Each output drives its ADC pin through 100 Ω and 1 nF (R221/C244, R222/C245), a 1.6 MHz pole [calc].

The pin voltages are

$ V_"IL" = V_"ref" / 2 - G R_"sh" I_"L", quad V_"IOUT" = V_"ref" / 2 - G R_"sh" I_"out", quad G R_"sh" = 100 times 0.5 thin "mΩ" = 50 thin "mV/A" $ <eq-sense>

VREF+ is the filtered 3.32 V rail (@aux), 12-bit ADC [NL, calc]:

#table(
  columns: (2fr, 3fr),
  table.header[Quantity][Value [calc]],
  [Zero current], [3.32 V / 2 = 1.66 V (code 2048)],
  [Resolution], [3.32 V / 4096 / 50 mV/A = 16.2 mA per LSB],
  [Guaranteed output swing], [20 mV to V#sub[S] − 0.2 V = 3.12 V [DS]],
  [`I_L_SENSE` range (inverted)], [+32.8 A forward, −29.2 A reverse],
  [`I_OUT_SENSE` range (inverted)], [+32.8 A forward, −29.2 A reverse],
  [Shunt loss at 20 A], [0.2 W each],
  [Offset error], [10 µV / 0.5 mΩ = 20 mA maximum at 25 °C],
)

#note[Both current readings are inverted.][U203 IN+ is on the inductor side of R209 and IN− on `VS_A`, U204 IN+ is on the `VOUT` side of R216 and IN− on `OUT_CAP` [NL]: forward current gives a voltage *below* 1.66 V (@eq-sense). This was done for the layout, so that the amplifier inputs face their shunt [STD]. Firmware must negate both, and the two inductor current trips are therefore reversed: forward overcurrent is now the low threshold (COMP1, about 0.31 V at +27 A), reverse overcurrent the high one (COMP6, about 3.01 V at −27 A, only 0.11 V below the guaranteed swing).]

There is no input current sensor. Input current must be derived from I_L and duty; MPPT uses V_OUT × I_OUT [DEC]. The inductor shunt sits on the switching node, so its amplifier sees 0 to 80 V edges; the simulation uses an ideal amplifier and cannot predict the resulting disturbance [SIM]. Amplifier and filter together delay the signal by about 0.25 µs, which rounds its corners (@fig-buck).

== Voltage

Both dividers are 200 kΩ (0805) over 4.7 kΩ (0603) with 10 nF at the ADC pin: V_IN R202/R203/C201 to PB13, V_OUT R212/R213/C236 to PA7 [NL].

#table(
  columns: (2fr, 3fr),
  table.header[Quantity][Value [calc]],
  [Ratio], [4.7 / 204.7 = 0.02296],
  [ADC full scale], [3.32 V / 0.02296 = 144.6 V],
  [Resolution], [144.6 V / 4096 = 35.3 mV per LSB],
  [Pin voltage at 80 V], [1.84 V],
  [Overvoltage trip, 82 V at a limit of 80 V, never above 86 V [DEC]], [1.88 V and 1.97 V at the pin],
  [Filter], [R = 200k ∥ 4.7k = 4.59 kΩ, τ = 46 µs, corner 3.5 kHz],
  [Divider loss at 80 V], [31 mW],
)

The pin voltage is $V_"pin" = V dot 4.7 slash 204.7$. The 46 µs filter also delays the overvoltage comparators, so the voltage trip is far slower than the current trip. If the load disappears at 20 A, the bank charges at

$ (dif V) / (dif t) = I / C = (20 thin "A") / (1.72 thin "mF") = 11.6 thin "V/ms" arrow.r.double Delta V = 11.6 thin "V/ms" times 46 thin µ"s" = 0.5 thin "V" $ <eq-dump>

during the delay, which is acceptable. Fast edges and short surges will not be caught by it.

ADC and DAC accuracy follow VREF+, which is the buck rail (±2 % reference plus divider tolerance) behind ferrite FB301. Calibrate, or correct against VREFINT.

== Temperature

- *FET NTC:* one per leg, because the legs are about 41 mm apart and which FET is hottest depends on the mode: TH201 beside Q202 on PB1 (`NTC_FET`), TH202 beside Q204 on PC4 (`NTC_FET_B`), each about 5 mm from the centre of its FET. Each is an NCP18XH103F03RB (10 kΩ) to GND with 10 kΩ to +3V3A (R206, R227) and 100 nF [NL, STD]. The firmware must read both and act on the hotter one. With $B = 3380 thin "K"$ (25/50 °C, distributor data for this part) the voltage at the pin is

$ R(T) = 10 thin "kΩ" times e^(B (1/T - 1/(298 thin "K"))), quad V_"NTC" = V_"ref" R(T) / (R(T) + 10 thin "kΩ") $ <eq-ntc>

  #plot("ntc", [Voltage of the FET temperature sensors, @eq-ntc [calc]. Hot means low; an open sensor reads cold.], width: 80%, placement: none)
- *External NTC:* TH401 header between +3V3 and PC0, with R415 100 kΩ to GND and 100 nF [NL]. The sensor value is not specified; with a 10 kΩ NTC the reading at 25 °C is 3.02 V [calc], poorly centred. A 100 kΩ NTC would match R415.

= Supplies <aux>

== 12 V: LM5163 (U502)

LM5163DDAR (C2873264), synchronous constant-on-time buck, 100 V input, 0.5 A, fed directly from `VIN`; input capacitors C501, C502 (4.7 µF 100 V) and C504 (100 nF) [NL]. Inductor L502 150 µH (LanTu SDRH104R-151MT, drum core in a closed ferrite ring: 506 mΩ max, I#sub[sat] 1.40 A at −30 %, 1.15 A for a 40 K rise, −40 to 125 °C [DS]), output C510, C511 (2 × 22 µF 25 V), TVS D501 (H12VH22U, 12 V working) [NL].

#table(
  columns: (1.3fr, 2.9fr),
  table.header[Quantity][Value [calc from NL values, formulas DS LM5163]],
  [Output], [1.2 V × (1 + R507 300k / R508 33k) = 12.11 V; about half of the FB ripple adds to it, so up to 12.35 V at 80 V in],
  [Frequency (R505 = 100 kΩ)], [V#sub[OUT] × 2500 / R#sub[ON] (kΩ) = 303 kHz; t#sub[on] = 40 µs·V / V#sub[IN]],
  [Enable (R503 330k, R504 47k)], [on 1.5 V × 377/47 = 12.0 V, off 1.4 V × 377/47 = 11.2 V; EN = 10.0 V at 80 V in],
  [Inductor ripple at 80 V], [12.11 × (1 − 12.11/80) / (150 µH × 303 kHz) = 0.23 A p-p; 0.13 A at 24 V],
  [Current limit], [0.75 A typical peak, 0.63 A minimum [DS]. Guaranteed output at 80 V with L502 at −20 %: 0.63 − 0.28/2 = *0.49 A* [calc]],
)

*Why this inductor* [DEC, 2026-12-24]. The LM5163 switches off at 0.87 A at most, so 1.40 A leaves 60 %. At 0.5 A it loses $0.5^2 times 0.506 = 0.13 thin "W"$, 0.05 W more than the part before [calc]. That one was 12.5 × 12.5 mm with 2.3 A, a package chosen for the supply chip of v1.3 with its 4 A limit; this one is 10.3 × 10.5 mm. The LCD lines run under L502. An 8 × 8 mm type (Sunlord SWPA8040S) was rejected because it is shielded with magnetic resin only and leaks more field than a closed ring.

*Load budget.* The gate drive takes about 64 mA (four FETs with 80 nC at 12 V, extrapolated from the 72 nC maximum at 10 V, at 200 kHz), the drivers themselves 8 mA at most, and the 3.3 V supply about 100 mA at 0.3 A output, 85 % efficiency assumed [calc]. About 0.3 A of the guaranteed 0.49 A remains. *Limit the fan on J405 to 0.2 A including its starting current.* In current limit +12 V sags, and the drivers keep switching down to 4.2 to 4.9 V, with FETs that are no longer fully on. The LM5163 replaced the 1 A LM5164 on 2026-12-23: same pins and package, lower price. If a stronger fan is needed, the LM5164 with 47 µH and 470 kΩ for R506 fits the same pads.

At start-up C209, C235, C510 and C511 (88 µF nominal together) are charged within the soft-start time of 3 ms typical, 1.75 ms minimum [DS]. That takes 0.36 A, or 0.6 A in the fastest case [calc], so the current limit may stretch the start.

*Type-3 ripple network.* The ceramic output has too little ESR ripple for the on-time comparator, so a ramp is synthesised from the switch node: R506 (R#sub[A] = 220 kΩ) from `AUX_SW` to a node tied to +12 V by C512 (C#sub[A] = 3.3 nF), coupled into FB by C513 (C#sub[B] = 100 pF) [NL].

- C#sub[A] ≥ 10 / (f#sub[SW] × (R507 ∥ R508)) = 10 / (303 kHz × 29.7 kΩ) = 1.11 nF: met [calc].
- FB ripple, @eq-fb: *10.6 mV at 15 V*, 38 mV at 40 V, 47 mV at 80 V [calc]. TI recommends 20 mV typical and at least 12 mV at minimum input [DS]; 12 mV is reached from about 15.5 V input. Check for jitter below that.
- C#sub[B] settling time 3 × R507 × C513 = 90 µs [calc].

$ Delta V_"FB" = ((V_"in" - V_"out") t_"on") / (R_"A" C_"A"), quad t_"on" = (40 thin µ"s" dot "V") / V_"in" $ <eq-fb>

#plot("fb_ripple", [Ripple at the feedback pin of the 12 V supply over the input voltage, @eq-fb [calc].], width: 80%)

C508, between BST and SW (U502 pins 7 and 8) [NL], is 2.2 nF 50 V X7R (C1604). The datasheet gives 1.5 to 2.5 nF as absolute maximum [DS LM5163].

== 3.3 V: SY8120B (U501)

SY8120B1ABC (C88474), 2 A, 500 kHz, input 4.5 to 18 V, fed from `3V3_IN` with EN tied to it [NL, DS SY8120B1]. `3V3_IN` gets the higher of +12 V (through D502) and USB VBUS (through D503). Output = 0.6 V × (1 + 68 kΩ / 15 kΩ) = 3.32 V [calc]; feedforward C503 47 pF, bootstrap C505 100 nF, inductor L501 4.7 µH (FXL0530-4R7-M, C177246), output C507 + C509 (2 × 22 µF 6.3 V), input C506 10 µF [NL].

+3V3A for VDDA and VREF+ is taken through ferrite FB301 (600 Ω at 100 MHz) with 1 µF + 10 nF at VDDA and 1 µF + 100 nF at VREF+ [NL].

*USB powers the 3.3 V parts only.* That is meant for flashing and reading data without a supply on the input. +12 V, the fan and the gate drivers then have no supply, so the power stage cannot run [NL].

D502 and D503 are B5819W SL (C8598, JLCPCB Basic, SOD-123, 40 V 1 A). They drop about 0.30 V at 0.1 A and 0.38 to 0.40 V at 0.5 A (typical curve) [DS]. The SS210 already used at the gates drops about 0.50 V at 0.1 A, which is too much here:

#table(
  columns: (1.2fr, 1.2fr, 2.6fr),
  table.header[USB port voltage][At U501, 0.1 to 0.2 A [calc]][Against the 4.5 V maximum start threshold of U501 [DS]],
  [5.0 V], [about 4.65 V], [starts],
  [4.75 V], [about 4.40 V], [start not guaranteed; measure on the first board],
)

R401/R402 are 510 Ω each instead of 10 kΩ. The leakage of D503 would otherwise lift VBUS above 1 V on a warm board without a USB cable, and a USB-C source may then refuse to switch on. The divider ratio is unchanged; it draws 5 mA from the port [calc].

If D503 fails short, up to 12 V reaches the VBUS pin of the connected computer. A P-FET instead of the diode was rejected: when +12 V collapses quickly it could push the charge of C506 back into the port.

= MCU pin map and connectors

== STM32G474RBT3 (U301)

#table(
  columns: (0.9fr, 1.3fr, 2.8fr),
  table.header[Pin (number)][Net][Function],
  [PA8 (42), PA9 (43)], [PWM_AH, PWM_AL], [HRTIM CHA1/CHA2, leg A],
  [PC8 (40), PC9 (41)], [PWM_BH, PWM_BL], [HRTIM CHE1/CHE2, leg B],
  [PA1 (13), PB11 (33)], [I_L_SENSE], [ADC12_IN2; COMP1 and COMP6 (inverted signal)],
  [PA0 (12)], [I_OUT_SENSE], [ADC12_IN1 (inverted signal)],
  [PA7 (21)], [V_OUT_SENSE], [ADC2_IN4, COMP2],
  [PB13 (35)], [V_IN_SENSE], [ADC3_IN5, COMP5],
  [PB1 (25), PC4 (22)], [NTC_FET, NTC_FET_B], [ADC1_IN12 or ADC3_IN1, ADC2_IN5],
  [PC0 (8)], [NTC_TEMP], [ADC12_IN6],
  [PA11 (45), PA12 (46)], [USB_DM, USB_DP], [USB CDC and DFU; HSI48 with CRS, independent of the crystal],
  [PC13 (2)], [VBUS_SENSE], [510 Ω / 510 Ω from VBUS],
  [PA13 (49), PA14 (50), PB3 (56)], [SWDIO, SWCLK, SWO], [J404 through 100 Ω],
  [PG10 (7)], [NRST], [J404, SW401, 10k up, 1 µF],
  [PB8 (61)], [BOOT0], [SW402 to 3V3, R403 10k down],
  [PA2 (14), PA3 (17)], [UART_TX, UART_RX], [USART2, J404],
  [PC10 (52), PB5 (58)], [LCD_CLK, LCD_DIN_CAN_RX], [SPI3 SCK/MOSI; PC10 = USART3 TX (ESP32), PB5 = FDCAN2 RX],
  [PB6 (59)], [LCD_CE_CAN_TX], [GPIO or FDCAN2 TX],
  [PC11 (53), PD2 (55), PB7 (60)], [LCD_RST, LCD_DC, LCD_BL], [GPIO, GPIO, TIM4_CH2; PC11 = USART3 RX (ESP32)],
  [PA15 (51), PB9 (62)], [I2C_SCL, I2C_SDA], [I2C1],
  [PB4 (57), PC3 (11), PC7 (39), PC2 (10), PC1 (9), PB15 (37)], [GPIO1 to GPIO3, GPIO4_AIN to GPIO6_AIN], [J407; PC3, PC2, PC1 and PB15 are ADC capable, PB4 has a pull-up at reset (NJTRST). 3.3 V signals only],
  [PC6 (38)], [FAN_PWM], [TIM3_CH1],
  [PC12 (54)], [LED_STATUS], [D302 through 510 Ω; D301 is a 3V3 power LED],
)

== Connectors

#table(
  columns: (1.1fr, 1.3fr, 3fr),
  table.header[Ref][Type][Pins [NL]],
  [J402 (in), J403 (out)], [XT60PW-M], [2 = + (to fuse); 1, 3, 4 = GND],
  [J401], [USB-C], [data, CC (5.1 kΩ), VBUS through D503 to U501; no ESD array on D+/D−],
  [J404], [JST B8B-XH-A, upright], [1 3V3, 2 SWDIO, 3 SWCLK, 4 NRST, 5 SWO, 6 TX, 7 RX, 8 GND],
  [J405], [1×4 header], [1 GND, 2 +12 V (fan up to 0.2 A including starting current, @aux), 3 not connected, 4 fan PWM (3.3 V, no series resistor)],
  [J406], [1×8 socket, 2.54 mm], [1 RST, 2 CE, 3 DC, 4 DIN, 5 CLK, 6 3V3, 7 BL, 8 GND],
  [J407], [1×10 header], [1 GND, 2 3V3, 3 SCL, 4 SDA, 5 to 7 GPIO1 to 3, 8 to 10 GPIO4 to 6 (also analog inputs). Two rotary encoders with push buttons fit on GPIO1 to 6, and I²C stays free. No I²C pull-ups on the board.],
  [TH401], [1×2 header], [1 3V3, 2 NTC],
)

Input, output and USB share one ground. Mind ground offsets when connecting a PC to a powered system. Test points TP301 to TP317 (without TP313) cover the supplies, ground, PWM and the four sense signals [NL]. They have a 0.7 mm plated hole so that a probe tip centres itself or a wire can be soldered in. TP314 and TP315 are flat pads, because tracks run on the other side of the board; TP314 is on the bottom. A design rule keeps 0.5 mm between a test point and pads of other nets. TP309 (PWM_AH) has no label on the board for lack of room: it is the hole between R203 and TP310, left of U301.

=== LCD / CAN header J406

The signals run directly to the MCU; only the backlight has 100 Ω in series (R421), because some modules have no LED resistor of their own. R416 to R420 were removed on 2026-12-22, so do not plug or unplug the module while powered. The pin order was matched against the owner's photo of a red Nokia 5110 (PCD8544) module: 1 RST, 2 CE, 3 DC, 4 DIN, 5 CLK, 6 VCC 3V3, 7 BL, 8 GND (owner's information, matches [NL]). Backlight polarity differs between modules, so PB7 polarity is a firmware setting. For CAN, an external transceiver module uses pins 2 (TX), 4 (RX), 6 and 8 [DEC]; the board has no transceiver.

The connector is a 2.54 mm female socket (`PinSocket_1x08_P2.54mm`, C27438), so a module with male pins plugs in directly (decided 2026-12-22).

=== ESP32 on J406 <esp>

Wi-Fi, Bluetooth, Zigbee and Thread come from an external ESP32 board on J406, for example with an ESP32-C6 [DEC, 2026-12-24]. The G474 keeps the control loop and all trips, so the converter must keep working when the ESP32 hangs or is missing. An ESP32 instead of the G474 was rejected: none of the types checked (C5, C6, S3, S31) has comparators that can replace the four trips in @firmware, and their PWM steps are 6.25 ns instead of 184 ps.

The link is a plain UART (USART3, 3.3 V on both sides). It needs no transceiver, unlike CAN:

#table(
  columns: (0.8fr, 1.2fr, 2fr),
  table.header[J406 pin][G474][ESP32 board],
  [5 (CLK)], [PC10, USART3_TX], [RX],
  [1 (RST)], [PC11, USART3_RX], [TX],
  [6], [3V3], [3.3 V pin],
  [8], [GND], [GND],
)

- *LCD or ESP32*, not both: they share pins 1 and 5. Pins 1, 2, 4 and 5 also carry a full SPI (PC11 = SPI3_MISO) if the UART is too slow.
- *USB on the ESP32 board:* disconnect pin 6 first. Otherwise its regulator and U501 feed the same 3.3 V line.
- *Supply:* an ESP32-C6 draws up to 0.38 A at 3.3 V in transmit peaks [DS ESP32-C6-MINI-1, v1.5], about 0.12 A from +12 V [calc, 85 % efficiency assumed]. With the fan at 0.2 A that uses up the margin of U502 (@aux). The 3.3 V tracks are 0.3 to 0.5 mm wide, so put about 100 µF at the ESP32.

The pin functions come from KiCad's symbol of the G474, the connections from the netlist. Nothing of this is tested.

= Protection limits

#table(
  columns: (1.5fr, 1.6fr, 2.3fr),
  table.header[Quantity][Limit][Mechanism and status],
  [V_IN, V_OUT], [80 V, or lower as set by the user], [Firmware],
  [V_IN minimum], [12.5 V], [Firmware; aux supply off below 11.2 V [calc]],
  [I_IN, I_OUT], [20 A], [Firmware; I_IN is derived from inductor current and duty],
  [Reverse current], [0 A in the solar modes, up to −20 A as set by the user in two-way mode], [Firmware],
  [Temperature, MCU], [85 °C, less current from 75 °C], [Firmware],
  [Temperature, FET NTCs], [100 °C, less current from 80 °C], [Firmware; a guess until measured [DEC]],
  [Overcurrent trip], [about ±27 A inductor current], [COMP + DAC into HRTIM fault [DEC]],
  [Overvoltage trip], [user's limit + 2 V, never above 86 V], [Same [DEC]; 46 µs input filter],
  [Shoot-through], [both inputs high: both FETs off], [Driver interlock (hardware)],
  [MCU in reset], [all FETs off], [Pull-downs on the four PWM lines (hardware)],
  [Port overcurrent], [30 A fuse], [Blade fuse],
  [Port surge, reversal], [TVS 78 V stand-off], [See @margin],
)

The firmware limits and the trips are those of the new firmware (`firmware/`). They are tested in the simulation only, not on a board.

The current trip must act before the inductor saturates or the FETs fail. At a short circuit with 80 V across the inductor the current rises at

$ (dif I) / (dif t) = V / L = (80 thin "V") / (15 thin µ"H") = 5.3 thin "A/µs" $ <eq-short>

so the 0.25 µs of the sense path let it overshoot the 27 A threshold by about 1.3 A. Comparator and HRTIM together add 16 ns (31 ns maximum, DS12288 Rev 6, table 60), the driver another 16 ns (30 ns maximum) [DS]. With the inductor already saturating (11.4 µH) the current peaks at about 29 A [calc], plus what it gains while the FETs turn off. The thresholds for the DACs are

$ V_"trip" = V_"ref"/2 minus.plus 50 thin "mV/A" times 27 thin "A" = 0.31 thin "V" "and" 3.01 thin "V" quad ("12-bit codes" 382 "and" 3713). $ <eq-trip>

The hardware pins for the comparator trips are wired, but nothing trips until firmware configures the comparators, DACs and HRTIM faults.

= Notes for the new firmware <firmware>

The firmware will be written from scratch. The old STM32F072 code is only a reference (tag `v1.3-final`). Decided so far [DEC], none of it tested:

#table(
  columns: (1.5fr, 1.5fr, 1.2fr, 1fr),
  table.header[Trip (stops all four FETs in hardware)][Pin, comparator][Threshold from][HRTIM fault],
  [Inductor current forward, about +27 A (signal *low*)], [PA1, COMP1], [DAC3_CH1], [FLT4],
  [Inductor current reverse, about −27 A (signal *high*)], [PB11, COMP6], [DAC4_CH2], [FLT3],
  [V_OUT, user's limit + 2 V, at most 86 V], [PA7, COMP2], [DAC3_CH2], [FLT1],
  [V_IN, user's limit + 2 V, at most 86 V], [PB13, COMP5], [DAC4_CH1], [FLT6],
)

The pins, comparators, thresholds and fault inputs in this table are checked against RM0440 Rev 9 (tables 84, 199 and 200). None of it is tested.

- *Fault behaviour:* with the fault filter off (`FLTxF` = 0) a trip works without the HRTIM clock. The outputs then stay off until software enables them again. Set the fault state of all four outputs to inactive (`FAULTx` = 10; the reset value 00 ignores faults), then lock the fault settings (`FLTxLCK`, `FLTLCK`).
- *False trips:* the current amplifier sits on the switching node, so its edges may trip COMP1 or COMP6. Measure this before adding a fault filter or blanking, because a filter delays the trip and blanking hides a real fault.
- *Comparator offset:* −20 to +3 mV (errata sheet ES0430 Rev 10, 2.9.1), worse than the datasheet says. 20 mV move a current trip by 0.4 A and a voltage trip by 0.9 V [calc].
- *Current polarity:* both current signals are inverted: negate them. The trip direction belongs in the *HRTIM fault polarity*: `FLT4P` = 0 (the comparator goes low at forward overcurrent) and `FLT1P`, `FLT3P`, `FLT6P` = 1. The polarity bit of the comparator (`POL`) and its blanking do not reach the HRTIM, which takes the signal before them (RM0440 Rev 9, figure 168 and `VALUE` in 24.6.1). With `POL` alone the forward trip would work backwards: a fault at normal current and none at overcurrent.
- *Fault source:* after reset the fault inputs listen to pins, active low (`FLTxSRC` = 00), and PB11 is then the input of FLT4. Select the comparators (`FLTxSRC` = 01), read it back and only then lock.
- *Other faults into HRTIM:* clock failure (CSS), supply dip (PVD), flash ECC error, SRAM parity error and CPU lockup can stop the PWM without the CPU (RM0440, table 85). All but the clock failure must first be connected in `SYSCFG_CFGR2`. The watchdog is not on that list: it cannot stop the HRTIM, it only resets the MCU.
- *Dead time:* about 80 ns, set separately for rising and falling edges. Check it with the double-pulse test.
- *Bootstrap refresh:* in buck and boost mode one leg stands still with its high side on. Refresh it once in 64 periods with a low-side pulse of 400 ns (including the 80 ns dead time), where the inductor current is lowest: 0.05 W instead of 3 W for a refresh in every period [SIM]. Boost: the same low-side pulse. Switching only the high side off is *not* enough, because with reverse current it charges nothing [SIM].
- *Sampling:* trigger the ADC from HRTIM in the middle of the on-time, so that one sample is the average inductor current.
- *Input current* is not measured; derive it from inductor current and duty.
- *Start-up:* set the duty to match the two port voltages before closing the loop, or current flows backwards at once.
- *Settings in flash:* the G474 writes 64 bits at a time. Switch the PWM off before a write.
- *USB supply only:* the MCU can run from USB while +12 V is missing. Keep all HRTIM outputs off until V_IN is above 12.5 V.
- *Switching off:* the drivers have no enable pin. Every fault and every stop must switch all four PWM outputs off, and their idle and fault state must be low. Do it on two independent ways: the HRTIM (fault, output disable), and the GPIO registers, which set PA8, PA9, PC8 and PC9 to output low or analog so that the pull-downs hold the FETs off. Run the independent watchdog (IWDG) for a hung loop: its reset releases the pins too, but only after its timeout, so keep that short.
- *PA9 and PB6:* a high level on PA9 (`PWM_AL`) switches a 5.1 kΩ pull-down onto PB6 (`LCD_CE_CAN_TX`). Set `UCPD1_DBDIS` in `PWR_CR3` at start-up (DS12288, pin table note 6).
- *USB* runs from HSI48 with clock recovery and does not need the crystal. The crystal is for CAN; measure its frequency on the first board, because the 12 pF load capacitors are calculated.
- *Controller tuning:* the simulation is open loop and needs a closed-loop model first. The corner points of the power stage are calculated below; confirm them on the bench.
- *Floating point* is fine on this MCU; the integer-only rule belonged to the STM32F072.

*Corner points for the control loop* with $C = 1.72 thin "mF"$ and $R_"ESR" = 5.0 thin "mΩ"$ on the output [calc]. $D'$ is the share of time the boost high side is on, $D' = V_"in" slash V_"out"$; for buck mode it is 1:

$ f_0 = D' / (2 pi sqrt(L C)) = 991 thin "Hz" #h(0.3em) "(buck)", quad 495 thin "Hz" #h(0.3em) "(boost," D' = 0.5")" $ <eq-f0>
$ f_"ESR" = 1 / (2 pi R_"ESR" C) = 18.5 thin "kHz", quad quad f_"RHPZ" = (R_"load" D'^2) / (2 pi L) $ <eq-rhpz>

In boost mode the right half-plane zero $f_"RHPZ"$ limits the loop: more duty cycle first lowers the output current. It lies at 12.7 kHz for 24 V to 48 V at 10 A and at 21.2 kHz for 40 V to 80 V at 10 A. A voltage loop should cross over well below a third of it, that is, at 4 kHz at most.

= Simulation <simulation>

The power stage is simulated in LTspice, from plug to plug. Files, run instructions and full tables are in `hardware/sim/`. *It is a model, not a measurement*, and it runs open loop with fixed duty cycles.

#page(flipped: true, margin: 14mm)[
  #figure(
    image("img/power_stage_schematic.png", width: 100%),
    caption: [The simulated circuit, `sim/power_stage.asc`. Q1, Q2, Q4, Q3 are Q201, Q202, Q203, Q204; L4 is L201.],
  ) <fig-asc>
]

== The model against the board

#table(
  columns: (1.2fr, 2.6fr, 2fr),
  table.header[Part][Model][Remark],
  [Q201 to Q204], [VDMOS fitted to Infineon's model of the BSC040N10NS5], [R#sub[DS(on)], gate charge and transfer curve within about 10 %; 27 °C],
  [Drivers], [Source 1.3 Ω, sink 0.85 Ω, 12 V, internal bootstrap diode, 80 ns dead time], [propagation delay left out],
  [L201], [@eq-sat, 2.2 mΩ], [no core loss],
  [Capacitors], [4 electrolytics, 4 polymers, 5.3 µF ceramics per side], [ESL and ceramic value assumed],
  [Shunts, amplifiers], [0.5 mΩ, 100 V/V, 1.1 MHz, 100 Ω and 1 nF], [ideal: no disturbance from the switching edges],
  [Hot loop], [5 nH per leg, nearly no resistance], [*estimated* from the pad positions (`loop_inductance.py`), strong influence. A field calculation on the filled copper of leg A gave about 8 nH (2026-12-24), so the real spikes may be higher than in the runs with 5 nH],
  [Body diode], [stores $8.5 thin "ns" times I$, 170 nC at 20 A], [*assumed*: between the 90 nC typical and 180 nC maximum of the datasheet],
  [Copper, output fuse], [not in the circuit], [loss added afterwards from the resistances in @copper],
)

All values match the schematic as of 2026-12-26 except the gate turn-off diode: the board here has an SS210, and the results are from runs of that day with the B5819W SL of pull request 53; only the refresh checks for 64 periods and for reverse current are from earlier runs with an SS210. Two faults of the earlier model are corrected. It still had the 1 mΩ shunts, 12 µF of ceramics and an external Schottky diode for the bootstrap. That diode had a breakdown voltage of 100 V and sat across the switch node: it secretly clamped the ringing and burnt 13 W that appeared nowhere in the results. This is why the older switching loss of 3.97 W was far too low.

== Operating points

#table(
  columns: (1.9fr, 1fr, 1fr, 1fr, 1fr),
  table.header[Result [SIM]][Buck 80 → 48 V][Boost 24 → 48 V][Buck 80 → 13 V][Boost 40 → 80 V],
  [Output], [958 W, 20.0 A], [475 W, 9.9 A], [275 W, 20.5 A], [792 W, 9.9 A],
  [Inductor current, average and ripple], [20.0 A, 7.8 A], [20.5 A, 5.1 A], [20.5 A, 4.5 A], [20.4 A, 8.4 A],
  [Loss in Q201 / Q202], [*5.5* / 2.6 W], [1.5 / 0.0 W], [*5.1* / 3.4 W], [1.5 / 0.1 W],
  [Loss in Q203 / Q204], [1.5 / 0.1 W], [2.2 / *2.6* W], [1.5 / 0.0 W], [2.9 / *5.2* W],
  [Highest V#sub[DS]], [108 V (Q202)], [108 V (Q203)], [108 V (Q202)], [108 V (Q203)],
  [Total loss], [15.1 W], [11.6 W], [14.9 W], [15.0 W],
  [Efficiency], [98.5 %], [97.6 %], [94.9 %], [98.1 %],
  [Bootstrap of the standing leg, minimum], [9.7 V], [11.2 V], [9.8 V], [11.1 V],
  [Inductor current from the sense signal], [19.99 A], [20.52 A], [20.55 A], [20.35 A],
)

The averaged sense signal gives the true current to within 0.01 A, as expected from an ideal amplifier.

#plot("loss", [Loss budget [SIM; copper and fuses calc]. Core loss and the supplies of the board are not included.]) <fig-loss>

Most of the loss is in one place: the leg that switches. The copper of the board and the fuses follow with about 3 W.

#plot("wave_buck", [Buck 80 V to 48 V, 20 A: switch node, inductor current and the signal at the ADC pin, which is inverted.]) <fig-buck>

#plot("wave_boost", [Boost 24 V to 48 V, 10 A.])

== Turn-on, ringing and gate resistor <switching>

When Q201 turns on, it must first clear the charge in the body diode of Q202. The current in Q201 climbs to about 58 A. When the diode finally blocks, the energy in the stray inductance drives the switch node into the breakdown of Q202, and the hot loop rings (@fig-turnon).

#plot("turn_on", [One turn-on of Q201 at 80 V and 20 A. The flat tops at 108 V are Q202 in avalanche.]) <fig-turnon>

The loop inductance and the FET capacitance set the frequency,

$ f_"ring" = 1 / (2 pi sqrt(L_"loop" C_"oss")) = 1 / (2 pi sqrt(5.1 thin "nH" times 0.5 thin "nF")) approx 100 thin "MHz", $ <eq-ring>

with 0.5 nF at 80 V; the simulated waveform rings at 95 MHz. Almost nothing damps it. In boost mode Q204 turns on and Q203 rings in the same way.

*The gate resistor.* A slower edge costs more in Q201 but clears the diode more gently, so Q202 gains more than Q201 loses. At the best estimate for this board the minimum is near 10 Ω:

#table(
  columns: (2.4fr, 1fr, 1fr, 1fr, 1fr),
  table.header[Turn-on resistor [SIM], buck 80 → 48 V, 20 A][2.2 Ω][4.7 Ω][*10 Ω*][22 Ω],
  [Loss of leg A], [10.6 W], [9.4 W], [*8.7 W*], [9.9 W],
  [Q201 / Q202], [4.0 / 6.7 W], [5.0 / 4.5 W], [6.3 / 2.4 W], [8.4 / 1.5 W],
  [Peak current in Q201], [73 A], [66 A], [56 A], [45 A],
  [Slope of the switch node], [58 V/ns], [51 V/ns], [41 V/ns], [29 V/ns],
)

These runs are 1 ms long and include 0.3 nH of source inductance in the gate loop, so they differ slightly from the operating points above.

#plot("loss_rg", [Loss of leg A over the turn-on resistor, 200 kHz, 80 ns dead time [SIM].])

The parts and the layout are not measured, so each assumption was varied (@fig-gate). 10 Ω has the lowest loss of the three in every case, though the lead over 4.7 Ω is sometimes within the accuracy. It is also the only one of the three values that keeps the slope below the 50 V/ns limit of the driver in all cases but the worst diode. Turn-off keeps its speed because of the Schottky diode across the resistor.

#plot("gate_study", [Three gate resistors against different assumptions about the board and the diode [SIM]. Boost shows small slopes because the stray inductance of the model lies on the side of the output capacitors.]) <fig-gate>

*A lower frequency helps the loss, not the spike:* leg A loses 7.0 W at 150 kHz and 6.2 W at 125 kHz instead of 8.7 W, and boost 40 V to 80 V 5.5 W and 4.6 W instead of 7.3 W. The ripple grows by 33 % and 60 %. The frequency is set by firmware and can be chosen on the bench.

*Avalanche in every cycle is not covered by the datasheet.* It rates the energy of a single pulse only [DS BSC040N10NS5]. No gate resistor avoids it in the model.

== Snubbers <snubber>

A series RC across the ringing FET gives the energy of the loop a resistor to go to. It has to sit across that FET: Q202 in buck mode, Q203 in boost mode, Q201 and Q204 when power flows backwards. A snubber across Q204 does nothing in boost mode, because Q204 itself shorts it at that moment. The board therefore has four empty positions:

#table(
  columns: (1fr, 1.2fr, 1.6fr, 1.6fr),
  table.header[Pads][Across][Rings in][Path inductance [calc]],
  [R223, C258], [Q202 (`VS_A` to GND)], [buck], [about 4 nH],
  [R226, C261], [Q203 (`OUT_CAP` to `VS_B`)], [boost], [6 to 8 nH],
  [R225, C260], [Q201 (`VIN` to `VS_A`)], [reverse flow, boost], [6 to 8 nH],
  [R224, C259], [Q204 (`VS_B` to GND)], [reverse flow, buck], [about 4 nH],
)

All are on the bottom, 1206 for the resistor and 0805 for the capacitor, easy to solder by hand. The path inductance is a filament estimate without the copper planes, so the real value is lower. It decides what the snubber can do (@fig-cases):

#table(
  columns: (2.6fr, 1fr, 1fr, 1fr, 1.2fr),
  table.header[4.7 nF, 10 Ω gate resistor, 20 A in the inductor [SIM]][Highest V#sub[DS]][Above 100 V, per period][Snubber resistor][Switching leg],
  [Buck 80 → 48 V, no snubber], [108 V], [105 ns], [none], [8.7 W],
  [1 Ω, path 1 nH], [93 V], [0], [3.6 W], [11.9 W],
  [2 Ω, path 1 nH], [85 V], [0], [4.8 W], [12.6 W],
  [2 Ω, path 3 nH], [*102 V*], [1 ns], [5.0 W], [12.7 W],
  [2 Ω, path 4 nH, input 60 V], [*107 V*], [1 ns], [3.4 W], [8.7 W],
  [Boost 40 → 80 V, no snubber], [108 V], [65 ns], [none], [7.3 W],
  [2 Ω across Q203, path 3 nH], [*102 V*], [1 ns], [4.9 W], [11.5 W],
  [2 Ω across Q203, path 6 nH], [*108 V*], [6 ns], [5.2 W], [11.7 W],
  [2 Ω across Q203, path 6 nH, output 60 V], [*104 V*], [1 ns], [3.2 W], [6.6 W],
)

#plot("loss_cases", [The board with 10 Ω: loss of leg A and highest voltage at Q202, buck mode. Upper group: operating point and frequency. Lower group: snubbers, with the inductance of their path [SIM].]) <fig-cases>

- *With 1 nH the snubber would solve the problem. With the pads of this board it shortens the time in breakdown from about 100 ns to a few ns per period, but the first peak still touches the limit.* Larger resistors (3.3 and 5 Ω) do not help at 3 nH.
- *It costs heat.* The capacitor is charged and discharged in every period, whatever the load:

$ P_"snub" = C_"s" V^2 f_"sw" = 4.7 thin "nF" times (80 thin "V")^2 times 200 thin "kHz" = 6.0 thin "W" $ <eq-snub>

The simulation puts 5 W of it into the resistor. A normal 1206 part takes about 0.25 W, so a real snubber at 80 V needs a power resistor on wires or a much smaller capacitor. At 5 A the leg loses 5.7 W instead of 2.4 W.

- *With 2.2 Ω at the gate the two simulated snubbers did not help at all* (2.2 and 4.7 nF with 3.3 Ω: 108 V); 10 Ω come first.

=== What other designs do

Other published converters of this kind use the same means:

#table(
  columns: (1.6fr, 1.5fr, 2.6fr),
  table.header[Design][Voltage, FETs][Turn-on, snubber, result],
  [#link("https://www.infineon.com/assets/row/public/documents/24/44/infineon-ref-4sbb-optimizer-user-guide-usermanual-en.pdf")[Infineon REF_4SBB_OPTIMIZER], 400 W], [60 V maximum, 80 V FETs, 15 µH, 200 kHz], [4 to 33 Ω with a diode for turn-off; empty snubber pads at all four FETs; 67.2 V measured, 11.9 V/ns],
  [#link("https://www.infineon.com/assets/row/public/documents/24/44/infineon-infineon-evaluation-board-usermanual-ref-optimizer-600w-usermanual-en.pdf")[Infineon REF_OPTIMIZER_600W], buck], [80 V in, 100 V FETs], [4.7 Ω and 1 nF at the gate; snubber not fitted; *94.4 V measured* at 80 V and 10 A, 13 V/ns],
  [#link("https://github.com/LibreSolar/mppt-2420-hc")[Libre Solar MPPT 2420 HC]], [100 V FETs], [3.3 Ω; fitted snubber of 2.2 nF and two 4.7 Ω in parallel],
)

The second one is the closest to this board and stays below 100 V without a snubber. Its slopes are three times lower than ours in the simulation. *The model may therefore be too pessimistic,* and TI recommends the same order of steps: layout, gate and boot resistor, then a snubber (#link("https://www.ti.com/lit/pdf/slpa010")[SLPA010]). If the bench shows the same spikes as the model, a capacitor of 1 nF from gate to source and a larger gate resistor can be tried before any snubber.

== The body diode

#plot("diode_recovery", [The diode of the model in the datasheet test: 50 A, 50 V, 100 A/µs [SIM].], width: 80%)

In the datasheet test the model stores 86 nC (90 nC typical, 180 nC maximum) [DS]. On the board the current changes about a hundred times faster than in that test, where no datasheet value exists. This is the largest unknown, and a double-pulse test has to settle it.

= Open items

Everything below is calculated or simulated only.

== Fix or decide before ordering

+ TVS leakage at 80 V, 2 V above its stand-off voltage: not a reason to wait. The diode reaches 1 mA only at 86.7 V or more, about 81 V at −40 °C, so it leaks less than 1 mA (80 mW) [calc]. Measure it hot and cold (@margin).
+ Voltage margin (@margin): switch-node overshoot and TVS clamp against 100 V parts; the empty snubber pads can shorten the overshoot but not remove it (@snubber). Start the first board at low voltage and current and set the limit from the double-pulse test.

== Bench tests

The new firmware comes first: without it no comparator trip exists, so no powered test of the power stage is protected. Raise the current in steps while watching the temperature of Q201.

- Before the first power-up: resistance from VIN to GND and from OUT_CAP to GND, to find a shorted capacitor.
- Aux supply: start-up and stability from 12 to 80 V, FB ripple and jitter below 16 V, rail voltage under gate-drive and fan load, temperature of L502, U201 and U202.
- USB supply: start of the 3.3 V rail from a 4.75 V and a 5.0 V port, VBUS with the cable unplugged on a warm board, and changeover when +12 V comes and goes.
- Double-pulse test: V#sub[DS] and HS overshoot, body-diode recovery (@spike).
- Gate drive: dead time, gate resistor value, bootstrap refresh interval, HB voltage in single-leg modes.
- Inductor: temperature at 20 A and 200 kHz, saturation near the trip level.
- Capacitor ripple current and temperature; polymer capacitors run closest to their rating in simulation.
- Current sense: offset, gain, sign, edge disturbance on U203, ADC sampling point.
- Trip thresholds and response time; calibration of VREF+.
- Surge and reverse polarity behaviour; fuse clearing against the TVS.
- Efficiency, against the loss budget in @simulation. It leaves out core loss, the aux supply and the temperature rise of the FETs.
- USB DFU: the ROM bootloader runs USB from HSI48 with clock recovery, so no crystal is needed (AN2606 Rev 71, table 118); try it on the first board.

== Measuring the spike <spike>

Highest V#sub[DS] of Q202 with the fitted 10 Ω, 8 nH loop, 100 kHz, no snubber [SIM, 2026-12-24]. The current is the average in the inductor. The model breaks down at 108 V, so 108 V means "at least". The second figure is for a very bad, hot body diode.

#table(
  columns: (1.6fr, 1fr, 1fr, 1fr),
  table.header[Buck, input → output][3 A][6 A][10 A],
  [24 → 12 V], [68 / 75 V], [82 / 103 V], [93 / 108 V],
  [40 → 24 V], [84 / 83 V], [108 / 108 V], [108 / 108 V],
  [50 → 24 V], [59 / 59 V], [108 / 108 V], [108 / 108 V],
  [60 → 48 V], [108 / 108 V], [108 / 108 V], [108 / 108 V],
)

*A low reading at low current proves nothing.* At 50 → 24 V and 3 A the ripple turns the inductor current negative in every period, Q201 then turns on without having to clear the body diode of Q202, and the spike is small. With a little more current this ends and the peak jumps: from 59 V to 108 V between 3 A and 6 A.

+ Measure buck mode from `VS_A` to GND at Q202, which is also the voltage at the HS pin of U201 (100 V maximum), and boost mode from `OUT_CAP` to `VS_B` at Q203 with a differential probe. Keep the ground lead a few millimetres long: a spring or a soldered coaxial cable, not the clip. The ringing is near 100 MHz, so a probe or oscilloscope of 200 MHz or less reads too low.
+ Start at 24 V input and 3 A in the inductor. Raise the current first, in steps of 0.5 A or less, then go back to 3 A before each step in voltage.
+ Stop at 90 V. That leaves 10 V to the limit of the driver and the FETs.
+ If 90 V comes too early, change R207, R208, R217 and R219 to 47 Ω (C23182, 0603, JLCPCB Basic). At 100 kHz and 15 A in the inductor the model then gives 91 / 96 V for 80 → 48 V and 92 / 103 V for 40 → 80 V. That is above the 90 V of the step before, and in boost mode a very bad diode still exceeds 100 V: 47 Ω helps, but does not prove full voltage safe.

= Copper widths and temperature rise <copper>

Two layers, 1 oz copper (35 µm), 1.0 mm (1.6 mm until 2026-12-24; the thinner board costs the same and passes the heat of the FETs to the heatsink more easily). Widths are the narrowest cut through the filled copper of the routed board, both layers, measured with `hardware/scripts/powercheck.py`.

#table(
  columns: (1fr, 1.3fr, 0.8fr, 0.8fr, 1.1fr),
  table.header[Net][Path][Top, mm][Bottom, mm][Rise at 20 A [calc]],
  [`VIN_PORT`], [J402 to F401], [5.0], [5.0], [28 K],
  [`VIN`], [F401 to Q201], [11.25], [0], [23 K],
  [`VS_A`], [Q201 to R209], [4.5], [4.5], [33 K],
  [`VS_L`], [R209 to L201], [7.5], [8.0], [14 K],
  [`VS_B`], [L201 to Q203], [5.75], [5.75], [22 K],
  [`OUT_CAP`], [Q203 to R216], [8.25], [0], [39 K],
  [`VOUT`], [R216 to F402], [8.25], [7.0], [14 K],
  [`VOUT_PORT`], [F402 to J403], [10.25], [0], [27 K],
  [`GND`], [J402 to Q202], [0], [17.25], [11 K],
  [`GND`], [J403 to Q204], [0], [10.25], [27 K],
  [`GND`], [J403 to J402], [1.5], [10.25], [22 K],
)

The rise is the IPC-2221 formula for outer layers with the cross-section $A$ in square mils, applied to the narrowest width as if the whole path were that narrow:

$ I = 0.048 thin Delta T^0.44 A^0.725 quad arrow.l.r.double quad Delta T = (I / (0.048 thin A^0.725))^(1 slash 0.44) $ <eq-ipc>

20 A at 30 K need 9.6 mm of 1 oz copper.

#plot("copper_rise", [Temperature rise over current for four paths, @eq-ipc [calc].])

The formula reads high for short necks. `VS_A` and `OUT_CAP` are above the 30 K requirement by this formula; they reach it at 19.1 A and 17.9 A. The narrowest cut of `OUT_CAP` is the edge of the shunt pad itself; before it, a strip on the bottom along the board edge helps the top copper, joined to it by 34 vias. R216 stands upright right above F402, so `VOUT` is only a few millimetres long. C256 is turned round against its neighbours, so its plus pin feeds R216 directly. Whether both stay below 30 K has to be measured at 20 A.

`hardware/scripts/currentmap.py` solves the current flow in both layers together (vias and plated holes included) and lists the spots with the highest density. Copper resistance at 85 °C and 20 A through each path, calculated for the 1.0 mm board [calc]:

#table(
  columns: (1fr, 1.3fr, 1fr, 1fr),
  table.header[Net][Path][Resistance, mΩ][Loss at 20 A, W],
  [`VIN_PORT`], [J402 to F401], [0.21], [0.08],
  [`VIN`], [F401 to Q201], [1.89], [0.76],
  [`VS_A`], [Q201 to R209], [0.52], [0.21],
  [`VS_A`], [Q202 to R209], [0.26], [0.10],
  [`VS_L`], [R209 to L201], [0.05], [0.02],
  [`VS_B`], [L201 to Q203], [0.42], [0.17],
  [`VS_B`], [L201 to Q204], [0.25], [0.10],
  [`OUT_CAP`], [Q203 to R216], [1.70], [0.68],
  [`VOUT`], [R216 to F402], [0.16], [0.06],
  [`VOUT_PORT`], [F402 to J403], [0.31], [0.12],
  [`GND`], [J402 to Q202], [1.51], [0.60],
  [`GND`], [J403 to Q204], [1.90], [0.76],
  [`GND`], [J403 to J402], [2.02], [0.81],
)

#figure(
  image("currentmap_v1.4.png", width: 66%),
  caption: [Current density in the power copper at 20 A, both layers; each point shows the highest value of all paths. Dark spots are bottlenecks. Calculated with `currentmap.py`, not measured.],
)

The tightest spots left are in the ground on the bottom below Q204 (as dense as in a 4.3 mm wide track), where the traces of TH202 and of the gate of Q204 cross it, at the drain of Q203 and beside the fuse F401 (both 4.5 mm) and at the drain of Q201 (5.2 mm). They are only a few millimetres long.

`VIN` and `OUT_CAP` also run on the bottom, between the rows of the electrolytic capacitors and beside the drains of Q201 and Q203, joined to the top by vias [NL]. This takes copper from the ground, so `GND` rises while `VIN` and `OUT_CAP` fall. Together the copper loss drops from 1.97 to 1.88 W (80 → 48 V, 20 A) and from 1.77 to 1.68 W (24 → 48 V, 10 A) [calc]. Supply and return share the same two layers, so more copper for one is less for the other.

Each FET loses its heat through 28 vias of 0.3 mm in its pad and 23 to 27 vias of 0.3 mm beside it into the bottom copper. Nothing here has been measured.
