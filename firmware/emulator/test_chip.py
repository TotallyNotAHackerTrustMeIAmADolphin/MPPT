"""The finished firmware on an emulated chip. Build it first: pio run -d firmware -e board"""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "sim"))
import power_stage
from power_stage import PERIOD_s, average, battery, resistor, shorted_fet

import chip as chip_module
from chip import (CMP1, CMP2, CMP3, CMP4, COMMON, COMP1, COMP2, COMP5, COMP6, DAC3, EOC, ADC1, FAULTS, FLTINR3, FLTINR4, ODISR, PERIOD,
                  TIMER_A, TIMER_E, TIMISR, REPETITION, Chip)

NO_EDGE, FIRST_EDGE = 0xFFDF, 0xC0  # control/edges.h and .c
LIMITS = (12.5, 80, 0, 80, 20)
stage = power_stage.PowerStage()


def edges(chip):
    """What the HRTIM does in the period that starts now."""
    return tuple(chip.get(register) for register in (TIMER_A + CMP4, TIMER_A + CMP1, TIMER_E + CMP1, TIMER_E + CMP4,
                                                     TIMER_A + CMP2, TIMER_A + CMP3, TIMER_A + PERIOD))


def waveform(chip, rise_a, fall_a, rise_b, fall_b, sample, ripple, period):
    """For power_stage: the gates that follow from the edges and the outputs that are on."""
    outputs = chip.outputs
    if len(outputs) == 4:
        high_off_a = 0 if rise_a == NO_EDGE else period if fall_a == NO_EDGE else fall_a - FIRST_EDGE
        high_on_b = 0 if fall_b == NO_EDGE else period if rise_b == NO_EDGE else rise_b - FIRST_EDGE
        return high_off_a, high_on_b, sample, ripple, period
    if len(outputs) > 1:
        raise AssertionError(f"only {outputs} are on")
    gate = outputs.pop() if outputs else None
    start, end = {"ha": (rise_a, fall_a), "la": (fall_a, rise_a), "hb": (rise_b, fall_b), "lb": (fall_b, rise_b), None: (0, 0)}[gate]
    if start == NO_EDGE:
        gate = None
    return start, end, sample, ripple, period, gate


def closed_loop(chip, source, load, vin_V, vout_V, periods, each_period=lambda period: None):
    """The firmware drives the simulated power stage. What the interrupt writes takes effect one period later."""
    def compare(time_5us, sample):
        now = edges(chip)
        if sample:
            chip.pins_V.update(currentL=sample["isense_l"], currentRipple=sample["isense_l_ripple"], currentOut=sample["isense_out"],
                               voltageIn=sample["vsense_in"], voltageOut=sample["vsense_out"])
            chip.measure()
            each_period(time_5us)
            closed_loop.instructions = max(closed_loop.instructions, chip.period())
        return waveform(chip, *now)
    closed_loop.instructions = 0
    signals = stage.run(compare, source, load, vin_V, vout_V, periods, periods)  # samples exist only while it records
    first = next(i for i, time_s in enumerate(signals["time"]) if time_s > (periods - 40) * PERIOD_s)
    return {name: values[first:] for name, values in signals.items()}


def checked_registers(chip):
    """The table of registers.c: address, mask, expected."""
    with chip_module.ELF.open("rb") as file:
        symbol = chip_module.ELFFile(file).get_section_by_name(".symtab").get_symbol_by_name("settings")[0]
    return list(struct.iter_unpack("<3I", bytes(chip._cpu.mem_read(symbol["st_value"], symbol["st_size"]))))


class Start(unittest.TestCase):
    def test_nothing_switches_on_by_itself(self):
        chip = Chip()
        for _ in range(100):
            chip.measure()
            chip.period()
            self.assertEqual((chip.state, chip.outputs), ("off", set()))

    def test_healthy_chip_starts(self):
        chip = Chip()
        self.assertTrue(chip.start())
        self.assertEqual((chip.state, chip.last_stop), ("testing FETs", "none"))

    def test_every_wrong_bit_in_a_checked_register_refuses_the_start(self):
        chip = Chip()
        settings = checked_registers(chip)
        self.assertGreater(len(settings), 40)
        healthy = dict(chip.registers)
        for address, mask, _ in settings:
            for bit in range(32):
                if mask >> bit & 1:
                    chip.registers = {**healthy, address: healthy.get(address, 0) ^ 1 << bit}
                    self.assertFalse(chip.start(), f"{address:#x} bit {bit}")
                    self.assertEqual(chip.outputs, set())

    def test_blanking_from_cubemx_refuses_the_start(self):
        """The generated code switches it on, and then a trip is deaf for a part of every period."""
        chip = Chip(ignore_write=lambda address, value: address in (COMMON + FLTINR3, COMMON + FLTINR4) and value == 0)
        self.assertNotEqual(chip.get(COMMON + FLTINR3), 0)
        self.assertFalse(chip.start())
        self.assertEqual(chip.last_stop, "trip test")

    def test_dead_comparator_refuses_the_start(self):
        for comparator in (COMP1, COMP2, COMP5, COMP6):
            for level in (0, 1):
                with self.subTest(comparator=hex(comparator), level=level):
                    chip = Chip()
                    chip.stuck_comparators[comparator] = level
                    self.assertFalse(chip.start())
                    self.assertEqual(chip.last_stop, "trip test")

    def test_empty_output_starts(self):
        chip = Chip()
        chip.pins_V["voltageOut"] = 0.0
        self.assertTrue(chip.start())

    def test_locks_hold_and_a_second_start_works(self):
        chip = Chip()
        self.assertTrue(chip.start())
        chip.call("APP_Stop")
        self.assertEqual(chip.last_stop, "requested")
        locked = {address: chip.get(address) for address in (COMP1, COMP2, COMP5, COMP6)}
        for address in locked:
            chip._set(address, 0)
        self.assertEqual(locked, {address: chip.get(address) for address in locked})
        self.assertTrue(chip.start())


