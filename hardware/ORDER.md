# Ordering openMPPT v1.4 at JLCPCB (DRAFT, not yet cleared to order)

Files in `KiCad/fab/` (regenerate with `sh hardware/tools/scripts/fab.sh`):

| Upload | File |
|---|---|
| Gerbers + drill | `openMPPT_v1.4_gerbers.zip` |
| Assembly BOM | `openMPPT_v1.4_bom.csv` |
| Placement (CPL) | `openMPPT_v1.4_cpl.csv` |
| Not assembled, solder by hand | `openMPPT_v1.4_hand_solder.csv` |

PCB settings:

- 4 layers, 150 x 105 mm, 1.6 mm
- Outer copper 2 oz, inner copper 1 oz (In1/In2 carry most of the ground return; do not take 0.5 oz)
- Vias 0.3 mm drill / 0.6 mm; smallest track and gap 0.18 mm
- Via covering: epoxy filled and capped. The 0.3 mm holes in the thermal pads of Q201-Q204, U201 and U202 are
  footprint holes, not vias: add the order remark "fill and cap the 0.3 mm holes inside the thermal pads"
  and expect the DFM check to flag their 0.15 mm ring

Assembly: top side only. In the placement preview check the rotation of every IC, diode and connector.

Stencil/paste, plated slots and prices are whatever the JLCPCB page shows; nothing was uploaded or ordered.

## Checked

- kicad-cli DRC with schematic parity: 0 errors, 0 unconnected
- Ground return runs on In1/In2, not on the outer layers: on the output side the OUT_CAP copper crosses
  its path, so F/B carry none of it (commit 30bbc4f's "every power path" did not include ground).
  Width: about 26 + 26 mm (input side) and 21 + 15 mm (output side). IPC-2221 asks about 25 mm of 1 oz
  inner copper in total for 20 A at 30 K, so this holds with 1 oz inner and not with 0.5 oz
- JLCPCB 4-layer 2 oz limits: all hole-to-hole gaps >= 0.55 mm. Ring below 0.254 mm only on the
  thermal vias of Q201-Q204/U201/U202 (0.15, vias) and on J407 and the USB shell (0.25)

## Before ordering

- [x] L201 matches its datasheet: leads 6.0 x 0.8 mm at 12 mm pitch in 6.6 x 1.6 mm slots, body outline
      33.6 x 23 mm, 0.7 mm to C242/C250. Lead pitch tolerance is +-1 mm, so the leads may need a slight bend.
      Not assembled by JLCPCB: buy it at LCSC (33 in stock on 2026-12-17)
- [x] 330 uF, 100 uF and L502 footprints match their datasheets; "+" is on the positive net on all 16
      capacitors. C204/C205 have 0.3 mm between cans (touching if both are at maximum diameter)
- [x] XT60PW-M: pin pitch, tabs and polarity (pin 1 = minus) match KiCad's AMASS footprint; drill 2.9 vs 2.7 mm
- [x] Switching loops reviewed (geometry only, not measured): 4.7 uF caps 10-13 mm (path to both FETs)
      over the ground plane, 100 nF 15-25 mm; gate tracks 20-32 mm; sense pairs 6-12 mm. Watch switch-node
      ringing at first power-up
- [ ] Gerbers looked at in JLCPCB's viewer before paying
- [ ] Temperature rise at 20 A not verified (copper widths: `tools/scripts/powercheck.py`)
- [ ] J406 module pin order is assumed
- [ ] F401/F402: fit fuses rated for the pack voltage (80 V type above 36 V nominal)
- Firmware in the repo still targets the STM32F072; v1.4 has an STM32G474

## JLCPCB quote check (2026-12-17, this gerber zip uploaded, nothing ordered)

- Detected as 4 layers, 105 x 150 mm. Bare boards, 5 pcs, 2 oz outer / 1 oz inner, epoxy filled and capped:
  USD 112.29 plus 24.82 shipping (UPS DDP).
- Economic PCBA is greyed out for these specs: only Standard PCBA is offered.
- Economic PCBA availability seen on the quote page (HASL, tented vias): 2 layers 1 oz yes (bare USD 12.40),
  4 layers 1 oz / 0.5 oz inner yes (USD 101.90), 2 layers 2 oz no.
- 4 layers with 1 oz outer and 1 oz inner also gets Economic PCBA (bare USD 119.16). The 2-layer results were read
  with the 4-layer gerbers loaded, so they show which specs are allowed, not a 2-layer quote.
- Parts check and assembly price need the next page: sign-in and accepting JLCPCB's assembly terms.
