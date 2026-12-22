# openMPPT

A solar MPPT charge controller: a 4-switch synchronous buck-boost converter (up to 80 V and 20 A, design target), with firmware, KiCad hardware and a browser dashboard.

| | Status |
|---|---|
| **Hardware v1.4** (STM32G474) | Layout finished, ready for a first prototype batch. Simulated and calculated only, never built or tested. |
| **Firmware** | ⚠️ Does **not** run on v1.4. The code here is still for the v1.3 design (STM32F072), which is no longer developed; the port to the STM32G474 comes next. |
| **Built board** | Only v1.1 (pictured below). |

![openMPPT v1.1 assembled board on test bench](images/openmppt_assembled_board.jpg)

The photo shows v1.1: through-hole FETs, isolated high-side supplies, INA240 sensing.

## 🔌 Hardware v1.4

- **Topology:** 4-switch synchronous non-inverting buck-boost, 15 µH, 200 kHz.
- **MCU:** STM32G474RBT3.
- **Power stage:** four BSC040N10NS5 100 V MOSFETs, two UCC27282 half-bridge drivers.
- **Sensing:** 0.5 mΩ shunts with INA241A4 on the inductor and the output.
- **Supplies:** LM5164 (input to 12 V), then SY8120B (12 V to 3.3 V).
- **Protection:** 30 A blade fuse ([not included, choose the right voltage](#choosing-the-fuses-v14)) and TVS on each port. Fast comparator trip is wired, but needs firmware.
- **Interfaces:** USB-C (data only), SWD/UART, LCD/CAN, I²C/GPIO, fan, NTC.
- **Board:** 2 layers, 124 × 82 mm.

The design values, their sources and the open items are in [`hardware/docs/HARDWARE_v1.4.typ`](hardware/docs/HARDWARE_v1.4.typ). None of them are measured.

### Choosing the fuses (v1.4)

> ⚠️ **An ordinary car fuse is not safe above 32 V.** When it blows at a higher voltage, the arc inside may not stop: the current keeps flowing and the fuse can catch fire. It works normally until then, so you will not notice the wrong fuse beforehand.

The board has two holders for regular-size (ATO/ATC) blade fuses: F401 at the input and F402 at the output. The fuses are not included. Go by the highest voltage your battery or power supply can reach, **including while charging**:

| Battery or supply | Fuse for **both** holders |
|---|---|
| Never above 32 V (12 V and 24 V batteries) | 30 A ATO, 32 V DC |
| Above 32 V (36 V and 48 V batteries), up to the board's 80 V | 30 A ATO, **80 V DC**, for example OptiFuse ANR80-30A or ANR80-UL-30A |

- **If in doubt, use the 80 V fuse.** It is also fine at low voltage.
- **Read the DC voltage** on the fuse or in its datasheet. The colour only shows the current, so a green 30 A fuse can be either type.
- **Use 30 A for 20 A operation.** 25 A is the minimum, because blade fuses should not carry more than about 80 % of their rating all the time. Never fit more than 30 A.
- **Solar panels:** a panel whose short-circuit current is well below 30 A cannot blow the fuse, so its voltage does not matter here. If your array can deliver more than that, its open-circuit voltage counts too.
- **Large batteries need their own fuse.** The ANR80 can interrupt up to 1000 A, and a big lithium pack can deliver more in a short circuit. Fit a DC fuse with a higher breaking capacity close to the battery. It also protects the cable, which the fuse on the board does not.
- **Disconnect the battery and the panel** before changing a fuse. The capacitors stay charged for a while, so measure first.

---

## 🚀 Firmware Features (v1.3, STM32F072)

### 1. High-Frequency PWM with Resolution Dithering
- **Frequency:** 200 kHz switching frequency for high power density.
- **Dithering:** Implements a **4-bit dithering table** (16 cycles). This effectively increases the PWM resolution from 240 steps to **3840 steps**, allowing for ultra-fine-grained voltage and current control.
- **Hardware Integration:** Managed via TIM1 with DMA-based automated duty cycle updates.

### 2. High-Performance Sensing (Ping-Pong ADC)
- **Zero-Latency DMA:** Uses circular DMA to sample 6 analog channels continuously.
- **Double Buffering:** Implements industry-standard **Ping-Pong buffering**. The CPU processes one half of the sample buffer while the DMA fills the other half, eliminating data tearing and race conditions.
- **Channels:** Input Voltage, Output Voltage, Input Current, Output Current, MOSFET Temperature, and MCU Internal Temperature.

### 3. Optimized Math Engine (Semantic Fixed-Point)
- **No FPU overhead:** Designed specifically for the STM32F0 (which lacks a hardware Floating Point Unit). All calculations use high-speed 32-bit and 64-bit integer arithmetic.
- **Unit Precision:** 
  - **Voltages:** Millivolts (`_mV`)
  - **Currents:** Milliamps (`_mA`)
  - **Power:** Microwatts (`_uW`)
  - **PWM:** Raw Dithered Ticks (`_ticks`)

### 4. Sunlight-Readable Telemetry Display
- **Hardware:** Integrated **Nokia 5110 (PCD8544)** LCD via SPI1.
- **Performance:** Non-blocking 10Hz UI refresh task decoupled from high-rate power control.
- **UI Design:** Real-time monitoring of Vin, Vout, Pout, and Operation Mode with vertical decimal alignment for high readability.

### 5. Advanced Control & Safety Logic
- **Velocity PI Regulation:** Implements a mathematically stable **Velocity PI algorithm** for Constant Voltage (CV) and Constant Current (CC) modes. This eliminates double-integration instability and provides rock-solid, ripple-free regulation.
- **Limit-Aware MPPT (Incremental Conductance by default, P&O selectable in `mppt.h`):** A tracking algorithm with **power accumulation logic**. It accurately tracks the maximum power point on gentle slopes and intelligently "parks" the duty cycle near user limits to prevent state flapping.
- **Stabilized Global Sweep:** Slowed-down global sweep (15s duration) ensures hardware capacitors settle, providing a near-perfect MPP baseline without voltage offsets.
- **Hardware Safety Architecture:** Dedicated protection layer for the board:
  - **Over-Voltage:** 80V (Vin), 80V (Vout) hard limits; the default user Vout limit is 24V.
  - **Over-Current:** 20A (Input/Output).
  - **Under-Voltage:** 12.5V (Vin) floor to protect auxiliary power.
  - **Thermal:** 85°C internal limit.
  - **Reverse Flow:** Active backflow detection from battery to panel.

---

## 🛠 Firmware Platform

- **MCU:** STM32F072RBT6 (ARM Cortex-M0 @ 48 MHz).
- **Framework:** STM32Cube HAL.
- **Build system:** PlatformIO with a custom `openmppt` board definition.
- **Headless operation:** the board regulates on its own, without a serial connection.

---

## 🏗 Build & Development Workflow

### Requirements
- [PlatformIO Core](https://platformio.org/)
- STM32CubeMX (optional, for peripheral reconfiguration)

### Custom Build Automation
This project uses a custom script, `setup_cubemx_env_auto.py`, which bridges the gap between STM32CubeMX and PlatformIO.
- **Automatic Constant Extraction:** The script automatically reads your PWM frequency and timer settings directly from the `MPPT.ioc` file at compile-time.
- **Link Management:** Automatically handles library linking for USB and HAL drivers.

### Commands
```bash
# Build the firmware
pio run

# Upload via USB DFU (default in platformio.ini; Black Magic Probe is available there, commented out)
pio run -t upload

# Open the serial monitor (115200 baud)
pio device monitor
```

## 📈 Auto-Tuning
The firmware supports dynamic parameter tuning over serial. A Python script is provided to automate the finding of optimal MPPT parameters (aggressiveness, step sizes, and filtering) using a hybrid machine-learning approach.

```bash
# Install dependencies
pip install pyserial

# Run the tuner (Phase 1: Random Search, Phase 2: Local Fine-Tuning)
python scripts/tune_mppt.py --port /dev/ttyACM0
```

## 📐 Hardware Files
The KiCad 10 project is in `hardware/KiCad/` (file names still say v1.3). Datasheets, the LTspice power-stage simulation, design rules and ordering notes are under `hardware/`; see [`hardware/README.md`](hardware/README.md). Do not order from the files in `hardware/fab/` until the v1.4 layout is finished and they have been regenerated.

---

## 🔗 Useful Links & Resources
- **Redirect printf to USB-VCP:** [Alexey Kosinov GitHub](https://github.com/alexeykosinov/Redirect-printf-to-USB-VCP-on-STM32H7-MCU)
- **How to use C++ with STM32 HAL:** [Bare Naked Embedded](https://barenakedembedded.com/how-to-use-cpp-with-stm32-hal/)
- **STM32 ADC Multiple Channels:** [Controllerstech](https://controllerstech.com/stm32-adc-multiple-channels/)
- **Send UART over USB:** [Controllerstech](https://controllerstech.com/send-and-receive-data-to-pc-without-uart-stm32-usb-com/)

---

## 📊 Telemetry & Debugging
Real-time telemetry and configuration are provided via **USB CDC (Virtual COM Port)**.

### 🌐 Web Dashboard
The easiest way to monitor and configure the controller is via the **Web Serial Dashboard**:
👉 **[Live Dashboard](https://totallynotahackertrustmeiamadolphin.github.io/MPPT/)**

*Requires a Chrome or Edge browser. Displays data in standard units (**V**, **A**, **W**) and features a robust settings synchronization mechanism.*

### Serial Protocol
The firmware emits machine-readable **JSON packets** with descriptive fault reporting:
- `Vin_mV / Vout_mV`: Input and Output Voltages.
- `Ain_mA / Aout_mA`: Input and Output Currents.
- `state`: IDLE, SWEEPING, MPPT, CV, CC, FAULT.
- `fault_reason`: Descriptive hardware error (e.g., `INPUT_UNDERVOLTAGE`).
- `duty_x100`: PWM duty cycle as a percentage with 0.01% precision.

---

## 📏 Development Conventions

- **Variable Naming:** Always include the unit suffix in variable names (e.g., `currentIn_mA`).
- **EEPROM Safety:** The board uses a **Signature Check** (`0xABCD`) to ensure safe defaults on first flash. PWM is automatically disabled during Flash writes to prevent controller crashes.
- **Integer Math:** Perform **multiplication before division** in all scaling logic to maintain precision. Avoid `float` and `double` at all costs.

---

## 📝 License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
