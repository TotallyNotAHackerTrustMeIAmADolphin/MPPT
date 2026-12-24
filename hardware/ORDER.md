# Ordering openMPPT v1.4 at JLCPCB (DRAFT, not yet cleared to order)

Files in `fab/` (regenerate with `sh hardware/scripts/fab.sh`):

| Upload | File |
|---|---|
| Gerbers + drill | `openMPPT_v1.4_gerbers.zip` |
| Assembly BOM | `openMPPT_v1.4_bom.csv` |
| Placement (CPL) | `openMPPT_v1.4_cpl.csv` |

PCB settings:

- 2 layers, 124 x 82 mm, **1.0 mm** (JLCPCB preselects 1.6 mm), 1 oz copper (chosen for JLCPCB's economic PCBA)
- **Black** solder mask, lead-free HASL. Black costs the same as green and keeps economic PCBA. It needs 0.13 mm between
  pads at 1 oz (green 0.10 mm); the smallest gap between two pins here is 0.20 mm (U301, J401)
- All vias 0.3 mm drill / 0.6 mm, the free option "0.3mm/(0.4/0.45mm)"; smallest track 0.2 mm, smallest gap 0.18 mm
- Via covering: **tented** (the default, free), no filling or capping. Exception, on purpose: the 28 vias in the pad of each
  of Q201-Q204 are open on top and covered on the bottom. In the Gerber viewer check that the top mask is open and the
  bottom mask closed there, and put in the PCB remark: "Vias in the pads of Q201-Q204: open on top, tented on the bottom,
  as in the Gerber". The vias in the pads of U201,
  U202 and U502 must stay covered on top

Assembly: top side only. JLCPCB solders all parts, the through-hole ones too (decided 2026-12-22). Of the pin headers only the
DEV connector J404 is fitted; J405 (fan), J406 (display), J407 (GPIO) and TH401 (temperature sensor) are soldered by hand when needed. Ask for an X-ray or check the joints of Q201-Q204 on the first boards: solder runs into the vias, and trapped gas can leave voids. In the placement preview check the rotation of every IC, diode and connector.

Set "Assembly remark" to Yes and enter: "D401 and D402 (C55967758): cathode band towards the outer board edge, at the closed end of the silkscreen outline.
D401: cathode left. D402: cathode right. Seen from the top with the USB connector at the bottom."
JLCPCB's library has no drawing of this part, so nothing else tells them its direction.

Stencil/paste, plated slots and prices are whatever the JLCPCB page shows; the files were uploaded for a quote only, nothing was ordered.

## Checked

- kicad-cli DRC with schematic parity (2026-12-23, routed 2-layer board): 0 errors, 0 unconnected; Boardproof `verify_board`: PASS
- Copper widths and calculated temperature rise: `docs/HARDWARE_v1.4.typ`, last section. `VS_A` and
  `OUT_CAP` have short necks that exceed 30 K at 20 A by the IPC-2221 formula

## Before ordering

- [x] L201 matches its datasheet: leads 6.0 x 0.8 mm at 12 mm pitch in 6.6 x 1.6 mm slots, body outline
      33.6 x 23 mm, 0.7 mm to C242/C250. Lead pitch tolerance is +-1 mm, so the leads may need a slight bend.
      JLCPCB's quote accepts it for assembly (33 in stock on 2026-12-22)
- [x] 330 uF, 100 uF and L502 footprints match their datasheets; "+" is on the positive net on all 16
      capacitors. C204/C205 have 0.3 mm between cans (touching if both are at maximum diameter)
- [x] XT60PW-M: pin pitch, tabs and polarity (pin 1 = minus) match KiCad's AMASS footprint; drill 2.9 vs 2.7 mm
- [x] Switching loops on the routed 2-layer board: about 5 nH per leg, estimated with `sim/loop_inductance.py`. The
      ringing it causes is an open risk (`docs/HARDWARE_v1.4.typ`, section 8.3)
- [x] Order files agree: 60 BOM lines, 166 parts, 166 placements, all on the top side (2026-12-23, after the cheaper parts
      below). JLCPCB reads them as 2 layers, 82 x 124 mm, and matches all 60 part types. Mask at the 28 vias of Q201-Q204: open on top,
      closed on the bottom
- [x] Stock on 2026-12-22 covers 5 boards for every part. Tightest: L201 33 pcs, INA241A4IDDFR 765 pcs. JLCPCB's stock of
      the new parts on 2026-12-23: UCC27282DRMR 989, GXDR1207-151MT 1720, LM5163DDAR 7138, HMK325C7475KN-TE 88741
- [x] TVS leakage at 80 V: below 1 mA (80 mW) per diode down to -40 C, because the 1 mA breakdown point is at 86.7 V
      or more at 25 C and about 81 V at -40 C [calculated from the datasheet]
- [x] Vias in the pads of Q201-Q204: 28 of 0.3 mm instead of 63 of 0.2 mm, because 0.2 mm holes cost about USD 50 more on
      a 2-layer board (quote check below). Same hole volume for the solder (3.2 mm3 per pad), about 0.6 K/W more
- [x] Cheaper parts, 2026-12-23 (JLCPCB page prices of that day, 5 boards; USD 73.66 less in the quote below):
      - U201, U202: UCC27282DRMR (C6902719), 8-pin package without enable pin, USD 2.87 instead of 6.29 each
      - U502: LM5163DDAR (C2873264, 0.5 A) instead of LM5164DDAR (1 A), with L502 150 uH and R506 220 kOhm
      - Ten 4.7 uF 100 V ceramics per board: Taiyo Yuden HMK325C7475KN-TE (C697607). Unlike the Murata GCJ part before, it has
        no soft termination: do not bend the board, and break it from the panel carefully
- [x] JLCPCB check with these files, 2026-12-23: pin 1 of U201, U202 and U502 matches the board in the placement preview, without a
      rotation correction for the drivers. DFM of the bare board: the same red groups with the same counts as before
- [x] JLCPCB cart entry replaced on 2026-12-24 with the current files (F401 moved 2 mm, round copper cutouts at the screw
      holes), now in black. All 60 part lines are matched, and F401 sits on its pads in the placement preview
- [x] Every LCSC number stands on one BOM line only. JLCPCB deselects parts that are on two lines: C1525, C437430 and C52923
      (24 capacitors per board) would have been left out. `fab.sh` now groups by LCSC number and stops if one repeats
- [x] Rotation in JLCPCB's placement preview, 2026-12-22: pin 1 or cathode matches the board for all ICs, Q201-Q204, D201-D204,
      D301, D302, D501, Y301 and J401. U201, U202 and U301 were 90 degrees off; `fab.sh` corrects U301 in the CPL.
      U201 and U202 have another package since 2026-12-23
- [x] Through-hole parts in the same preview: "+" of all 16 capacitors and both XT60s matches the board. `fab.sh` corrects two
      things: the 100 uF capacitors and J404 are placed by their middle (KiCad exports pin 1), and J404 is turned by 180 degrees.
      Without the turn its keyed side is wrong and a cable would swap 3.3 V and GND
- [ ] D401 and D402 (TVS): JLCPCB's library has no footprint or model for C55967758, so the preview cannot show their direction.
      Enter the assembly remark above and check them in the DFM analysis JLCPCB shows 4-6 hours after ordering. Before the
      first power-up, measure at the pads of each diode with a multimeter in diode mode: red probe on VIN (VOUT for D402),
      black on GND. After the capacitors have charged it must not settle at about 0.5 V: that would be a reversed diode, which
      shorts the port and blows the fuse
- [x] Gerbers looked at in JLCPCB's viewer on 2026-12-22: FET pad vias open on top, covered on the bottom, snubber pads there
- [x] JLCPCB's DFM check of the bare board, 2026-12-22: nothing red for track width, spacing, annular ring or hole spacing.
      Red, and accepted: silkscreen over pads and vias (they normally cut it away at pads); 0.60 mm slots of J401, J402 and J403
      (alert below 0.61 mm, their minimum for plated slots is 0.5 mm); through-hole pads close to SMD pads
      (checked when the through-hole parts were still to be soldered by hand; JLCPCB solders them now and may ask about it). "PTH without pad" are the 4 mounting holes and 2 USB pegs, not plated
- [x] JLCPCB checks repeated on 2026-12-23 with the current files (hand-optimised layout, USB supply diodes D502 and D503):
      - Parts: all 60 BOM lines matched, none reported short
      - Placement preview: pin 1, cathode or "+" matches the board for U201-U204, U301, U501, U502, Q201-Q204, D201-D204, D301,
        D302, D501-D503, Y301, J401-J404 and all 16 capacitors. The cathodes of D502 and D503 both point to 3V3_IN
      - DFM of the bare board: red only for the points accepted above, plus "solder mask opening exposing trace" (2 red, 0.03 and
        0.05 mm). Harmless: no track of another net is closer than 0.148 mm to a mask opening
- [x] J406 is a 2.54 mm socket; pin order matched against a photo of the owner's module
- [ ] F401/F402: buy two 30 A ATO fuses separately, they are in no order file. 32 V DC type only if the battery
      never exceeds 32 V, otherwise 80 V DC (36 V packs included); see "Choosing the fuses" in the main README
- [ ] There is no firmware for this board yet

After the boards arrive, not before ordering: temperature rise at 20 A and switch-node ringing.

## JLCPCB quote check (2026-12-22, 2-layer files with 0.2 mm holes in the FET pads, 5 pcs, lead-free HASL, 1 oz)

| Via option | Bare boards | Via covering |
|---|---|---|
| 0.3 mm holes | USD 10.20 (page showed 27.41 with the 4-wire test still selected) | tented |
| 0.2 mm holes | USD 61.84 | "Plugged" is forced, plus a 4-wire test |

- Repeated the same day with the final files (0.3 mm holes only): USD 10.20 for 5 bare boards, via covering USD 0.
- The help text on the page says that 0.2 mm holes with a 0.45 mm ring are free on **multi-layer** boards only.
- Economic PCBA can be selected.
- Prices for 5 boards with economic PCBA, 2026-12-22, without shipping:

| | SMD parts only | all parts, through-hole included |
|---|---|---|
| Bare boards | USD 10.20 | USD 10.20 |
| Parts | USD 193.48 | USD 252.21 |
| Extended part fees | USD 40.17 | USD 40.17 |
| Setup, stencil, SMT, nitrogen | USD 14.56 | USD 14.56 |
| Hand soldering and manual assembly | - | USD 8.40 |
| Total | USD 258.41 | USD 325.54 |

- The files in `fab/` are for "all parts, through-hole included".
- Repeated on 2026-12-23 with the files before the cheaper parts, all parts: USD 325.82 without shipping (boards 10.20, parts 252.46, extended
  part fees 40.17, setup, stencil, SMT and nitrogen 14.59, hand soldering and manual assembly 8.40). JLCPCB prices the assembly
  remark only after its review, so that comes on top. Old parts, no longer in the cart; not ordered.
- **Current: 1.0 mm board in black, 2026-12-24, all parts: EUR 235.78** without shipping and assembly remark (boards 9.54, parts
  167.24, extended part fees 37.57, setup, stencil, SMT and nitrogen 13.58, hand soldering and manual assembly 7.86). The page showed
  the green entry at the same EUR 235.78. Saved to the JLCPCB cart with both remarks and the customs description
  "Charger - HS Code 850490"; not ordered.
- The green 1.0 mm entry it replaced, saved earlier the same day: USD 252.09 without shipping and assembly remark (boards 10.20, parts 178.81,
  extended part fees 40.17, setup, stencil, SMT and nitrogen 14.51, hand soldering and manual assembly 8.40). The same at 1.6 mm was
  USD 252.16 the day before. Deleted from the cart; not ordered.

## JLCPCB quote check (2026-12-17, with the old 4-layer files; get a new quote)

- Detected as 4 layers, 105 x 150 mm. Bare boards, 5 pcs, 2 oz outer / 1 oz inner, epoxy filled and capped:
  USD 112.29 plus 24.82 shipping (UPS DDP).
- Economic PCBA is greyed out for these specs: only Standard PCBA is offered.
- Economic PCBA availability seen on the quote page (HASL, tented vias): 2 layers 1 oz yes (bare USD 12.40),
  4 layers 1 oz / 0.5 oz inner yes (USD 101.90), 2 layers 2 oz no.
- 4 layers with 1 oz outer and 1 oz inner also gets Economic PCBA (bare USD 119.16). The 2-layer results were read
  with the 4-layer gerbers loaded, so they show which specs are allowed, not a 2-layer quote.
- Parts check and assembly price need the next page: sign-in and accepting JLCPCB's assembly terms.