class ClosedLoop(unittest.TestCase):
    CASES = (("buck", 51.2, 25.6), ("boost", 25.6, 51.2), ("both legs", 48, 47), ("steep buck", 78, 40), ("steep boost", 40, 78))

    def test_starts_and_reaches_the_current(self):
        for name, vin_V, vout_V in self.CASES:
            for request_A in (8.0, -8.0):
                with self.subTest(name, request_A=request_A):
                    chip = Chip()
                    self.assertTrue(chip.start(LIMITS, request_A))
                    signals = closed_loop(chip, battery("vin", vin_V), battery("vout", vout_V), vin_V, vout_V, 400)
                    self.assertEqual((chip.state, chip.last_stop), ("running", "none"))
                    self.assertAlmostEqual(average(signals, "vil#branch"), request_A, delta=0.6)

    def test_starts_into_an_empty_output(self):
        chip = Chip()
        self.assertTrue(chip.start(LIMITS, 8.0))
        closed_loop(chip, battery("vin", 51.2), resistor(20), 51.2, 0.0, 900)
        self.assertEqual((chip.state, chip.last_stop), ("running", "none"))

    def test_shorted_fet_refuses_the_start(self):
        for name, nodes in (("Q201", "in vsa"), ("Q202", "vsa 0"), ("Q203", "out vsb"), ("Q204", "vsb 0")):
            with self.subTest(name):
                chip = Chip()
                self.assertTrue(chip.start(LIMITS))
                closed_loop(chip, battery("vin", 51.2), battery("vout", 25.6) + shorted_fet(nodes), 51.2, 25.6, 60)
                self.assertEqual((chip.state, chip.outputs), ("off", set()))
                # Q201 connects the higher voltage to the inductor, that trips before the first pulse
                self.assertEqual(chip.last_stop, "trip" if name == "Q201" else "shorted FET")


class Running(unittest.TestCase):
    def setUp(self):
        self.chip = Chip()
        self.assertTrue(self.chip.start(LIMITS, 8.0))
        closed_loop(self.chip, battery("vin", 51.2), battery("vout", 25.6), 51.2, 25.6, 200)
        self.assertEqual((self.chip.state, len(self.chip.outputs)), ("running", 4))

    def next_period(self):
        self.chip.measure()
        self.chip.period()

    def test_trips_switch_off_without_the_cpu(self):
        for fault, (_, pin, _) in FAULTS.items():
            with self.subTest(fault=fault):
                self.setUp()
                self.chip.pins_V[pin] = 0.2 if fault == 4 else 3.2
                self.chip._update_faults()
                self.assertEqual(self.chip.outputs, set())
                self.next_period()
                self.assertEqual((self.chip.state, self.chip.last_stop), ("off", "trip"))

    def test_changed_register_switches_off(self):
        self.chip.registers[COMMON + 0x3C] = 0
        self.chip.call("APP_Poll")
        self.assertEqual((self.chip.last_stop, self.chip.wrong_register, self.chip.outputs), ("register", COMMON + 0x3C, set()))

    def test_moved_trip_threshold_switches_off(self):
        self.chip.registers[DAC3 + 0x14] = 4095
        self.chip.call("APP_Poll")
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("trip codes", set()))

    def test_missing_sample_switches_off(self):
        self.chip.measure()
        self.chip.registers[ADC1] &= ~EOC
        self.chip.period()
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("no sample", set()))

    def test_overrun_switches_off(self):
        """The next period starts while the interrupt still calculates."""
        original = self.chip._set
        def period_ends_early(address, value):
            original(address, value)
            if address == TIMER_E + CMP4:
                self.chip.registers[TIMER_A + TIMISR] = REPETITION
        self.chip._set = period_ends_early
        self.next_period()
        self.assertEqual((self.chip.last_stop, self.chip.outputs), ("too slow", set()))

    def test_crash_switches_off_even_with_a_dead_hrtim(self):
        self.chip._ignore_write = lambda address, value: address == COMMON + ODISR
        with self.assertRaisesRegex(RuntimeError, "stuck in HardFault_Handler"):
            self.chip.call("HardFault_Handler")
        self.assertEqual(self.chip.outputs, set())

    def test_interrupt_is_short_enough(self):
        """Not the run time, that needs a real chip: 850 cycles are one period at 200 kHz, and many instructions take more than one.
        The limit only shows when it grows."""
        closed_loop(self.chip, battery("vin", 51.2), battery("vout", 25.6), 51.2, 25.6, 40)
        print(f"\ninterrupt: at most {closed_loop.instructions} instructions")
        self.assertLess(closed_loop.instructions, 600)


if __name__ == "__main__":
    unittest.main()
