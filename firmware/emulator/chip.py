"""Runs the finished firmware of the v1.4 board (.pio/build/board/firmware.elf) on an emulated Cortex-M4.

Only the peripherals that the safety depends on behave as in the reference manual (RM0440): comparators, DACs, the fault inputs,
outputs, locks and preload of the HRTIM, the flags of the ADCs, and the flash pages with the settings. Everything else is plain memory. There is no timing.
"""
import math
import struct
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import (UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_S0, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_M4)

ELF = Path(__file__).parent.parent / ".pio/build/board/firmware.elf"
RETURN, NMI_RETURN = 0x1FFF0000, 0x1FFF0010  # functions and the NMI return here
STACKED = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_LR, UC_ARM_REG_CPSR, UC_ARM_REG_PC)

GPIOA, GPIOB, GPIOC = 0x48000000, 0x48000400, 0x48000800
ADC1, ADC2, ADC3, ADC5 = 0x50000000, 0x50000100, 0x50000400, 0x50000600
ADC_CR, ADC_DR = 0x08, 0x40
MCU_AT_30_C, MCU_AT_130_C = 1040, 1385  # raw values that ST writes into the chip, typical
DAC3, DAC4 = 0x50001000, 0x50001400
COMP1, COMP2, COMP5, COMP6 = 0x40010200, 0x40010204, 0x40010210, 0x40010214
RCC, SYSCFG, USART2, IWDG = 0x40021000, 0x40010000, 0x40004400, 0x40003000
HRTIM = 0x40016800
FLASH, BANK_1_BYTES, BANK_2, PAGE_BYTES = 0x40022000, 0x10000, 0x08040000, 2048  # the chip with 128 KB
FLASH_SR, FLASH_CR, FLASH_ECCR, FLASH_OPTR = FLASH + 0x10, FLASH + 0x14, FLASH + 0x18, FLASH + 0x20
FLASH_KEYS = (0x45670123, 0xCDEF89AB)
TIMER_A, TIMER_E, COMMON = HRTIM + 0x80, HRTIM + 0x280, HRTIM + 0x380
TIMISR, TIMICR, COUNTER, PERIOD, REPETITIONS, CMP1, CMP2, CMP3, CMP4 = 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x24, 0x28, 0x2C
DEAD_TIME, OUTR, FLTR = 0x38, 0x64, 0x68
PRELOAD, COUNTERS_ON = 1 << 27, 1 << 17 | 1 << 21  # in TIMxCR and MCR
# rise A, fall A, rise B, fall B, two samples, period
EDGES = tuple(timer + register for timer, register in ((TIMER_A, CMP4), (TIMER_A, CMP1), (TIMER_E, CMP1), (TIMER_E, CMP4), (TIMER_A, CMP2),
                                                      (TIMER_A, CMP3), (TIMER_A, PERIOD)))
CR2, ISR, ICR, OENR, ODISR, ADC1R, FLTINR1, FLTINR2, FLTINR3, FLTINR4 = 0x04, 0x08, 0x0C, 0x14, 0x18, 0x3C, 0x50, 0x54, 0x88, 0x8C
REPETITION = 1 << 4
ADC_READY, EOC, JEOC, JEOS = 1 << 0, 1 << 2, 1 << 5, 1 << 6

# Registers that do not start at 0
POWER_UP, WATCHDOG, SOFTWARE = 1 << 27 | 1 << 26, 1 << 29 | 1 << 26, 1 << 28 | 1 << 26  # RCC_CSR after a reset, bit 26 comes with each
AFTER_RESET = {GPIOA: 0xABFFFFFF, GPIOB: 0xFFFFFEBF, GPIOC: 0xFFFFFFFF, GPIOA + 0x0C: 0x64000000, GPIOB + 0x0C: 0x100, IWDG + 8: 0xFFF,
               FLASH_CR: 1 << 31, FLASH_OPTR: 1 << 22,
               **{adc + 0x0C: 1 << 31 for adc in (ADC1, ADC2, ADC3, ADC5)}, **{timer + PERIOD: 0xFFDF for timer in (TIMER_A, TIMER_E)}}

