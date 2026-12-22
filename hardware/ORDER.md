# Ordering openMPPT v1.4 at JLCPCB (DRAFT, not yet cleared to order)

Files in `fab/` (regenerate with `sh hardware/scripts/fab.sh`):

| Upload | File |
|---|---|
| Gerbers + drill | `openMPPT_v1.4_gerbers.zip` |
| Assembly BOM | `openMPPT_v1.4_bom.csv` |
| Placement (CPL) | `openMPPT_v1.4_cpl.csv` |
| Not assembled, solder by hand | `openMPPT_v1.4_hand_solder.csv` |

PCB settings:

- 2 layers, 124 x 82 mm, 1.6 mm, 1 oz copper (chosen for JLCPCB's economic PCBA)
- Vias 0.3 mm drill / 0.6 mm, and 0.2 mm / 0.45 mm in the pads of Q201-Q204; smallest track 0.2 mm, smallest gap 0.18 mm.
  Pick the via size option that includes 0.2 mm holes. JLCPCB's capability page lists 0.2 mm with a 0.45 mm ring without
  extra cost (read 2026-12-22); check on the quote page that economic PCBA stays available
- Via covering: **tented** (the default, free), no filling or capping. Exception, on purpose: the 63 vias in the pad of each
  of Q201-Q204 are open on top and covered on the bottom. In the Gerber viewer check that the top mask is open and the
  bottom mask closed there, and put in the PCB remark: "Vias in the pads of Q201-Q204: open on top, tented on the bottom,
  as in the Gerber". The vias in the pads of U201,
  U202 and U502 must stay covered on top

Assembly: top side only. Ask for an X-ray or check the joints of Q201-Q204 on the first boards: solder runs into the vias, and trapped gas can leave voids. In the placement preview check the rotation of every IC, diode and connector.

Stencil/paste, plated slots and prices are whatever the JLCPCB page shows; nothing was uploaded or ordered.

## Checked

- kicad-cli DRC with schematic parity (2026-12-22, routed 2-layer board): 0 errors, 0 unconnected; Boardproof `verify_board`: PASS
- Copper widths and calculated temperature rise: `docs/HARDWARE_v1.4.typ`, last section. `VS_A` and
  `OUT_CAP` have short necks that exceed 30 K at 20 A by the IPC-2221 formula

## Before ordering

- [x] L201 matches its datasheet: leads 6.0 x 0.8 mm at 12 mm pitch in 6.6 x 1.6 mm slots, body outline
      33.6 x 23 mm, 0.7 mm to C242/C250. Lead pitch tolerance is +-1 mm, so the leads may need a slight bend.
      Not assembled by JLCPCB: buy it at LCSC (33 in stock on 2026-12-17)
- [x] 330 uF, 100 uF and L502 footprints match their datasheets; "+" is on the positive net on all 16
      capacitors. C204/C205 have 0.3 mm between cans (touching if both are at maximum diameter)
- [x] XT60PW-M: pin pitch, tabs and polarity (pin 1 = minus) match KiCad's AMASS footprint; drill 2.9 vs 2.7 mm
- [ ] Switching loops: reviewed on the old 4-layer placement only (geometry, not measured): 4.7 uF caps 10-13 mm (path to both FETs)
      over the ground plane, 100 nF 15-25 mm; gate tracks 20-32 mm; sense pairs 6-12 mm. Watch switch-node
      ringing at first power-up
- [ ] Gerbers looked at in JLCPCB's viewer before paying
- [ ] Temperature rise at 20 A not verified (copper widths: `scripts/powercheck.py`)
- [x] J406 is a 2.54 mm socket; pin order matched against a photo of the owner's module
- [ ] F401/F402: buy two 30 A ATO fuses separately, they are in no order file. 32 V DC type only if the battery
      never exceeds 32 V, otherwise 80 V DC (36 V packs included); see "Choosing the fuses" in the main README
- Firmware in the repo still targets the STM32F072; v1.4 has an STM32G474

## JLCPCB quote check (2026-12-17, with the old 4-layer files; get a new quote)

- Detected as 4 layers, 105 x 150 mm. Bare boards, 5 pcs, 2 oz outer / 1 oz inner, epoxy filled and capped:
  USD 112.29 plus 24.82 shipping (UPS DDP).
- Economic PCBA is greyed out for these specs: only Standard PCBA is offered.
- Economic PCBA availability seen on the quote page (HASL, tented vias): 2 layers 1 oz yes (bare USD 12.40),
  4 layers 1 oz / 0.5 oz inner yes (USD 101.90), 2 layers 2 oz no.
- 4 layers with 1 oz outer and 1 oz inner also gets Economic PCBA (bare USD 119.16). The 2-layer results were read
  with the 4-layer gerbers loaded, so they show which specs are allowed, not a 2-layer quote.
- Parts check and assembly price need the next page: sign-in and accepting JLCPCB's assembly terms.
