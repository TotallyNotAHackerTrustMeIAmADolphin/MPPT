# CLAUDE.md

Guidance for Claude Code (claude.ai/code) in this repository.

## What this is

**openMPPT**, a solar charge controller: a 4-switch synchronous buck-boost converter (80 V, 20 A design target) with an STM32G474RBT3. It also supports reverse power flow (e-bike motor) and a bench-supply mode (CV/CC).

- `hardware/`: the v1.4 board (KiCad 10), order files, simulation. Layout finished, **never built or measured**.
- `docs/`: web dashboard (GitHub Pages) and the USB protocol.
- `scripts/mppt_tool.py`: serial monitor and command tool.
- `firmware/`: new firmware for the STM32G474, started from scratch and developed against a simulated power stage. Nothing runs on a board yet. Plan: `firmware/PLAN.md`; model, failure cases and results: `firmware/sim/README.md` (update it with every new case). The old STM32F072 firmware and the v1.3 board are at tag `v1.3-final`, the v1.3 audit at commit `869f79f`; use them as inspiration only (`git show v1.3-final:Core/Src/controller.c`).

## New firmware

- Decisions already made (trips, dead time, bootstrap refresh, sampling, current polarity) are in the firmware section of `hardware/docs/HARDWARE_v1.4.typ`; the pin map is there and in `hardware/docs/STANDARDS.md`. Read both first.
- Keep the USB protocol in `docs/PROTOCOL.md`, or change the dashboard and `mppt_tool.py` with it.
- Put the unit in variable names (`voltageIn_mV`).
- Tests: `pip install -r firmware/requirements.txt`, then `python -m unittest discover -s firmware/sim` (needs KiCad 10 for ngspice). Control code goes in `firmware/control/` without ST headers, so that it runs in the simulation.
- Target build: `pio run -d firmware` (PlatformIO, on Windows in `~/.platformio/penv/Scripts/`). `firmware/target/` holds everything that needs ST headers: `board/` for the v1.4 board, `nucleo/` measures the run time of the control code.
- After the build: `python -m unittest discover -s firmware/emulator` runs the finished `firmware.elf` on an emulated chip. A new safety setting also goes into `firmware/target/board/registers.c`.

### Safety limits (do not relax without hardware justification)

Vin 12.5 V to 80 V, Vout 80 V max, Iin and Iout 20 A max, MCU temperature 85 °C max.

## Git workflow

1. Never commit or push directly to `main`; it holds a reviewed state only.
2. Work on `feature/<name>`, `fix/<name>` or `hardware/<name>` (anything under `hardware/`) and merge through a pull request that says what was tested (unit tests, simulation, bench).
3. **The user must confirm hardware verification, or explicitly sign off a simulation, before a PR that touches control or safety logic is merged**, even if all checks are green.
4. Conventional Commits (`feat:`, `fix:`, `refactor:`, `chore:`, `docs:`); explain *why*, especially for timing constants. Keep unrelated concerns in separate commits.
5. Squash-merge, then delete the branch.
6. Once firmware exists again: every PR must build without warnings and pass its unit tests.

## Dashboard (`docs/`)

Web Serial page, served by GitHub Pages. **Always bump the version number in the `<h1>` tag of `docs/index.html` when changing any file under `docs/`.**

## Hardware (`hardware/`)

- `docs/HARDWARE_v1.4.typ`: design document with sources and open items. After every change run `typst compile hardware/docs/HARDWARE_v1.4.typ` and commit the PDF with it.
- `docs/STANDARDS.md`: pin map, components, net classes, manufacturing rules. Add any new part or pin there immediately.
- `ORDER.md`: how to order, and the open checks. `scripts/fab.sh` regenerates `fab/`; do that after every board change.
- Power copper (VIN, VOUT, GND, VS_A, VS_B) must carry 20 A continuous at ≤ 30 K rise; 3.5 mm in 1 oz is not enough.
- Nothing merges to `main` without a clean ERC and DRC report.