# fault input -> comparator, the pin it looks at, its DAC register (RM0440 tables 228 and COMP inputs)
FAULTS = {1: (COMP2, "voltageOut", DAC3 + 0x14), 3: (COMP6, "currentL", DAC4 + 0x14),
          4: (COMP1, "currentL", DAC3 + 0x08), 6: (COMP5, "voltageIn", DAC4 + 0x08)}
FAULT_FLAG = {1: 1 << 0, 3: 1 << 2, 4: 1 << 3, 6: 1 << 6}
FAULT_ENABLE = {1: 1 << 0, 3: 1 << 2, 4: 1 << 3, 6: 1 << 5}
STATES = ("off", "testing FETs", "starting", "running")
STOPS = ("none", "requested", "register", "trip codes", "trip test", "lock", "limits", "voltage", "temperature", "shorted FET", "out of phase", "trip",
         "control", "no sample", "too slow", "main loop")


class PowerLost(Exception):
    pass


class SettingsFlash:
    """Bank 2 of the flash. It outlives the Chip: give it to the next one, and that one has been switched off and on again."""

    def __init__(self):
        self.words = {}  # address -> value, erased when missing
        self.unreadable = set()  # double words with a wrong checksum of their own (ECC)
        self.log = []  # ("erase", page) and ("write", address)
        self.power_fails_at = None  # number of the erase or write
        self.first_word = None

    def _begin(self, *operation):
        self.log.append(operation)
        return len(self.log) - 1 == self.power_fails_at

    def erase(self, page):
        start = BANK_2 + page * PAGE_BYTES
        failed = self._begin("erase", page)
        if failed:  # some bits are erased already
            self.unreadable |= {address & ~7 for address in self.words if start <= address < start + PAGE_BYTES}
            raise PowerLost
        self.words = {address: value for address, value in self.words.items() if not start <= address < start + PAGE_BYTES}
        self.unreadable = {address for address in self.unreadable if not start <= address < start + PAGE_BYTES}

    def write(self, address, value):
        """Returns the error flags."""
        if address & 7 == 0:
            self.first_word = address, value
            return 0
        if self.first_word is None or self.first_word[0] != address - 4:
            return 1 << 7  # sequence
        (first, low), self.first_word = self.first_word, None
        if first in self.words or first in self.unreadable:
            return 1 << 3  # not erased
        failed = self._begin("write", first)
        self.words |= {first: low, address: value}
        if failed:
            self.unreadable.add(first)
            raise PowerLost
        return 0


# By the cycle table of the Cortex-M4. The mean of all others in the control interrupt, with its loads, stores and branches.
DIVISION_CYCLES, INSTRUCTION_CYCLES = 14, 1.5


