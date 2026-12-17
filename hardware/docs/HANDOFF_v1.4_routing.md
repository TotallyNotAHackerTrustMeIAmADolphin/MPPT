# Handoff: v1.4 board routing (2026-12-17)

**Goal:** a board that can be ordered at JLCPCB. **Next step:** hand route, after the usage limit resets on
2026-12-22 06:00. Start a session with "hand route the board".

## State

- Branch `hardware/v1.4`, commit `e580384`. No PR yet; merge needs Sebastian's sign-off.
- Schematic: ERC 0. Board: DRC 0 violations, parity 0, **not routed** (about 220 unconnected).
- The board holds placement, power areas and power vias. Testpoints are parked off the board.

## Sebastian's decisions

- Route by hand. "dont waste time on autorouters if you have to reroute most by hand anyways".
- 2 layers only. No 4-layer fallback.
- Priority: power path first, then data and measurement lines, then the rest.
- Visually pleasing: 45 degree runs, tidy bundles.
- A direct wide ground path from input to output.
- Keep optimising placement. THT pads are free power vias (a suggestion, not a rule).
- Testpoints go anywhere, onto the routes, after routing.

## Method

- Follow `single-cell-battery-emulator/docs/routing-skill/SKILL.md` (small proven stages, look at every render).
- Rebuild power areas in a project copy: `NO_STITCH=1 python scripts/v2layer/route2.py <folder> pours`
  (KiCad's python). `NO_STITCH` only skips the ground grid; power vias are always placed.
- Check copper widths with `scripts/powercheck.py`, run from the board's folder, **on the routed board**.
  Numbers from pours alone have been wrong before.

## Copper widths to expect (autorouted run, before the placement pass)

Top + bottom, in mm. Target is about 10 for 20 A.

| Path | Width | Note |
|---|---|---|
| VIN_PORT | 5.75 + 5.75 | |
| VIN | 12 | top only |
| VS_A | 3.25 + 4.5 | narrow spot is the shunt's own 3.5 mm pad, about 1.6 mm long |
| VS_L | 7.75 + 7.75 | pad to pad, very short |
| VS_B | 5.75 + 5.75 | |
| OUT_CAP to R216 | 6.75 | below 10, check |
| VOUT | 6.5 + 10 | |
| VOUT_PORT | 10 | top only, so ground passes under the XT60 pin |
| GND, input to output | 12 to 19 | bottom |

## Open questions for Sebastian

1. May LCD and UART move to MCU pins facing their connectors? Shortens 6 to 8 traces, changes the firmware pin map.
2. J406: the footprint is JST B8B-XH-A, the LCSC number (C27438) is a 2.54 mm socket. Which is meant?

## Open work

- Placement still to check: C214 (NTC_FET filter, 7.9 mm from its pin), C506 (10 uF, 7 mm from any +12V pad),
  R212 (now near the output corner, so V_OUT_SENSE runs long to the MCU).
- After routing: testpoints, silkscreen, fill the copper/temperature section of `HARDWARE_v1.4.typ`.
- `fab/ORDER.md` and `fab.sh` still describe 4 layers. Regenerate BOM and placement files (crystal is new).
- Before ordering: review the design issues listed in `HARDWARE_v1.4.typ` (I_L comparator polarity,
  OV trip delay, voltage margin, fuse rating), and check filled vias against JLCPCB's assembly options.
- First prototype: measure the crystal frequency (load capacitor value is calculated, not proven).
- Firmware still targets the STM32F072 and does not enable the crystal.

## Added later on 2026-12-17

- Output side mirrored onto the input side (owner): J403 x=108, F402 x=112, D402; R212 moved to the corner.
- Routing inspection of the autorouted board: no net class for gate drive or regulator switch nets
  (routed at 0.2 mm). **Add those classes before hand routing.** Use Boardproof's finders
  (`find_track_detours`, `find_track_jogs`, `find_track_end_misses`, `report_critical_nets`) and the cell
  emulator's `scripts/routing/bild.py` instead of own scripts (owner).
- Ground return J403 side: bottom copper is narrowest (about 10 mm, plus 4 mm on top) in the lower right.

## Traps found today

- Autorouting: Freerouting left 33 real connections open at best; a custom grid router left 26.
  `scripts/v2layer/freeroute.py` and `finish.py` are kept untracked and are not needed.
- KiCad python: after `board.Remove(...)` later zone calls fail. Remove last, save, reload.
- Stopping a background shell does not stop its `java.exe`; a leftover one locked the working folder.
