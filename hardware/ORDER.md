# Ordering openMPPT v1.4 at JLCPCB (DRAFT, not yet cleared to order)

Files in `fab/` (regenerate with `sh hardware/scripts/fab.sh`):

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
- Via covering: epoxy filled and capped (there are vias in the thermal pads of Q1-Q4, UA1, UB1)

Assembly: top side only. In the placement preview check the rotation of every IC, diode and connector.

Stencil/paste, plated slots and prices are whatever the JLCPCB page shows; nothing was uploaded or ordered.

## Before ordering

- [ ] L4, XT60 and other hand-soldered footprints checked against datasheets
- [ ] Switching loops and current-sense routing reviewed
- [ ] Temperature rise at 20 A not verified (copper widths: `scripts/powercheck.py`)
- [ ] J_LCD1 module pin order is assumed
- [ ] F1/F2: fit fuses rated for the pack voltage (80 V type above 36 V nominal)
- Firmware in the repo still targets the STM32F072; v1.4 has an STM32G474