class Chip:
    """pins_V: what the sensor pins show. Change it and call measure() and period()."""

    def __init__(self, ignore_write=lambda address, value: False, flash=None, reset=POWER_UP):
        """ignore_write(address, value) -> True: this write to a peripheral does not arrive."""
        self.flash, self._flash_keys, self._stacked, self._nmi = flash or SettingsFlash(), [], None, False
        self.registers, self.pins_V = {**AFTER_RESET, RCC + 0x94: reset}, {"currentL": 1.66, "currentOut": 1.66, "voltageIn": 1.18, "voltageOut": 0.59}
        self.sensor_errors = {}  # pin -> gain: what the tolerances of the parts do to it
        self.sensor_zeros_V = {}  # pin -> shift
        self.temperatures_C = {"fetA": 25.0, "fetB": 25.0, "mcu": 30.0}
        self.late_counter = False  # a new repetition counts one interrupt later, the manual does not say
        self._periods_left = self._last_repetition = 0
        self.edges = (0xFFDF,) * 6 + (27264,)
        self.stuck_comparators = {}  # address -> output that no input can change
        self._active_period = {TIMER_A: 0xFFDF, TIMER_E: 0xFFDF}  # after a reset; PERxR shows the preload register
        self.legs_in_phase = False
        self.cycles = 0.0  # estimated: there is no timing here
        self._ignore_write = ignore_write
        cpu = self._cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        cpu.mem_map(0x08000000, BANK_1_BYTES)
        cpu.mmio_map(BANK_2, 2 * PAGE_BYTES, self._read, BANK_2, self._write, BANK_2)
        cpu.mem_map(0x10000000, 0x8000)
        cpu.mem_map(0x20000000, 0x20000)
        cpu.mem_map(0x1FFF0000, 0x10000)  # calibration values of the factory, and the two places to return to
        cpu.mem_map(0xE0000000, 0x100000)
        for start, size in ((0x40000000, 0x30000), (0x48000000, 0x2000), (0x50000000, 0x2000)):
            cpu.mmio_map(start, size, self._read, start, self._write, start)
        cpu.mem_write(0x1FFF75A8, struct.pack("<H", MCU_AT_30_C))
        cpu.mem_write(0x1FFF75CA, struct.pack("<H", MCU_AT_130_C))
        with ELF.open("rb") as file:
            elf = ELFFile(file)
            for segment in elf.iter_segments("PT_LOAD"):
                cpu.mem_write(segment["p_paddr"], segment.data())
            text = elf.get_section_by_name(".text")
            code = struct.unpack(f"<{len(text.data()) // 2}H", text.data()[:len(text.data()) & ~1])
            self._divisions = {text["sh_addr"] + 2 * n for n, (high, low) in enumerate(zip(code, code[1:]))
                               if high & 0xFFB0 == 0xEE80 and low & 0x0F50 == 0x0A00}  # VDIV.F32
            symbols = list(elf.get_section_by_name(".symtab").iter_symbols())
        self.symbols = {symbol.name: symbol["st_value"] for symbol in symbols}
        self._functions = sorted((symbol["st_value"] & ~1, symbol.name) for symbol in symbols if symbol["st_info"]["type"] == "STT_FUNC")
        cpu.hook_add(UC_HOOK_CODE, self._count)
        cpu.hook_add(UC_HOOK_CODE, self._nmi_returns, begin=NMI_RETURN, end=NMI_RETURN)
        cpu.hook_add(UC_HOOK_CODE, self._time_is_read, begin=self.symbols["HAL_GetTick"] & ~1, end=self.symbols["HAL_GetTick"] & ~1)
        cpu.hook_add(UC_HOOK_CODE, self._failed, begin=self.symbols["Error_Handler"] & ~1, end=self.symbols["Error_Handler"] & ~1)
        self.time_passes_when_read = True  # so that every wait ends. False for tests with a clock of their own.
        self.to_chip, self.from_chip = [], ""  # characters on the virtual COM port. The USB below it is not emulated.
        cpu.hook_add(UC_HOOK_CODE, self._serial_read, begin=self.symbols["SERIAL_Read"] & ~1, end=self.symbols["SERIAL_Read"] & ~1)
        cpu.hook_add(UC_HOOK_CODE, self._serial_write, begin=self.symbols["SERIAL_Write"] & ~1, end=self.symbols["SERIAL_Write"] & ~1)
        cpu.reg_write(UC_ARM_REG_SP, self.symbols["_estack"])
        self._run(self.symbols["Reset_Handler"], self.symbols["APP_Poll"])  # up to the main loop
        self.thread_sp = cpu.reg_read(UC_ARM_REG_SP)

    def _run(self, start, until):
        self._error = None
        try:
            self._cpu.emu_start(start | 1, until & ~1, count=5_000_000)
        finally:
            if self._error:
                raise self._error
        if self._cpu.reg_read(UC_ARM_REG_PC) & ~1 != until & ~1:
            raise RuntimeError(f"stuck in {self._function(UC_ARM_REG_PC)}, called from {self._function(UC_ARM_REG_LR)}")

    def _function(self, register):
        address = self._cpu.reg_read(register)
        return max(((start, name) for start, name in self._functions if start <= address), default=(0, "?"))[1]

    def call(self, name, r0=0, s0=0.0):
        self._cpu.reg_write(UC_ARM_REG_SP, self.thread_sp)
        self._cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        self._cpu.reg_write(UC_ARM_REG_R0, r0)
        self._cpu.reg_write(UC_ARM_REG_S0, struct.unpack("<I", struct.pack("<f", s0))[0])
        self._run(self.symbols[name], RETURN)
        return self._cpu.reg_read(UC_ARM_REG_R0) & 0xFF

    def call_address(self, name, r0=0):
        self.call(name, r0)
        return self._cpu.reg_read(UC_ARM_REG_R0)

    def _count(self, _, address, *__):
        self.cycles += DIVISION_CYCLES if address in self._divisions else INSTRUCTION_CYCLES
        if self._nmi and self._stacked is None:
            self._nmi, self._stacked = False, [self._cpu.reg_read(register) for register in STACKED]
            self._cpu.reg_write(UC_ARM_REG_LR, NMI_RETURN | 1)
            self._cpu.reg_write(UC_ARM_REG_PC, self.symbols["NMI_Handler"] | 1)

    def _nmi_returns(self, *_):
        for register, value in zip(STACKED, self._stacked):
            self._cpu.reg_write(register, value | 1 if register == UC_ARM_REG_PC else value)
        self._stacked = None

    def _failed(self, *_):
        self._stop(RuntimeError(f"Error_Handler, called from {self._function(UC_ARM_REG_LR)}"))

    def _time_is_read(self, *_):
        if self.time_passes_when_read:
            self._tick()

    def _tick(self, ticks=1):
        address = self.symbols["uwTick"]
        self._cpu.mem_write(address, struct.pack("<I", (struct.unpack("<I", self._cpu.mem_read(address, 4))[0] + ticks) & 0xFFFFFFFF))

    def _return(self, value):
        self._cpu.reg_write(UC_ARM_REG_R0, value & 0xFFFFFFFF)
        self._cpu.reg_write(UC_ARM_REG_PC, self._cpu.reg_read(UC_ARM_REG_LR))

    def _serial_read(self, *_):
        self._return(self.to_chip.pop(0) if self.to_chip else -1)

    def _serial_write(self, *_):
        self.from_chip += self.text(self._cpu.reg_read(UC_ARM_REG_R0))
        self._return(0)

    def text(self, address):
        return bytes(self._cpu.mem_read(address, 512)).split(b"\0")[0].decode("ascii")

    def main_loop(self):
        """One round, with an interrupt after it."""
        self.poll()
        self.measure()
        self.period()

    def poll(self):
        """One round of the main loop. The clock jumps by 100 ms, so every round sends telemetry and needs a new temperature."""
        self.temperature_is_due()
        self._tick(ticks=100)
        self.call("APP_Poll")
        self.call("COMMS_Poll")

    # what the firmware shows

    def _app(self, offset, form):
        return struct.unpack(form, self._cpu.mem_read(self.symbols["app"] + offset, struct.calcsize(form)))[0]

    @property
    def state(self):
        return STATES[self._app(0, "<B")]

    @property
    def last_stop(self):
        return STOPS[self._app(1, "<B")]

    @property
    def wrong_register(self):
        return self._app(4, "<I")

    @property
    def limits(self):
        """V_IN min, max, V_OUT min, max, inductor current, I_OUT min, max, I_IN min, max"""
        return [self._app(offset, "<f") for offset in range(12, 48, 4)]

    @property
    def outputs(self):
        """The outputs that are on: ha, la, hb, lb. The pin must also still belong to the HRTIM."""
        enabled = self.get(COMMON + OENR)
        return {name for name, bit, port, pin in (("ha", 0, GPIOA, 8), ("la", 1, GPIOA, 9), ("hb", 8, GPIOC, 8), ("lb", 9, GPIOC, 9))
                if enabled >> bit & 1 and self.get(port) >> 2 * pin & 3 == 2}

    # what happens on the chip

    def temperature_is_due(self):
        """The next interrupt reads the last temperatures and starts new conversions, instead of only every 64th."""
        self._cpu.mem_write(self.symbols["interruptsWithoutTemperature"], struct.pack("<I", 63))

    def start(self, limits=(12.5, 80, 0, 80, 20), request_A=5.0):
        """request_A: at V_OUT, below 0 it is forced to flow back"""
        for _ in range(2):
            self.temperature_is_due()
            self.measure()
            self.period()
        address = 0x2001F000 - 0x100
        self._cpu.mem_write(address, struct.pack("<9f", *limits, min(request_A, 0), request_A, -20, 20))
        return bool(self.call("APP_Start", address))

    def measure(self):
        """All conversions of one period."""
        def counts(pin, conversions=1):
            return min(max(round(self._seen_V(pin) / 3.32 * 4096), 0), 4095) * conversions
        self.registers[ADC1 + 0x80], self.registers[ADC1 + 0x84] = counts("currentL"), counts("currentOut")
        self.registers[ADC1 + 0x40] = counts("currentRipple" if "currentRipple" in self.pins_V else "currentL")
        self.registers[ADC2 + 0x80], self.registers[ADC3 + 0x80] = counts("voltageOut", 8), counts("voltageIn", 8)
        for adc, flags in ((ADC1, EOC | JEOC | JEOS), (ADC2, JEOC | JEOS), (ADC3, JEOC | JEOS)):
            self.registers[adc] = self.get(adc) | flags

    def _temperature_counts(self, adc):
        if adc == ADC5:
            return round((MCU_AT_30_C + (self.temperatures_C["mcu"] - 30) / 100 * (MCU_AT_130_C - MCU_AT_30_C)) * 3.0 / 3.32)
        celsius = self.temperatures_C["fetA" if adc == ADC3 else "fetB"]
        if celsius in ("open", "shorted"):
            return 4095 if celsius == "open" else 0
        resistance = math.exp(3380 * (1 / (celsius + 273.15) - 1 / 298.15))
        return round(4096 * resistance / (1 + resistance))

    def period(self):
        """A period starts. When the last values have run often enough, the new ones start and the interrupt comes. Returns its
        cycles, or 0."""
        self._update_faults()
        if self._periods_left:
            self._periods_left -= 1
            return 0
        repetition = self.get(TIMER_A + REPETITIONS)
        self._periods_left, self._last_repetition = self._last_repetition if self.late_counter else repetition, repetition
        self.repetition = self._periods_left
        self.edges = tuple(self.get(register) for register in EDGES)
        self.registers[TIMER_A + TIMISR] = REPETITION
        before = self.cycles
        self.call("HRTIM1_TIMA_IRQHandler")
        return self.cycles - before

    # registers

    def get(self, address):
        return self.registers.get(address, 0)

    def _read(self, _cpu, offset, size, start):
        try:
            address = (start + offset) & ~3
            return self._value(address) >> 8 * ((start + offset) & 3) & ((1 << 8 * size) - 1)
        except Exception as error:
            self._stop(error)
            return 0

    def _value(self, address):
        if BANK_2 <= address < BANK_2 + 2 * PAGE_BYTES:
            return self._read_flash(address)
        value = self.get(address)
        if address == RCC:  # every oscillator and the PLL are ready at once
            return value | (value & 1 << 8) << 2 | (value & (1 << 16 | 1 << 24)) << 1
        if address == RCC + 0x98:  # 48 MHz oscillator for USB
            return value | (value & 1) << 1
        if address == RCC + 0x08:  # the clock switches at once
            return value & ~0xC | (value & 3) << 2
        if address in (COMP1, COMP2, COMP5, COMP6):
            return value | self._comparator(address) << 30
        if address == USART2 + 0x1C:
            return 3 << 21  # sender and receiver ready
        if address in (ADC2 + ADC_DR, ADC3 + ADC_DR, ADC5 + ADC_DR):
            self.registers[address - ADC_DR] = self.get(address - ADC_DR) & ~EOC
        if address == COMMON + ISR:
            return value | 1 << 16  # calibrated
        if address in (TIMER_A + COUNTER, TIMER_E + COUNTER):  # shortly after the period start, leg E is read a few cycles later
            return 3200 if address < TIMER_E else 3400 if self.legs_in_phase else 3400 + 16064
        if address & ~0xFF in (DAC3, DAC4) and address & 0xFF in (0x2C, 0x30):  # the DAC puts out what was written
            return self.get((address & ~0xFF) + (0x08 if address & 0xFF == 0x2C else 0x14)) & 0xFFF
        return value

    def _read_flash(self, address):
        if not self.get(FLASH_OPTR) >> 22 & 1:
            raise RuntimeError("with one bank there is nothing at this address")
        if address & ~7 in self.flash.unreadable and not self.get(FLASH_ECCR) >> 31:
            self.registers[FLASH_ECCR] = self.get(FLASH_ECCR) | 1 << 31
            self._nmi = True
            if self.get(SYSCFG + 0x18) >> 3 & 1:  # system fault of the HRTIM
                self.registers[COMMON + ISR] = self.get(COMMON + ISR) | 1 << 5
                self.registers[COMMON + OENR] = 0
        return self.flash.words.get(address, 0xFFFFFFFF)

    def _command_flash(self, value):
        """A write to the control register."""
        if self.get(FLASH_CR) >> 31:
            return
        self.registers[FLASH_CR] = value & ~(1 << 16)
        if value >> 16 & 1 and value >> 1 & 1:
            self._outputs_must_be_off()
            if not value >> 11 & 1 or self._cpu.reg_read(UC_ARM_REG_PRIMASK):
                raise RuntimeError("nobody feeds the watchdog while the page is erased")
            self.flash.erase(value >> 3 & 0x7F)

    def _outputs_must_be_off(self):
        if self.outputs:
            raise RuntimeError("the outputs are on while the flash is written")

    def _write(self, _cpu, offset, size, value, start):
        try:
            address, shift = (start + offset) & ~3, 8 * ((start + offset) & 3)
            mask = (1 << 8 * size) - 1 << shift
            value = self.get(address) & ~mask | value << shift & mask
            if not self._ignore_write(address, value):
                self._set(address, value)
        except Exception as error:
            self._stop(error)

    def _stop(self, error):
        self._error = self._error or error
        self._cpu.emu_stop()

    def _set(self, address, value):
        old = self.get(address)
        if address >= BANK_2 and address < BANK_2 + 2 * PAGE_BYTES:
            self._outputs_must_be_off()
            error = 1 << 7 if not self.get(FLASH_CR) & 1 or self.get(FLASH_SR) else self.flash.write(address, value)
            self.registers[FLASH_SR] = self.get(FLASH_SR) | error
            return
        if address == RCC + 0x94 and value >> 23 & 1:
            value &= 0x7FFFFF  # the reset flags are cleared
        if address == FLASH_CR:
            self._command_flash(value)
            return
        if address == FLASH + 0x08:
            self._flash_keys.append(value)
            if tuple(self._flash_keys[-2:]) == FLASH_KEYS:
                self.registers[FLASH_CR] = self.get(FLASH_CR) & ~(1 << 31)
        elif address in (FLASH_SR, FLASH_ECCR):
            value = old & ~value
        elif address in (ADC1, ADC2, ADC3, ADC5):  # write 1 to clear
            value = old & ~value
        elif address in (ADC1 + ADC_CR, ADC2 + ADC_CR, ADC3 + ADC_CR, ADC5 + ADC_CR):  # control: writing 0 does nothing, calibration is done at once, on = ready
            value = value & ~(1 << 31) | old & 0b1101
            if value & 1:
                self.registers[address - ADC_CR] = self.get(address - ADC_CR) | ADC_READY
            if value & 1 << 2 and address != ADC1 + ADC_CR:  # started by software: converts once, at once
                value &= ~(1 << 2)
                self.registers[address - ADC_CR + ADC_DR] = self._temperature_counts(address - ADC_CR)
                self.registers[address - ADC_CR] |= EOC
        elif address in (GPIOA + 0x18, GPIOB + 0x18, GPIOC + 0x18):
            self.registers[address - 4] = self.get(address - 4) & ~(value >> 16) | value & 0xFFFF
        elif address in (COMP1, COMP2, COMP5, COMP6) and old >> 31:
            value = old  # locked
        elif address in (TIMER_A + TIMICR, TIMER_E + TIMICR):
            self.registers[address - 4] = self.get(address - 4) & ~value
        elif address == COMMON + ICR:
            self.registers[COMMON + ISR] = self.get(COMMON + ISR) & ~value
        elif address in (TIMER_A + PERIOD, TIMER_E + PERIOD):
            if not self.get(address - PERIOD) & PRELOAD:
                self._active_period[address - PERIOD] = value
        elif address == COMMON + CR2:  # software update: preload -> active, the bits clear themselves
            for timer, bit in ((TIMER_A, 1 << 1), (TIMER_E, 1 << 5)):
                if value & bit:
                    self._active_period[timer] = self.get(timer + PERIOD)
            value &= ~0x3F
        elif address == HRTIM and value & COUNTERS_ON == COUNTERS_ON != old & COUNTERS_ON:
            # A counter that starts with another period never meets the other one again (RM0440 28.3.4, roll-over)
            self.legs_in_phase = self._active_period[TIMER_A] == self._active_period[TIMER_E]
        elif address == COMMON + OENR:
            value |= old
        elif address == COMMON + ODISR:
            self.registers[COMMON + OENR] = self.get(COMMON + OENR) & ~value
        elif address in (COMMON + FLTINR1, COMMON + FLTINR2):
            for shift in (0, 8, 16, 24):
                if old >> shift + 7 & 1 and (address == COMMON + FLTINR1 or shift < 16):
                    value = value & ~(0xFF << shift) | old & 0xFF << shift
        elif address in (COMMON + FLTINR3, COMMON + FLTINR4):  # takes a value only while the fault input is off
            enables = self.get(address - 0x38)
            for shift in (0, 8, 16, 24):
                if enables >> shift & 1 and (address == COMMON + FLTINR3 or shift < 16):
                    value = value & ~(0xFF << shift) | old & 0xFF << shift
        elif address in (TIMER_A + FLTR, TIMER_E + FLTR) and old >> 31:
            value = old
        elif address in (TIMER_A + DEAD_TIME, TIMER_E + DEAD_TIME) and old & 0xC000C000:
            value = old
        self.registers[address] = value
        self._update_faults()

    def _seen_V(self, pin):
        """The pin with the errors of the parts. The current signals are inverted around the middle."""
        middle_V = 1.66 if "current" in pin else 0.0
        return middle_V + (self.pins_V[pin] - middle_V) * self.sensor_errors.get(pin.replace("Ripple", "L"), 1.0) + self.sensor_zeros_V.get(pin.replace("Ripple", "L"), 0.0)

    def _pin_V(self, pin):
        if pin == "voltageOut" and self.get(GPIOA) >> 14 & 3 == 0 and self.get(GPIOA + 0x0C) >> 14 & 3 == 1:
            return max(self._seen_V(pin), 0.33)  # pull-up against the divider
        return self._seen_V(pin)

    def _comparator(self, address):
        if address in self.stuck_comparators:
            return self.stuck_comparators[address]
        _, pin, dac = next(entry for entry in FAULTS.values() if entry[0] == address)
        dac_on = self.get(dac & ~0xFF) >> (0 if dac & 0xFF == 0x08 else 16) & 1
        connected = self.get(address) >> 4 & 7 == 0b100 and self.get(address) >> 8 & 1 == 0
        return int(self.get(address) & 1 and dac_on and connected and self._pin_V(pin) > self.get(dac) / 4096 * 3.32)

    def _update_faults(self):
        """Fault inputs act on levels. A blanked one counts as deaf: blanking depends on timers that may not even run."""
        for fault, (comparator, _, _) in FAULTS.items():
            number, shift = (fault - 1, 8 * (fault - 1)) if fault < 5 else (fault - 1, 8 * (fault - 5))
            setting = self.get(COMMON + (FLTINR1 if fault < 5 else FLTINR2)) >> shift & 0xFF
            source = setting >> 2 & 1 | (self.get(COMMON + FLTINR2) >> 16 + number & 1) << 1
            blanked = self.get(COMMON + (FLTINR3 if fault < 5 else FLTINR4)) >> shift & 1
            if not setting & 1 or source != 1 or blanked or self._comparator(comparator) != setting >> 1 & 1:
                continue
            self.registers[COMMON + ISR] = self.get(COMMON + ISR) | FAULT_FLAG[fault]
            for timer, outputs in ((TIMER_A, 0x003), (TIMER_E, 0x300)):
                if self.get(timer + FLTR) & FAULT_ENABLE[fault]:
                    self.registers[COMMON + OENR] = self.get(COMMON + OENR) & ~outputs
